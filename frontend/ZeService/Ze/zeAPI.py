import time
from typing import List, Optional

import requests

from Ze.log.logger import getLogger
from Ze.models.base import from_dict
from Ze.models.credenciaisZe import credenciaisZe
from Ze.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('zeAPI')

BASE = 'https://seller-public-api.ze.delivery'

# Status/eventos que esse robô acompanha -- CONFIRMED/EDITED/READY_FOR_PICKUP/
# DISPATCHED não precisam de ação local (o Zé já conduz esse trecho do ciclo
# sozinho; a confirmação de pedido novo é a única ação que ESTE robô dispara).
EVENT_TYPES = ('CREATED', 'CANCELLED', 'CONCLUDED')


class zeAPI:
    """Cliente da Seller Public API do Zé Delivery. Todo o tráfego com o Zé
    passa por aqui -- o backend :2002 não fala com o Zé (mesmo padrão do
    IFoodService/IFood/ifoodAPI.py e do KeetaService/Keeta/keetaAPI.py)."""

    MAX_TENTATIVAS = 3
    BACKOFF_BASE_SEG = 2
    BACKOFF_TETO_SEG = 10
    TIMEOUT_SEG = 30

    def _request(self, method: str, url: str, headers: dict = None,
                 json_body=None, data=None, params: dict = None) -> Optional[requests.Response]:
        ultimoErro = None

        for tentativa in range(1, self.MAX_TENTATIVAS + 1):
            try:
                return requests.request(
                    method, url, headers=headers, json=json_body, data=data,
                    params=params, timeout=self.TIMEOUT_SEG,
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

    def _status(self, resp) -> str:
        return str(getattr(resp, 'status_code', '-'))

    # -- autenticação --------------------------------------------------

    def oauth_token(self, cred: credenciaisZe) -> Optional[OauthTokenResponse]:
        url = f'{BASE}/auth'

        query = {
            'grant_type': 'client_credentials',
            'scope': 'orders/read',
        }

        payload = {
            'client_id': cred.CLIENT_ID_ZE,
            'client_secret': cred.CLIENT_SECRET_ZE,
        }

        headers = {'Content-Type': 'application/x-www-form-urlencoded'}

        resp = self._request('POST', url, headers=headers, data=payload, params=query)

        if resp is None or resp.status_code != 200:
            log.error(f'oauth_token: HTTP {self._status(resp)}')
            return None

        return from_dict(OauthTokenResponse, resp.json())

    # -- eventos ---------------------------------------------------

    def polling_events(self, cred: credenciaisZe, token: OauthTokenResponse) -> List[dict]:
        """Só pede os eventType que este robô trata (CREATED/CANCELLED/
        CONCLUDED) -- CONFIRMED/EDITED/READY_FOR_PICKUP/DISPATCHED não
        geram ação local nessa primeira versão."""
        url = f'{BASE}/events:polling'

        headers = {
            'x-polling-merchants': cred.MERCHANT_ID_ZE,
            'Authorization': f'Bearer {token.access_token}',
        }

        params = [('eventType', tipo) for tipo in EVENT_TYPES]

        resp = self._request('GET', url, headers=headers, params=params)

        if resp is None:
            return []

        if resp.status_code == 200:
            return resp.json() or []

        if resp.status_code == 204:
            return []

        log.error(f'polling_events: HTTP {resp.status_code} {resp.text[:300]}')
        return []

    def acknowledge(self, events: List[dict], token: OauthTokenResponse) -> bool:
        if not events:
            return True

        url = f'{BASE}/events/acknowledgment'

        payload = [
            {'id': e['eventId'], 'orderId': e['orderId'], 'eventType': e['eventType']}
            for e in events
        ]

        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token.access_token}',
        }

        resp = self._request('POST', url, headers=headers, json_body=payload)

        ok = resp is not None and resp.status_code == 202

        if not ok:
            log.error(f'acknowledge ({len(events)} evento(s)): HTTP {self._status(resp)}')

        return ok

    # -- pedido -------------------------------------------------

    def get_order(self, order_id, token: OauthTokenResponse) -> Optional[dict]:
        url = f'{BASE}/orders/{order_id}'

        headers = {'Authorization': f'Bearer {token.access_token}'}

        resp = self._request('GET', url, headers=headers)

        if resp is None or resp.status_code != 200:
            log.error(f'get_order {order_id}: HTTP {self._status(resp)}')
            return None

        return resp.json()

    def confirm(self, order_id, token: OauthTokenResponse) -> bool:
        url = f'{BASE}/orders/{order_id}/confirm'

        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token.access_token}',
        }

        resp = self._request('POST', url, headers=headers, json_body={})

        ok = resp is not None and resp.status_code == 202

        if not ok:
            log.error(f'confirm {order_id}: HTTP {self._status(resp)}')

        return ok
