import base64
import hashlib
import hmac
import json
import time
from typing import List, Optional

import requests

from Keeta.log.logger import getLogger
from Keeta.models.base import from_dict
from Keeta.models.credenciaisKeeta import credenciaisKeeta
from Keeta.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('keetaAPI')

BASE = 'https://open.mykeeta.com/api/open/opendelivery/'


class keetaAPI:
    """Cliente da opendelivery da Keeta. Todo o tráfego com a Keeta passa
    por aqui -- o backend :2002 não fala mais com a Keeta (mesmo padrão do
    IFoodService/IFood/ifoodAPI.py).

    Toda requisição (exceto o próprio oauth/token) precisa do header
    X-App-Signature: HMAC-SHA256(url + query_params ordenados + body) em
    base64, assinado com o client_secret da loja -- ver _signature()."""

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

    def _signature(self, url: str, query_params: dict, request_body: str, client_secret: str) -> str:
        sb = url

        if query_params:
            for key, value in sorted(query_params.items()):
                sb += f'&{key}={value if value is not None else ""}'

        if request_body:
            sb += f'&{request_body}'

        mac = hmac.new(
            key=client_secret.encode('utf-8'),
            msg=sb.encode('utf-8'),
            digestmod=hashlib.sha256,
        )

        return base64.b64encode(mac.digest()).decode('utf-8')

    # -- autenticação --------------------------------------------------

    def oauth_token(self, cred: credenciaisKeeta) -> Optional[OauthTokenResponse]:
        url = f'{BASE}oauth/token'

        payload = {
            'client_id': cred.CLIENT_ID_KEETA,
            'client_secret': cred.CLIENT_SECRET_KEETA,
            'grant_type': 'client_credentials',
        }

        headers = {'Content-Type': 'application/x-www-form-urlencoded'}

        resp = self._request('POST', url, headers=headers, data=payload)

        if resp is None or resp.status_code not in (200, 202):
            log.error(f'oauth_token: HTTP {self._status(resp)}')
            return None

        return from_dict(OauthTokenResponse, resp.json())

    # -- eventos ---------------------------------------------------

    def polling_events(self, cred: credenciaisKeeta, token: OauthTokenResponse) -> List[dict]:
        """Só pede eventType=CREATED (pedido novo) -- este robô cuida de
        detectar/buscar/imprimir/enviar pedido novo, não de todo o ciclo de
        vida do pedido (confirmação, despacho, etc.)."""
        url = f'{BASE}v1/events:polling'
        query = {'eventType': 'CREATED'}

        signature = self._signature(url, query, '', cred.CLIENT_SECRET_KEETA)

        headers = {
            'x-polling-merchants': cred.MERCHANT_ID_KEETA,
            'Authorization': f'Bearer {token.access_token}',
            'X-App-Signature': signature,
        }

        resp = self._request('GET', url, headers=headers, params=query)

        if resp is None:
            return []

        if resp.status_code in (200,):
            return resp.json() or []

        if resp.status_code in (204,):
            return []

        log.error(f'polling_events: HTTP {resp.status_code} {resp.text[:300]}')
        return []

    def acknowledge(self, events: List[dict], cred: credenciaisKeeta, token: OauthTokenResponse) -> bool:
        if not events:
            return True

        url = f'{BASE}v1/events/acknowledgment'

        payload = [
            {'id': e['eventId'], 'orderId': e['orderId'], 'eventType': e['eventType']}
            for e in events
        ]

        # A Keeta exige o corpo canonicalizado (compacto, sem espaço) antes de
        # assinar -- confirmado testando contra a API real (ver histórico:
        # json.dumps() padrão do Python, com espaço, gera assinatura errada,
        # a Keeta rejeita com 401). Assina e envia EXATAMENTE essa mesma
        # string (data=), nunca deixa o requests reserializar via json= --
        # senão o corpo indo pela rede não bate mais com o que foi assinado.
        body = json.dumps(payload, separators=(',', ':'))
        signature = self._signature(url, {}, body, cred.CLIENT_SECRET_KEETA)

        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token.access_token}',
            'X-App-Signature': signature,
        }

        resp = self._request('POST', url, headers=headers, data=body)

        ok = resp is not None and resp.status_code in (200, 202)

        if not ok:
            log.error(f'acknowledge ({len(events)} evento(s)): HTTP {self._status(resp)}')

        return ok

    # -- pedido -------------------------------------------------

    def get_order(self, order_id: str, cred: credenciaisKeeta, token: OauthTokenResponse) -> Optional[dict]:
        url = f'{BASE}v1/orders/{order_id}'

        signature = self._signature(url, {}, '', cred.CLIENT_SECRET_KEETA)

        headers = {
            'Authorization': f'Bearer {token.access_token}',
            'X-App-Signature': signature,
        }

        resp = self._request('GET', url, headers=headers)

        if resp is None or resp.status_code != 200:
            log.error(f'get_order {order_id}: HTTP {self._status(resp)}')
            return None

        return resp.json()
