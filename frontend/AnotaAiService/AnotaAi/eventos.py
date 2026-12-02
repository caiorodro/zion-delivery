from base.server import zionAPI

from AnotaAi.log.logger import getLogger

log = getLogger('eventos')

class eventos:

    def __init__(self):
        self.api = zionAPI()

    def message(self, _text: str):
        log.info(_text)

    async def checkNewOrderssAnotaAi(self) -> bool:

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}checkNewOrderssAnotaAi',
            None
        )

        if result is None:
            self.generateLog(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )
            return False

        retorno = False

        if result.status_code == 200:
            retorno = result.json()

        elif result.status_code not in [200]:
            self.generateLog(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return retorno

    def buscaComanda(self, numeroPedido: int):
        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getComandaPedido',
            {'NUMERO_PEDIDO': numeroPedido}
        )

        if result is None or result.status_code != 200:
            self.generateLog(f'Não foi possível obter a comanda do pedido {numeroPedido}')
            return None

        return result.json()

    def generateLog(self, text: str):
        log.error(text)

    def __del__(self):
        pass
