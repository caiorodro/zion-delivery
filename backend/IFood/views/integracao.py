import asyncio
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta
import json
import os

import requests
import time
from typing import List, Optional

from base.dataclass_utils import from_dict, dataclass_json_default as pydantic_encoder

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.produto import proximoCodigoProduto
from log.logger import Logger
from base.mapTable import (
    mapEmpresa, mapPedido, mapItemPedido, mapPedidoPagamento, mapProduto,
    mapComboProduto, mapAssociacaoProduto, mapDoseProduto, mapFormaPagto,
    mapPlanoConta, mapCliente, mapEnderecoCliente, mapTransporte,
    mapPedidoNFe, mapTributo, mapFamiliaProduto,
)
from base.qBase import qBase

from cfg.config import Config

from IFood.models.prefs import prefs
from IFood.models.empresaIFood import empresaIFood
from IFood.models.formasDePagto import formasDePagamento
from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.Order import Item as itemIFood
from IFood.models.itemPedido import itemPedido
from IFood.models.merchantStatus import merchantStatus
from IFood.models.Order import Order
from IFood.models.Order_Grocery import Order_Grocery, Item_Grocery

from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoFinanceiro import pedidoFinanceiro
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion
from IFood.models.pollingIFood import pollingIFood
from IFood.models.produtoQtde import produtoQtde
from IFood.models.tokenIFood import OauthTokenResponse
from IFood.models.Message import Message
from IFood.models.Reopenable import Reopenable

from models.filtroPedido import filtroPedido
from models.filtroPedidoDelivery import filtroPedidoDelivery
from models.listaDePedido import listaDePedido
from models.listEmpresa import listEmpresa
from models.pedidoCliente import pedidoCliente

from ZeDelivery.models.dadosZe import dadosZe
from ZeDelivery.models.pedido import Pedido
from ZeDelivery.models.item import ItemPedidoItem
from ZeDelivery.models.pedidoZe import pedidoZe

class integracao:

    def __init__(self, empresa=None):

        self.qBase = qBase()
        self.empresaIFood = None
        self.xEmpresa = None

        self.prefsIFood = None

        if isinstance(empresa, empresaIFood):
            self.xEmpresa = empresa
            self.token = self.xEmpresa.TOKEN

            self.empresaIFood = db.query_one(
                'SELECT * FROM tb_empresa WHERE ID_EMPRESA = %s',
                (self.xEmpresa.ID_EMPRESA,),
                map_cls=mapEmpresa
            )

        self.idPlanoPagtoFuturo = "1.0.2"
        self.origens = ['IFood', 'Zé delivery', 'Delivery próprio', 'AnotaAi', '99Food', 'Goomer', 'CardapioWeb']

    async def getPollingIFood(self, pref: prefs) -> pollingIFood:
        self.prefsIFood = pref

        _status = await self.getMerchantStatusIFood()

        _novosPedidos = await self.pollingEvents()

        try:
            await self.checkOrders_readyToPickup()
        except:
            pass

        return pollingIFood(
            status=_status,
            novosPedidos=_novosPedidos
        )
    
    async def getPollingIFood_Groceries(self, pref: prefs) -> pollingIFood:
        self.prefsIFood = pref

        _status = await self.getMerchantStatusIFood()
        _novosPedidos = await self.pollingEvents_Groceries()

        try:
            await self.checkOrders_readyToPickup()
        except:
            pass

        return pollingIFood(
            status=_status,
            novosPedidos=_novosPedidos
        )

    async def getMerchantStatusIFood(self) -> List[merchantStatus]:

        listMerchantStatus = []

        url = f"https://merchant-api.ifood.com.br/merchant/v1.0/merchants/{self.empresaIFood.MERCHANT_ID_IFOOD}/status"

        token = await self.GetAuthenticationHeader()

        headers = { 
            "Authorization": token,
            "Accept": "application/json"
        }

        postData = f'x-polling-merchants: Authorization={token}'

        result = await self.doRequest(
            url,
            'get',
            headers,
            postData
        )

        listMerchantStatus = [
            merchantStatus(
                operation='',
                salesChannel='',
                available=False,
                state='Falha de comunicação',
                reopenable=Reopenable(
                    identifier='Zion',
                    type='error',
                    reopenable=False
                ),
                validations=[],
                message=Message(
                    title='Erro de comunicação com IFood',
                    subtitle='',
                    description='Falha de comunicação'
                ) 
            )
        ]

        if result is None:
            return listMerchantStatus

        if result.status_code in [200]:
            message = result.json()

            listMerchantStatus = [from_dict(merchantStatus, item) for item in message]

        elif result.status_code in [400, 403, 404, 413, 415, 500] :
            try:
                await self.generate_json_log_IFood_Error(result.json())
            except:
                pass

        return listMerchantStatus

    async def GetAuthenticationHeader(self) -> str:
        return f"Bearer {self.token.accessToken}"; 

    async def CreateOAuthToken(self, rec: listEmpresa):

        self.empresaIFood = db.query_one(
            'SELECT * FROM tb_empresa WHERE ID_EMPRESA = %s',
            (rec.ID_EMPRESA,),
            map_cls=mapEmpresa
        )

        if len(self.empresaIFood.CLIENT_ID_IFOOD) == 0 or \
            len(self.empresaIFood.CLIENT_SECRET_IFOOD) == 0 or \
            len(self.empresaIFood.GRANT_TYPE_IFOOD) == 0 or \
            len(self.empresaIFood.MERCHANT_ID_IFOOD) == 0:

            raise Exception("As credenciais de loja do IFood não estão configuradas")

        # O iFood passou a recusar parâmetros na query string (HTTP 400 "Query
        # string parameters are not allowed; send every parameter in the
        # request body", 12/2026): grantType/clientId/clientSecret vão no corpo
        # form-urlencoded. Credencial não vai mais em header. O refreshToken
        # legado (do DC_IFood.cs) não é usado no grant client_credentials.
        url = "https://merchant-api.ifood.com.br/authentication/v1.0/oauth/token"

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded"
        }

        postData = {
            "grantType": (self.empresaIFood.GRANT_TYPE_IFOOD or '').strip(),
            "clientId": (self.empresaIFood.CLIENT_ID_IFOOD or '').strip(),
            "clientSecret": (self.empresaIFood.CLIENT_SECRET_IFOOD or '').strip(),
        }

        result = await self.doRequest(url, 'post', headers, postData)

        if result.status_code in (200, 202):
            message = result.json()
            self.token = OauthTokenResponse(**message)

        elif result.status_code not in (200, 202):
            raise Exception(result.text)

    async def doRequest(self, url: str, method: str, headers: dict, postData: any):
        result = None
        n = 0

        while True:
            if n >= 30:
                break

            try:
                if method == 'get':
                    result = requests.get(
                        url, 
                        headers=headers,
                        data=postData
                    )

                elif method == 'post':
                    if postData is None:
                        result = requests.post(
                            url, 
                            headers=headers
                        )
                    else:
                        result = requests.post(
                            url, 
                            headers=headers,
                            data=postData
                        )

                break
            except:
                time.sleep(1)
                n += 1

        return result

    async def integrateOrders(self, orders) -> bool:
        pedidoIntegrado = False

        for item in orders:

            if not await self.exists_Order_IFood(item):
                order = await self.getOrderById(item)
                await self.parseIFood(order)

                pedidoIntegrado = True

        return pedidoIntegrado

    async def integrarPedido(self, order: Order) -> Optional[int]:
        """Grava um pedido do iFood já buscado pelo robô (o robô é quem fala
        com a merchant-api agora). Mesma regra do integrateOrders, sem o
        getOrderById: dedup por ID_PEDIDO_IFOOD e delega pro parseIFood.

        Idempotente: se o pedido já estava gravado, devolve o NUMERO_PEDIDO
        existente (não None) -- assim o robô tira do outbox em vez de
        retentar pra sempre. None só quando de fato não gravou."""
        existente = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_IFOOD = %s',
            (order.id,)
        )

        if existente is not None:
            return existente['NUMERO_PEDIDO']

        statusPedidoInicial = 3 if self.prefsIFood.FATURAMENTO_AUTOMATICO else 8

        return await self.parseIFood(order, statusPedidoInicial=statusPedidoInicial)

    async def acquireEvents(self, message: any):

        for evt in message:
            await self.ProcessEvent(evt['id'])

    async def doEvents(self, orders: List, message: any):
        for orderId in orders:

            isPlaced = await self.checkEvent(
                "PLACED",
                orderId,
                message
            )

            isConfirmed = await self.checkEvent(
                "CONFIRMED",
                orderId,
                message
            )

            if isPlaced and not isConfirmed and self.prefsIFood.ACEITE_AUTOMATICO_IFOOD:
                await self.confirmOrder(orderId)

            existingOrder = await self.exists_Order_IFood(orderId)
            sent = await self.pedidoEnviadoIFood(orderId)

            if existingOrder and not sent:

                separationStarted = await self.checkEvent(
                    "SEPARATION_STARTED",
                    orderId,
                    message
                )

                # try:
                #     if not separationStarted and self.prefsIFood.INICIO_SEPARACAO_IFOOD:
                #         await self.startSeparation_Groceries(orderId)

                # except Exception as ex:
                #     pass

                separationEnded = await self.checkEvent(
                    "SEPARATION_ENDED",
                    orderId,
                    message
                )

                # if not separationEnded and self.prefsIFood.FIM_SEPARACAO_IFOOD:
                #     try:
                #         await self.endSeparation_Groceries(orderId)
                #     except Exception as ex:
                #         pass

                dispatched = await self.checkEvent(
                    "DISPATCHED",
                    orderId,
                    message
                )

                if not dispatched and self.prefsIFood.DESCPACHO_AUTOMATICO_IFOOD:
                    try:
                        await self.readyToPickup(
                            filtroPedido(
                                FILTRO=str(orderId),
                                ORIGEM='',
                                STATUS=[]
                            )
                        )
                    except Exception as ex:
                        print(f'Error Dispatch Order: {ex.args[0]}')

                try:
                    await self.EnviaPedidoIFood(orderId)
                except:
                    pass

            isConcluded = await self.checkEvent(
                "CONCLUDED",
                orderId,
                message
            )

            if isConcluded:
                await self.ConcluiPedido(orderId)

    async def pollingEvents(self) -> bool:

        pedidoIntegrado = False

        url = 'https://merchant-api.ifood.com.br/events/v1.0/events:polling?categories=ALL'

        authHeader = await self.GetAuthenticationHeader()

        postData = f'x-polling-merchants: Authorization={authHeader}'

        headers = {
            "Accept": "application/json",
            "Authorization": authHeader,
            "x-polling-merchants": self.empresaIFood.MERCHANT_ID_IFOOD
        }

        result = await self.doRequest(
            url,
            'get',
            headers,
            postData
            )

        if result is None:
            return pedidoIntegrado

        if result.status_code in [400, 403, 404, 413, 415, 500]:
            try:
                await self.generate_json_log_IFood_Error(result.json())
            except:
                pass

        elif result.status_code == 200:

            message = result.json()

            orders = list(
                set([item['orderId'] for item in message])
            )

            pedidoIntegrado = await self.integrateOrders(orders)

            await self.doEvents(orders, message)

            await self.acquireEvents(message)

        return pedidoIntegrado

    def writeJsonEvents(self, data: dict):
        cwd = os.getcwd()

        logFile = os.path.normpath(
            f'{cwd}/IFood/json/events_{datetime.now().microsecond}.json'
        )

        if os.path.exists(logFile):
            os.remove(logFile)

        content = json.dumps(data, default=pydantic_encoder) 

        with open(logFile, 'w', encoding='utf-8') as fi:
            fi.write(content)

    async def pollingEvents_Groceries(self) -> bool:

        pedidoIntegrado = False

        url = 'https://merchant-api.ifood.com.br/events/v1.0/events:polling'

        authHeader = await self.GetAuthenticationHeader()

        postData = f'x-polling-merchants: Authorization={authHeader}'

        headers = {
            "Accept": "application/json",
            "Authorization": authHeader,
            "x-polling-merchants": self.empresaIFood.MERCHANT_ID_IFOOD
        }

        result = await self.doRequest(
            url,
            'get',
            headers,
            postData
            )

        if result is None:
            return pedidoIntegrado

        if result.status_code in [400, 403, 404, 413, 415, 500]:
            try:
                await self.generate_json_log_IFood_Error(result.json())
            except:
                pass

        elif result.status_code == 200:

            message = result.json()

            for evt in message:
                orderId = evt['orderId']
                await self.ProcessEvent(evt['id'])

                if await self.exists_Order_IFood(orderId) == False:
                    order = await self.getOrderById_Grocery(orderId)

                    await self.parseIFood_Groceries(order)

                    pedidoIntegrado = True

                isPlaced = await self.checkEvent(
                    "PLACED",
                    orderId,
                    message
                )

                if isPlaced and self.prefsIFood.ACEITE_AUTOMATICO_IFOOD:
                    cnf = await self.confirmOrder_Grocery(orderId)

                    if cnf and self.prefsIFood.DESCPACHO_AUTOMATICO_IFOOD:
                        await self.readyToPickup_Groceries(
                            filtroPedido(
                                FILTRO=str(orderId),
                                ORIGEM='',
                                STATUS=[]
                            )
                        )

                isConfirmed = await self.checkEvent(
                    "CONFIRMED",
                    orderId,
                    message
                )

                if isConfirmed and self.prefsIFood.DESCPACHO_AUTOMATICO_IFOOD:
                    await self.readyToPickup_Groceries(
                        filtroPedido(
                            FILTRO=str(orderId),
                            ORIGEM='',
                            STATUS=[]
                        )
                    )

                isConcluded = await self.checkEvent(
                    "CONCLUDED",
                    orderId,
                    message
                )

                if isConcluded:
                    await self.ConcluiPedido(orderId)

        return pedidoIntegrado

    async def ProcessEvent(self, id: str) -> bool:

        url = 'https://merchant-api.ifood.com.br/order/v1.0/events/acknowledgment'

        _header = await self.GetAuthenticationHeader()

        headers = {
            "Accept": "*/*",
            "Authorization": _header,
            "ContentType": "application/json"
        }

        postData = json.dumps(
            [{ "id":  id }]
        )

        result = await self.doRequest(
            url, 
            'post',
            headers,
            postData
        )

        return result.status_code in [200, 202]

    async def getOrderById(self, orderId: str) -> Order:
        url = f'https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}'

        _header = await self.GetAuthenticationHeader()

        postData = f"x-polling-merchants: Authorization={_header}"

        headers = {
            "Accept": "application/json",
            "Authorization": _header
        }

        result = await self.doRequest(
            url,
            'get', 
            headers,
            postData
        )

        message = result.json()

        await self.generate_json_log_IFood(message)

        order = from_dict(Order, message)

        return order

    async def getOrderById_Grocery(self, orderId: str) -> Order_Grocery:

        url = f'https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/virtual-bag'

        _header = await self.GetAuthenticationHeader()

        postData = f"x-polling-merchants: Authorization={_header}"

        headers = {
            "Accept": "application/json",
            "Authorization": _header
        }

        result = await self.doRequest(
            url,
            'get', 
            headers,
            postData
        )

        message = result.json()

        await self.generate_json_log_IFood(message)

        order = from_dict(Order_Grocery, message)

        return order

    async def confirmOrder(self, orderId: str) -> bool:        
        url = f"https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/confirm"

        postData = ''.join((
            f'grantType={self.empresaIFood.GRANT_TYPE_IFOOD}',
            f'&clientId={self.empresaIFood.CLIENT_ID_IFOOD}',
            f'&clientSecret={self.empresaIFood.CLIENT_SECRET_IFOOD}',
            '&authorizationCode=&authorizationCodeVerifier=&refreshToken='
            ))

        headers = {
            "Accept": "application/json",
            "Authorization": await self.GetAuthenticationHeader()
        }

        # Sem query string: o iFood recusa (12/2026) e a autenticação já é o
        # Bearer do header -- clientId/clientSecret na URL só vazavam o segredo.
        result = await self.doRequest(url, 'post', headers, None)

        return result.status_code in (200, 202)

    async def confirmOrder_Grocery(self, orderId: str) -> bool:        
        url = f"https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/confirm"

        postData = ''.join((
            f'grantType={self.empresaIFood.GRANT_TYPE_IFOOD}',
            f'&clientId={self.empresaIFood.CLIENT_ID_IFOOD}',
            f'&clientSecret={self.empresaIFood.CLIENT_SECRET_IFOOD}',
            '&authorizationCode=&authorizationCodeVerifier=&refreshToken='
            ))

        headers = {
            "Accept": "application/json",
            "Authorization": await self.GetAuthenticationHeader()
        }

        # Sem query string: o iFood recusa (12/2026) e a autenticação já é o
        # Bearer do header -- clientId/clientSecret na URL só vazavam o segredo.
        result = await self.doRequest(url, 'post', headers, None)

        return result.status_code in (200, 202)

    async def readyToPickup(self, filtro: filtroPedido) -> bool:
        url = f"https://merchant-api.ifood.com.br/order/v1.0/orders/{filtro.FILTRO}/readyToPickup"

        headers = { "Authorization": await self.GetAuthenticationHeader() }
        
        result = await self.doRequest(
            f'{url}',
            'post',
            headers,
            None
        )

        if result.status_code is None:
            return False
        
        return result.status_code in (200, 202) 

    async def readyToPickup_Groceries(self, filtro: filtroPedido) -> bool:
        url = f"https://merchant-api.ifood.com.br/order/v1.0/orders/{filtro.FILTRO}/readyToPickup"

        headers = { "Authorization": await self.GetAuthenticationHeader() }
        
        result = await self.doRequest(
            f'{url}',
            'post',
            headers,
            None
        )

        if result.status_code is None:
            return False
        
        return result.status_code in (200, 202) 

    async def startSeparation_Groceries(self, orderId: str) -> bool:
        url = f'https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/startSeparation'

        headers = {
            "Accept": "application/json",
            "Authorization": await self.GetAuthenticationHeader()
        }

        result = await self.doRequest(
            url,
            'post',
            headers,
            { }
        )

        return result.status_code in (200, 202)

    async def endSeparation_Groceries(self, orderId: str) -> bool:
        url = f'https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/endSeparation'

        headers = {
            "Accept": "application/json",
            "Authorization": await self.GetAuthenticationHeader()
        }

        result = await self.doRequest(
            url,
            'post',
            headers,
            { }
        )

        return result.status_code in (200, 202)

    async def insereConcluidoRetroativo(self, orderId: str, idEmpresa: int) -> Optional[int]:
        """Pedido chegou com evento CONCLUDED mas nunca foi integrado (robô
        ligado depois do pedido já ter sido entregue no iFood). Autentica
        direto na merchant-api com as credenciais da empresa, busca o
        pedido completo e grava já com STATUS_PEDIDO=3 -- reusa parseIFood/
        gravaPedido, que já fazem a baixa de estoque e o financeiro na hora
        do insert."""
        await self.CreateOAuthToken(
            listEmpresa(ID_EMPRESA=idEmpresa, NOME_FANTASIA='', CNPJ='', STATUS='')
        )

        order = await self.getOrderById(orderId)

        self.prefsIFood = prefs(
            IMPRESSAO_PEDIDO=False,
            IMPRESSAO_FISCAL=False,
            NUMERO_IMPRESSORA=0,
            ACEITE_AUTOMATICO_IFOOD=True,
            DESCPACHO_AUTOMATICO_IFOOD=False,
            NUMERO_VIAS_IMPRESSAO_IFOOD=1,
            # Pedido já foi entregue -- não faz sentido imprimir comanda agora.
            IMPRIMIR_PEDIDO_INTEGRADO_IFOOD=False,
            ACEITAR_IMPRIMIR_ZE=True,
            NUMERO_VIAS_IMPRESSAO_ZE=2,
            MODO_INTEGRACAO='FOOD',
            INICIO_SEPARACAO_IFOOD=False,
            FIM_SEPARACAO_IFOOD=False,
            TAXA_ENTREGA_ISENTA=False,
            INTEGRACAO_ZE=True,
            FATURAMENTO_AUTOMATICO=False,
        )

        return await self.parseIFood(order, statusPedidoInicial=3)

    async def ConcluiPedido(self, orderId: str, idEmpresa: int = 0):

        query = db.query_all(
            'SELECT * FROM tb_pedido WHERE ID_PEDIDO_IFOOD = %s',
            (orderId,),
            map_cls=mapPedido
        )

        if len(query) == 0:
            # Evento CONCLUDED de um pedido que o robô nunca viu como
            # PLACED/CONFIRMED (robô ligado depois do pedido já ter sido
            # entregue). Busca o pedido completo na merchant-api e insere
            # já como concluído -- gravaPedido já faz a baixa de estoque e
            # grava o financeiro na hora do insert, então não repete esse
            # processamento aqui.
            if idEmpresa:
                await self.insereConcluidoRetroativo(orderId, idEmpresa)
            else:
                print(f'ConcluiPedido: pedido {orderId} não encontrado e sem idEmpresa pra buscar na merchant-api')

            return

        if query[0].STATUS_PEDIDO not in (8, 9):
            return

        with db.transaction() as conn:
            db.execute_in(
                conn,
                'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE ID_PEDIDO_IFOOD = %s',
                (3, orderId)
            )

            items = db.query_all_in(
                conn,
                'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
                (query[0].NUMERO_PEDIDO,),
                map_cls=mapItemPedido
            )

            for item in items:
                await self.baixaEstoque(
                    itemPedido(
                        NUMERO_ITEM=item.NUMERO_ITEM,
                        NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                        ID_PRODUTO=item.ID_PRODUTO,
                        CODIGO_PRODUTO='' if item.CODIGO_PRODUTO is None else item.CODIGO_PRODUTO,
                        QTDE=int(item.QTDE),
                        PRECO_UNITARIO=float(item.PRECO_UNITARIO),
                        VALOR_TOTAL=float(item.VALOR_TOTAL),
                        ID_TRIBUTO=int(item.ID_TRIBUTO),
                        OBS_ITEM='' if item.OBS_ITEM is None else item.OBS_ITEM,
                        ID_ITEM_LOCAL=0,
                        ID_TERMINAL=0
                    ),
                    1,
                    conn=conn
                )

            pagamentos = db.query_all_in(
                conn,
                'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
                (query[0].NUMERO_PEDIDO,),
                map_cls=mapPedidoPagamento
            )

            pedido = pedidoFinanceiro(
                NUMERO_PEDIDO=query[0].NUMERO_PEDIDO,
                NOME_CLIENTE=query[0].NOME_CLIENTE
            )

            pags = [
                pedidoPagamento(
                    ID_PAGAMENTO=item.ID_PAGAMENTO,
                    NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                    DATA_HORA=datetime.strftime(item.DATA_HORA, '%d/%m/%Y %H:%M'),
                    FORMA_PAGTO=item.FORMA_PAGTO,
                    VALOR_PAGO= float(item.VALOR_PAGO),
                    ID_CAIXA= int(item.ID_CAIXA),
                    ORIGEM=item.ORIGEM,
                    ID_PAGAMENTO_LOCAL=0,
                    ID_TERMINAL=0,
                    CODIGO_NSU='' if item.CODIGO_NSU is None else item.CODIGO_NSU,
                    VALOR_PAGO_STONE=0 if item.VALOR_PAGO_STONE is None else item.VALOR_PAGO_STONE,
                    DATA_AUTORIZACAO='',
                    BANDEIRA='')
                for item in pagamentos]

            for pagamento in pags:
                await self.gravaFinanceiro(
                    pedido,
                    items,
                    pagamento,
                    conn=conn
                )

    async def checkOrders_readyToPickup(self):

        format = '%d/%m/%Y'

        dt = datetime.strptime(
            datetime.strftime(datetime.now(), format),
            format
        )

        dt = dt + timedelta(hours=-2)

        pedidos = db.query_all(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE DATA_HORA >= %s AND STATUS_PEDIDO = %s',
            (dt, 16)
        )

        pedidos = [item['NUMERO_PEDIDO'] for item in pedidos]

        async def prepareStatement(pedido: int, conn):
            await self.readyToPickup(
                filtroPedido(
                    FILTRO=str(pedido),
                    ORIGEM='',
                    STATUS=[]
                )
            )

            db.execute_in(
                conn,
                'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE NUMERO_PEDIDO = %s',
                (1, pedido)
            )

        with db.transaction() as conn:
            for pedido in pedidos:
                await prepareStatement(pedido, conn)

    async def checkEvent(self, fullCode: str, orderId: str, message: List[dict]) -> bool:
        li = list(
            filter(lambda e: e['fullCode'] == fullCode and e['orderId'] == orderId, message)
        )

        return len(li) > 0

    async def cancelOrder(self, filtro: filtroPedido) -> bool:
        orderId = db.query_one(
            'SELECT ID_PEDIDO_IFOOD FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (int(filtro.FILTRO),)
        )['ID_PEDIDO_IFOOD']

        url = f'https://merchant-api.ifood.com.br/order/v1.0/orders/{orderId}/requestCancellation'

        postData = {
            "reason": "Infelizmente não podemos atender o seu pedido",
            "cancellationCode": "501"
        }

        headers = {
            "Accept": "application/json",
            "Authorization": await self.GetAuthenticationHeader()
        }

        result = await self.doRequest(
            url,
            'post',
            headers,
            postData
        )

        if result.status_code is None:
            return False

        return result.status_code in (200, 202)

    # (código morto removido na migração: baixaEstoque/gravaFinanceiro/inserePagtoFuturo/
    # inserePagtoCartao estavam definidos duas vezes nesta classe; esta primeira definição
    # nunca era executada, pois a segunda cópia mais abaixo sobrescrevia estes nomes em
    # tempo de importação. Só a versão viva foi portada.

    async def exists_Order_IFood(self, orderId: str) -> bool:
        query = db.query_all(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_IFOOD = %s',
            (orderId,)
        )

        return len(query) > 0

    async def pedidoEnviadoIFood(self, orderId: str) -> bool:
        query = db.query_one(
            'SELECT STATUS_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_IFOOD = %s',
            (orderId,)
        )

        return query['STATUS_PEDIDO'] in [1, 3, 5]

    async def EnviaPedidoIFood(self, orderId: str) -> bool:
        query = db.query_one(
            'SELECT STATUS_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_IFOOD = %s',
            (orderId,)
        )

        if query['STATUS_PEDIDO'] not in [1, 3, 5]:
            db.execute(
                'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE ID_PEDIDO_IFOOD = %s',
                (1, orderId)
            )

    def trataFormaPagto(self, formaDePGTO: str, order: Order) -> str:
        if formaDePGTO == "CASH":
            formaDePGTO = "DINHEIRO"

        elif formaDePGTO == "CREDIT":
            formaDePGTO = "CREDITO"
        
        elif "DEB" in formaDePGTO:
            formaDePGTO = "DEBITO"

        if len(
            list(
                filter(lambda e: e.prepaid == True, order.payments.methods)
            )) > 0:

            formaDePGTO += "-ONLINE"

        return formaDePGTO
 
    def trataFormaPagto_Grocery(self, formaDePGTO: str) -> str:
        if formaDePGTO == "CASH":
            formaDePGTO = "DINHEIRO"

        elif formaDePGTO == "CREDIT":
            formaDePGTO = "CREDITO"

        elif "DEB" in formaDePGTO:
            formaDePGTO = "DEBITO"

        return formaDePGTO
 
    async def parseIFood(self, order: Order, statusPedidoInicial: int = 8) -> Optional[int]:
        MERCHANT_ID = order.merchant.id

        empresa = db.query_one(
            'SELECT * FROM tb_empresa WHERE MERCHANT_ID_IFOOD = %s',
            (MERCHANT_ID,),
            map_cls=mapEmpresa
        )

        if empresa is None:
            empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        PRODUTOS = order.total.subTotal
        DESCONTO = order.total.benefits
        TAXA_ENTREGA = order.total.deliveryFee
        CAIXINHA = order.total.additionalFees
        TROCO = 0.00
        TOTAL = 0.00

        # Reforma Tributária: só item/carrinho (iFood + loja) é desconto do
        # cupom; subsídio da entrega abate da taxa; indústria/rede vira
        # pagamento de terceiro (ver _classificaBeneficios). Sem benefits[]
        # detalhado, mantém o total.benefits de antes.
        beneficios = self._classificaBeneficios(order)

        if order.benefits:
            DESCONTO = round(beneficios['IFOOD'] + beneficios['LOJA'] + beneficios['OUTROS'], 2)
            TAXA_ENTREGA = max(round((TAXA_ENTREGA or 0) - beneficios['ENTREGA'], 2), 0.0)

        try:
            if self.prefsIFood.TAXA_ENTREGA_ISENTA:
                TAXA_ENTREGA = 0.00
        except:
            pass

        try:
            TROCO = order.payments.methods[0].cash.changeFor
            TOTAL = TROCO
        except:
            TOTAL = order.total.orderAmount

        if TROCO > 0.00:
            TROCO -= TOTAL

        if TROCO < 0.00:
            TROCO = 0

        textPgto = [formasDePagamento(
            name='ONLINE',
            provider='',
            value=TOTAL,
            flag=''
        )]

        try:
            textPgto = [
                formasDePagamento(
                    name=self.trataFormaPagto(_.method, order),
                    provider='',
                    value=_.value,
                    flag=''
                )
                for _ in order.payments.methods
            ]
        except:
            pass

        # Incentivo de indústria/rede: não é desconto do cupom -> entra como
        # pagamento de terceiro, para o pedido fechar (o cliente pagou menos).
        if beneficios['TERCEIROS'] > 0:
            textPgto.append(formasDePagamento(
                name='INCENTIVO INDUSTRIA/REDE',
                provider='',
                value=beneficios['TERCEIROS'],
                flag=''
            ))
            TOTAL = round(TOTAL + beneficios['TERCEIROS'], 2)

        dHora =  await self.trataDataHoraIFood(order.createdAt)
        dEntrega = dHora

        idCaixa = await self.buscaCaixaDelivery(date.today(), empresa)

        reference = ""

        try:
            reference = order.delivery.deliveryAddress.reference

            if reference is None:
                reference = ""
        except:
            pass

        comentarios = []

        if len(reference) > 0:
            comentarios.append(reference)

        # calculaDescontos() sempre devolvia 0 (percorria lista de listas) --
        # os valores agora vêm de _classificaBeneficios.
        if beneficios['LOJA'] > 0.00:
            comentarios.append(f"Desconto pela loja: {beneficios['LOJA']}")

        if beneficios['IFOOD'] > 0.00:
            comentarios.append(f"Desconto IFood: {beneficios['IFOOD']}")

        if beneficios['ENTREGA'] > 0.00:
            comentarios.append(f"Subsidio entrega: {beneficios['ENTREGA']}")

        if beneficios['TERCEIROS'] > 0.00:
            comentarios.append(f"Incentivo industria/rede: {beneficios['TERCEIROS']}")

        COMENTARIOS = '|'.join(comentarios)

        clienteEndereco = None

        qCliente = db.query_all(
            'SELECT * FROM tb_cliente WHERE CPF = %s',
            (order.customer.documentNumber,),
            map_cls=mapCliente
        )

        if order.customer.documentNumber is None:
            order.customer.documentNumber = 'ISENTO'

        lat = 0.00
        lng = 0.00

        try:
            lat = order.delivery.deliveryAddress.coordinates.latitude
            lng = order.delivery.deliveryAddress.coordinates.longitude
        except:
            pass

        if len(order.customer.documentNumber) > 0 and len(qCliente) > 0:
            cliente = qCliente[0]

            idCliente = cliente.ID_CLIENTE

            endereco = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND LATITUDE = %s AND LONGITUDE = %s',
                (
                    idCliente,
                    lat,
                    lng,
                ),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)

            elif len(endereco) == 0:
                idEndereco = await self.gravaNovoEndereco(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente(order, empresa)

        origem = 'IFood'

        for item in textPgto:
            item.name = item.name.replace("-ONLINE", "")

            if len(item.name) > 30:
                item.name = item.name[0:30]

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        if len(
            list(
                filter(lambda e: e.prepaid == True, order.payments.methods)
            )) > 0:
            COMENTARIOS = COMENTARIOS.replace(receber, " | PAGO, NAO COBRAR DO CLIENTE")

        COMENTARIOS += f" | {order.merchant.name} [{empresa.ID_EMPRESA}]"

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)

        try:
            ENDERECO_CLIENTE=self.stringMax(order.delivery.deliveryAddress.formattedAddress, 200)
            BAIRRO_CLIENTE=self.stringMax(order.delivery.deliveryAddress.neighborhood, 150)
        except:
            pass

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dHora,
            DATA_HORA_AGENDA=dEntrega,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=clienteEndereco[0],
            ID_ENDERECO=clienteEndereco[1],
            CPF=self.stringMax(order.customer.documentNumber, 15),
            IE='',
            NOME_CLIENTE=self.stringMax(order.customer.name, 120),
            ENDERECO_CLIENTE=ENDERECO_CLIENTE,
            BAIRRO_CLIENTE=BAIRRO_CLIENTE,
            TELEFONE_CLIENTE=self.stringMax(order.customer.phone.number, 20),
            LATITUDE=lat,
            LONGITUDE=lng,
            ORIGEM=origem,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=statusPedidoInicial,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL=f'% geral',
            TOTAL_PRODUTOS=PRODUTOS,
            TROCO=TROCO,
            DESCONTO=DESCONTO,
            ADICIONAL=CAIXINHA,
            TAXA_ENTREGA=TAXA_ENTREGA,
            TOTAL_PEDIDO=TOTAL,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=COMENTARIOS,
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD=order.displayId,
            ID_PEDIDO_IFOOD=order.id,
            TIPO_PEDIDO_IFOOD=0,
            CODIGO_IDENTIFICACAO_IFOOD=order.customer.phone.localizer,
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=0,
            INTERNAL_KEY_WABIZ='',
            ORDER_NUMBER_RAPPI=0,
            REQUEST_ID_FATTORINO='',
            INTERNAL_KEY_ZION='',
            MOTIVO_CANCELAMENTO='',
            COMENTARIOS_AVALIACAO='',
            NOTA_AVALIACAO=0,
            ORDEM_ROTEIRO=0,
            TEMPO_ATENDIMENTO_ROBO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            TEMPO_ENTREGA_PEDIDO=datetime.strftime(datetime(1901, 1, 1, 0, 0, 0), '%d/%m/%Y %H:%M'),
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0
        )

        items = [] 

        for item in order.items:

            rec = await self.getProduto(
                item, 
                empresa.ID_EMPRESA
                )

            itemObservations = ''
            unitPrice = item.unitPrice

            if item.options is not None:
                if len(item.options) > 0:
                    itemObservations += ', '.join([item.name for item in item.options])
                    unitPrice += sum(
                        [item.unitPrice for item in item.options]
                    )

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.externalCode if item.externalCode is not None else '',
                    QTDE=item.quantity,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=item.quantity * unitPrice,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM=' '.join((itemObservations, item.observations)).strip(),
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO = 0,
                NUMERO_PEDIDO = 0,
                DATA_HORA = dHora,
                FORMA_PAGTO = item.name,
                VALOR_PAGO = item.value,
                ORIGEM = origem,
                ID_CAIXA = idCaixa,
                ID_PAGAMENTO_LOCAL = 0,
                ID_TERMINAL = 0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=''
            )
            for item in textPgto]

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL= 1 if self.prefsIFood.IMPRIMIR_PEDIDO_INTEGRADO_IFOOD == True else 0,
            IMPRESSAO_FISCAL= 1 if self.prefsIFood.IMPRESSAO_FISCAL == True else 0,
            NUMERO_IMPRESSORA=self.prefsIFood.NUMERO_IMPRESSORA,
            NUMERO_VIAS=self.prefsIFood.NUMERO_VIAS_IMPRESSAO_IFOOD
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        numeroPedido = await self.gravaPedido(orderZion)

        await self.enfileiraComanda(numeroPedido, impressao)

        return numeroPedido

    async def parseIFood_Groceries(self, order: Order_Grocery) -> bool:
        MERCHANT_ID = order.merchant.id

        empresa = db.query_one(
            'SELECT * FROM tb_empresa WHERE MERCHANT_ID_IFOOD = %s',
            (MERCHANT_ID,),
            map_cls=mapEmpresa
        )

        if empresa is None:
            empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        # Reforma Tributária: desconto do cupom = só item/carrinho pago pelo
        # iFood (OWN) ou pela loja (PARTNER). Entrega fica fora (aqui a
        # TAXA_ENTREGA já é 0) e indústria/rede vira pagamento de terceiro.
        # Antes somava TODOS os sponsorships, inclusive entrega e indústria.
        beneficios = self._classificaBeneficios_Grocery(order)

        PRODUTOS = order.bag.prices.grossValue.value
        DESCONTO = round(beneficios['IFOOD'] + beneficios['LOJA'] + beneficios['OUTROS'], 2)
        TAXA_ENTREGA = 0.00
        CAIXINHA = 0.00
        TROCO = 0.00

        somaPagamentos = 0.00

        try:
            somaPagamentos = sum(
                [item.amount.value for item in order.payment.methods]
            )
        except:
            pass

        textPgto = [formasDePagamento(
            name='ONLINE',
            provider='',
            value=somaPagamentos,
            flag=''
        )]

        try:
            textPgto = [
                formasDePagamento(
                    name=self.trataFormaPagto_Grocery(_.name),
                    provider=_.liability,
                    value=_.amount.value,
                    flag=''
                )
                for _ in order.payment.methods
            ]
        except:
            pass

        # Incentivo de indústria/rede: pagamento de terceiro, não desconto.
        if beneficios['TERCEIROS'] > 0:
            textPgto.append(formasDePagamento(
                name='INCENTIVO INDUSTRIA/REDE',
                provider='',
                value=beneficios['TERCEIROS'],
                flag=''
            ))
            somaPagamentos = round(somaPagamentos + beneficios['TERCEIROS'], 2)

        dHora =  await self.trataDataHoraIFood(order.createdAt)
        dEntrega = dHora

        idCaixa = await self.buscaCaixaDelivery(date.today(), empresa)

        comentarios = []

        # Antes os rótulos estavam trocados (OWN como loja, EXTERNAL como
        # iFood): na multicategoria OWN = iFood e PARTNER = loja.
        if beneficios['LOJA'] > 0.00:
            comentarios.append(f"Desconto pela loja: {beneficios['LOJA']}")

        if beneficios['IFOOD'] > 0.00:
            comentarios.append(f"Desconto IFood: {beneficios['IFOOD']}")

        if beneficios['ENTREGA'] > 0.00:
            comentarios.append(f"Subsidio entrega: {beneficios['ENTREGA']}")

        if beneficios['TERCEIROS'] > 0.00:
            comentarios.append(f"Incentivo industria/rede: {beneficios['TERCEIROS']}")

        COMENTARIOS = '|'.join(comentarios)

        clienteEndereco = None

        qCliente = db.query_all(
            'SELECT * FROM tb_cliente WHERE CPF = %s',
            (order.customer.document.value,),
            map_cls=mapCliente
        )

        if order.customer.document.value is None:
            order.customer.document.value = 'ISENTO'

        lat = 0.00
        lng = 0.00

        try:
            lat = order.operationMode.delivery.destination.latitude
            lng = order.operationMode.delivery.destination.longitude
        except:
            pass

        if len(order.customer.document.value) > 0 and len(qCliente) > 0:
            cliente = qCliente[0]

            idCliente = cliente.ID_CLIENTE

            endereco = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND LATITUDE = %s AND LONGITUDE = %s',
                (idCliente, lat, lng),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)

            elif len(endereco) == 0:
                idEndereco = await self.gravaNovoEndereco_Grocery(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente_Grocery(order, empresa)

        origem = 'IFood'

        for item in textPgto:
            item.name = item.name.replace("-ONLINE", "")

            if len(item.name) > 30:
                item.name = item.name[0:30]

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        COMENTARIOS = COMENTARIOS.replace(receber, " | PAGO, NAO COBRAR DO CLIENTE")

        COMENTARIOS += f" | {order.merchant.name} [{empresa.ID_EMPRESA}]"

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)

        try:
            ENDERECO_CLIENTE=self.stringMax(
                ''.join([
                        order.operationMode.delivery.destination.streetName, ', ',
                        order.operationMode.delivery.destination.streetNumber, ' ',
                        order.operationMode.delivery.destination.complement
                    ]), 
                    200
                )
            
            BAIRRO_CLIENTE=self.stringMax(order.operationMode.delivery.destination.district, 150)
        except:
            pass

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dHora,
            DATA_HORA_AGENDA=dEntrega,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=clienteEndereco[0],
            ID_ENDERECO=clienteEndereco[1],
            CPF=self.stringMax(order.customer.document.value, 15),
            IE='',
            NOME_CLIENTE=self.stringMax(order.customer.name, 120),
            ENDERECO_CLIENTE=ENDERECO_CLIENTE,
            BAIRRO_CLIENTE=BAIRRO_CLIENTE,
            TELEFONE_CLIENTE=self.stringMax(order.customer.phones[0].phone, 20),
            LATITUDE=lat,
            LONGITUDE=lng,
            ORIGEM=origem,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=8,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL=f'% geral',
            TOTAL_PRODUTOS=PRODUTOS,
            TROCO=TROCO,
            DESCONTO=DESCONTO,
            ADICIONAL=CAIXINHA,
            TAXA_ENTREGA=TAXA_ENTREGA,
            TOTAL_PEDIDO=somaPagamentos,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=COMENTARIOS,
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD=order.shortCode,
            ID_PEDIDO_IFOOD=order.id,
            TIPO_PEDIDO_IFOOD=0,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=0,
            INTERNAL_KEY_WABIZ='',
            ORDER_NUMBER_RAPPI=0,
            REQUEST_ID_FATTORINO='',
            INTERNAL_KEY_ZION='',
            MOTIVO_CANCELAMENTO='',
            COMENTARIOS_AVALIACAO='',
            NOTA_AVALIACAO=0,
            ORDEM_ROTEIRO=0,
            TEMPO_ATENDIMENTO_ROBO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            TEMPO_ENTREGA_PEDIDO=datetime.strftime(datetime(1901, 1, 1, 0, 0, 0), '%d/%m/%Y %H:%M'),
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0
        )

        items = [] 

        for item in order.bag.items:

            rec = await self.getProduto_Grocery(
                item, 
                empresa.ID_EMPRESA
                )

            unitPrice = item.prices.unitValue.value

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.ean if item.ean is not None else '',
                    QTDE=item.quantity,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=item.prices.grossValue.value,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM=item.note if item.note is not None else '',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO = 0,
                NUMERO_PEDIDO = 0,
                DATA_HORA = dHora,
                FORMA_PAGTO = item.name,
                VALOR_PAGO = item.value,
                ORIGEM = origem,
                ID_CAIXA = idCaixa,
                ID_PAGAMENTO_LOCAL = 0,
                ID_TERMINAL = 0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=''
            )
            for item in textPgto]

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL= 1 if self.prefsIFood.IMPRIMIR_PEDIDO_INTEGRADO_IFOOD == True else 0,
            IMPRESSAO_FISCAL= 1 if self.prefsIFood.IMPRESSAO_FISCAL == True else 0,
            NUMERO_IMPRESSORA=self.prefsIFood.NUMERO_IMPRESSORA,
            NUMERO_VIAS=self.prefsIFood.NUMERO_VIAS_IMPRESSAO_IFOOD
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        numeroPedido = await self.gravaPedido(orderZion)

        await self.enfileiraComanda(numeroPedido, impressao)

    async def enfileiraComanda(self, numeroPedido: int, impressao: IMPRESSAO_PEDIDO):
        # Enfileira pro botImpressao (views/filaComanda.listFilaComandaZe),
        # que remove a linha via /confirmaImpressaoFilaComanda depois de
        # imprimir. Uma linha só: o bot decide as vias (cfg/impressaoRobo.json).
        if impressao.IMPRESSAO_NAO_FISCAL != 1:
            return

        db.execute(
            'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
            (numeroPedido, 0)
        )

    async def getDescricaoProduto(self, ID_PRODUTO) -> str:
        rec = db.query_one(
            'SELECT DESCRICAO_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
            (ID_PRODUTO,)
        )

        return rec['DESCRICAO_PRODUTO']
    
    async def gravaPedido(self, order: OrderZion):
        with db.transaction() as conn:
            formasOriginais = formasPagto(order.pagamento)

            await aplicaAgrupamentoFormaPagto(order.pagamento, conn=conn)

            # cfg/fechamentoFormaPagto.json (opcional): fecha (3) o pedido
            # pago só com as formas configuradas. Estoque e financeiro já
            # são gravados aqui no insert.
            aplicaFechamentoFormaPagto(order.pedido, order.pagamento, formasOriginais)

            numeroPedido = await self.insereNovoPedido(order.pedido, conn=conn)

            for item in order.itemsPedido:
                item.NUMERO_PEDIDO = numeroPedido

            for item in order.pagamento:
                item.NUMERO_PEDIDO = numeroPedido

            for item in order.itemsPedido:
                await self.gravaItensPedido(item, conn=conn)

            for item in order.pagamento:
                await self.gravaPagamentos(item, conn=conn)

            for item in order.itemsPedido:
                await self.baixaEstoque(item, 1, conn=conn)

            for pagamento in order.pagamento:
                await self.gravaFinanceiro(
                    order.pedido,
                    order.itemsPedido,
                    pagamento,
                    conn=conn
                )

        await self.garantePagamentoPedido(numeroPedido, order.pagamento)

        return numeroPedido

    async def garantePagamentoPedido(self, numeroPedido: int, pagamentos: List[pedidoPagamento]):
        """Rede de segurança: se o pedido ficou gravado em tb_pedido sem
        nenhuma linha em tb_pedido_pagamento, grava os pagamentos de novo,
        um a um e fora da transação, logando (log/) o que ainda falhar. O
        pedido sem pagamento aparece como "SEM PAGAMENTO" no /listaPedidos."""
        existe = db.query_one(
            'SELECT ID_PAGAMENTO FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s LIMIT 1',
            (numeroPedido,)
        )

        if existe is not None:
            return

        for item in pagamentos:
            item.NUMERO_PEDIDO = numeroPedido

            try:
                await self.gravaPagamentos(item)
            except Exception as ex:
                Logger(f'garantePagamentoPedido: pagamento do pedido {numeroPedido} nao gravado', ex).write()

    async def insereNovoPedido(self, pedido: pedidoZion, conn=None) -> int:
        # NUMERO_VENDA é sequencial por ID_CAIXA + ORIGEM (cada origem —
        # Balcão, iFood, Zé Delivery, Goomer, Anota Aí etc. — tem sua própria
        # numeração dentro do caixa) — calculado aqui, dentro da transação
        # (FOR UPDATE trava a leitura até o commit/rollback do `conn`
        # recebido, então duas gravações concorrentes no mesmo caixa/origem,
        # mesmo vindas de processos/serviços diferentes, não recebem o mesmo
        # número), em vez de aceitar o que veio pronto no pedido.
        numeroVenda = db.query_one_in(
            conn,
            'SELECT COALESCE(MAX(NUMERO_VENDA), 0) + 1 AS PROXIMO FROM tb_pedido WHERE ID_CAIXA = %s AND ORIGEM = %s FOR UPDATE',
            (pedido.ID_CAIXA, pedido.ORIGEM)
        )
        pedido.NUMERO_VENDA = numeroVenda['PROXIMO']

        sql = '''
            INSERT INTO tb_pedido (
                DATA_HORA, DATA_ENTREGA, DATA_HORA_AGENDA, TEMPO_ENTREGA, TEMPO_RETIRADA_LOJA,
                TEMPO_MOTOBOY_CAMINHO, ID_CLIENTE, ID_ENDERECO, CPF, IE, NOME_CLIENTE,
                ENDERECO_CLIENTE, BAIRRO_CLIENTE, TELEFONE_CLIENTE, LATITUDE, LONGITUDE, ORIGEM,
                ID_CAIXA, STATUS_PEDIDO, NUMERO_PESSOAS, NUMERO_VENDA, TIPO_ADICIONAL,
                TOTAL_PRODUTOS, TROCO, DESCONTO, ADICIONAL, TAXA_ENTREGA, TOTAL_PEDIDO,
                MOTIVO_DEVOLUCAO, ID_TRANSPORTE, INFO_ADICIONAL, NUMERO_PEDIDO_ZE_DELIVERY,
                NUMERO_PEDIDO_DELIVERY, NUMERO_PEDIDO_LALAMOVE, NUMERO_PEDIDO_IFOOD,
                ID_PEDIDO_IFOOD, TIPO_PEDIDO_IFOOD, CODIGO_IDENTIFICACAO_IFOOD,
                ORDER_NUMBER_GOOMER, ID_PEDIDO_GOOMER, ORDER_NUMBER_WABIZ, INTERNAL_KEY_WABIZ,
                ORDER_NUMBER_RAPPI, REQUEST_ID_FATTORINO, INTERNAL_KEY_ZION,
                MOTIVO_CANCELAMENTO, COMENTARIOS_AVALIACAO, NOTA_AVALIACAO, ORDEM_ROTEIRO,
                TEMPO_ATENDIMENTO_ROBO, TEMPO_ENTREGA_PEDIDO, ID_PEDIDO_LOCAL, ID_TERMINAL
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            datetime.strptime(pedido.DATA_HORA, '%d/%m/%Y %H:%M'),
            datetime.strptime(pedido.DATA_ENTREGA, '%d/%m/%Y %H:%M'),
            datetime.strptime(pedido.DATA_HORA_AGENDA, '%d/%m/%Y %H:%M'),
            pedido.TEMPO_ENTREGA,
            datetime(1901, 1, 1, 0, 0, 0),
            datetime(1901, 1, 1, 0, 0, 0),
            pedido.ID_CLIENTE,
            pedido.ID_ENDERECO,
            pedido.CPF,
            pedido.IE,
            pedido.NOME_CLIENTE,
            pedido.ENDERECO_CLIENTE,
            pedido.BAIRRO_CLIENTE,
            pedido.TELEFONE_CLIENTE,
            pedido.LATITUDE,
            pedido.LONGITUDE,
            pedido.ORIGEM,
            pedido.ID_CAIXA,
            pedido.STATUS_PEDIDO,
            pedido.NUMERO_PESSOAS,
            pedido.NUMERO_VENDA,
            pedido.TIPO_ADICIONAL,
            pedido.TOTAL_PRODUTOS,
            pedido.TROCO,
            pedido.DESCONTO,
            pedido.ADICIONAL,
            pedido.TAXA_ENTREGA,
            pedido.TOTAL_PEDIDO,
            pedido.MOTIVO_DEVOLUCAO,
            pedido.ID_TRANSPORTE,
            pedido.INFO_ADICIONAL,
            pedido.NUMERO_PEDIDO_ZE_DELIVERY,
            pedido.NUMERO_PEDIDO_DELIVERY,
            pedido.NUMERO_PEDIDO_LALAMOVE,
            pedido.NUMERO_PEDIDO_IFOOD,
            pedido.ID_PEDIDO_IFOOD,
            pedido.TIPO_PEDIDO_IFOOD,
            pedido.CODIGO_IDENTIFICACAO_IFOOD,
            pedido.ORDER_NUMBER_GOOMER,
            pedido.ID_PEDIDO_GOOMER,
            pedido.ORDER_NUMBER_WABIZ,
            pedido.INTERNAL_KEY_WABIZ,
            pedido.ORDER_NUMBER_RAPPI,
            pedido.REQUEST_ID_FATTORINO,
            pedido.INTERNAL_KEY_ZION,
            pedido.MOTIVO_CANCELAMENTO,
            pedido.COMENTARIOS_AVALIACAO,
            pedido.NOTA_AVALIACAO,
            pedido.ORDEM_ROTEIRO,
            datetime.strptime(pedido.TEMPO_ATENDIMENTO_ROBO, '%d/%m/%Y %H:%M'),
            datetime.strptime(pedido.TEMPO_ENTREGA_PEDIDO, '%d/%m/%Y %H:%M'),
            pedido.ID_PEDIDO_LOCAL,
            pedido.ID_TERMINAL,
        )

        if conn is not None:
            return db.execute_in(conn, sql, params)

        return db.execute(sql, params)

    async def gravaItensPedido(self, item: itemPedido, conn=None) -> bool:
        sql = '''
            INSERT INTO tb_item_pedido
                (NUMERO_PEDIDO, ID_PRODUTO, CODIGO_PRODUTO, QTDE, PRECO_UNITARIO, VALOR_TOTAL,
                 ID_TRIBUTO, OBS_ITEM, ID_ITEM_LOCAL, ID_TERMINAL)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            item.NUMERO_PEDIDO, item.ID_PRODUTO, item.CODIGO_PRODUTO, item.QTDE,
            item.PRECO_UNITARIO, item.VALOR_TOTAL, item.ID_TRIBUTO, item.OBS_ITEM,
            item.ID_ITEM_LOCAL, item.ID_TERMINAL,
        )

        descricaoProduto = await self.getDescricaoProduto(item.ID_PRODUTO)

        sql1 = '''
            INSERT INTO tb_atendimento_comanda
                (NUMERO_COMANDA_ATENDIMENTO, ID_PRODUTO, QTDE, PRECO, NUMERO_COMANDA, FECHADO,
                 DATA_HORA, ID_TRIBUTO, MESA, OBS_ITEM, IMPRESSAO, AGRUPADOR, IMPRESSAO_PRECONTA,
                 DESCONTO, ADICIONAL, DESCRICAO_PRODUTO, QTDE_IMPRESSAO, ID_ATENDIMENTO_LOCAL,
                 ID_TERMINAL, NOME_MESA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params1 = (
            0, item.ID_PRODUTO, item.QTDE, item.PRECO_UNITARIO, item.NUMERO_PEDIDO, 1,
            datetime.today(), item.ID_TRIBUTO, '', '', 0, 0, 0, 0, 0, descricaoProduto, 0, 0, 0, '',
        )

        if conn is not None:
            db.execute_in(conn, sql, params)
            db.execute_in(conn, sql1, params1)
        else:
            db.execute(sql, params)
            db.execute(sql1, params1)

    async def gravaPagamentos(self, item: pedidoPagamento, conn=None) -> bool:
        # MySQL do servidor (Linux) roda com STRICT_TRANS_TABLES: texto maior
        # que a coluna (FORMA_PAGTO/ORIGEM são varchar(30)) ou valor com mais
        # de 2 casas viram erro em vez de truncar — normaliza antes do INSERT.
        item.FORMA_PAGTO = self.stringMax(item.FORMA_PAGTO, 30) or 'SEM FORMA'
        item.ORIGEM = self.stringMax(item.ORIGEM, 30)
        item.VALOR_PAGO = round(float(item.VALOR_PAGO or 0), 2)
        item.CODIGO_NSU = self.stringMax(item.CODIGO_NSU, 100)
        item.BANDEIRA = self.stringMax(item.BANDEIRA, 50)

        sql = '''
            INSERT INTO tb_pedido_pagamento
                (NUMERO_PEDIDO, DATA_HORA, FORMA_PAGTO, VALOR_PAGO, ID_CAIXA, ORIGEM,
                 ID_PAGAMENTO_LOCAL, ID_TERMINAL, CODIGO_NSU, VALOR_PAGO_STONE,
                 DATA_AUTORIZACAO, BANDEIRA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            item.NUMERO_PEDIDO,
            datetime.strptime(item.DATA_HORA, '%d/%m/%Y %H:%M'),
            item.FORMA_PAGTO,
            item.VALOR_PAGO,
            item.ID_CAIXA,
            item.ORIGEM,
            item.ID_PAGAMENTO_LOCAL,
            item.ID_TERMINAL,
            item.CODIGO_NSU,
            item.VALOR_PAGO_STONE,
            datetime(1901, 1, 1, 0, 0, 0),
            item.BANDEIRA,
        )

        if conn is not None:
            db.execute_in(conn, sql, params)
        else:
            db.execute(sql, params)

    async def baixaEstoque(self, item: itemPedido, movimento: int, conn=None) -> bool:
        def _query_all(sql, params):
            if conn is not None:
                return db.query_all_in(conn, sql, params)
            return db.query_all(sql, params)

        def _insereEstoque(ID_PRODUTO, QTDE_ESTOQUE, SALDO):
            existe = _query_all(
                '''
                    SELECT ID_PRODUTO FROM tb_estoque
                    WHERE NUMERO_COMANDA = %s AND ID_PRODUTO = %s AND QTDE_ESTOQUE = %s AND MOVIMENTO = 1
                ''',
                (item.NUMERO_PEDIDO, ID_PRODUTO, QTDE_ESTOQUE)
            )

            if len(existe) > 0:
                return

            sql = '''
                INSERT INTO tb_estoque
                    (DATA_ESTOQUE, ID_PRODUTO, MOVIMENTO, QTDE_ESTOQUE, ID_FORNECEDOR,
                     ID_EMPRESA, SALDO, NUMERO_COMANDA, PRECO_CUSTO, CONTAGEM)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            params = (
                datetime.today(), ID_PRODUTO, movimento, QTDE_ESTOQUE, None,
                1, SALDO, item.NUMERO_PEDIDO, 0.00, 0,
            )

            if conn is not None:
                db.execute_in(conn, sql, params)
            else:
                db.execute(sql, params)

        comboProduto = _query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_COMBO, QTDE_COMBO FROM tb_combo_produto WHERE ID_PRODUTO = %s',
            (item.ID_PRODUTO,)
        )

        for combo in comboProduto:
            exists = _query_all(
                'SELECT ID_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
                (combo['ID_PRODUTO_COMBO'],)
            )

            if len(exists) == 0:
                continue

            _insereEstoque(combo['ID_PRODUTO_COMBO'], combo['QTDE_COMBO'], combo['QTDE_COMBO'])

        if len(comboProduto) > 0:
            return True

        associacaoProduto = _query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_ESTOQUE FROM tb_associacao_produto WHERE ID_PRODUTO = %s',
            (item.ID_PRODUTO,)
        )

        for item1 in associacaoProduto:
            exists = _query_all(
                'SELECT ID_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
                (item1['ID_PRODUTO_ESTOQUE'],)
            )

            if len(exists) == 0:
                continue

            _insereEstoque(item1['ID_PRODUTO_ESTOQUE'], item.QTDE, item.QTDE)

        if len(associacaoProduto) > 0:
            return True

        doseProduto = _query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_DOSE, DOSE_ML FROM tb_dose_produto WHERE ID_PRODUTO_DOSE = %s',
            (item.ID_PRODUTO,)
        )

        for item1 in doseProduto:
            exists = _query_all(
                'SELECT ID_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
                (item1['ID_PRODUTO'],)
            )

            if len(exists) == 0:
                continue

            _insereEstoque(item1['ID_PRODUTO'], item1['DOSE_ML'], item1['DOSE_ML'])

        if len(doseProduto) > 0:
            return True

        _insereEstoque(item.ID_PRODUTO, item.QTDE, item.QTDE)

        return True

    async def gravaFinanceiro(self,
            pedido: any,
            itemsPedido: List[itemPedido],
            pagamento: pedidoPagamento,
            conn=None) -> bool:

        formaPagto = db.query_all(
            'SELECT * FROM tb_forma_pagto WHERE DESCRICAO_FORMA = %s',
            (pagamento.FORMA_PAGTO,),
            map_cls=mapFormaPagto
        ) if conn is None else db.query_all_in(
            conn,
            'SELECT * FROM tb_forma_pagto WHERE DESCRICAO_FORMA = %s',
            (pagamento.FORMA_PAGTO,),
            map_cls=mapFormaPagto
        )

        if len(formaPagto) > 0:
            if formaPagto[0].PAGTO_FUTURO == 1:
                await self.inserePagtoFuturo(
                    pedido,
                    itemsPedido,
                    pagamento,
                    conn=conn
                    )

                return True

            await self.inserePagtoCartao(
                pedido,
                itemsPedido,
                pagamento,
                conn=conn
                )

        return True

    async def inserePagtoFuturo(self,
            pedido: any,
            itemsPedido: List[itemPedido],
            pagamento: pedidoPagamento,
            conn=None) -> bool:
        def _exec(sql, params):
            if conn is not None:
                return db.execute_in(conn, sql, params)
            return db.execute(sql, params)

        def _query_all(sql, params):
            if conn is not None:
                return db.query_all_in(conn, sql, params)
            return db.query_all(sql, params)

        planoConta = _query_all(
            'SELECT ID_PLANO FROM tb_plano_conta WHERE ID_PLANO = %s',
            (self.idPlanoPagtoFuturo,)
        )

        if len(planoConta) == 0:
            _exec(
                '''
                INSERT INTO tb_plano_conta (ID_PLANO, DESCRICAO_PLANO, PAI_PLANO, CREDITO_DEBITO)
                VALUES (%s, %s, %s, %s)
                ''',
                (self.idPlanoPagtoFuturo, "RECEBIMENTO FUTURO", "1", 0)
            )

        hoje = datetime.today()

        mes = hoje.month
        ano = hoje.year

        if hoje.day >= 7:
            mes = (hoje + relativedelta(months=1)).month
            ano = (hoje + relativedelta(months=1)).year

        _vencimento = datetime(
            ano,
            mes,
            7,
            hoje.hour,
            hoje.minute,
            0)

        _exec(
            'DELETE FROM tb_financeiro WHERE NUMERO_COMANDA = %s',
            (pagamento.ID_PAGAMENTO,)
        )

        items = [produtoQtde(
            await self.getDescricaoProduto(item.ID_PRODUTO),
            item.QTDE) for item in itemsPedido]

        strItems = ', '.join(
            [f'[{item.DESCRICAO_PRODUTO}, Qtde: {str(item.QTDE)}]' for item in items]
        )

        descricao = ''.join([
                f'Recebimento futuro {pedido.NOME_CLIENTE} - Nr. Pedido {pedido.NUMERO_PEDIDO}',
                f', ITENS: {strItems}'
                ])

        if len(descricao) > 250:
            descricao = descricao[0:250]

        sql = '''
            INSERT INTO tb_financeiro
                (DATA_LANCAMENTO, DATA_VENCIMENTO, DATA_PAGAMENTO, HISTORICO, ID_PLANO,
                 VALOR, VALOR_DESCONTO, VALOR_ACRESCIMO, VALOR_TOTAL, CREDITO_DEBITO,
                 NUMERO_SEQ_NF_ENTRADA, ID_EMPRESA, NUMERO_COMANDA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            datetime.today(), _vencimento, datetime(1901, 1, 1), descricao,
            self.idPlanoPagtoFuturo, pagamento.VALOR_PAGO, 0, 0, pagamento.VALOR_PAGO,
            0, 0, 1, pagamento.ID_PAGAMENTO,
        )

        _exec(sql, params)

        return True

    async def inserePagtoCartao(self,
        pedido: any,
        itemsPedido: List[itemPedido],
        pagamento: pedidoPagamento,
        conn=None) -> bool:
        def _exec(sql, params):
            if conn is not None:
                return db.execute_in(conn, sql, params)
            return db.execute(sql, params)

        def _query_all(sql, params, map_cls=None):
            if conn is not None:
                return db.query_all_in(conn, sql, params, map_cls=map_cls)
            return db.query_all(sql, params, map_cls=map_cls)

        formaPagto = _query_all(
            'SELECT * FROM tb_forma_pagto WHERE DESCRICAO_FORMA = %s',
            (pagamento.FORMA_PAGTO,),
            map_cls=mapFormaPagto
        )

        if len(formaPagto) == 0:
            return True

        recPagamento = formaPagto[0]

        if recPagamento.DIAS_PAGAMENTO is None:
            return True

        if recPagamento.DIAS_PAGAMENTO <= 0:
            return True

        planoConta = _query_all(
            'SELECT ID_PLANO FROM tb_plano_conta WHERE ID_PLANO = %s',
            (self.idPlanoPagtoFuturo,)
        )

        if len(planoConta) == 0:
            _exec(
                '''
                INSERT INTO tb_plano_conta (ID_PLANO, DESCRICAO_PLANO, PAI_PLANO, CREDITO_DEBITO)
                VALUES (%s, %s, %s, %s)
                ''',
                (self.idPlanoPagtoFuturo, "RECEBIMENTO FUTURO", "1", 0)
            )

        hoje = datetime.today()

        mes = hoje.month
        ano = hoje.year

        if hoje.day >= 7:
            mes = (hoje + relativedelta(months=1)).month
            ano = (hoje + relativedelta(months=1)).year

        _vencimento = datetime(
            ano,
            mes,
            7,
            hoje.hour,
            hoje.minute,
            0)

        _exec(
            'DELETE FROM tb_financeiro WHERE NUMERO_COMANDA = %s',
            (pagamento.ID_PAGAMENTO,)
        )

        items = [produtoQtde(**{
            "DESCRICAO_PRODUTO": await self.getDescricaoProduto(item.ID_PRODUTO),
            "QTDE": item.QTDE
        }) for item in itemsPedido]

        strItems = ', '.join(
            [f'[{item.DESCRICAO_PRODUTO}, Qtde: {str(item.QTDE)}]' for item in items]
        )

        descricao = ''.join([
                f'Recebimento futuro {pedido.NOME_CLIENTE} - Nr. Pedido {pedido.NUMERO_PEDIDO}',
                f', ITENS: {strItems}'
                ])

        if len(descricao) > 250:
            descricao = descricao[0:250]

        percentualAbatimento = 0.00

        try:
            percentualAbatimento = float(recPagamento.TAXA_PAGAMENTO)
        except:
            pass

        valorPago = float(pagamento.VALOR_PAGO)

        valorAbatimento = round(valorPago * (percentualAbatimento / 100), 2)

        sql = '''
            INSERT INTO tb_financeiro
                (DATA_LANCAMENTO, DATA_VENCIMENTO, DATA_PAGAMENTO, HISTORICO, ID_PLANO,
                 VALOR, VALOR_DESCONTO, VALOR_ACRESCIMO, VALOR_TOTAL, CREDITO_DEBITO,
                 NUMERO_SEQ_NF_ENTRADA, ID_EMPRESA, NUMERO_COMANDA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            datetime.today(), _vencimento, datetime(1901, 1, 1), descricao,
            self.idPlanoPagtoFuturo, valorPago, valorAbatimento, 0, valorPago - valorAbatimento,
            0, 0, 1, pagamento.ID_PAGAMENTO,
        )

        _exec(sql, params)

        return True

    async def getProduto(self, item: itemIFood, idEmpresa: int):
        rec = None

        codigoIFood = item.externalCode

        if codigoIFood is None:
            codigoIFood = ''

        if len(codigoIFood) > 0:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_IFOOD = %s',
                (codigoIFood,),
                map_cls=mapProduto
            )

            if len(rec) > 0:
                return rec[0]

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s',
            (item.name,),
            map_cls=mapProduto
        )

        if len(rec) > 0:
            return rec[0]

        idTributo = db.query_one('SELECT * FROM tb_tributo')['ID_TRIBUTO']
        idFamilia = db.query_one('SELECT * FROM tb_familia_produto')['ID_FAMILIA']

        sql = '''
            INSERT INTO tb_produto (
                CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, PRECO_BALCAO,
                PRODUTO_ATIVO, ID_TRIBUTO, PRECO_VENDA, ID_FAMILIA, ID_EMPRESA, FOTO_PRODUTO,
                FOTO2_PRODUTO, PRECO_CUSTO, ARQUIVO_FOTO, ARQUIVO2_FOTO, ORDEM_RELEVANCIA, NCM,
                CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE, PRECO_ATACADO,
                PRECO_DELIVERY, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ,
                DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            proximoCodigoProduto(), '', item.name if len(item.name) < 151 else item.name[0: 150], item.unitPrice,
            0, idTributo, item.unitPrice, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, codigoIFood, '', '', 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def getProduto_Grocery(self, item: Item_Grocery, idEmpresa: int):
        rec = None

        if len(item.uniqueId) > 0:
            # Bug pré-existente corrigido: o filtro original usava `or` do Python entre
            # duas expressões SQLAlchemy (nunca funcionava como OR de SQL). Aqui vira
            # OR de SQL de verdade, que é o que o código claramente pretendia fazer.
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_IFOOD = %s OR CODIGO_PRODUTO_PDV = %s',
                (item.ean, item.ean),
                map_cls=mapProduto
            )

            if len(rec) > 0:
                return rec[0]

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s',
            (item.name,),
            map_cls=mapProduto
        )

        if len(rec) > 0:
            return rec[0]

        idTributo = db.query_one('SELECT * FROM tb_tributo')['ID_TRIBUTO']
        idFamilia = db.query_one('SELECT * FROM tb_familia_produto')['ID_FAMILIA']

        sql = '''
            INSERT INTO tb_produto (
                CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, PRECO_BALCAO,
                PRODUTO_ATIVO, ID_TRIBUTO, PRECO_VENDA, ID_FAMILIA, ID_EMPRESA, FOTO_PRODUTO,
                FOTO2_PRODUTO, PRECO_CUSTO, ARQUIVO_FOTO, ARQUIVO2_FOTO, ORDEM_RELEVANCIA, NCM,
                CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE, PRECO_ATACADO,
                PRECO_DELIVERY, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ,
                DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            proximoCodigoProduto(), item.ean, item.name if len(item.name) < 151 else item.name[0: 150],
            item.prices.unitValue.value, 0, idTributo, item.prices.unitValue.value, idFamilia,
            idEmpresa, None, None, 0, '', '', 0, '', '', 0, 0, 0, '', 0, 0, 0,
            item.ean if item.ean is not None else '', '', '', 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def getProdutoZe(self, item: ItemPedidoItem, idEmpresa: int):
        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE CODIGO_ZE = %s',
            (item.CODIGO_ZE,),
            map_cls=mapProduto
        )

        if len(rec) > 0:
            return rec[0]

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s',
            (item.DESCRICAO_PRODUTO,),
            map_cls=mapProduto
        )

        if len(rec) > 0:
            return rec[0]

        idTributo = db.query_one('SELECT * FROM tb_tributo')['ID_TRIBUTO']
        idFamilia = db.query_one('SELECT * FROM tb_familia_produto')['ID_FAMILIA']

        sql = '''
            INSERT INTO tb_produto (
                CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, PRECO_BALCAO,
                PRODUTO_ATIVO, ID_TRIBUTO, PRECO_VENDA, ID_FAMILIA, ID_EMPRESA, FOTO_PRODUTO,
                FOTO2_PRODUTO, PRECO_CUSTO, ARQUIVO_FOTO, ARQUIVO2_FOTO, ORDEM_RELEVANCIA, NCM,
                CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE, PRECO_ATACADO,
                PRECO_DELIVERY, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ,
                DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            proximoCodigoProduto(), '', self.stringMax(item.DESCRICAO_PRODUTO, 150), item.PRECO, self.produtoAtivoZe(), idTributo,
            item.PRECO, idFamilia, idEmpresa, None, None, 0, '', '', 0, '', '', 0, 0, 0, '', 0,
            0, 0, '', '', '', 0, '', '', '', 0, item.CODIGO_ZE, '',
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def buscaCaixaDelivery(self, dataPedido: datetime, empresa: any):
        return buscaCaixaDeliveryAberto(empresa)

    async def gravaNovoCliente(self, order: Order, empresa: any) -> tuple:
        customer = order.customer

        address = None

        try:
            address = order.delivery.deliveryAddress
        except:
            pass

        idEmpresa = empresa.ID_EMPRESA

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.stringMax(empresa.CEP, 9)

        try:
            ENDERECO_CLIENTE = self.stringMax(address.formattedAddress, 200)
            NUMERO_ENDERECO = self.stringMax(address.streetNumber, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.neighborhood, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.postalCode, 9)
        except: 
            pass

        lat = 0.00
        lng = 0.00

        try:
            lat = order.delivery.deliveryAddress.coordinates.latitude
            lng = order.delivery.deliveryAddress.coordinates.longitude
        except:
            pass

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.stringMax(customer.name, 120).upper(), "",
                self.stringMax(customer.phone.number, 20), idEmpresa, ENDERECO_CLIENTE,
                NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE, BAIRRO_CLIENTE,
                MUNICIPIO_CLIENTE, UF_CLIENTE, self.stringMax(customer.documentNumber, 15),
            )

            ID_CLIENTE = db.execute_in(conn, sqlCliente, paramsCliente)

            sqlEndereco = '''
                INSERT INTO tb_endereco_cliente
                    (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                     BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsEndereco = (
                ID_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, idEmpresa, lat, lng,
            )

            ID_ENDERECO = db.execute_in(conn, sqlEndereco, paramsEndereco)

        return (ID_CLIENTE, ID_ENDERECO)

    async def gravaNovoCliente_Grocery(self, order: Order_Grocery, empresa: any) -> tuple:
        customer = order.customer

        address = None

        try:
            address = order.operationMode.delivery.destination
        except:
            pass

        idEmpresa = empresa.ID_EMPRESA

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.stringMax(empresa.CEP, 9)

        try:
            ENDERECO_CLIENTE = self.stringMax(address.streetName, 200)
            NUMERO_ENDERECO = self.stringMax(address.streetNumber, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.district, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.zipCode, 9)
        except: 
            pass

        lat = 0.00
        lng = 0.00

        try:
            lat = order.operationMode.delivery.destination.latitude
            lng = order.operationMode.delivery.destination.longitude
        except:
            pass

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.stringMax(customer.name, 120).upper(), "",
                self.stringMax(customer.phones[0].phone, 20), idEmpresa, ENDERECO_CLIENTE,
                NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE, BAIRRO_CLIENTE,
                MUNICIPIO_CLIENTE, UF_CLIENTE, self.stringMax(customer.document.value, 15),
            )

            ID_CLIENTE = db.execute_in(conn, sqlCliente, paramsCliente)

            sqlEndereco = '''
                INSERT INTO tb_endereco_cliente
                    (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                     BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsEndereco = (
                ID_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, idEmpresa, lat, lng,
            )

            ID_ENDERECO = db.execute_in(conn, sqlEndereco, paramsEndereco)

        return (ID_CLIENTE, ID_ENDERECO)

    async def gravaNovoEndereco(self, ID_CLIENTE, order: Order, empresa: any) -> int:
        address = None

        try:
            address = order.delivery.deliveryAddress
        except:
            pass

        address = order.deliveryAddress

        if address is None and order.delivery is not None:
            address = order.delivery.deliveryAddress

        idEmpresa = empresa.ID_EMPRESA

        lat = 0.00
        lng = 0.00

        try:
            lat = order.delivery.deliveryAddress.coordinates.latitude
            lng = order.delivery.deliveryAddress.coordinates.longitude
        except:
            pass

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.stringMax(empresa.CEP, 9)

        try:
            ENDERECO_CLIENTE = self.stringMax(address.formattedAddress, 200)
            NUMERO_ENDERECO = self.stringMax(address.streetNumber, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.neighborhood, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.postalCode, 9)
        except: 
            pass

        ID_ENDERECO = db.execute(
            '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                ID_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, idEmpresa, lat, lng,
            )
        )

        return ID_ENDERECO

    async def gravaNovoEndereco_Grocery(self, ID_CLIENTE, order: Order_Grocery, empresa: any) -> int:
        address = None


        address = order.operationMode.delivery.destination

        idEmpresa = empresa.ID_EMPRESA

        lat = 0.00
        lng = 0.00

        try:
            lat = address.latitude
            lng = address.longitude
        except:
            pass

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.stringMax(empresa.CEP, 9)

        try:
            ENDERECO_CLIENTE = self.stringMax(address.streetName, 200)
            NUMERO_ENDERECO = self.stringMax(address.streetNumber, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.district, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.zipCode, 9)
        except: 
            pass

        ID_ENDERECO = db.execute(
            '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                ID_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, idEmpresa, lat, lng,
            )
        )

        return ID_ENDERECO

    def separaEnderecoZe(self, texto: str) -> tuple:
        # O Zé manda "Rua X, 123": logradouro antes da vírgula, número depois.
        texto = texto or ''

        if ',' not in texto:
            return (texto.strip(), "SN")

        logradouro, numero = texto.split(',', 1)

        return (logradouro.strip(), numero.strip())

    async def gravaNovoClienteZe(self, order: Pedido, empresa: any) -> tuple:
        idEmpresa = empresa.ID_EMPRESA

        endereco, numero_endereco = self.separaEnderecoZe(order.ENDERECO)

        lat = 0.00
        lng = 0.00

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.stringMax(order.NOME, 120).upper(), "",
                self.stringMax(order.TELEFONE, 20), idEmpresa,
                self.stringMax(endereco, 200), self.stringMax(numero_endereco, 12),
                self.stringMax(order.COMPLEMENTO, 50), self.stringMax(order.BAIRRO, 150),
                self.stringMax(order.CIDADE, 80), self.stringMax(order.ESTADO, 2),
                self.stringMax(order.CPF, 15),
            )

            ID_CLIENTE = db.execute_in(conn, sqlCliente, paramsCliente)

            sqlEndereco = '''
                INSERT INTO tb_endereco_cliente
                    (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                     BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsEndereco = (
                ID_CLIENTE, self.stringMax(endereco, 200), self.stringMax(numero_endereco, 12),
                self.stringMax(order.COMPLEMENTO.upper(), 50), order.CEP,
                self.stringMax(order.BAIRRO, 150), self.stringMax(order.CIDADE, 80),
                order.ESTADO, idEmpresa, lat, lng,
            )

            ID_ENDERECO = db.execute_in(conn, sqlEndereco, paramsEndereco)

        return (ID_CLIENTE, ID_ENDERECO)

    async def gravaNovoEnderecoZe(self, ID_CLIENTE, order: Pedido, empresa: any) -> int:
        idEmpresa = empresa.ID_EMPRESA

        lat = 0.00
        lng = 0.00

        endereco, numero_endereco = self.separaEnderecoZe(order.ENDERECO)

        ID_ENDERECO = db.execute(
            '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                ID_CLIENTE, self.stringMax(endereco.upper(), 200),
                self.stringMax(numero_endereco, 12),
                self.stringMax(order.COMPLEMENTO.upper(), 50), order.CEP,
                self.stringMax(order.BAIRRO, 150), self.stringMax(order.CIDADE, 80),
                order.ESTADO, idEmpresa, lat, lng,
            )
        )

        return ID_ENDERECO

    # -- Reforma Tributária (comunicado iFood, vigência 01/01/2027) ------
    # Subsídio sobre itens/carrinho (CART, ITEM, PROGRESSIVE_DISCOUNT_ITEM)
    # pago pelo iFood ou pela loja = DESCONTO, abatido no cupom fiscal (a
    # NFC-e usa tb_pedido.DESCONTO como vDesc). Fica FORA do desconto:
    #   - target DELIVERY_FEE (subsídio da entrega, de quem for): não entra
    #     no cupom -> abate da TAXA_ENTREGA do pedido (o que o cliente pagou);
    #   - indústria/rede (EXTERNAL, CHAIN): não é desconto do cupom ->
    #     registrado como pagamento de terceiro (INCENTIVO INDUSTRIA/REDE).
    # Patrocinador desconhecido continua como desconto (comportamento antigo).

    def _classificaBeneficios(self, order: Order) -> dict:
        """Benefícios do pedido de restaurante (benefits[].sponsorshipValues,
        valores em reais) separados por tratamento fiscal."""
        r = {'IFOOD': 0.0, 'LOJA': 0.0, 'OUTROS': 0.0, 'TERCEIROS': 0.0, 'ENTREGA': 0.0}

        for b in (order.benefits or []):
            if (b.target or '').upper() == 'DELIVERY_FEE':
                r['ENTREGA'] += float(b.value or 0)
                continue

            for s in (b.sponsorshipValues or []):
                nome = (s.name or '').upper()
                valor = float(s.value or 0)

                if nome == 'IFOOD':
                    r['IFOOD'] += valor
                elif nome == 'MERCHANT':
                    r['LOJA'] += valor
                elif nome in ('EXTERNAL', 'CHAIN'):
                    r['TERCEIROS'] += valor
                else:
                    r['OUTROS'] += valor

        return {k: round(v, 2) for k, v in r.items()}

    def _classificaBeneficios_Grocery(self, order: Order_Grocery) -> dict:
        """Benefícios do pedido multicategoria (benefit.benefits[].
        sponsorships[].liability): OWN = iFood, PARTNER = loja, EXTERNAL/
        CHAIN = indústria/rede. Mesma unidade que o resto do parse usa."""
        r = {'IFOOD': 0.0, 'LOJA': 0.0, 'OUTROS': 0.0, 'TERCEIROS': 0.0, 'ENTREGA': 0.0}

        try:
            beneficios = order.benefit.benefits or []
        except Exception:
            beneficios = []

        for b in beneficios:
            soma = 0.0

            for s in (b.sponsorships or []):
                liab = (s.liability or '').upper()
                valor = float(s.amount.value or 0)
                soma += valor

                if (b.target or '').upper() == 'DELIVERY_FEE':
                    continue

                if liab == 'OWN':
                    r['IFOOD'] += valor
                elif liab == 'PARTNER':
                    r['LOJA'] += valor
                elif liab in ('EXTERNAL', 'CHAIN'):
                    r['TERCEIROS'] += valor
                else:
                    r['OUTROS'] += valor

            if (b.target or '').upper() == 'DELIVERY_FEE':
                r['ENTREGA'] += soma

        return {k: round(v, 2) for k, v in r.items()}

    async def calculaDescontos(self, origem: str, order: Order) -> float:
        descontoOrigem = 0.00

        try:
            sponsorshipValues = [item.sponsorshipValues for item in order.benefits]

            descontoOrigem =  [item.value for item in sponsorshipValues if item.name == origem]
        except:
            pass

        return round(descontoOrigem, 2)

    async def calculaDescontos_Grocery(self, origem: str, order: Order_Grocery) -> float:
        descontoOrigem = 0.00

        try:
            for item in order.benefit.benefits:
                descontoOrigem = sum(
                    [item1.amount.value for item1 in item.sponsorships if item1.liability == origem]
                )
        except:
            pass

        return round(descontoOrigem, 2)

    async def trataDataHoraIFood(self, date_string: str) -> str:
        
        retorno = datetime.strftime(
            datetime.now(),
            '%d/%m/%Y %H:%M'
        )

        return retorno

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1
        
        return str1[0: max]
    
    def toFloat(self, str1) -> float:
        # Valores do Zé chegam como texto ("R$ 25.90", "1.310.54",
        # "1.310,54"...). Acima de mil vem separador de milhar, e o float()
        # quebrava com "1.310.54". O último separador seguido de 1-2 dígitos
        # é o decimal; os demais são milhar e saem.
        s = ''.join(i for i in str(str1) if i.isdigit() or i in '.,')

        if len(s) == 0:
            return 0.0

        pos = max(s.rfind('.'), s.rfind(','))

        # Milhar sempre tem 3 dígitos; com 1-2 ou 4+ dígitos depois do último
        # separador ele é o decimal. O robô às vezes manda float sem arredondar
        # ("7.970000000000001" na CAIXINHA) e virava 7970000000000001,
        # estourando o decimal(12,2) de tb_pedido.ADICIONAL.
        casas = len(s) - pos - 1

        if pos >= 0 and (1 <= casas <= 2 or casas >= 4):
            inteiro = s[:pos].replace('.', '').replace(',', '')
            return round(float(f'{inteiro or 0}.{s[pos + 1:]}'), 2)

        return float(s.replace('.', '').replace(',', ''))

    def statusPedidoInicialZe(self) -> int:
        """/parseZe não recebe as prefs do robô (diferente do
        /integrarPedidoIFood), então lê FATURAMENTO_AUTOMATICO direto de
        cfg/prefs.json pra decidir se o pedido do Zé entra faturado (3)
        ou aguardando aceite (8)."""
        try:
            with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
                data = json.loads(fi.read())

            if data.get('FATURAMENTO_AUTOMATICO', False):
                return 3
        except Exception:
            pass

        return 8

    def produtoAtivoZe(self) -> int:
        """Valor de PRODUTO_ATIVO pro produto que o /parseZe cadastra
        automaticamente: 0 se ITEM_ZE_INATIVO = true no cfg/prefs.json,
        1 (default) caso contrário ou se não der pra ler o arquivo."""
        try:
            with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
                data = json.loads(fi.read())

            if data.get('ITEM_ZE_INATIVO', False):
                return 0
        except Exception:
            pass

        return 1

    async def generate_json_log_IFood(self, order: dict):
        try:
            cwd = os.getcwd()

            displayId = ''
            
            try:
                displayId = order['displayId']
            except:
                displayId = order['shortCode']

            logFile = os.path.normpath(
                f'{cwd}/IFood/json/orderIFood_{displayId}.json'
            )

            content = json.dumps(order, default=pydantic_encoder) 

            with open(logFile, 'w', encoding='utf-8') as fi:
                fi.write(content)
        except: 
            pass

    async def generate_json_log_IFood_Grocery(self, order: dict):
        try:
            cwd = os.getcwd()

            logFile = os.path.normpath(
                f'{cwd}/IFood/json/orderIFood_Grocery{order["shortCode"]}.json'
            )

            content = json.dumps(order, default=pydantic_encoder) 

            with open(logFile, 'w', encoding='utf-8') as fi:
                fi.write(content)
        except: 
            pass

    async def generate_json_log_IFood_Error(self, data: dict):
        try:
            cwd = os.getcwd()

            d1 = datetime.strftime(
                datetime.now(),
                '%d_%m-%Y+%H_%M'
            )

            logFile = os.path.normpath(
                f'{cwd}/IFood/json/Error_{d1}.json'
            )

            content = json.dumps(data, default=pydantic_encoder) 

            with open(logFile, 'w', encoding='utf-8') as fi:
                fi.write(content)
        except: 
            pass

    async def trataFormaPagtoZe(self, formaPagto: str) -> str:

        if 'ONLINE' in formaPagto.upper() and 'PIX' in formaPagto.upper():
            formaPagto = 'PIX-ONLINE'

        elif 'ONLINE' in formaPagto.upper():
            # Qualquer pagamento online (Nubank, cartão de crédito/débito
            # pago no app do Zé...) -- antes só Nubank era reconhecido aqui
            # e "cartão de crédito online" caía em CREDITO logo abaixo, que
            # o agrupamento (tb_agrupamento_forma_pagto) transformava em
            # CARTAO, como se fosse cobrado na entrega.
            formaPagto = "ONLINE"

        elif 'DÉBITO' in formaPagto.upper():
            formaPagto = "DEBITO"

        elif 'DEBITO' in formaPagto.upper():
            formaPagto = "DEBITO"

        elif 'CRÉDITO' in formaPagto.upper():
            formaPagto = "CREDITO"

        elif 'CREDITO' in formaPagto.upper():
            formaPagto = "CREDITO"

        elif 'CARD' in formaPagto.upper():
            formaPagto = "DEBITO"
        
        elif 'MONEY' in formaPagto.upper():
            formaPagto = "DINHEIRO"

        return formaPagto

    def ehDinheiroZe(self, formaPagto: str) -> bool:
        forma = formaPagto.upper()
        return 'DINHEIRO' in forma or 'MONEY' in forma

    async def parseZeDelivery(self, PedidoZe: pedidoZe) -> bool:
        order = PedidoZe.pedido

        existente = await self.getPedidoZe(order.NUMERO_PEDIDO_ZE)

        if existente is not None:
            # Pedido já importado: aproveita o reenvio do robô pra completar
            # o pagamento se ele tiver ficado de fora numa gravação anterior.
            await self.reparaPagamentoZe(existente['NUMERO_PEDIDO'], order)
            return True

        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        PRODUTOS = self.toFloat(order.TOTAL_PRODUTOS)
        DESCONTO = self.toFloat(order.DESCONTO)
        TAXA_ENTREGA = self.toFloat(order.TAXA_ENTREGA)
        CAIXINHA = self.toFloat(order.CAIXINHA)
        TROCO = self.toFloat(order.TROCO)
        TOTAL = self.toFloat(order.TOTAL)

        if len(order.FORMA_PAGTO) > 30:
            order.FORMA_PAGTO = order.FORMA_PAGTO[0:30]

        formaPagto = await self.trataFormaPagtoZe(order.FORMA_PAGTO)

        # O Zé manda em TROCO o "troco para" (valor que o cliente entrega).
        # Grava em tb_pedido.TROCO só o troco devolvido, e só p/ dinheiro.
        TROCO = TROCO - TOTAL if TROCO > TOTAL and self.ehDinheiroZe(formaPagto) else 0

        dHora =  order.DATA_HORA
        dEntrega = dHora

        idCaixa = await self.buscaCaixaDelivery(date.today(), empresa)

        COMENTARIOS = order.COMENTARIOS

        clienteEndereco = None

        if len(order.CPF) > 0:
            cliente = db.query_one(
                'SELECT * FROM tb_cliente WHERE CPF = %s',
                (order.CPF,),
                map_cls=mapCliente
            )

            if cliente is not None:
                idCliente = cliente.ID_CLIENTE
            else:
                clienteEndereco = await self.gravaNovoClienteZe(
                    order,
                    empresa
                )

                idCliente = clienteEndereco[0]

            # Busca pelo logradouro + número, não pelo CEP: o Zé costuma mandar
            # CEP vazio e vários endereços do cliente também estão sem CEP, aí
            # o primeiro endereço qualquer era usado no pedido.
            logradouro, numero = self.separaEnderecoZe(order.ENDERECO)

            endereco = db.query_all(
                '''
                SELECT * FROM tb_endereco_cliente
                WHERE ID_CLIENTE = %s
                  AND UPPER(TRIM(ENDERECO)) = %s
                  AND UPPER(TRIM(NUMERO_ENDERECO)) = %s
                ORDER BY ID_ENDERECO DESC
                ''',
                (idCliente, self.stringMax(logradouro.upper(), 200), self.stringMax(numero.upper(), 12)),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)

            elif len(endereco) == 0:
                idEndereco = await self.gravaNovoEnderecoZe(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoClienteZe(order, empresa)

        origem = 'Zé delivery'

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        if 'online' in order.FORMA_PAGTO.lower():
            COMENTARIOS = COMENTARIOS.replace(receber, " | PAGO, NAO COBRAR DO CLIENTE")

        lat = 0.00
        lng = 0.00

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dHora,
            DATA_HORA_AGENDA=dEntrega,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=clienteEndereco[0],
            ID_ENDERECO=clienteEndereco[1],
            CPF=self.stringMax(order.CPF, 15),
            IE='',
            NOME_CLIENTE=self.stringMax(order.NOME, 120),
            ENDERECO_CLIENTE=self.stringMax(order.ENDERECO, 200),
            BAIRRO_CLIENTE=self.stringMax(order.BAIRRO, 150),
            TELEFONE_CLIENTE=order.TELEFONE,
            LATITUDE=lat,
            LONGITUDE=lng,
            ORIGEM=origem,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=self.statusPedidoInicialZe(),
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL=f'% geral',
            TOTAL_PRODUTOS=PRODUTOS,
            TROCO=TROCO,
            DESCONTO=DESCONTO,
            ADICIONAL=CAIXINHA,
            TAXA_ENTREGA=TAXA_ENTREGA,
            TOTAL_PEDIDO=TOTAL,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=COMENTARIOS,
            NUMERO_PEDIDO_ZE_DELIVERY=int(order.NUMERO_PEDIDO_ZE),
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=0,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=0,
            INTERNAL_KEY_WABIZ='',
            ORDER_NUMBER_RAPPI=0,
            REQUEST_ID_FATTORINO='',
            INTERNAL_KEY_ZION='',
            MOTIVO_CANCELAMENTO='',
            COMENTARIOS_AVALIACAO='',
            NOTA_AVALIACAO=0,
            ORDEM_ROTEIRO=0,
            TEMPO_ATENDIMENTO_ROBO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            TEMPO_ENTREGA_PEDIDO=datetime.strftime(datetime(1901, 1, 1, 0, 0, 0), '%d/%m/%Y %H:%M'),
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0
        )

        items = [] 

        for item in PedidoZe.itemPedido:

            rec = await self.getProdutoZe(
                item, 
                empresa.ID_EMPRESA
                )

            unitPrice = item.PRECO

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.CODIGO_ZE,
                    QTDE=item.QTDE,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=item.QTDE * unitPrice,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO = 0,
                NUMERO_PEDIDO = 0,
                DATA_HORA = dHora,
                FORMA_PAGTO = formaPagto,
                # Valor entregue pelo cliente: o caixa faz VALOR_PAGO - TROCO.
                VALOR_PAGO = round(pedido.TOTAL_PEDIDO + pedido.TROCO, 2),
                ORIGEM = origem,
                ID_CAIXA = idCaixa,
                ID_PAGAMENTO_LOCAL = 0,
                ID_TERMINAL = 0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=''
            )]

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1 if empresa.SEM_IMPRESSAO_PEDIDO == '0' else 0,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0 if empresa.MAQUINA_IMPRESSAO is None else int(empresa.MAQUINA_IMPRESSAO),
            NUMERO_VIAS=1 if empresa.VIAS_IMPRESSAO is None else int(empresa.VIAS_IMPRESSAO)
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        numeroPedido = await self.gravaPedido(orderZion)

        # Enfileira pro botImpressao (views/filaComanda.listFilaComandaZe),
        # que remove a linha via /confirmaImpressaoFilaComanda depois de imprimir.
        db.execute(
            'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
            (numeroPedido, 0)
        )

        return True

    async def reparaPagamentoZe(self, numeroPedido: int, order):
        """Grava o pagamento de um pedido do Zé que já está em tb_pedido mas
        sem linha em tb_pedido_pagamento, com os dados do próprio pedido
        gravado (data, caixa, total) e a forma de pagamento do reenvio."""
        pedido = db.query_one(
            'SELECT DATA_HORA, ID_CAIXA, TOTAL_PEDIDO, TROCO, ORIGEM FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,)
        )

        if pedido is None:
            return

        total = float(pedido['TOTAL_PEDIDO'] or 0)
        troco = float(pedido['TROCO'] or 0)

        pagamento = pedidoPagamento(
            ID_PAGAMENTO=0,
            NUMERO_PEDIDO=numeroPedido,
            DATA_HORA=datetime.strftime(pedido['DATA_HORA'], '%d/%m/%Y %H:%M'),
            FORMA_PAGTO=await self.trataFormaPagtoZe(order.FORMA_PAGTO[0:30]),
            VALOR_PAGO=round(total + troco, 2),
            ORIGEM=pedido['ORIGEM'],
            ID_CAIXA=pedido['ID_CAIXA'],
            ID_PAGAMENTO_LOCAL=0,
            ID_TERMINAL=0,
            CODIGO_NSU='',
            VALOR_PAGO_STONE=0,
            DATA_AUTORIZACAO='',
            BANDEIRA=''
        )

        await aplicaAgrupamentoFormaPagto([pagamento])

        await self.garantePagamentoPedido(numeroPedido, [pagamento])

    async def getPedidoZe(self, numeroPedidoZe: str):
        """Busca o pedido local (tb_pedido) pelo numero do pedido do Ze
        Delivery. Usado pelo robo (botLe.py/botZe.py) para saber se um
        pedido ja foi importado e para resolver o NUMERO_PEDIDO local antes
        de finalizar/cancelar. Retorna None se nao encontrado."""
        return db.query_one(
            '''
            SELECT NUMERO_PEDIDO, STATUS_PEDIDO, NOME_CLIENTE
            FROM tb_pedido
            WHERE NUMERO_PEDIDO_ZE_DELIVERY = %s AND ORIGEM = %s
            ''',
            (int(numeroPedidoZe), 'Zé delivery')
        )

    async def checkOrderExistsZe(self, numeroPedidoZe: str) -> bool:
        return await self.getPedidoZe(numeroPedidoZe) is not None

    async def getPedidoZeComCliente(self, numeroPedidoZe: str):
        """Igual a getPedidoZe, mas tambem traz ID_CLIENTE e o telefone
        atualmente gravado no pedido - usado por
        telefonePedidoZeJaExtraido/atualizaTelefonePedidoZe (robo
        botTelefone.py). Retorna None se o pedido ainda nao foi importado."""
        return db.query_one(
            '''
            SELECT NUMERO_PEDIDO, ID_CLIENTE, TELEFONE_CLIENTE
            FROM tb_pedido
            WHERE NUMERO_PEDIDO_ZE_DELIVERY = %s AND ORIGEM = %s
            ''',
            (int(numeroPedidoZe), 'Zé delivery')
        )

    async def telefonePedidoZeJaExtraido(self, numeroPedidoZe: str) -> bool:
        """True se o pedido ja existe e ja tem um telefone gravado (ou
        seja, o robo botTelefone.py ja passou por ele com sucesso)."""
        rec = await self.getPedidoZeComCliente(numeroPedidoZe)
        return rec is not None and len(rec['TELEFONE_CLIENTE'] or '') > 0

    async def atualizaTelefonePedidoZe(self, numeroPedidoZe: str, telefone: str):
        """Grava o telefone extraido pelo robo botTelefone.py em
        tb_pedido.TELEFONE_CLIENTE (sempre vazio hoje em pedidos do Ze,
        ver parseZeDelivery) e, se o cliente ainda nao tiver telefone
        cadastrado, tambem em tb_cliente.TELEFONE_CLIENTE - sem sobrescrever
        um telefone que o cliente ja tenha de outro canal."""
        rec = await self.getPedidoZeComCliente(numeroPedidoZe)

        if rec is None:
            raise Exception(f'Pedido Ze Delivery {numeroPedidoZe} nao encontrado')

        db.execute(
            'UPDATE tb_pedido SET TELEFONE_CLIENTE = %s WHERE NUMERO_PEDIDO = %s',
            (telefone, rec['NUMERO_PEDIDO'])
        )

        if rec['ID_CLIENTE'] and len(rec['TELEFONE_CLIENTE'] or '') == 0:
            cliente = db.query_one(
                'SELECT TELEFONE_CLIENTE FROM tb_cliente WHERE ID_CLIENTE = %s',
                (rec['ID_CLIENTE'],)
            )

            if cliente is not None and len(cliente['TELEFONE_CLIENTE'] or '') == 0:
                db.execute(
                    'UPDATE tb_cliente SET TELEFONE_CLIENTE = %s WHERE ID_CLIENTE = %s',
                    (telefone, rec['ID_CLIENTE'])
                )

    async def finalizaPedidoZe(self, numeroPedidoZe: str):
        """Marca como entregue (STATUS_PEDIDO=3, 'Finalizado') o pedido do
        Ze Delivery identificado por numeroPedidoZe, reaproveitando
        pedidoDelivery.finalizaPedido (mesma rotina usada pela tela do PDV -
        idempotente e com toda a baixa de estoque/financeiro ja tratada)."""
        rec = await self.getPedidoZe(numeroPedidoZe)

        if rec is None:
            raise Exception(f'Pedido Ze Delivery {numeroPedidoZe} nao encontrado')

        # Import tardio: views.pedido -> NNFoods.views.integracao ->
        # IFood.views.integracao fecha um ciclo se importado no topo do arquivo.
        from views.pedido import pedidoDelivery

        await pedidoDelivery().finalizaPedido(
            pedidoCliente(NUMERO_PEDIDO=rec['NUMERO_PEDIDO'], NOME_CLIENTE=rec['NOME_CLIENTE'])
        )

    async def cancelaPedidoZe(self, numeroPedidoZe: str):
        """Cancela (STATUS_PEDIDO=5) o pedido do Ze Delivery identificado por
        numeroPedidoZe, reaproveitando pedidoDelivery.cancelaPedido (mesma
        rotina usada pela tela do PDV)."""
        rec = await self.getPedidoZe(numeroPedidoZe)

        if rec is None:
            raise Exception(f'Pedido Ze Delivery {numeroPedidoZe} nao encontrado')

        # Import tardio: mesmo motivo de finalizaPedidoZe (evita ciclo de import).
        from views.pedido import pedidoDelivery

        await pedidoDelivery().cancelaPedido(
            filtroPedido(FILTRO=str(rec['NUMERO_PEDIDO']), ORIGEM='Zé delivery', STATUS=[])
        )

    async def getDadosZe(self) -> dadosZe:
        query = db.query_all('SELECT EMAIL_LOGIN_ZE, SENHA_LOGIN_ZE FROM tb_empresa')

        rec = list(
            filter(lambda e: len(e['EMAIL_LOGIN_ZE']) > 0, query)
        )[0]

        return dadosZe(
            EMAIL_LOGIN_ZE=rec['EMAIL_LOGIN_ZE'],
            SENHA_LOGIN_ZE=rec['SENHA_LOGIN_ZE']
        )

    def listaPedidos(self, filtro: filtroPedidoDelivery) -> List[listaDePedido]:
        soNumeros = self.qBase.onlyNumbers(filtro.FILTRO)

        retorno = []

        if len(filtro.FILTRO) == len(soNumeros) and len(soNumeros) > 0:
            retorno = asyncio.run(self.getByNumeroPedido(filtro))

            if len(retorno) == 0 and filtro.ORIGEM == 'Zé delivery':
                retorno = asyncio.run(self.getByNumeroZe(filtro))

            if len(retorno) == 0 and filtro.ORIGEM == 'IFood':
                retorno = asyncio.run(self.getByNumeroIFood(filtro))

            return retorno

        retorno = self.getByDataHora(filtro)

        return retorno

    async def getByNumeroPedido(self, filtro: filtroPedidoDelivery) -> List[listaDePedido]:
        sql = '''
            SELECT p.NUMERO_PEDIDO, p.NUMERO_PEDIDO_ZE_DELIVERY, p.DATA_HORA, p.STATUS_PEDIDO,
                   p.NOME_CLIENTE, p.TOTAL_PEDIDO, p.TAXA_ENTREGA, p.ORIGEM, p.ID_CLIENTE,
                   p.NUMERO_PEDIDO_IFOOD, p.ENDERECO_CLIENTE, p.BAIRRO_CLIENTE, p.TELEFONE_CLIENTE, p.ID_CAIXA,
                   p.ID_TRANSPORTE, t.NOME_TRANSPORTE,
                   COALESCE(pg.FORMA_PAGTO, 'SEM PAGAMENTO') AS FORMA_PAGTO,
                   COALESCE(pg.VALOR_PAGO, 0) AS VALOR_PAGO, p.NUMERO_PEDIDO_DELIVERY
            FROM tb_pedido p
            LEFT JOIN tb_pedido_pagamento pg ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            LEFT JOIN tb_transporte t ON t.ID_TRANSPORTE = p.ID_TRANSPORTE
            WHERE p.NUMERO_PEDIDO = %s
        '''

        query = db.query_all(sql, (filtro.FILTRO,))

        retorno = await self.retornoQueryPedidos(query)

        return retorno

    async def getByNumeroZe(self, filtro: filtroPedidoDelivery) -> List[listaDePedido]:
        sql = '''
            SELECT p.NUMERO_PEDIDO, p.NUMERO_PEDIDO_ZE_DELIVERY, p.DATA_HORA, p.STATUS_PEDIDO,
                   p.NOME_CLIENTE, p.TOTAL_PEDIDO, p.TAXA_ENTREGA, p.ORIGEM, p.ID_CLIENTE,
                   p.NUMERO_PEDIDO_IFOOD, p.ENDERECO_CLIENTE, p.BAIRRO_CLIENTE, p.TELEFONE_CLIENTE, p.ID_CAIXA,
                   p.ID_TRANSPORTE, t.NOME_TRANSPORTE,
                   COALESCE(pg.FORMA_PAGTO, 'SEM PAGAMENTO') AS FORMA_PAGTO,
                   COALESCE(pg.VALOR_PAGO, 0) AS VALOR_PAGO, p.NUMERO_PEDIDO_DELIVERY
            FROM tb_pedido p
            LEFT JOIN tb_pedido_pagamento pg ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            LEFT JOIN tb_transporte t ON t.ID_TRANSPORTE = p.ID_TRANSPORTE
            WHERE p.NUMERO_PEDIDO_ZE_DELIVERY = %s AND p.ORIGEM = %s
        '''

        query = db.query_all(sql, (filtro.FILTRO, filtro.ORIGEM))

        retorno = await self.retornoQueryPedidos(query)

        return retorno

    async def getByNumeroIFood(self, filtro: filtroPedidoDelivery) -> List[listaDePedido]:
        sql = '''
            SELECT p.NUMERO_PEDIDO, p.NUMERO_PEDIDO_ZE_DELIVERY, p.DATA_HORA, p.STATUS_PEDIDO,
                   p.NOME_CLIENTE, p.TOTAL_PEDIDO, p.TAXA_ENTREGA, p.ORIGEM, p.ID_CLIENTE,
                   p.NUMERO_PEDIDO_IFOOD, p.ENDERECO_CLIENTE, p.BAIRRO_CLIENTE, p.TELEFONE_CLIENTE, p.ID_CAIXA,
                   p.ID_TRANSPORTE, t.NOME_TRANSPORTE,
                   COALESCE(pg.FORMA_PAGTO, 'SEM PAGAMENTO') AS FORMA_PAGTO,
                   COALESCE(pg.VALOR_PAGO, 0) AS VALOR_PAGO, p.NUMERO_PEDIDO_DELIVERY
            FROM tb_pedido p
            LEFT JOIN tb_pedido_pagamento pg ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            LEFT JOIN tb_transporte t ON t.ID_TRANSPORTE = p.ID_TRANSPORTE
            WHERE p.NUMERO_PEDIDO_IFOOD = %s AND p.ORIGEM = %s
        '''

        query = db.query_all(sql, (filtro.FILTRO, filtro.ORIGEM))

        retorno = await self.retornoQueryPedidos(query)

        return retorno

    def getByDataHora(self, filtro: filtroPedidoDelivery) -> List[listaDePedido]:
        d1 = datetime.today() + timedelta(days=-1)
        d2 = datetime.today() + timedelta(days=1)

        try:
            d1 = datetime.strptime(
                filtro.PERIODO_INICIAL,
                '%d/%m/%Y'
            )

            d2 = datetime.strptime(
                filtro.PERIODO_FINAL,
                '%d/%m/%Y'
            )

            d2 = d2 + timedelta(days=1)
        except:
            pass

        # Filtra pelas colunas de tb_pedido (não de tb_pedido_pagamento): o
        # LEFT JOIN traz também pedido sem pagamento, listado como
        # "SEM PAGAMENTO" com valor 0 pra chamar a atenção do usuário.
        where = ['p.DATA_HORA >= %s', 'p.DATA_HORA < %s']
        params = [d1, d2]

        if len(filtro.FILTRO) > 0:
            where.append('p.NOME_CLIENTE LIKE %s')
            params.append(f'%{filtro.FILTRO}%')

        if filtro.ORIGEM != 'Todos':
            where.append('p.ORIGEM = %s')
            params.append(filtro.ORIGEM)

        if 0 not in filtro.STATUS:
            placeholders = ', '.join(['%s'] * len(filtro.STATUS))
            where.append(f'p.STATUS_PEDIDO IN ({placeholders})')
            params.extend(filtro.STATUS)

        origem_placeholders = ', '.join(['%s'] * len(self.origens))
        where.append(f'p.ORIGEM IN ({origem_placeholders})')
        params.extend(self.origens)

        sql = f'''
            SELECT p.NUMERO_PEDIDO, p.NUMERO_PEDIDO_ZE_DELIVERY, p.DATA_HORA, p.STATUS_PEDIDO,
                   p.NOME_CLIENTE, p.TOTAL_PEDIDO, p.TAXA_ENTREGA, p.ORIGEM, p.ID_CLIENTE,
                   p.NUMERO_PEDIDO_IFOOD, p.ENDERECO_CLIENTE, p.BAIRRO_CLIENTE, p.TELEFONE_CLIENTE, p.ID_CAIXA,
                   p.ID_TRANSPORTE, t.NOME_TRANSPORTE,
                   COALESCE(pg.FORMA_PAGTO, 'SEM PAGAMENTO') AS FORMA_PAGTO,
                   COALESCE(pg.VALOR_PAGO, 0) AS VALOR_PAGO, p.NUMERO_PEDIDO_DELIVERY
            FROM tb_pedido p
            LEFT JOIN tb_pedido_pagamento pg ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            LEFT JOIN tb_transporte t ON t.ID_TRANSPORTE = p.ID_TRANSPORTE
            WHERE {' AND '.join(where)}
            ORDER BY p.DATA_HORA DESC
        '''

        query = db.query_all(sql, tuple(params))

        retorno = asyncio.run(self.retornoQueryPedidos(query))

        return retorno

    async def getStatusNFe(self, NUMERO_PEDIDO: int) -> int:
        query = db.query_all(
            'SELECT ID_PEDIDO_NFE FROM tb_pedido_nfe WHERE NUMERO_PEDIDO = %s AND PROCESSADO = %s',
            (NUMERO_PEDIDO, 10)
        )

        return 10 if any(query) else 0

    async def getStatusNFeEmLote(self, numerosPedido: List[int]) -> set:
        # Substitui N idas ao banco (uma por pedido, via getStatusNFe) por
        # uma única consulta -- era o maior gargalo de listaPedidos quando
        # o período tinha muitos pedidos (cada um disparava seu próprio
        # round-trip ao MySQL, sequencial).
        if not numerosPedido:
            return set()

        placeholders = ', '.join(['%s'] * len(numerosPedido))

        rows = db.query_all(
            f'SELECT DISTINCT NUMERO_PEDIDO FROM tb_pedido_nfe WHERE NUMERO_PEDIDO IN ({placeholders}) AND PROCESSADO = %s',
            tuple(numerosPedido) + (10,)
        )

        return {row['NUMERO_PEDIDO'] for row in rows}

    async def retornoQueryPedidos(self, query) -> List[listaDePedido]:
        empresa = db.query_all('SELECT * FROM tb_empresa', map_cls=mapEmpresa)[0]

        # Agrupa por NUMERO_PEDIDO em vez de escanear `query` (ou o
        # `retorno` já montado) inteiro a cada item -- o LEFT JOIN com
        # tb_pedido_pagamento devolve uma linha por forma de pagamento do
        # pedido, então um pedido com mais de uma forma vinha duplicado em
        # `query`, e tanto a deduplicação quanto o cálculo de PAGAMENTOS
        # reprocessavam `query` inteiro pra cada pedido (O(n²) em Python,
        # fora as N idas ao banco do getStatusNFe por item).
        porPedido = {}

        for item in query:
            porPedido.setdefault(item['NUMERO_PEDIDO'], []).append(item)

        statusNFe = await self.getStatusNFeEmLote(list(porPedido.keys()))

        retorno = []

        for numeroPedido, linhas in porPedido.items():
            item = linhas[0]

            retorno.append(
                listaDePedido(
                    NUMERO_PEDIDO=item['NUMERO_PEDIDO'],
                    NUMERO_PEDIDO_IFOOD=item['NUMERO_PEDIDO_IFOOD'],
                    NUMERO_PEDIDO_ZE=0 if item['NUMERO_PEDIDO_ZE_DELIVERY'] is None else item['NUMERO_PEDIDO_ZE_DELIVERY'],
                    DATA_HORA=datetime.strftime(item['DATA_HORA'], '%d/%m/%Y %H:%M'),
                    ORIGEM='' if item['ORIGEM'] is None else item['ORIGEM'],
                    STATUS_PEDIDO=Config.getStatus(item),
                    NOME_CLIENTE=item['NOME_CLIENTE'],
                    TRANSPORTE=item['NOME_TRANSPORTE'] or '',
                    TOTAL_PEDIDO=0.00 if item['TOTAL_PEDIDO'] is None else float(item['TOTAL_PEDIDO']),
                    TAXA_ENTREGA=0.00 if item['TAXA_ENTREGA'] is None else float(item['TAXA_ENTREGA']),
                    PAGAMENTOS='\n'.join(
                        f"{linha['FORMA_PAGTO']}: {self.qBase.currency(linha['VALOR_PAGO'])}"
                        for linha in linhas
                    ),
                    ENDERECO=item['ENDERECO_CLIENTE'] or empresa.ENDERECO,
                    BAIRRO=item['BAIRRO_CLIENTE'] or '',
                    TELEFONE=item['TELEFONE_CLIENTE'] or empresa.TELEFONE,
                    ITEMS='',
                    ID_CAIXA=item['ID_CAIXA'],
                    ID_TRANSPORTE=item['ID_TRANSPORTE'] or 0,
                    NUMERO_PEDIDO_DELIVERY=item['NUMERO_PEDIDO_DELIVERY'],
                    ORDEM=item['DATA_HORA'],
                    STATUS_NFE=10 if numeroPedido in statusNFe else 0
                ))

        return sorted(retorno, key=lambda e: e.ORDEM, reverse=True)

    async def get_Pagamentos_Do_Pedido(self, NUMERO_PEDIDO: int) -> str:
        q = db.query_all(
            'SELECT FORMA_PAGTO, VALOR_PAGO FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (NUMERO_PEDIDO,)
        )

        retorno = '\n'.join([
            f"{item['FORMA_PAGTO']}: {self.qBase.currency(item['VALOR_PAGO'])}"
            for item in q
        ])

        return retorno

    async def get_Itens_do_Pedido(self, NUMERO_PEDIDO: int) -> str:
        sql = '''
            SELECT ip.ID_PRODUTO, p.DESCRICAO_PRODUTO, ip.QTDE
            FROM tb_item_pedido ip
            INNER JOIN tb_produto p ON ip.ID_PRODUTO = p.ID_PRODUTO
            WHERE ip.NUMERO_PEDIDO = %s
        '''

        query = db.query_all(sql, (NUMERO_PEDIDO,))

        def line(item):
            descricao = f"{item['DESCRICAO_PRODUTO'][0: 20]}..." if len(item['DESCRICAO_PRODUTO']) > 20 else item['DESCRICAO_PRODUTO']

            return f"{descricao}, Qtde.: {int(item['QTDE'])}"

        retorno = '|'.join(
            [line(item) for item in query]
        )

        return retorno

    async def testZe(self):
        content = ''

        with open('c:/Projetos/ZionPDVLocal/Zion_Delivery/ZeDelivery/json/pedidoZe_721084566.json', 'r') as fi:
            content = fi.read()

        json1 = json.loads(content)

        order = from_dict(pedidoZe, json1)

        await self.parseZeDelivery(order)

    async def testIFood(self):
        cwd = os.getcwd()

        logFile = os.path.normpath(
            f'{cwd}/IFood/json/orderIFood_5697.json'
        )

        content  = ''

        with open(logFile, 'r', encoding='utf-8') as fi:
            content = fi.read()

        json1 = json.loads(content)

        obj = from_dict(Order, json1) 

        await self.parseIFood(obj)

    async def initControls(self):

        self.token = self.xEmpresa.TOKEN

        try:
            self.empresaIFood = db.query_one(
                'SELECT * FROM tb_empresa WHERE ID_EMPRESA = %s',
                (self.xEmpresa.ID_EMPRESA,),
                map_cls=mapEmpresa
            )
        except:
            pass
