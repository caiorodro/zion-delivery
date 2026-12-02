from datetime import datetime
import requests
import time

class zionAPI:
    def __init__(self):
        SERVER_ADDRESS = '127.0.0.1'
        PORT = 2002
        PROTOCOL = 'http'

        self.url = f'{PROTOCOL}://{SERVER_ADDRESS}:{PORT}/'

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

                result = self.client.request(
                    method.upper(),
                    url,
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
