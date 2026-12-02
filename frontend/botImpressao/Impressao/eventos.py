from typing import List

from base.server import zionAPI
from Impressao.log.logger import getLogger

log = getLogger('eventos')


class eventos:
    """Cliente do backend :2002. Diferente do IFoodService/KeetaService,
    esse bot não fala com nenhuma API externa -- só lê a fila de comanda do
    Zé Delivery (já pronta pra imprimir) e confirma o que já imprimiu."""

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

    def listar_pendentes(self) -> List[dict]:
        try:
            result = self.api.makeRequest(
                'get', f'{self.api.url}listFilaComandaZe', None
            )
        except Exception as ex:
            log.error(f'listFilaComandaZe: {ex}')
            return []

        if not self._resposta_ok(result, 'listFilaComandaZe'):
            return []

        return result.json() or []

    def confirmar_impressao(self, numero_comanda: int) -> bool:
        try:
            result = self.api.makeRequest(
                'post', f'{self.api.url}confirmaImpressaoFilaComanda',
                {'NUMERO_COMANDA': numero_comanda}
            )
        except Exception as ex:
            log.error(f'confirmaImpressaoFilaComanda: {ex}')
            return False

        return self._resposta_ok(result, 'confirmaImpressaoFilaComanda') and result.json() is True
