from dataclasses import asdict
from typing import List, Optional

from base.server import zionAPI
from IFood.log.logger import getLogger

from IFood.models.base import from_dict
from IFood.models.credenciaisIFood import credenciaisIFood
from IFood.models.prefs import prefs

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. Depois da mudança de arquitetura o backend
    só serve APOIO (credenciais) e GRAVAÇÃO (tb_pedido/tb_item_pedido/
    tb_pedido_pagamento). Toda a conversa com o iFood é no IFood/ifoodAPI.py."""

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

    def get_credenciais_ifood(self) -> List[credenciaisIFood]:
        try:
            result = self.api.makeRequest(
                'get', f'{self.api.url}getCredenciaisIFood', None
            )
        except Exception as ex:
            log.error(f'getCredenciaisIFood: {ex}')
            return []

        if not self._resposta_ok(result, 'getCredenciaisIFood'):
            return []

        return [from_dict(credenciaisIFood, item) for item in result.json()]

    def integrar_pedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Manda o Order cru do iFood pro backend gravar (parseIFood +
        gravaPedido). Devolve NUMERO_PEDIDO, ou None se o backend não
        gravou (já existia, ou erro -- nesse caso o pedido fica no outbox
        e tenta de novo no próximo ciclo)."""
        payload = {'order': order, 'pref': asdict(pref)}

        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}integrarPedidoIFood', payload
            )
        except Exception as ex:
            log.error(f'integrarPedidoIFood: {ex}')
            return None

        if not self._resposta_ok(result, 'integrarPedidoIFood'):
            return None

        return result.json().get('NUMERO_PEDIDO')

    def concluir_pedido(self, order_id: str, id_empresa: int = 0) -> bool:
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}concluirPedidoIFood',
                {'orderId': order_id, 'idEmpresa': id_empresa}
            )
        except Exception as ex:
            log.error(f'concluirPedidoIFood: {ex}')
            return False

        return self._resposta_ok(result, 'concluirPedidoIFood') and result.json() is True
