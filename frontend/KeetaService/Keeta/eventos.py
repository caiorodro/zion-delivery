from dataclasses import asdict
from typing import List, Optional

from base.server import zionAPI
from Keeta.log.logger import getLogger

from Keeta.models.base import from_dict
from Keeta.models.credenciaisKeeta import credenciaisKeeta
from Keeta.models.prefs import prefs

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. O backend só serve APOIO (credenciais) e
    GRAVAÇÃO (tb_pedido/tb_item_pedido/tb_pedido_pagamento). Toda a conversa
    com a Keeta é no Keeta/keetaAPI.py."""

    def __init__(self):
        self.api = zionAPI()

    def message(self, _text: str):
        log.info(_text)

    def _resposta_ok(self, result, contexto: str) -> bool:
        if result is None:
            log.error(f'{contexto}: sem resposta de {self.api.url}')
            return False

        if result.status_code != 200:
            log.error(f'{contexto}: HTTP {result.status_code} - {result.text}')
            return False

        return True

    def get_credenciais_keeta(self) -> List[credenciaisKeeta]:
        try:
            result = self.api.makeRequest(
                'get', f'{self.api.url}getCredenciaisKeeta', None
            )
        except Exception as ex:
            log.error(f'getCredenciaisKeeta: {ex}')
            return []

        if not self._resposta_ok(result, 'getCredenciaisKeeta'):
            return []

        return [from_dict(credenciaisKeeta, item) for item in result.json()]

    def integrar_pedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Manda o Order cru da Keeta pro backend gravar (parseKeeta +
        gravaPedido). Devolve NUMERO_PEDIDO, ou None se o backend não
        gravou (já existia, ou erro -- nesse caso o pedido fica no outbox
        e tenta de novo no próximo ciclo).

        NOTA: o endpoint integrarPedidoKeeta ainda não existe no backend
        (parseKeeta é a próxima fase) -- até lá, toda gravação cai aqui e
        fica retendo no outbox, sem perder o pedido."""
        payload = {'order': order, 'pref': asdict(pref)}

        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}integrarPedidoKeeta', payload
            )
        except Exception as ex:
            log.error(f'integrarPedidoKeeta: {ex}')
            return None

        if not self._resposta_ok(result, 'integrarPedidoKeeta'):
            return None

        return result.json().get('NUMERO_PEDIDO')
