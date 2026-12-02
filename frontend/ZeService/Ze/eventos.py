from typing import List, Optional

from base.server import zionAPI
from Ze.log.logger import getLogger

from Ze.models.base import from_dict
from Ze.models.credenciaisZe import credenciaisZe

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. O backend só serve APOIO (credenciais) e
    GRAVAÇÃO (/parseZe, /cancelaPedidoZe, /finalizaPedidoZe -- os mesmos
    endpoints que o robô antigo, baseado em scraping, já usava). Toda a
    conversa com o Zé é no Ze/zeAPI.py."""

    def __init__(self):
        self.api = zionAPI()

    def message(self, _text: str):
        log.info(_text)

    def _resposta_ok(self, result, contexto: str, codigos_ok=(200,)) -> bool:
        if result is None:
            log.error(f'{contexto}: sem resposta de {self.api.url}')
            return False

        if result.status_code not in codigos_ok:
            log.error(f'{contexto}: HTTP {result.status_code} - {result.text}')
            return False

        return True

    def get_credenciais_ze(self) -> List[credenciaisZe]:
        try:
            result = self.api.makeRequest(
                'get', f'{self.api.url}getCredenciaisZe', None
            )
        except Exception as ex:
            log.error(f'getCredenciaisZe: {ex}')
            return []

        if not self._resposta_ok(result, 'getCredenciaisZe'):
            return []

        return [from_dict(credenciaisZe, item) for item in result.json()]

    def integrar_pedido(self, payload: dict) -> Optional[int]:
        """Manda o pedido (já mapeado pro formato do Zé/mapeamento.py) pro
        backend gravar via /parseZe -- mesmo endpoint que o robô antigo
        (botLe.py/botZe.py) já usava. Devolve True se gravou (o endpoint
        não devolve NUMERO_PEDIDO, só 200), ou None se falhou -- nesse caso
        o pedido fica no outbox e tenta de novo no próximo ciclo."""
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}parseZe', payload
            )
        except Exception as ex:
            log.error(f'parseZe: {ex}')
            return None

        if not self._resposta_ok(result, 'parseZe'):
            return None

        return True

    def cancelar_pedido(self, numero_pedido_ze: str) -> bool:
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}cancelaPedidoZe',
                {'NUMERO_PEDIDO_ZE': numero_pedido_ze}
            )
        except Exception as ex:
            log.error(f'cancelaPedidoZe: {ex}')
            return False

        return self._resposta_ok(result, 'cancelaPedidoZe')

    def concluir_pedido(self, numero_pedido_ze: str) -> bool:
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}finalizaPedidoZe',
                {'NUMERO_PEDIDO_ZE': numero_pedido_ze}
            )
        except Exception as ex:
            log.error(f'finalizaPedidoZe: {ex}')
            return False

        return self._resposta_ok(result, 'finalizaPedidoZe')
