import time
from typing import List, Optional

import requests

from Goomer.log.logger import getLogger
from Goomer.models.base import from_dict
from Goomer.models.credenciaisGoomer import credenciaisGoomer
from Goomer.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('goomerAPI')

BASE = 'https://api-integration.goomer.app/'

# Token de integração "nível software" (Zion, não por loja) -- confirmado
# em DC_Dados/classes/Goomer/OperacaoGoomer.cs (sistema antigo), o mesmo
# valor já em uso em produção.
INTEGRATION_TOKEN = __import__('os').getenv('GOOMER_INTEGRATION_TOKEN', '')


class goomerAPI:
    """Cliente da API da Goomer. Todo o tráfego com a Goomer passa por
    aqui -- o backend :2002 não fala com a Goomer (mesmo padrão do
    IFoodService/KeetaService). Porta OperacaoGoomer.cs (sistema antigo)."""

    MAX_TENTATIVAS = 3
    BACKOFF_BASE_SEG = 2
    BACKOFF_TETO_SEG = 10
    TIMEOUT_SEG = 30

    def _request(self, method: str, url: str, headers: dict = None,
                 json_body=None) -> Optional[requests.Response]:
        ultimoErro = None

        for tentativa in range(1, self.MAX_TENTATIVAS + 1):
            try:
                return requests.request(
                    method, url, headers=headers, json=json_body,
                    timeout=self.TIMEOUT_SEG,
                )
            except Exception as ex:
                ultimoErro = ex
                if tentativa < self.MAX_TENTATIVAS:
                    espera = min(
                        tentativa * self.BACKOFF_BASE_SEG, self.BACKOFF_TETO_SEG
                    )
                    log.warning(
                        f'{method} {url} tentativa {tentativa}/{self.MAX_TENTATIVAS} '
                        f'falhou ({ex}). Retentando em {espera}s'
                    )
                    time.sleep(espera)

        log.error(f'{method} {url}: sem resposta ({ultimoErro})')
        return None

    def _auth(self, token: OauthTokenResponse) -> dict:
        return {'x-api-key': token.authToken}

    def _status(self, resp) -> str:
        return str(getattr(resp, 'status_code', '-'))

    # -- autenticação --------------------------------------------------

    def oauth_token(self, cred: credenciaisGoomer) -> Optional[OauthTokenResponse]:
        url = f'{BASE}auth/v1/authorize'

        payload = {
            'integrationToken': INTEGRATION_TOKEN,
            'storeId': cred.STORE_ID_GOOMER,
            'clientId': cred.CLIENT_ID_GOOMER,
            'clientSecret': cred.CLIENT_SECRET_GOOMER,
        }

        resp = self._request('POST', url, headers={'Content-Type': 'application/json'}, json_body=payload)

        if resp is None or resp.status_code not in (200, 202):
            log.error(f'oauth_token: HTTP {self._status(resp)}')
            return None

        return from_dict(OauthTokenResponse, resp.json())

    # -- eventos ---------------------------------------------------

    def list_new_orders(self, token: OauthTokenResponse) -> Optional[List[int]]:
        """None (distinto de lista vazia) só quando o token foi
        rejeitado -- deixa quem chamou saber que precisa reautenticar,
        em vez de confundir com "sem pedido novo esse ciclo"."""
        url = f'{BASE}orders/v1.1/list/new'

        resp = self._request('GET', url, headers=self._auth(token))

        if resp is None:
            return []

        if resp.status_code == 401:
            log.warning('list_new_orders: 401 -- token expirado/inválido')
            return None

        if resp.status_code != 200:
            log.error(f'list_new_orders: HTTP {resp.status_code} {resp.text[:300]}')
            return []

        return (resp.json() or {}).get('orders') or []

    def list_cancelled_orders(self, token: OauthTokenResponse) -> List[int]:
        url = f'{BASE}orders/v1.1/list/cancelled'

        resp = self._request('GET', url, headers=self._auth(token))

        if resp is None or resp.status_code != 200:
            return []

        return (resp.json() or {}).get('orders') or []

    # -- pedido -------------------------------------------------

    def get_order_detail(self, order_id: int, token: OauthTokenResponse) -> Optional[dict]:
        url = f'{BASE}orders/v1.1/details/{order_id}'

        resp = self._request('GET', url, headers=self._auth(token))

        if resp is None or resp.status_code != 200:
            log.error(f'get_order_detail {order_id}: HTTP {self._status(resp)}')
            return None

        return resp.json()

    def accept_order(self, order_id: int, token: OauthTokenResponse) -> bool:
        url = f'{BASE}orders/v1.1/accept/{order_id}'

        resp = self._request(
            'POST', url, headers=self._auth(token), json_body={'externalId': ''}
        )

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'accept_order {order_id}: HTTP {self._status(resp)}')

        return ok

    def deny_order(self, order_id: int, token: OauthTokenResponse,
                    message: str = 'Por problemas técnicos não pudemos aceitar o seu pedido') -> bool:
        url = f'{BASE}orders/v1.1/deny/{order_id}'

        resp = self._request(
            'POST', url, headers=self._auth(token), json_body={'message': message}
        )

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'deny_order {order_id}: HTTP {self._status(resp)}')

        return ok

    def update_status(self, order_id: int, status: str, token: OauthTokenResponse) -> bool:
        """status: 'preparing' | 'delivering' | 'finished' | 'canceled'."""
        url = f'{BASE}orders/v1.1/update/{order_id}'

        resp = self._request(
            'POST', url, headers=self._auth(token), json_body={'status': status}
        )

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'update_status {order_id} -> {status}: HTTP {self._status(resp)}')

        return ok
