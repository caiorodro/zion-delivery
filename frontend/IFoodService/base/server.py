import json
import os
import time

import requests

from IFood.log.logger import getLogger

log = getLogger('server')


class zionAPI:
    # Espelha a ideia do wait/maxTries do DC_IFood.cs (C#), mas com teto:
    # 3 tentativas, backoff incremental (2s, 4s) limitado a 10s. Se esgotar
    # sem resposta, levanta -- quem chama (handleIFood.keepEventsIFood) loga
    # e o service.py reinicia o ciclo.
    MAX_TENTATIVAS = 3
    BACKOFF_BASE_SEG = 2
    BACKOFF_TETO_SEG = 10

    def __init__(self):
        self.SERVER_ADDRESS = '127.0.0.1'
        self.PORT = 2002
        self.PROTOCOL = 'http'

        # cfg/prefServer.json é opcional -- se não existir, mantém o padrão
        # acima. Se existir, respeita endereço/porta/protocolo configurados
        # (mesmo padrão de Zion_Delivery_Nativo_V2/frontend, Zion_PDV_Nativo
        # e Zion_Mesa_Nativo_V2).
        filePref = 'cfg/prefServer.json'

        try:
            if os.path.exists(filePref):
                with open(filePref, 'r', encoding='utf-8') as fi:
                    objPref = json.loads(fi.read())

                self.SERVER_ADDRESS = objPref.get('SERVER', self.SERVER_ADDRESS)
                self.PORT = objPref.get('PORT', self.PORT)
                self.PROTOCOL = objPref.get('PROTOCOL', self.PROTOCOL)

        except Exception as ex:
            log.warning(f'cfg/prefServer.json ignorado: {ex}')

        self.url = f'{self.PROTOCOL}://{self.SERVER_ADDRESS}:{self.PORT}/'

    def message(self, _message):
        log.info(_message)

    def makeRequest(self, method: str, url: str, params: dict) -> requests.models.Response:
        method = method.lower()

        if method not in ('get', 'post'):
            raise ValueError(f'Método HTTP não suportado: {method}')

        log.info(f'{method.upper()} {url}')

        ultimoErro = None

        for tentativa in range(1, self.MAX_TENTATIVAS + 1):
            try:
                if method == 'get':
                    return requests.get(url=url, json=params)

                return requests.post(url=url, json=params)

            except Exception as ex:
                ultimoErro = ex

                if tentativa < self.MAX_TENTATIVAS:
                    espera = min(
                        tentativa * self.BACKOFF_BASE_SEG, self.BACKOFF_TETO_SEG
                    )
                    log.warning(
                        f'Tentativa {tentativa}/{self.MAX_TENTATIVAS} falhou '
                        f'({ex}). Retentando em {espera}s'
                    )
                    time.sleep(espera)

        raise Exception(
            f'Erro interno. Verifique se o servidor {self.url} está funcionando'
        ) from ultimoErro
