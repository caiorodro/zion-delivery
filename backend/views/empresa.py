from typing import List

import infra.db as db
from base.qBase import qBase

from models.listEmpresa import listEmpresa

from IFood.models.credenciaisIFood import credenciaisIFood
from Keeta.models.credenciaisKeeta import credenciaisKeeta
from Goomer.models.credenciaisGoomer import credenciaisGoomer
from CardapioWeb.models.credenciaisCardapioWeb import credenciaisCardapioWeb
from ZeDelivery.models.credenciaisZe import credenciaisZe

class empresa:
    def __init__(self):
        self.qBase = qBase()

    async def getEmpresasIFood(self) -> List[listEmpresa]:

        rows = db.query_all("SELECT ID_EMPRESA, NOME_FANTASIA, CNPJ FROM tb_empresa")

        retorno = [
            listEmpresa(
                ID_EMPRESA=item['ID_EMPRESA'],
                NOME_FANTASIA=item['NOME_FANTASIA'],
                CNPJ=item['CNPJ'],
                STATUS=''
            )
            for item in rows
        ]

        return retorno

    async def getCredenciaisIFood(self) -> List[credenciaisIFood]:
        # Consumido só pelo robô IFoodService, que agora fala direto com a
        # merchant-api do iFood e precisa das credenciais de cada loja.
        # Só devolve empresas com as 4 credenciais preenchidas (mesma
        # exigência do DC_IFood.cs / CreateOAuthToken).
        rows = db.query_all(
            """
            SELECT ID_EMPRESA, NOME_FANTASIA, CLIENT_ID_IFOOD, CLIENT_SECRET_IFOOD,
                   GRANT_TYPE_IFOOD, MERCHANT_ID_IFOOD
            FROM tb_empresa
            """
        )

        retorno = []

        for item in rows:
            if not all((
                item['CLIENT_ID_IFOOD'],
                item['CLIENT_SECRET_IFOOD'],
                item['GRANT_TYPE_IFOOD'],
                item['MERCHANT_ID_IFOOD'],
            )):
                continue

            retorno.append(
                credenciaisIFood(
                    ID_EMPRESA=item['ID_EMPRESA'],
                    NOME_FANTASIA=item['NOME_FANTASIA'],
                    CLIENT_ID_IFOOD=item['CLIENT_ID_IFOOD'],
                    CLIENT_SECRET_IFOOD=item['CLIENT_SECRET_IFOOD'],
                    GRANT_TYPE_IFOOD=item['GRANT_TYPE_IFOOD'],
                    MERCHANT_ID_IFOOD=item['MERCHANT_ID_IFOOD'],
                )
            )

        return retorno

    async def getCredenciaisKeeta(self) -> List[credenciaisKeeta]:
        # Consumido pelo robô KeetaService, que fala direto com a
        # opendelivery da Keeta e precisa das credenciais de cada loja.
        # Só devolve empresas com as 3 credenciais preenchidas (mesma
        # exigência do getCredenciaisIFood).
        rows = db.query_all(
            """
            SELECT ID_EMPRESA, NOME_FANTASIA, CLIENT_ID_KEETA, CLIENT_SECRET_KEETA,
                   MERCHANT_ID_KEETA
            FROM tb_empresa
            """
        )

        retorno = []

        for item in rows:
            if not all((
                item['CLIENT_ID_KEETA'],
                item['CLIENT_SECRET_KEETA'],
                item['MERCHANT_ID_KEETA'],
            )):
                continue

            retorno.append(
                credenciaisKeeta(
                    ID_EMPRESA=item['ID_EMPRESA'],
                    NOME_FANTASIA=item['NOME_FANTASIA'],
                    CLIENT_ID_KEETA=item['CLIENT_ID_KEETA'],
                    CLIENT_SECRET_KEETA=item['CLIENT_SECRET_KEETA'],
                    MERCHANT_ID_KEETA=item['MERCHANT_ID_KEETA'],
                )
            )

        return retorno

    async def getCredenciaisGoomer(self) -> List[credenciaisGoomer]:
        # Consumido pelo robô GoomerService, que fala direto com a API da
        # Goomer e precisa das credenciais de cada loja. Só devolve
        # empresas com as 3 credenciais preenchidas (mesma exigência do
        # getCredenciaisIFood/getCredenciaisKeeta).
        rows = db.query_all(
            """
            SELECT ID_EMPRESA, NOME_FANTASIA, STORE_ID_GOOMER, CLIENT_ID_GOOMER,
                   CLIENT_SECRET_GOOMER
            FROM tb_empresa
            """
        )

        retorno = []

        for item in rows:
            if not all((
                item['STORE_ID_GOOMER'],
                item['CLIENT_ID_GOOMER'],
                item['CLIENT_SECRET_GOOMER'],
            )):
                continue

            retorno.append(
                credenciaisGoomer(
                    ID_EMPRESA=item['ID_EMPRESA'],
                    NOME_FANTASIA=item['NOME_FANTASIA'],
                    STORE_ID_GOOMER=item['STORE_ID_GOOMER'],
                    CLIENT_ID_GOOMER=item['CLIENT_ID_GOOMER'],
                    CLIENT_SECRET_GOOMER=item['CLIENT_SECRET_GOOMER'],
                )
            )

        return retorno

    async def getCredenciaisCardapioWeb(self) -> List[credenciaisCardapioWeb]:
        # Consumido pelo robô CardapioWebService (polling/aceite direto na
        # API do Cardápio Web). Só devolve empresa com a chave preenchida.
        # Banco sem a coluna (sql/add_cardapioweb_columns.sql não rodou)
        # = nenhuma empresa, em vez de 500.
        try:
            rows = db.query_all(
                'SELECT ID_EMPRESA, NOME_FANTASIA, API_KEY_CARDAPIOWEB FROM tb_empresa'
            )
        except Exception as ex:
            print(f'getCredenciaisCardapioWeb: {ex}')
            return []

        return [
            credenciaisCardapioWeb(
                ID_EMPRESA=item['ID_EMPRESA'],
                NOME_FANTASIA=item['NOME_FANTASIA'],
                API_KEY_CARDAPIOWEB=item['API_KEY_CARDAPIOWEB'],
            )
            for item in rows
            if item['API_KEY_CARDAPIOWEB']
        ]

    async def getCredenciaisZe(self) -> List[credenciaisZe]:
        # Consumido pelo robô zeService, que fala direto com a Seller
        # Public API do Zé Delivery (oauth, polling, ack, confirm). O
        # backend só entrega credenciais e grava pedido (parseZeDelivery,
        # via /parseZe -- mesmo endpoint que o robô antigo já usava). Só
        # devolve empresas com as 3 credenciais preenchidas (mesma
        # exigência do getCredenciaisIFood/getCredenciaisKeeta).
        rows = db.query_all(
            """
            SELECT ID_EMPRESA, NOME_FANTASIA, CLIENT_ID_ZE, CLIENT_SECRET_ZE,
                   MERCHANT_ID_ZE
            FROM tb_empresa
            """
        )

        retorno = []

        for item in rows:
            if not all((
                item['CLIENT_ID_ZE'],
                item['CLIENT_SECRET_ZE'],
                item['MERCHANT_ID_ZE'],
            )):
                continue

            retorno.append(
                credenciaisZe(
                    ID_EMPRESA=item['ID_EMPRESA'],
                    NOME_FANTASIA=item['NOME_FANTASIA'],
                    CLIENT_ID_ZE=item['CLIENT_ID_ZE'],
                    CLIENT_SECRET_ZE=item['CLIENT_SECRET_ZE'],
                    MERCHANT_ID_ZE=item['MERCHANT_ID_ZE'],
                )
            )

        return retorno
