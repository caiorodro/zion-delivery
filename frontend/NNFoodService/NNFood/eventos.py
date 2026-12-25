from typing import List, Optional

from base.server import zionAPI
from NNFood.log.logger import getLogger
from NNFood.models.prefs import prefs

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. O backend é quem fala com a 99 (credenciais
    e auth_token ficam só no .env/servidor -- NNFoods/views/api99Food.py);
    o robô só faz o ciclo: eventos -> outbox -> ACK -> aceite -> gravação."""

    def __init__(self):
        self.api = zionAPI()

    def _ok(self, result, contexto: str) -> bool:
        if result is None:
            log.error(f'{contexto}: sem resposta de {self.api.url}')
            return False

        if result.status_code != 200:
            log.error(f'{contexto}: HTTP {result.status_code} - {result.text[:300]}')
            return False

        return True

    def _chama(self, metodo: str, rota: str, params, contexto: str):
        try:
            result = self.api.makeRequest(metodo, f'{self.api.url}{rota}', params)
        except Exception as ex:
            log.error(f'{contexto}: {ex}')
            return None

        if not self._ok(result, contexto):
            return None

        return result.json()

    def lista_eventos(self) -> Optional[List[dict]]:
        """None = backend/99 fora do ar (não faz nada neste ciclo)."""
        dados = self._chama('get', 'eventos99Food', None, 'eventos99Food')
        return dados if isinstance(dados, list) else (None if dados is None else [])

    def ack(self, lista: List[dict]) -> bool:
        if not lista:
            return True

        corpo = {'EVENTOS': [{'event_id': e.get('event_id'), 'order_id': e.get('order_id')} for e in lista]}
        return self._chama('post', 'ackEventos99Food', corpo, 'ackEventos99Food') is not None

    def detalhe(self, order_id) -> Optional[dict]:
        # GET com query string -- makeRequest manda params como json; aqui
        # vai na URL.
        dados = self._chama('get', f'pedido99Food?ORDER_ID={order_id}', None, f'pedido99Food {order_id}')
        return dados if isinstance(dados, dict) and dados.get('order_id') else None

    def confirmar(self, order_id) -> bool:
        return self._chama('post', 'confirmaPedido99Food', {'ORDER_ID': str(order_id)},
                           f'confirmaPedido99Food {order_id}') is not None

    def integrar_pedido(self, order: dict, pref: prefs) -> Optional[int]:
        """NUMERO_PEDIDO gravado (ou o já existente), ou None se não gravou
        -- o pedido fica no outbox e tenta de novo no próximo ciclo."""
        dados = self._chama('post', 'integrarPedido99Food', {'order': order, 'pref': pref.paraBackend()},
                            f'integrarPedido99Food {order.get("order_id")}')
        return None if dados is None else dados.get('NUMERO_PEDIDO')

    def cancelar_pedido(self, order_id, motivo: str = '') -> Optional[dict]:
        """{ENCONTRADO, NUMERO_PEDIDO, JA_CANCELADO} ou None (backend fora)."""
        return self._chama('post', 'cancelaPedido99Food', {'ORDER_ID': str(order_id), 'MOTIVO': motivo or ''},
                           f'cancelaPedido99Food {order_id}')
