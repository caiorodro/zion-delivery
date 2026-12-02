from datetime import datetime
import json
import os
import requests
import socket
import time
from models.prefServer import prefServer

# Sessão HTTP única, compartilhada por todas as instâncias de zionAPI (e
# threads). Antes cada requests.get/post abria uma conexão HTTPS nova --
# handshake TCP+TLS de ~0,35s por chamada com o servidor na nuvem, mais
# da metade do tempo de abrir um card (getPedido +
# get_Dados_Cliente_Endereco_Transporte). Com a sessão a conexão fica
# aberta e é reaproveitada. Se o servidor derrubar uma conexão ociosa, o
# laço de nova tentativa do makeRequest cobre.
_sessao = requests.Session()

class zionAPI:
    def __init__(self):
        self.SERVER_ADDRESS = '127.0.0.1'
        self.PORT = 2002
        self.PROTOCOL = 'http'

        filePref = 'cfg/prefServer.json'
        objPref = None

        try:
            if os.path.exists(filePref):
                with open(filePref, 'r', encoding='utf-8') as fi:
                    objPref = prefServer(**json.loads(fi.read()))

                self.SERVER_ADDRESS = objPref.SERVER
                self.PORT = objPref.PORT
                self.PROTOCOL = objPref.PROTOCOL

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
                    result = _sessao.get(
                        url=url,
                        json=params
                        )

                elif method == 'post':
                    result = _sessao.post(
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

    def getServerAndPort(self) -> bool:
        filePref = 'cfg/prefServer.json'
        objPref = None

        try:
            if os.path.exists(filePref):
                with open(filePref, 'r', encoding='utf-8') as fi:
                    objPref = prefServer(**json.loads(fi.read()))

                self.SERVER_ADDRESS = objPref.SERVER
                self.PORT = objPref.PORT
                self.PROTOCOL = objPref.PROTOCOL
        except Exception as ex:
            print(ex.args)

        ipv4 = self.getIPV4_Address()

        return self.SERVER_ADDRESS in ['127.0.0.1', 'localhost', ipv4]
    
    def getIPV4_Address(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        try:
            s.connect(("8.8.8.8", 80))
            ipv4_address = s.getsockname()[0]
        except Exception as e:
            self.message(f"An error occurred: {e}")
            ipv4_address = None
        finally:
            s.close()

        return ipv4_address

    def makeConnectionTest(self) -> bool:
        try:
            with socket.create_connection((self.SERVER_ADDRESS, self.PORT), timeout=10):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError) as e:
            return False
