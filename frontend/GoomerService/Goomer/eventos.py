from dataclasses import asdict
from typing import List, Optional

from base.server import zionAPI
from Goomer.log.logger import getLogger

from Goomer.models.base import from_dict
from Goomer.models.credenciaisGoomer import credenciaisGoomer
from Goomer.models.prefs import prefs

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. O backend só serve APOIO (credenciais) e
    GRAVAÇÃO (tb_pedido/tb_item_pedido/tb_pedido_pagamento). Toda a
    conversa com a Goomer é em Goomer/goomerAPI.py."""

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

    def get_credenciais_goomer(self) -> List[credenciaisGoomer]:
        try:
            result = self.api.makeRequest(
                'get', f'{self.api.url}getCredenciaisGoomer', None
            )
        except Exception as ex:
            log.error(f'getCredenciaisGoomer: {ex}')
            return []

        if not self._resposta_ok(result, 'getCredenciaisGoomer'):
            return []

        return [from_dict(credenciaisGoomer, item) for item in result.json()]

    def integrar_pedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Manda o Order cru da Goomer pro backend gravar (parseGoomer +
        gravaPedido). Devolve NUMERO_PEDIDO, ou None se o backend não
        gravou (já existia, ou erro -- nesse caso o pedido fica no outbox
        e tenta de novo no próximo ciclo)."""
        payload = {'order': order, 'pref': asdict(pref)}

        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}integrarPedidoGoomer', payload
            )
        except Exception as ex:
            log.error(f'integrarPedidoGoomer: {ex}')
            return None

        if not self._resposta_ok(result, 'integrarPedidoGoomer'):
            return None

        return result.json().get('NUMERO_PEDIDO')
