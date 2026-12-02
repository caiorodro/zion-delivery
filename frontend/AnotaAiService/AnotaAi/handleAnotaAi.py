import asyncio
import json
import time

from AnotaAi.eventos import eventos

from AnotaAi.models.prefs import prefs

from AnotaAi.log.logger import getLogger

from botImpressao.comandaPrint import printComanda

log = getLogger('handleAnotaAi')

class handleAnotaAi:
    def __init__(self):
        filePrefs = 'cfg/prefs.json'

        with open(filePrefs, 'r', encoding='utf-8') as fi:
            content = fi.read()

        self.prefs = prefs(**json.loads(content))

        # eventos() antes era recriado a cada ciclo em keepEventAnotaAi()
        # -- cada instância nova relia cfg/prefServer.json e recriava o
        # cliente HTTP à toa. Uma instância só, reaproveitada em todos os
        # ciclos de polling.
        self.evt = eventos()

    def message(self, _text: str):
        log.info(_text)

    async def startEventsIFood(self):

        try:
            await self.keepEventAnotaAi()
        except Exception as ex:
            log.error(f'Error in polling events in Anota Aí API. {ex.args}')

    async def keepEventAnotaAi(self):
        result = await self.evt.checkNewOrderssAnotaAi()

        time.sleep(30)

        if not result:
            return

        self.message('Novo pedido integrado')

        # cfg/prefs.json só é lido na abertura do robô -- mudou a chave,
        # precisa reiniciar o serviço.
        if not self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_ANOTAAI:
            self.message(f'Pedido {result} não impresso (IMPRIMIR_PEDIDO_INTEGRADO_ANOTAAI = false)')
            return

        self.imprimePedido(result)

    def imprimePedido(self, numeroPedido: int):
        comanda = self.evt.buscaComanda(numeroPedido)

        if comanda is None:
            return

        try:
            printComanda(
                comanda,
                impressora=self.prefs.NOME_IMPRESSORA,
                vias=self.prefs.NUMERO_VIAS_IMPRESSAO_ANOTAAI
            ).imprime()
        except Exception as ex:
            log.error(f'Falha ao imprimir pedido {numeroPedido}: {ex}')
