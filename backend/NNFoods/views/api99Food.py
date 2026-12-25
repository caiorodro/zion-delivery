"""Cliente da OpenAPI 99Food modalidade Food (restaurante) -- usado pelo
backend (status do pedido) e, via rotas /eventos99Food, /ackEventos99Food,
/pedido99Food e /confirmaPedido99Food, pelo robô NNFoodService (polling).

Credenciais e auth_token ficam SÓ no backend (as rotas não têm JWT; o
token daria acesso total à loja na 99, inclusive sobrescrever o cardápio):

    FOOD99_APP_ID=...          id da aplicação (teste ou produção)
    FOOD99_APP_SECRET=...      secret da aplicação
    FOOD99_APP_SHOP_ID=...     AppShopID escolhido na vinculação da loja
    FOOD99_BASE_URL=...        opcional (padrão https://openapi.99food.com)

Sem FOOD99_APP_ID a loja continua no fluxo antigo da Grocery
(NNFoods/views/integracao.py + tb_token99) -- ver configurado().

Toda resposta da 99 é HTTP 200 com {"errno", "errmsg", "data"}; errno 0 =
ok. errno 10100 = auth_token inválido/expirado: renova uma vez e repete.
"""

import json
import logging
import os
import threading
import time

import requests

log = logging.getLogger('food99.api')

TIMEOUT_SEG = 15

ERRNO_TOKEN_INVALIDO = 10100

# authtoken/get (ou qualquer chamada) com o token já vencido -- ex.: backend
# ligado depois de uma noite parado. Só o refresh resolve.
ERRNO_TOKEN_VENCIDO = 10102
ERRNOS_RENOVAR = (ERRNO_TOKEN_INVALIDO, ERRNO_TOKEN_VENCIDO)

# Renova o token com essa folga antes de expirar. A 99 diz que a expiração
# é "aleatória" e na loja de teste o token veio com ~12 min de vida --
# folga grande faria renovar em toda chamada.
FOLGA_EXPIRACAO_SEG = 120

# Intervalo mínimo entre dois refresh de rotina.
INTERVALO_MIN_REFRESH_SEG = 60

_lock = threading.Lock()
_cache = {'token': '', 'expira': 0.0, 'ultimoRefresh': 0.0}


def _env(nome: str, padrao: str = '') -> str:
    return (os.getenv(nome) or padrao).strip()


def baseUrl() -> str:
    return _env('FOOD99_BASE_URL', 'https://openapi.99food.com').rstrip('/')


def configurado() -> bool:
    return bool(_env('FOOD99_APP_ID') and _env('FOOD99_APP_SECRET') and _env('FOOD99_APP_SHOP_ID'))


def appShopId() -> str:
    return _env('FOOD99_APP_SHOP_ID')


def _credenciais() -> dict:
    return {
        'app_id': _env('FOOD99_APP_ID'),
        'app_secret': _env('FOOD99_APP_SECRET'),
        'app_shop_id': _env('FOOD99_APP_SHOP_ID'),
    }


class erro99Food(Exception):
    def __init__(self, errno, errmsg, caminho=''):
        super().__init__(f'{caminho}: errno {errno} - {errmsg}')
        self.errno = errno
        self.errmsg = errmsg


def _json(resp: requests.Response, caminho: str) -> dict:
    if resp.status_code != 200:
        raise erro99Food(-resp.status_code, resp.text[:300], caminho)

    try:
        return resp.json()
    except ValueError:
        raise erro99Food(-1, f'resposta não é JSON: {resp.text[:300]}', caminho)


def _buscaToken(renova: bool) -> dict:
    cred = _credenciais()

    if renova:
        _cache['ultimoRefresh'] = time.time()

        # O refresh estende a validade (na loja de teste o token continua o
        # mesmo); o get seguinte devolve o vigente. Falha no refresh não
        # impede o get.
        try:
            resp = requests.get(f'{baseUrl()}/v1/auth/authtoken/refresh', params=cred, timeout=TIMEOUT_SEG)
            dados = _json(resp, 'authtoken/refresh')

            if dados.get('errno') != 0:
                log.warning(f'authtoken/refresh: errno {dados.get("errno")} - {dados.get("errmsg")}')
        except Exception as ex:
            log.warning(f'authtoken/refresh falhou ({ex})')

    resp = requests.post(f'{baseUrl()}/v1/auth/authtoken/get', json=cred, timeout=TIMEOUT_SEG)
    dados = _json(resp, 'authtoken/get')

    if dados.get('errno') == ERRNO_TOKEN_VENCIDO and not renova:
        log.info('auth_token 99Food vencido, renovando')
        return _buscaToken(renova=True)

    if dados.get('errno') != 0:
        raise erro99Food(dados.get('errno'), dados.get('errmsg'), 'authtoken/get')

    return dados.get('data') or {}


def obterToken(renova: bool = False) -> dict:
    """{'AUTH_TOKEN', 'EXPIRA_EM'} -- do cache enquanto valer."""
    if not configurado():
        raise erro99Food(-1, 'FOOD99_APP_ID/FOOD99_APP_SECRET/FOOD99_APP_SHOP_ID ausentes no .env', 'token')

    with _lock:
        agora = time.time()
        vencendo = _cache['expira'] - FOLGA_EXPIRACAO_SEG < agora

        if renova or not _cache['token'] or vencendo:
            # 1ª vez: só get (pega o token vigente). Recusado (10100) ou
            # perto de vencer: refresh + get, no máximo 1x por minuto.
            podeRenovar = agora - _cache['ultimoRefresh'] >= INTERVALO_MIN_REFRESH_SEG
            fazRefresh = (renova or bool(_cache['token'])) and podeRenovar

            dados = _buscaToken(renova=fazRefresh)

            # get devolveu um token que já está dentro da folga: renova
            # uma vez (sem laço).
            expira = float(dados.get('token_expiration_time') or (agora + 3600))

            if not fazRefresh and podeRenovar and expira - FOLGA_EXPIRACAO_SEG < agora:
                dados = _buscaToken(renova=True)
                expira = float(dados.get('token_expiration_time') or (agora + 3600))

            _cache['token'] = dados.get('auth_token') or ''
            _cache['expira'] = expira

            log.info(f'auth_token 99Food obtido (vence em {int(expira - agora)}s)')

        return {'AUTH_TOKEN': _cache['token'], 'EXPIRA_EM': int(_cache['expira'])}


def chamar(metodo: str, caminho: str, body: dict = None) -> dict:
    """POST (json) ou GET (query) com auth_token. Devolve `data` da
    resposta; levanta erro99Food se errno != 0. Token inválido: renova e
    repete uma vez."""
    for tentativa in (1, 2):
        token = obterToken(renova=(tentativa == 2))['AUTH_TOKEN']
        dados = dict(body or {})
        dados['auth_token'] = token
        url = f'{baseUrl()}/{caminho.lstrip("/")}'

        if metodo.lower() == 'get':
            resp = requests.get(url, params=dados, timeout=TIMEOUT_SEG)
        else:
            resp = requests.post(url, data=json.dumps(dados), headers={'Content-Type': 'application/json'},
                                 timeout=TIMEOUT_SEG)

        retorno = _json(resp, caminho)
        errno = retorno.get('errno')

        if errno == 0:
            return retorno.get('data')

        if errno in ERRNOS_RENOVAR and tentativa == 1:
            log.warning(f'{caminho}: auth_token recusado, renovando')
            continue

        raise erro99Food(errno, retorno.get('errmsg'), caminho)


# -- polling (mesmos endpoints da Grocery, Zion_Service_API) -------------

def listaEventos() -> list:
    """Eventos pendentes de ACK: [{event_id, event_type, order_id,
    create_time}]. Repete os mesmos eventos até o ACK."""
    return chamar('get', 'v1/order/events/list') or []


def ackEventos(eventos: list):
    """ACK dos eventos já guardados pelo robô. Mesmo formato da Grocery
    (auth_token na query, polling_events no corpo)."""
    corpo = {
        'polling_events': [
            {'event_id': e.get('event_id'), 'order_id': e.get('order_id')}
            for e in eventos or []
        ]
    }

    if not corpo['polling_events']:
        return None

    for tentativa in (1, 2):
        token = obterToken(renova=(tentativa == 2))['AUTH_TOKEN']
        resp = requests.post(
            f'{baseUrl()}/v1/order/events/ack', params={'auth_token': token},
            data=json.dumps(corpo), headers={'Content-Type': 'application/json'}, timeout=TIMEOUT_SEG
        )
        retorno = _json(resp, 'events/ack')

        if retorno.get('errno') == 0:
            return retorno.get('data')

        if retorno.get('errno') in ERRNOS_RENOVAR and tentativa == 1:
            continue

        raise erro99Food(retorno.get('errno'), retorno.get('errmsg'), 'events/ack')


# -- pedido -------------------------------------------------------------

def detalhePedido(orderId) -> dict:
    """order_info do pedido (o detalhe vem como data.order_info)."""
    data = chamar('get', 'v1/order/order/detail', {'order_id': str(orderId)}) or {}
    return data.get('order_info') or data


def confirmaPedido(orderId):
    return chamar('post', 'v1/order/order/confirm', {'order_id': str(orderId)})


def prontoPedido(orderId):
    return chamar('post', 'v1/order/order/ready', {'order_id': str(orderId)})


def entreguePedido(orderId):
    # Só pedido com entrega feita pela loja.
    return chamar('post', 'v1/order/order/delivered', {'order_id': str(orderId)})


def finalizaPedido(orderId):
    # Só pedido com retirada na loja ("Confirm Pickup").
    return chamar('post', 'v1/order/order/finish', {'order_id': str(orderId)})


def cancelaPedido(orderId, reasonId: int = 1050, reason: str = ''):
    return chamar('post', 'v1/order/order/cancel', {
        'order_id': str(orderId), 'reason_id': int(reasonId), 'reason': reason or ''
    })
