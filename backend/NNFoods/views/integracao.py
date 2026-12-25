
from datetime import date, datetime, timedelta
import json
import os
from typing import List

import requests

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.produto import proximoCodigoProduto
from base.qBase import qBase

from base.mapTable import (
    mapToken99, mapEmpresa, mapTransporte, mapCliente, mapEnderecoCliente,
    mapProduto, mapFila99,
)

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from IFood.views.integracao import integracao as integracaoIFood

from NNFoods.models.authResponse import dataAuthentication
from NNFoods.models.authResponse import authResponse
from NNFoods.models.credentials import credentials
from NNFoods.models.formasDePagamento import formasDePagamento
from NNFoods.models.order import OrderInfo
from NNFoods.models.order import Price
from NNFoods.models.order import ReceiveAddress
from NNFoods.models.order import Shop
from NNFoods.models.order import SubItem
from NNFoods.models.order import PromotionDetail
from NNFoods.models.order import ShopperInfo
from NNFoods.models.order import OrderItem
from NNFoods.models.refreshToken import genericResponse

class integracao:

    def __init__(self, token: str = None):
        self.urlBase = 'https://openapi.99food.com/'
        self.filePrefs = 'NNFoods/cfg/prefs.json'

        creds = self.readCredentials()

        self.app_id = creds.APP_ID
        self.app_secret = creds.APP_SECRET

        self.app_shop_id = creds.APP_SHOP_ID
        self.token = token

        self.store_id = creds.STORE_ID

        self.fileRefreshedToken = 'NNFoods/token/token_nnfoods.json'
        self.util = qBase()

    def readCredentials(self) -> credentials:
        result = credentials(
            APP_ID='',
            APP_SECRET='',
            APP_SHOP_ID='',
            STORE_ID='',
            IMPRESSAO=False
        )

        try:
            with open(self.filePrefs, 'r', encoding='utf-8') as fi:
                data = json.loads(fi.read())

            result = credentials(
                APP_ID=data['APP_ID'],
                APP_SECRET=data['APP_SECRET'],
                APP_SHOP_ID=data['APP_SHOP_ID'],
                STORE_ID=data['STORE_ID'],
                IMPRESSAO=data.get('IMPRESSAO', False)
            )
        except Exception as ex:
            print(ex.args)

        return result

    async def getAuthentication(self) -> authResponse | dict:

        url = f"{self.urlBase}v1/auth/authtoken/get"

        payload = {
            "app_id": self.app_id,
            "app_secret": self.app_secret,
            "app_shop_id": self.app_shop_id
        }

        headers = {"Content-Type": "application/json"}

        response = requests.post(
            url=url, 
            data=json.dumps(payload), 
            headers=headers
        )

        data = response.json()

        result = {}

        try:
            result = authResponse(**data)
            result.data = dataAuthentication(**data['data'])

            self.writeTokenRefreshed(
                json.dumps(result.__dict__)
            )

        except:
           pass

        return result

    def getRefreshToken(self) -> genericResponse | dict:

        url = f"{self.urlBase}v1/auth/authtoken/refresh"

        payload = {
            "app_id": self.app_id,
            "app_secret": self.app_secret,
            "app_shop_id": self.app_shop_id
        }

        headers = {"Content-Type": "application/json"}

        response = requests.get(
            url=f'{url}', 
            params=payload,
            headers=headers
        )

        data = response.json()

        result = {}

        try:
            result = genericResponse(**data)

            with open(self.fileRefreshedToken, 'w', encoding='utf-8') as fi:
                fi.write(json.dumps(data))

        except:
           pass

        return result

    async def parseOrderNNFood(self, order: OrderInfo):
        MERCHANT = order.shopper_info

        empresa = db.query_one(
            'SELECT * FROM tb_empresa WHERE NOME_FANTASIA = %s',
            (MERCHANT.name,),
            map_cls=mapEmpresa
        )

        if empresa is None:
            empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        somaDescontos = 0.00

        try:
            somaDescontos = sum(
                [(item.promo_discount / 100) for item in order.promotions]
                )
        except:
            pass

        PRODUTOS = sum(
            [item.total_price for item in order.order_items]
        )

        DESCONTO = somaDescontos
        TAXA_ENTREGA = order.price.store_charged_delivery_price / 100
        CAIXINHA = order.price.others_fees['service_price'] / 100
        TROCO = 0.00

        tablePay = [
            (1, 'ONLINE'),
            (2, 'DINHEIRO'),
            (3, 'DEBITO'),
            (4, 'CARTEIRA DIGITAL')
        ]

        TOTAL_PEDIDO = ((PRODUTOS / 100) + TAXA_ENTREGA + CAIXINHA) - DESCONTO

        descricaoFormaPagto = list(filter(lambda e: e[0] == order.pay_type, tablePay))[0][1]

        if order.pay_method == 1:
            descricaoFormaPagto = 'ONLINE'

        textPgto = [formasDePagamento(
            name=descricaoFormaPagto,
            provider=order.pay_channel,
            value=TOTAL_PEDIDO
        )]

        dHora = self.trataDataHoraNNFood(order.create_time)
        dEntrega = dHora

        idCaixa = self.buscaCaixaDelivery(date.today(), empresa)

        comentarios = []

        COMENTARIOS = '|'.join(comentarios)

        clienteEndereco = None

        qCliente = db.query_all(
            'SELECT * FROM tb_cliente WHERE TELEFONE_CLIENTE = %s',
            (''.join([order.receive_address.calling_code, order.receive_address.phone]),),
            map_cls=mapCliente
        )

        lat = 0.00
        lng = 0.00

        try:
            lat = order.receive_address.poi_lat
            lng = order.receive_address.poi_lng
        except:
            pass

        if len(qCliente) > 0:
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
                idEndereco = self.gravaNovoEndereco(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = self.gravaNovoCliente(order, empresa)

        origem = '99Food'

        for item in textPgto:
            item.name = item.name.replace("-ONLINE", "")

            if len(item.name) > 30:
                item.name = item.name[0:30]

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        if order.pay_method == 1:
            COMENTARIOS = COMENTARIOS.replace(receber, " | PAGO, NAO COBRAR DO CLIENTE")

        COMENTARIOS += f" | {order.shop.shop_name}"

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)

        try:
            ENDERECO_CLIENTE=self.stringMax(
                ''.join([
                        order.receive_address.street_name, ', ',
                        order.receive_address.street_number, ' ',
                        order.receive_address.complement
                    ]), 
                    200
                )
            
            BAIRRO_CLIENTE=self.stringMax(order.receive_address.district, 150)
        except:
            pass

        customerName = ' '.join([
            order.receive_address.first_name,
            order.receive_address.last_name
        ])

        phone = ''.join([
            order.receive_address.calling_code,
            order.receive_address.phone
        ])

        phone = phone.replace('+', '').strip()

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
            CPF='ISENTO',
            IE='',
            NOME_CLIENTE=self.stringMax(customerName, 120),
            ENDERECO_CLIENTE=ENDERECO_CLIENTE,
            BAIRRO_CLIENTE=BAIRRO_CLIENTE,
            TELEFONE_CLIENTE=self.stringMax(phone, 20),
            LATITUDE=lat,
            LONGITUDE=lng,
            ORIGEM=origem,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=8,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL=f'% geral',
            TOTAL_PRODUTOS=PRODUTOS / 100,  # 99Food manda em centavos (igual ao TOTAL_PEDIDO acima)
            TROCO=TROCO,
            DESCONTO=DESCONTO,
            ADICIONAL=CAIXINHA,
            TAXA_ENTREGA=TAXA_ENTREGA,
            TOTAL_PEDIDO=TOTAL_PEDIDO,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=COMENTARIOS,
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=0,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=order.order_id,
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

        for item in order.order_items:

            rec = self.getProduto(
                item, 
                empresa.ID_EMPRESA
                )

            unitPrice = item.sku_price / 100

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.app_item_id,
                    QTDE=item.amount,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=item.amount * unitPrice,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM=item.remark if item.remark is not None else '',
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
                VALOR_PAGO = TOTAL_PEDIDO,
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

        creds = self.readCredentials()

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1 if creds.IMPRESSAO else 0,
            IMPRESSAO_FISCAL= 0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=1
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        await self.gravaPedido(orderZion)

    async def receiveNewOrders99Foods(self, data: dict) -> genericResponse | dict:

        orderId = data['order_id']

        record = db.query_one(
            'SELECT * FROM tb_fila99 WHERE ORDER_ID = %s',
            (str(orderId),),
            map_cls=mapFila99
        )

        status = record.STATUS if record is not None else 'CREATED'

        orderDetail = self.getOrderInfo(data)

        await self.parseOrderNNFood(orderDetail)

        retorno = genericResponse(
            errno=0,
            errmsg='ok',
            requestId='',
            time=int(datetime.now().timestamp()),
            data=True
        )

        if record is not None:
            if status == 'CREATED':
                try:
                    retorno = await self.confirmOrder(orderId)
                except:
                    pass

        return retorno.__dict__

    async def confirmOrder(self, order_id: str) -> genericResponse | dict:
        url = f"{self.urlBase}v1/order/order/confirm"

        authentication = self.readTokenRefreshed()

        payload = {
            "auth_token": authentication,
            "order_id": order_id
        }

        headers = {"Content-Type": "application/json"}

        response = requests.post(
            url=url, 
            data=json.dumps(payload), 
            headers=headers
        )

        data = response.json()

        retorno = genericResponse(**data)

        return retorno

    def cancelOrder(self, order_id: str, reason_id: int = 1050, reason: str = "") -> genericResponse | dict:
        """
        Cancela um pedido na 99Food
        
        Args:
            order_id (str): ID do pedido na 99Food
            reason_id (int): ID da razão do cancelamento (padrão: 1050)
            reason (str): Descrição do motivo do cancelamento
        
        Returns:
            genericResponse | dict: Resposta da API
        """
        url = f"{self.urlBase}v1/order/order/cancel"

        authentication = self.readTokenRefreshed()

        payload = {
            "auth_token": authentication,
            "order_id": order_id,
            "reason_id": reason_id,
            "reason": reason
        }

        headers = {"Content-Type": "application/json"}

        response = requests.post(
            url=url, 
            data=json.dumps(payload), 
            headers=headers
        )

        data = response.json()

        retorno = genericResponse(**data)

        return retorno

    def partialCancelOrder(
        self,
        order_id: str,
        items: List[dict] | None = None
    ) -> genericResponse | dict:
        """
        Cancela parcialmente items de um pedido na 99Food via
        /v3/order/operate/adjustItem (substitui o antigo
        /v3/order/operate/partialCancel, descontinuado a partir de 15/12/2026).

        Args:
            order_id (str): ID do pedido na 99Food
            items (List[dict] | None): Lista com app_item_id, mdu_id e cancel_amount

        Returns:
            genericResponse | dict: Resposta da API
        """
        url = f"{self.urlBase}v3/order/operate/adjustItem"

        authentication = self.readTokenRefreshed()

        payload = {
            "auth_token": authentication,
            "order_id": int(order_id),
            "cancel": {
                "items": items if items is not None else []
            },
            "adjust": {
                "items": []
            }
        }

        headers = {"Content-Type": "application/json"}

        response = requests.post(
            url=url,
            data=json.dumps(payload),
            headers=headers
        )

        data = response.json()

        retorno = genericResponse(**data)

        return retorno

    async def getOrderDetail(self, order_id: str) -> OrderInfo | None:
        url = f"{self.urlBase}v1/order/order/detail"

        authentication = self.readTokenRefreshed()

        payload = {
            "auth_token": authentication,
            "order_id": order_id
        }

        headers = {"Content-Type": "application/json"}

        response = requests.get(
            url=f'{url}', 
            params=payload,
            headers=headers
        )

        data = response.json()

        orderDetail = self.getOrderInfo(data)

        return orderDetail

    def getOrderInfo(self, data: dict) -> OrderInfo | None:
        orderDetail = None

        try:
            dados = data

            orderDetail = OrderInfo(**dados)

            orderDetail.price = Price(**orderDetail.price)

            orderDetail.shop = Shop(**orderDetail.shop)

            orderDetail.receive_address = ReceiveAddress(**orderDetail.receive_address)

            orderDetail.order_items = [OrderItem(**item) for item in orderDetail.order_items]

            for item in orderDetail.order_items:
                if isinstance(item.sub_item_list, List):
                    try:
                        item.sub_item_list = [SubItem(**item1) for item1 in item.sub_item_list]
                    except:
                        pass

                if isinstance(item.promo_list, List):
                    try:
                        item.promo_list =  [PromotionDetail(**item1) for item1 in item.promo_list]
                    except:
                        pass

                if item.promotion_detail is not None:
                    item.promotion_detail = PromotionDetail(**item.promotion_detail)

            orderDetail.promotions = [PromotionDetail(**item) for item in orderDetail.promotions]

            orderDetail.shopper_info = ShopperInfo(**orderDetail.shopper_info)

        except Exception as ex:
           print(ex.args)

        return orderDetail

    def writeTokenRefreshed(self, token: str):
        file = 'NNFoods/token/token_nnfoods.json'

        if os.path.exists(file):
            os.remove(file)

        with open(file, 'w', encoding='utf-8') as f:
            f.write(token)

    def readTokenRefreshed(self) -> str:

        rec = db.query_one('SELECT * FROM tb_token99', map_cls=mapToken99)

        if rec.EXPIRE_IN < datetime.now():
            self.getRefreshToken()

            rec = db.query_one('SELECT * FROM tb_token99', map_cls=mapToken99)

        return rec.TOKEN if rec is not None else ''

    def trataDataHoraNNFood(self, date_string: str) -> str:

        retorno = datetime.strftime(
            datetime.now(),
            '%d/%m/%Y %H:%M'
        )

        try:
            date_object = datetime.fromtimestamp(date_string)

            retorno = datetime.strftime(
                date_object,
                '%d/%m/%Y %H:%M'
            )
        except:
            pass

        return retorno

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1

        return str1[0: max]

    def buscaCaixaDelivery(self, dataPedido: datetime, empresa: any):
        return buscaCaixaDeliveryAberto(empresa)

    def gravaNovoCliente(self, order: OrderInfo, empresa: any) -> tuple:
        address = None

        try:
            address = order.receive_address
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
            ENDERECO_CLIENTE = self.stringMax(address.street_name, 200)
            NUMERO_ENDERECO = self.stringMax(address.street_number, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.district, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.postal_code, 9)
        except:
            pass

        lat = 0.00
        lng = 0.00

        try:
            lat = order.receive_address.poi_lat
            lng = order.receive_address.poi_lng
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
                self.stringMax(
                    ' '.join([
                        order.receive_address.first_name,
                        order.receive_address.last_name
                    ]), 120).upper(),
                "",
                self.stringMax(' '.join([
                    order.receive_address.calling_code,
                    order.receive_address.phone
                ]), 20),
                idEmpresa, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, 'ISENTO',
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

    def gravaNovoEndereco(self, ID_CLIENTE, order: OrderInfo, empresa: any) -> int:
        address = ''

        try:
            address = order.receive_address
        except:
            pass

        idEmpresa = empresa.ID_EMPRESA

        lat = 0.00
        lng = 0.00

        try:
            lat = order.receive_address.poi_lat
            lng = order.receive_address.poi_lng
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
            ENDERECO_CLIENTE = self.stringMax(address.street_name, 200)
            NUMERO_ENDERECO = self.stringMax(address.street_number, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.district, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.postal_code, 9)
        except: 
            pass

        sql = '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            ID_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
            CEP_CLIENTE, BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, idEmpresa, lat, lng,
        )

        ID_ENDERECO = db.execute(sql, params)

        return ID_ENDERECO

    def getProduto(self, item: OrderItem, idEmpresa: int):
        rec = None

        codigoNNFood = item.app_item_id

        if codigoNNFood is None:
            codigoNNFood = ''

        if len(codigoNNFood) > 0:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_WABIZ = %s',
                (codigoNNFood,),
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
            proximoCodigoProduto(), '', item.name if len(item.name) < 151 else item.name[0: 150], item.real_price,
            0, idTributo, item.real_price, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, '', '', codigoNNFood, 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def gravaPedido(self, order: OrderZion):
        inIFood = integracaoIFood()

        with db.transaction() as conn:
            formasOriginais = formasPagto(order.pagamento)

            await aplicaAgrupamentoFormaPagto(order.pagamento, conn=conn)

            # cfg/fechamentoFormaPagto.json (opcional): fecha (3) o pedido
            # pago só com as formas configuradas.
            aplicaFechamentoFormaPagto(order.pedido, order.pagamento, formasOriginais)

            numeroPedido = await inIFood.insereNovoPedido(order.pedido, conn=conn)

            for item in order.itemsPedido:
                item.NUMERO_PEDIDO = numeroPedido

                await inIFood.gravaItensPedido(item, conn=conn)
                await inIFood.baixaEstoque(item, 1, conn=conn)

            for item in order.pagamento:
                item.NUMERO_PEDIDO = numeroPedido

                await inIFood.gravaPagamentos(item, conn=conn)

                await inIFood.gravaFinanceiro(
                        order.pedido,
                        order.itemsPedido,
                        item,
                        conn=conn
                    )

            if order.impressaoPedido.IMPRESSAO_NAO_FISCAL == 1:
                for i in range(order.impressaoPedido.NUMERO_VIAS):
                    db.execute_in(
                        conn,
                        'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                        (numeroPedido, order.impressaoPedido.NUMERO_IMPRESSORA)
                    )

        return numeroPedido
