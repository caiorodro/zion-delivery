import time
from typing import List, Optional

import requests

from IFood.log.logger import getLogger
from IFood.models.base import from_dict
from IFood.models.credenciaisIFood import credenciaisIFood
from IFood.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('ifoodAPI')

BASE = 'https://merchant-api.ifood.com.br'

# refreshToken legado mantido igual ao fluxo do backend/DC_IFood.cs. O grant
# por clientId/clientSecret não usa de fato esse valor, mas preservamos o
# request idêntico ao que já roda em produção. NUNCA logar credenciais.
_REFRESH_TOKEN_HEADER = ''
_REFRESH_TOKEN_BODY = ''


class ifoodAPI:
    """Cliente da merchant-api do iFood. Todo o tráfego com o iFood passa
    por aqui -- o backend :2002 não fala mais com o iFood."""

    MAX_TENTATIVAS = 3
    BACKOFF_BASE_SEG = 2
    BACKOFF_TETO_SEG = 10
    TIMEOUT_SEG = 30

    def _request(self, method: str, url: str, headers: dict = None,
                 json_body=None, data=None) -> Optional[requests.Response]:
        ultimoErro = None

        for tentativa in range(1, self.MAX_TENTATIVAS + 1):
            try:
                return requests.request(
                    method, url, headers=headers, json=json_body, data=data,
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
        return {'Authorization': f'Bearer {token.accessToken}'}

    def _status(self, resp) -> str:
        return str(getattr(resp, 'status_code', '-'))

    # -- autenticação --------------------------------------------------

    def oauth_token(self, cred: credenciaisIFood) -> Optional[OauthTokenResponse]:
        url = f'{BASE}/authentication/v1.0/oauth/token'

        # O iFood passou a recusar parâmetros na query string (HTTP 400 "Query
        # string parameters are not allowed; send every parameter in the
        # request body", 12/2026): vão no corpo form-urlencoded (requests
        # codifica). Credencial não vai mais em header.
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/x-www-form-urlencoded',
        }

        corpo = {
            'grantType': (cred.GRANT_TYPE_IFOOD or '').strip(),
            'clientId': (cred.CLIENT_ID_IFOOD or '').strip(),
            'clientSecret': (cred.CLIENT_SECRET_IFOOD or '').strip(),
        }

        resp = self._request('POST', url, headers=headers, data=corpo)

        if resp is None or resp.status_code not in (200, 202):
            # Corpo da resposta do iFood (não tem credencial) -- só o código
            # não dizia o motivo do 400.
            detalhe = resp.text[:300] if resp is not None else ''
            log.error(f'oauth_token: HTTP {self._status(resp)} {detalhe}')
            return None

        return from_dict(OauthTokenResponse, resp.json())

    # -- eventos ---------------------------------------------------

    def polling_events(self, merchant_id: str, token: OauthTokenResponse) -> List[dict]:
        url = f'{BASE}/events/v1.0/events:polling?categories=ALL'

        headers = {
            **self._auth(token),
            'Accept': 'application/json',
            'x-polling-merchants': merchant_id,
        }

        resp = self._request('GET', url, headers=headers)

        if resp is None:
            return []

        if resp.status_code in (200,):
            return resp.json() or []

        if resp.status_code in (204,):
            return []

        log.error(f'polling_events: HTTP {resp.status_code} {resp.text[:300]}')
        return []

    def acknowledge(self, event_ids: List[str], token: OauthTokenResponse) -> bool:
        if not event_ids:
            return True

        url = f'{BASE}/order/v1.0/events/acknowledgment'

        headers = {
            **self._auth(token),
            'Accept': '*/*',
            'Content-Type': 'application/json',
        }

        resp = self._request(
            'POST', url, headers=headers,
            json_body=[{'id': i} for i in event_ids],
        )

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'acknowledge ({len(event_ids)} eventos): HTTP {self._status(resp)}')

        return ok

    # -- pedido -------------------------------------------------

    def get_order(self, order_id: str, token: OauthTokenResponse) -> Optional[dict]:
        url = f'{BASE}/order/v1.0/orders/{order_id}'

        headers = {**self._auth(token), 'Accept': 'application/json'}

        resp = self._request('GET', url, headers=headers)

        if resp is None or resp.status_code != 200:
            log.error(f'get_order {order_id}: HTTP {self._status(resp)}')
            return None

        return resp.json()

    def confirm(self, order_id: str, token: OauthTokenResponse) -> bool:
        return self._acao_pedido(order_id, 'confirm', token)

    def ready_to_pickup(self, order_id: str, token: OauthTokenResponse) -> bool:
        return self._acao_pedido(order_id, 'readyToPickup', token)

    def _acao_pedido(self, order_id: str, acao: str, token: OauthTokenResponse) -> bool:
        url = f'{BASE}/order/v1.0/orders/{order_id}/{acao}'

        resp = self._request('POST', url, headers=self._auth(token))

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'{acao} {order_id}: HTTP {self._status(resp)} {getattr(resp, "text", "")[:200]}')

        return ok

    # -- loja ---------------------------------------------------

    def merchant_status(self, merchant_id: str, token: OauthTokenResponse) -> List[dict]:
        url = f'{BASE}/merchant/v1.0/merchants/{merchant_id}/status'

        headers = {**self._auth(token), 'Accept': 'application/json'}

        resp = self._request('GET', url, headers=headers)

        if resp is None or resp.status_code != 200:
            return []

        return resp.json() or []
