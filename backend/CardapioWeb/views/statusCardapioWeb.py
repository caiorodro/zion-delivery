"""Envia ao Cardápio Web as mudanças de status feitas no Zion (despachar,
finalizar, cancelar) -- chamado por views/pedido.py.

Roda numa thread separada e nunca levanta exceção: o Cardápio Web fora do
ar ou recusando a transição não pode travar nem desfazer a operação no
Zion. Falha só vai pro log.

Endpoints (POST, sem body, 204 = ok):
    /api/partner/v1/orders/{id}/prepared   confirmed -> ready
    /api/partner/v1/orders/{id}/dispatch   ready -> released (entrega)
                                            ou waiting_to_catch (retirada)
    /api/partner/v1/orders/{id}/delivered  released -> delivered
    /api/partner/v1/orders/{id}/finalize   -> closed
    /api/partner/v1/orders/{id}/cancel     -> canceled (body opcional
                                            {"cancellation_reason": str})
"""

import logging
import os
import threading

import requests

import infra.db as db

log = logging.getLogger('cardapioweb.status')

# Produção por padrão; CARDAPIOWEB_BASE_URL no .env aponta pro sandbox
# (https://integracao.sandbox.cardapioweb.com) em teste.
BASE_URL = os.environ.get('CARDAPIOWEB_BASE_URL', 'https://integracao.cardapioweb.com').rstrip('/')

TIMEOUT_SEG = 15

# 400 com esses códigos = "transição não permitida / pedido já finalizado":
# o pedido já está no status (ou além) -- segue para o próximo passo.
CODIGOS_JA_NO_STATUS = (4002, 4003)


def _dadosPedido(numeroPedido: int):
    """(id no Cardápio Web, api key, é entrega) ou None se o pedido não é
    do Cardápio Web / a loja não tem chave / o banco ainda não tem as
    colunas (sql/add_cardapioweb_columns.sql não rodou)."""
    try:
        pedido = db.query_one(
            'SELECT ORIGEM, ID_PEDIDO_CARDAPIOWEB, TIPO_PEDIDO_IFOOD FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,)
        )

        if pedido is None or pedido['ORIGEM'] != 'CardapioWeb' or not pedido['ID_PEDIDO_CARDAPIOWEB']:
            return None

        empresa = db.query_one('SELECT API_KEY_CARDAPIOWEB FROM tb_empresa')

        if empresa is None or not empresa['API_KEY_CARDAPIOWEB']:
            log.error(f'pedido {numeroPedido}: tb_empresa.API_KEY_CARDAPIOWEB vazia, status não enviado')
            return None

        return (
            pedido['ID_PEDIDO_CARDAPIOWEB'],
            empresa['API_KEY_CARDAPIOWEB'],
            int(pedido['TIPO_PEDIDO_IFOOD'] or 0) == 0,
        )
    except Exception as ex:
        log.error(f'pedido {numeroPedido}: falha lendo dados do Cardápio Web ({ex})')
        return None


def _post(idPedido: str, apiKey: str, acao: str, body: dict = None) -> bool:
    url = f'{BASE_URL}/api/partner/v1/orders/{idPedido}/{acao}'

    try:
        resp = requests.post(
            url,
            headers={'X-API-KEY': apiKey, 'Accept': 'application/json'},
            json=body,
            timeout=TIMEOUT_SEG,
        )
    except Exception as ex:
        log.error(f'{acao} {idPedido}: sem resposta ({ex})')
        return False

    if resp.status_code in (200, 204):
        log.info(f'{acao} {idPedido}: ok')
        return True

    try:
        codigo = resp.json().get('code')
    except Exception:
        codigo = None

    if resp.status_code == 400 and codigo in CODIGOS_JA_NO_STATUS:
        log.info(f'{acao} {idPedido}: transição já feita/não aplicável ({resp.text})')
        return True

    log.error(f'{acao} {idPedido}: HTTP {resp.status_code} - {resp.text}')
    return False


def _emSegundoPlano(numeroPedido: int, passos):
    """passos(dados) -> lista de (acao, body). Executa em sequência numa
    thread daemon."""
    def _rodar():
        dados = _dadosPedido(numeroPedido)

        if dados is None:
            return

        idPedido, apiKey, _ = dados

        for acao, body in passos(dados):
            if not _post(idPedido, apiKey, acao, body):
                break

    threading.Thread(target=_rodar, daemon=True, name=f'cardapioweb-{numeroPedido}').start()


def despachaPedido(numeroPedido: int):
    # dispatch exige o pedido em `ready` -- marca preparado antes. Se já
    # estava pronto, o /prepared volta 4003 e segue.
    _emSegundoPlano(numeroPedido, lambda dados: [('prepared', None), ('dispatch', None)])


def finalizaPedido(numeroPedido: int):
    # Entrega: delivered (released -> delivered) e depois finalize.
    # Retirada/local: só finalize. Pedido finalizado no Zion sem ter sido
    # despachado antes também passa por prepared/dispatch (4003 = já foi).
    def passos(dados):
        _, _, ehEntrega = dados
        lista = [('prepared', None), ('dispatch', None)]

        if ehEntrega:
            lista.append(('delivered', None))

        lista.append(('finalize', None))
        return lista

    _emSegundoPlano(numeroPedido, passos)


def cancelaPedido(numeroPedido: int, motivo: str = ''):
    body = {'cancellation_reason': motivo} if motivo else None
    _emSegundoPlano(numeroPedido, lambda dados: [('cancel', body)])
