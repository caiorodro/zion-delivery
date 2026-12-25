from dataclasses import asdict
from typing import List, Optional

from base.server import zionAPI
from CardapioWeb.log.logger import getLogger

from CardapioWeb.models.base import from_dict
from CardapioWeb.models.credenciaisCardapioWeb import credenciaisCardapioWeb
from CardapioWeb.models.prefs import prefs

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002 -- só APOIO (credenciais) e GRAVAÇÃO do
    pedido. Toda a conversa com o Cardápio Web é em cardapioWebAPI.py."""

    def __init__(self):
        self.api = zionAPI()

    def _resposta_ok(self, result, contexto: str) -> bool:
        if result is None:
            log.error(f'{contexto}: sem resposta de {self.api.url}')
            return False

        if result.status_code != 200:
            log.error(f'{contexto}: HTTP {result.status_code} - {result.text}')
            return False

        return True

    def get_credenciais(self) -> List[credenciaisCardapioWeb]:
        try:
            result = self.api.makeRequest('get', f'{self.api.url}getCredenciaisCardapioWeb', None)
        except Exception as ex:
            log.error(f'getCredenciaisCardapioWeb: {ex}')
            return []

        if not self._resposta_ok(result, 'getCredenciaisCardapioWeb'):
            return []

        return [from_dict(credenciaisCardapioWeb, item) for item in result.json()]

    def cancelar_pedido(self, order_id, motivo: str = '') -> Optional[dict]:
        """Cancela no Zion um pedido já integrado que o Cardápio Web cancelou.
        Devolve {ENCONTRADO, NUMERO_PEDIDO, JA_CANCELADO} ou None se o
        backend não respondeu (o robô tenta de novo no próximo ciclo)."""
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}cancelaPedidoCardapioWeb',
                {'ID_PEDIDO_CARDAPIOWEB': str(order_id), 'MOTIVO': motivo or ''}
            )
        except Exception as ex:
            log.error(f'cancelaPedidoCardapioWeb: {ex}')
            return None

        if not self._resposta_ok(result, 'cancelaPedidoCardapioWeb'):
            return None

        return result.json()

    def integrar_pedido(self, order: dict, pref: prefs) -> Optional[int]:
        """NUMERO_PEDIDO gravado (ou o já existente), ou None se não gravou
        -- aí o pedido fica no outbox e tenta de novo no próximo ciclo."""
        # AMBIENTE_CARDAPIOWEB é só do robô; o backend não conhece.
        dadosPref = {k: v for k, v in asdict(pref).items() if k != 'AMBIENTE_CARDAPIOWEB'}

        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}integrarPedidoCardapioWeb', {'order': order, 'pref': dadosPref}
            )
        except Exception as ex:
            log.error(f'integrarPedidoCardapioWeb: {ex}')
            return None

        if not self._resposta_ok(result, 'integrarPedidoCardapioWeb'):
            return None

        return result.json().get('NUMERO_PEDIDO')
