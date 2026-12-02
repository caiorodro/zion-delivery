import time
from typing import List, Optional

import requests

from CardapioWeb.log.logger import getLogger

log = getLogger('cardapioWebAPI')

BASES = {
    'producao': 'https://integracao.cardapioweb.com',
    'sandbox': 'https://integracao.sandbox.cardapioweb.com',
}

# Respostas de erro do Cardápio Web: {"code": int, "message": str, "details": str}.
# 401 = chave inválida/revogada.
NAO_AUTORIZADO = 401


class cardapioWebAPI:
    """Cliente da API do Cardápio Web (https://docs.cardapioweb.com/). Todo
    o tráfego com o Cardápio Web passa por aqui -- o backend :2002 só grava
    (mesmo padrão do GoomerService). Autenticação por X-API-KEY da loja
    (modelo "API Key"), lida do backend (tb_empresa.API_KEY_CARDAPIOWEB)."""

    MAX_TENTATIVAS = 3
    BACKOFF_BASE_SEG = 2
    BACKOFF_TETO_SEG = 10
    TIMEOUT_SEG = 30

    def __init__(self, ambiente: str = 'producao'):
        self.base = BASES.get((ambiente or 'producao').lower(), BASES['producao'])
        self.urlPedidos = f'{self.base}/api/partner/v1/orders'

    def _request(self, method: str, url: str, apiKey: str, params=None) -> Optional[requests.Response]:
        headers = {'X-API-KEY': apiKey, 'Accept': 'application/json'}
        ultimoErro = None

        for tentativa in range(1, self.MAX_TENTATIVAS + 1):
            try:
                return requests.request(method, url, headers=headers, params=params, timeout=self.TIMEOUT_SEG)
            except Exception as ex:
                ultimoErro = ex
                if tentativa < self.MAX_TENTATIVAS:
                    espera = min(tentativa * self.BACKOFF_BASE_SEG, self.BACKOFF_TETO_SEG)
                    log.warning(f'{method} {url} tentativa {tentativa}/{self.MAX_TENTATIVAS} falhou ({ex}). '
                                f'Retentando em {espera}s')
                    time.sleep(espera)

        log.error(f'{method} {url}: sem resposta ({ultimoErro})')
        return None

    def _erro(self, contexto: str, resp) -> None:
        if resp is None:
            return

        log.error(f'{contexto}: HTTP {resp.status_code} - {resp.text[:300]}')

    def list_orders(self, apiKey: str, updatedSince: str) -> Optional[List[dict]]:
        """GET /orders?updated_since=... -> [{id, status, order_type,
        order_timing, sales_channel, created_at, updated_at}].

        Devolve None em 401 (chave inválida) e [] em outra falha --
        o ciclo seguinte tenta de novo com a mesma janela."""
        resp = self._request('GET', self.urlPedidos, apiKey, params={'updated_since': updatedSince})

        if resp is None:
            return []

        if resp.status_code == NAO_AUTORIZADO:
            self._erro('list_orders', resp)
            return None

        if resp.status_code != 200:
            self._erro('list_orders', resp)
            return []

        dados = resp.json()
        return dados if isinstance(dados, list) else []

    def get_order(self, apiKey: str, orderId) -> Optional[dict]:
        resp = self._request('GET', f'{self.urlPedidos}/{orderId}', apiKey)

        if resp is None or resp.status_code != 200:
            self._erro(f'get_order {orderId}', resp)
            return None

        return resp.json()

    def confirm_order(self, apiKey: str, orderId) -> bool:
        """POST /orders/{id}/confirm (204). waiting_confirmation ->
        confirmed (ou scheduled_confirmed, se agendado)."""
        resp = self._request('POST', f'{self.urlPedidos}/{orderId}/confirm', apiKey)

        if resp is not None and resp.status_code in (200, 204):
            return True

        self._erro(f'confirm_order {orderId}', resp)
        return False
