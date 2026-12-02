from datetime import datetime
import json
import os
import time

import requests

from models.prefsServer import prefsServer

class zionAPI:
    def __init__(self):
        self.prefsServer = prefsServer(
            PROTOCOL='http',
            SERVER='127.0.0.1',
            PORT=2002
        )

        filePref = 'cfg/prefsServer.json'

        try:
            if os.path.exists(filePref):
                with open(filePref, 'r', encoding='utf-8') as fi:
                    self.prefsServer = prefsServer(**json.loads(fi.read()))

        except Exception as ex:
            print(ex.args)

        address = f'{self.prefsServer.PROTOCOL}://{self.prefsServer.SERVER}'

        # Antes, com PORT != 0 a URL saía sem barra final
        # (ex: "https://host:2002"), quebrando toda concatenação
        # f'{self.url}endpoint' feita pelos chamadores (virava
        # "https://host:2002endpoint"). PORT == 0 continua sem porta na URL
        # (usado pelo endpoint remoto atual, que fica atrás de HTTPS/443).
        self.url = f'{address}/' if self.prefsServer.PORT == 0 else f'{address}:{self.prefsServer.PORT}/'

    def message(self, _message):
        print(f"[{datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M:%S')}]", _message)

    def makeRequest(self, method: str, url: str, params: dict) -> requests.models.Response:
        n = 1
        result = None

        self.message(url)

        while True:
            try:
                if n == 3:
                    break

                if method == 'get':
                    result = requests.get(
                        url=url,
                        json=params
                        )

                elif method == 'post':
                    result = requests.post(
                        url=url,
                        json=params
                        )

                break
            except Exception as ex:
                print(ex)
                time.sleep(1)
                n += 1

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        return result
