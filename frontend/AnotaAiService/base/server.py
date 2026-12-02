from datetime import datetime
import json
import os
import time

import requests

class zionAPI:
    def __init__(self):
        self.SERVER_ADDRESS = '127.0.0.1'
        self.PORT = 2002
        self.PROTOCOL = 'http'

        # cfg/prefServer.json é opcional aqui -- se não existir, mantém os
        # valores padrão acima (mesmo comportamento de antes). Se existir,
        # passa a respeitar o endereço/porta/protocolo configurados, em vez
        # de ignorá-los como acontecia antes dessa correção (mesmo padrão
        # do IFoodService e do KeetaService).
        filePref = 'cfg/prefServer.json'

        try:
            if os.path.exists(filePref):
                with open(filePref, 'r', encoding='utf-8') as fi:
                    objPref = json.loads(fi.read())

                self.SERVER_ADDRESS = objPref.get('SERVER', self.SERVER_ADDRESS)
                self.PORT = objPref.get('PORT', self.PORT)
                self.PROTOCOL = objPref.get('PROTOCOL', self.PROTOCOL)

        except Exception as ex:
            print(ex.args)

        self.url = f'{self.PROTOCOL}://{self.SERVER_ADDRESS}:{self.PORT}/'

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
