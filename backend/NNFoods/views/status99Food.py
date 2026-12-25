"""Envia à 99Food (modalidade Food) as mudanças de status feitas no Zion --
chamado por views/pedido.py (despachar, finalizar, cancelar).

Fluxo exigido pela 99 (não dá para pular etapa):
    entrega pela loja : confirm > ready > delivered
    entrega pela 99   : confirm > ready            (a 99 finaliza)
    retirada na loja  : confirm > ready > finish   ("Confirm Pickup")

O confirm sai do robô NNFoodService assim que o pedido chega. Aqui:
    Despachar  -> ready (na entrega pela 99 é o que chama o motoboy)
    Finalizar  -> ready (se ainda não foi) + delivered / finish
    Cancelar   -> cancel com o reason_id escolhido na tela

Roda numa thread separada e nunca levanta exceção: a 99 fora do ar ou
recusando a transição não pode travar nem desfazer a operação no Zion.
Falha só vai pro log.
"""

import logging
import threading

import infra.db as db

from NNFoods.views import api99Food
from NNFoods.views import regras99Food as regras

log = logging.getLogger('food99.status')

ORIGEM_99FOOD = '99Food'

MOTIVO_PADRAO = 1050  # "Cancelado por problema com o cliente"


def ativo() -> bool:
    """Loja na modalidade Food (credenciais no .env). Sem elas o Zion segue
    no fluxo antigo da Grocery."""
    return api99Food.configurado()


def _orderId(numeroPedido: int):
    try:
        pedido = db.query_one(
            'SELECT ORIGEM, ORDER_NUMBER_WABIZ FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,)
        )
    except Exception as ex:
        log.error(f'pedido {numeroPedido}: falha lendo tb_pedido ({ex})')
        return None

    if pedido is None or pedido['ORIGEM'] != ORIGEM_99FOOD or not pedido['ORDER_NUMBER_WABIZ']:
        return None

    return pedido['ORDER_NUMBER_WABIZ']


def _passo(orderId, nome: str, funcao, *args) -> bool:
    try:
        funcao(orderId, *args)
        log.info(f'{nome} {orderId}: ok')
        return True
    except Exception as ex:
        # Transição já feita (ex.: ready enviado no despacho) também cai
        # aqui -- segue para o próximo passo.
        log.warning(f'{nome} {orderId}: {ex}')
        return False


def _emSegundoPlano(numeroPedido: int, rotina):
    def _rodar():
        orderId = _orderId(numeroPedido)

        if orderId is None:
            return

        try:
            rotina(orderId)
        except Exception as ex:
            log.error(f'pedido {numeroPedido} (99Food {orderId}): {ex}')

    threading.Thread(target=_rodar, daemon=True, name=f'99food-{numeroPedido}').start()


def _tipoEntrega(orderId) -> str:
    try:
        return regras.tipoEntrega(api99Food.detalhePedido(orderId))
    except Exception as ex:
        log.warning(f'detalhe {orderId}: {ex} -- assumindo entrega pela 99')
        return regras.ENTREGA_99


def despachaPedido(numeroPedido: int):
    _emSegundoPlano(numeroPedido, lambda orderId: _passo(orderId, 'ready', api99Food.prontoPedido))


def finalizaPedido(numeroPedido: int):
    def rotina(orderId):
        tipo = _tipoEntrega(orderId)

        # Finalizado sem ter sido despachado: manda o ready antes (se já
        # foi, a 99 recusa e segue).
        _passo(orderId, 'ready', api99Food.prontoPedido)

        if tipo == regras.ENTREGA_LOJA:
            _passo(orderId, 'delivered', api99Food.entreguePedido)
        elif tipo == regras.RETIRADA:
            _passo(orderId, 'finish', api99Food.finalizaPedido)
        # Entrega pela 99: a 99 finaliza sozinha.

    _emSegundoPlano(numeroPedido, rotina)


def cancelaPedido(numeroPedido: int, reasonId: int = None, motivo: str = ''):
    reason = int(reasonId) if reasonId else MOTIVO_PADRAO

    _emSegundoPlano(
        numeroPedido,
        lambda orderId: _passo(orderId, 'cancel', api99Food.cancelaPedido, reason, motivo)
    )
