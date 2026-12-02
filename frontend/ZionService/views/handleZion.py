
from datetime import datetime
import json
import os
import time
from typing import List

from views.eventos import eventos
from models.numeroPedido import numeroPedido
from models.prefs import prefs
from models.Order import Order

from base.server import zionAPI

class handleZion:
    def __init__(self):
        filePrefs = 'cfg/prefs.json'

        with open(filePrefs, 'r', encoding='utf-8') as fi:
            content = fi.read()

        self.prefs = prefs(**json.loads(content))

        self.api = zionAPI()

        # eventos() antes era recriado a cada ciclo em keepEventZion() --
        # cada instância nova relia e reparseava cfg/prefsServer.json do
        # disco à toa. Uma instância só, reaproveitada em todos os ciclos.
        self.evt = eventos()

    def message(self, _text: str):
        print(
            f'{datetime.strftime(datetime.now(), "%d/%m/%Y %H:%M")} - {_text} '
        )

    async def startEventsZion(self):

        try:
            dados = await self.keepEventZion()

            if len(dados) > 0:
                await self.postOrdersZion(
                    dados
                )

        except Exception as ex:
            print(f'Error in polling events in Zion API. {ex.args}')

    async def postOrdersZion(self, dados: List[Order]):

        toSend = [item.__dict__ for item in dados]

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}saveOrderZion',
            toSend
        )

        if result is None:
            self.generateLog(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            
            for item in dados:
                await self.deleteIntegratedOrder(item.Pedido.NUMERO_PEDIDO)

        elif result.status_code not in [200]:
            self.generateLog(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def deleteIntegratedOrder(self, NUMERO_PEDIDO: int):

        jsonData = numeroPedido(NUMERO_PEDIDO=NUMERO_PEDIDO)

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}deleteIntegratedOrder',
            jsonData.__dict__
        )

        if result is None:
            self.generateLog(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            self.generateLog(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def keepEventZion(self) -> List[Order]:
        result = await self.evt.checkNewOrdersZion()

        time.sleep(30)

        if len(result) > 0:
            self.message('Novos pedidos integrados')

        return result

    def generateLog(self, text: str):
        try:
            cwd = os.getcwd()

            dt = datetime.strftime(datetime.now(), '%d_%m_%Y_%H_%M')

            # os.path.normpath aceita só 1 argumento -- a chamada anterior
            # (normpath(cwd, caminho), com o nome do arquivo também errado
            # -- "errrLog_") lançava TypeError toda vez, engolido pelo
            # except abaixo, e nenhum log de erro de backend era gravado
            # nem impresso.
            logDir = os.path.normpath(os.path.join(cwd, 'log'))
            os.makedirs(logDir, exist_ok=True)

            log = os.path.join(logDir, f'erroLog_{dt}.txt')

            with open(log, 'w', encoding='utf-8') as fi:
                fi.write(text)

            print(text)
        except:
            pass