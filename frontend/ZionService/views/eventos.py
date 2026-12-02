from datetime import datetime
import os
from typing import List

from base.server import zionAPI
from models.Order import Order

class eventos:

    def __init__(self):
        self.api = zionAPI()

    def message(self, _text: str):
        print(
            f'{datetime.strftime(datetime.now(), "%d/%m/%Y %H:%M")} - {_text} '
        )

    async def checkNewOrdersZion(self) -> List[Order]:

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getOrders',
            None
        )

        if result is None:
            self.generateLog(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        orders = []

        if result.status_code == 200:
            result = result.json()

            orders = [Order(**item) for item in result]

        elif result.status_code not in [200]:
            self.generateLog(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return orders

    def generateLog(self, text: str):
        try:
            cwd = os.getcwd()

            dt = datetime.strftime(datetime.now(), '%d_%m_%Y_%H_%M')

            # os.path.normpath aceita só 1 argumento -- a chamada anterior
            # (normpath(cwd, caminho)) lançava TypeError toda vez, engolido
            # pelo except abaixo, e nenhum log de erro de backend era
            # gravado nem impresso.
            logDir = os.path.normpath(os.path.join(cwd, 'log'))
            os.makedirs(logDir, exist_ok=True)

            log = os.path.join(logDir, f'erroLog_{dt}.txt')

            with open(log, 'w', encoding='utf-8') as fi:
                fi.write(text)

            print(text)
        except:
            pass

    def __del__(self):
        pass
