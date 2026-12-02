import json
from datetime import date, datetime, timedelta

import requests

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.produto import proximoCodigoProduto
from base.mapTable import mapProduto, mapEmpresa, mapTransporte, mapUSUARIO, mapAberturaCaixa, mapTributo, mapFamiliaProduto

from DeliveryDireto.models.authResponse import OAuthClientCredentialsGrant
from DeliveryDireto.models.authResponse import OAuthError
from DeliveryDireto.models.credentials import credentials
from DeliveryDireto.models.order import AddressDTO
from DeliveryDireto.models.order import CustomerOrdersDTO
from DeliveryDireto.models.order import ItemWithDetailsDTO
from DeliveryDireto.models.order import Money
from DeliveryDireto.models.order import OrderDTO
from DeliveryDireto.models.order import OrderItemWithDetailsDTO
from DeliveryDireto.models.order import OrderOfflinePaymentDTO
from DeliveryDireto.models.order import OrderOnlinePaymentDTO
from DeliveryDireto.models.order import OrderOptionDTO
from DeliveryDireto.models.order import OrderPizzaFlavorDTO
from DeliveryDireto.models.order import OrderPizzaItemWithDetailsDTO
from DeliveryDireto.models.order import OrderPropertyDTO
from DeliveryDireto.models.order import OrderValuesDTO
from DeliveryDireto.models.order import PaginationDTO
from DeliveryDireto.models.order import PizzaSizeWithDetailsDTO

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from IFood.views.integracao import integracao as integracaoIFood

class integracao:

    def __init__(self, token: str = None):
        self.urlBase = 'https://deliverydireto.com.br/store-api/'
        self.filePrefs = 'cfg/prefs.json'

        creds = self.readCredentials()

        # Credenciais fornecidas pela Delivery Direto para a integração da loja
        self.client_id = creds.DELIVERYDIRETO_CLIENT_ID
        self.client_secret = creds.DELIVERYDIRETO_CLIENT_SECRET

        # Identificador enviado no header X-DeliveryDireto-ID em toda chamada autenticada
        self.deliveryDiretoId = creds.DELIVERYDIRETO_ID

        self.token = token

    def readCredentials(self) -> credentials:
        result = credentials(
            DELIVERYDIRETO_CLIENT_ID='',
            DELIVERYDIRETO_CLIENT_SECRET='',
            DELIVERYDIRETO_ID=''
        )

        try:
            with open(self.filePrefs, 'r', encoding='utf-8') as fi:
                data = json.loads(fi.read())

            result = credentials(
                DELIVERYDIRETO_CLIENT_ID=data['DELIVERYDIRETO_CLIENT_ID'],
                DELIVERYDIRETO_CLIENT_SECRET=data['DELIVERYDIRETO_CLIENT_SECRET'],
                DELIVERYDIRETO_ID=data['DELIVERYDIRETO_ID']
            )
        except Exception as ex:
            print(ex.args)

        return result

    async def getAuthentication(self) -> OAuthClientCredentialsGrant | OAuthError:
        url = f"{self.urlBase}token"

        payload = {
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }

        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        response = requests.post(
            url=url,
            data=payload,
            headers=headers
        )

        data = response.json()

        result = None

        try:
            result = OAuthClientCredentialsGrant(**data)
            self.token = result.access_token
        except:
            result = OAuthError(**data)

        return result

    async def listaUltimosPedidos(self, offset: int = 0, limit: int = 5) -> CustomerOrdersDTO:
        url = f"{self.urlBase}v1/customers/me/orders"

        params = {
            "offset": offset,
            "limit": limit
        }

        response = requests.get(
            url=url,
            params=params,
            headers=self.getHeaders()
        )

        data = response.json()

        return self.parseCustomerOrders(data['data'])

    async def buscaDetalhePedido(self, order_id: int) -> OrderDTO:
        url = f"{self.urlBase}v1/customers/me/orders/{order_id}"

        response = requests.get(
            url=url,
            headers=self.getHeaders()
        )

        data = response.json()

        self.salvaJsonPedido(order_id, data)

        return self.parseOrder(data['data'])

    def salvaJsonPedido(self, order_id: int, data: dict):
        file = f'DeliveryDireto/orderLog/order_{order_id}.json'

        try:
            with open(file, 'w', encoding='utf-8') as fi:
                json.dump(data, fi, ensure_ascii=False, indent=2)
        except Exception as ex:
            print(ex.args)

    def getHeaders(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "X-DeliveryDireto-ID": self.deliveryDiretoId
        }

    def parseMoney(self, data: dict) -> Money:
        return Money(**data)

    def parseAddress(self, data: dict | None) -> AddressDTO | None:
        if data is None:
            return None

        return AddressDTO(**data)

    def parseOption(self, data: dict) -> OrderOptionDTO:
        return OrderOptionDTO(
            optionId=data['optionId'],
            amount=data['amount'],
            price=self.parseMoney(data['price'])
        )

    def parseProperty(self, data: dict) -> OrderPropertyDTO:
        return OrderPropertyDTO(
            propertyId=data['propertyId'],
            options=[self.parseOption(item) for item in data['options']]
        )

    def parsePayment(self, data: dict) -> OrderOnlinePaymentDTO | OrderOfflinePaymentDTO:
        if data['type'] == 'ONLINE':
            return OrderOnlinePaymentDTO(
                type=data['type'],
                paymentDetails=data['paymentDetails']
            )

        return OrderOfflinePaymentDTO(
            type=data['type'],
            paymentFormId=data['paymentFormId'],
            requiredChange=self.parseMoney(data['requiredChange']) if data.get('requiredChange') else None
        )

    def parseItem(self, data: dict) -> ItemWithDetailsDTO:
        return ItemWithDetailsDTO(
            id=data['id'],
            name=data['name'],
            price=self.parseMoney(data['price']),
            type=data['type'],
            status=data['status'],
            encodedName=data['encodedName'],
            image=data['image'],
            description=data.get('description')
        )

    def parseOrderItem(self, data: dict) -> OrderItemWithDetailsDTO:
        return OrderItemWithDetailsDTO(
            itemId=data['itemId'],
            amount=data['amount'],
            properties=[self.parseProperty(item) for item in data['properties']],
            totalPrice=self.parseMoney(data['totalPrice']),
            item=self.parseItem(data['item'])
        )

    def parsePizzaItem(self, data: dict) -> OrderPizzaItemWithDetailsDTO:
        return OrderPizzaItemWithDetailsDTO(
            pizzaSizeId=data['pizzaSizeId'],
            amount=data['amount'],
            flavors=[OrderPizzaFlavorDTO(**item) for item in data['flavors']],
            properties=[self.parseProperty(item) for item in data['properties']],
            totalPrice=self.parseMoney(data['totalPrice']),
            pizzaSize=PizzaSizeWithDetailsDTO(
                id=data['pizzaSize']['id'],
                name=data['pizzaSize']['name']
            )
        )

    def parseValues(self, data: dict) -> OrderValuesDTO:
        return OrderValuesDTO(
            subtotal=self.parseMoney(data['subtotal']),
            discount=self.parseMoney(data['discount']),
            deliveryFee=self.parseMoney(data['deliveryFee']),
            total=self.parseMoney(data['total']),
            serviceFee=self.parseMoney(data['serviceFee']) if data.get('serviceFee') else None
        )

    def parseOrder(self, data: dict) -> OrderDTO:
        return OrderDTO(
            status=data['status'],
            payment=self.parsePayment(data['payment']),
            createdAt=data['createdAt'],
            expectedTime=data['expectedTime'],
            source=data['source'],
            id=data['id'],
            statusReason=data['statusReason'],
            values=self.parseValues(data['values']),
            items=[self.parseOrderItem(item) for item in data['items']],
            pizzaItems=[self.parsePizzaItem(item) for item in data['pizzaItems']],
            type=data.get('type'),
            address=self.parseAddress(data.get('address')),
            approvedAt=data.get('approvedAt'),
            requiredChange=self.parseMoney(data['requiredChange']) if data.get('requiredChange') else None,
            apiSource=data.get('apiSource')
        )

    def parseCustomerOrders(self, data: dict) -> CustomerOrdersDTO:
        return CustomerOrdersDTO(
            orders=[self.parseOrder(item) for item in data['orders']],
            pagination=PaginationDTO(**data['pagination'])
        )

    async def parseOrderDeliveryDireto(self, order: OrderDTO) -> int:
        # A autenticação da Delivery Direto é uma credencial por loja (cfg/prefs.json),
        # então diferente do NNFoods não há necessidade de casar a empresa pelo nome do merchant.
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)
        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        PRODUTOS = order.values.subtotal.value / 100
        DESCONTO = order.values.discount.value / 100
        TAXA_ENTREGA = order.values.deliveryFee.value / 100
        CAIXINHA = order.values.serviceFee.value / 100 if order.values.serviceFee else 0.00
        TOTAL_PEDIDO = order.values.total.value / 100

        TROCO = 0.00

        if order.requiredChange is not None:
            TROCO = max((order.requiredChange.value / 100) - TOTAL_PEDIDO, 0.00)

        descricaoFormaPagto, comentarioPagamento = self.getDescricaoPagamento(order.payment)

        dHora = self.trataDataHoraDeliveryDireto(order.createdAt)
        dEntrega = self.trataDataHoraDeliveryDireto(order.expectedTime) if order.expectedTime else dHora

        idCaixa = self.buscaCaixaDelivery(date.today(), empresa)

        COMENTARIOS = f'#{order.id} | Origem API: {order.source}'
        COMENTARIOS += comentarioPagamento

        origem = 'Delivery Direto'

        idCliente, idEndereco, enderecoTexto, bairroTexto, lat, lng = self.gravaNovoClienteDeliveryDireto(order, empresa)

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dEntrega,
            DATA_HORA_AGENDA=dEntrega,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=idCliente,
            ID_ENDERECO=idEndereco,
            CPF='ISENTO',
            IE='',
            # A Delivery Direto não devolve nome/telefone do cliente nesses 2 endpoints (list/detail),
            # então usamos um identificador genérico por pedido.
            NOME_CLIENTE=self.stringMax(f'Cliente Delivery Direto #{order.id}', 120),
            ENDERECO_CLIENTE=enderecoTexto,
            BAIRRO_CLIENTE=bairroTexto,
            TELEFONE_CLIENTE='',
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
            TOTAL_PEDIDO=TOTAL_PEDIDO,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=self.stringMax(COMENTARIOS, 3000),
            NUMERO_PEDIDO_ZE_DELIVERY=0,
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
            # A tabela de pedidos não tem uma coluna própria para a Delivery Direto ainda.
            # ORDER_NUMBER_RAPPI está livre hoje (nenhuma integração real usa esse campo),
            # então reaproveitamos para guardar o id do pedido na Delivery Direto.
            ORDER_NUMBER_RAPPI=order.id,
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
            rec = self.getOrCriaProduto(
                str(item.item.id),
                item.item.name,
                item.item.price.value / 100,
                empresa.ID_EMPRESA
            )

            precoTotal = item.totalPrice.value / 100
            precoUnitario = precoTotal / item.amount if item.amount else precoTotal

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=str(item.item.id),
                    QTDE=item.amount,
                    PRECO_UNITARIO=precoUnitario,
                    VALOR_TOTAL=precoTotal,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        for pizza in order.pizzaItems:
            descricaoPizza = ' + '.join(
                [pizza.pizzaSize.name] + [f'Sabor {flavor.pizzaFlavorId}' for flavor in pizza.flavors]
            )

            precoTotal = pizza.totalPrice.value / 100
            precoUnitario = precoTotal / pizza.amount if pizza.amount else precoTotal

            rec = self.getOrCriaProduto(
                f'PIZZA-{pizza.pizzaSizeId}',
                descricaoPizza,
                precoUnitario,
                empresa.ID_EMPRESA
            )

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=f'PIZZA-{pizza.pizzaSizeId}',
                    QTDE=pizza.amount,
                    PRECO_UNITARIO=precoUnitario,
                    VALOR_TOTAL=precoTotal,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=dHora,
                FORMA_PAGTO=descricaoFormaPagto,
                VALOR_PAGO=TOTAL_PEDIDO,
                ORIGEM=origem,
                ID_CAIXA=idCaixa,
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=''
            )
        ]

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=1
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        return await self.gravaPedido(orderZion)

    def getDescricaoPagamento(self, payment: OrderOnlinePaymentDTO | OrderOfflinePaymentDTO) -> tuple:
        if isinstance(payment, OrderOnlinePaymentDTO):
            return 'ONLINE', ' | PAGO, NAO COBRAR DO CLIENTE'

        if payment.requiredChange is not None:
            return 'DINHEIRO', ' | RECEBER O PAGAMENTO NO CLIENTE'

        # A Delivery Direto só devolve o paymentFormId (não o nome da forma de pagamento) nesses
        # 2 endpoints, então formas de pagamento na entrega que não são dinheiro caem aqui.
        return 'CARTAO NA ENTREGA', ' | RECEBER O PAGAMENTO NO CLIENTE'

    def trataDataHoraDeliveryDireto(self, date_string: str) -> str:
        retorno = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

        try:
            date_object = datetime.fromisoformat(date_string)

            retorno = datetime.strftime(date_object, '%d/%m/%Y %H:%M')
        except:
            pass

        return retorno

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1

        return str1[0:max]

    def buscaCaixaDelivery(self, dataPedido: date, empresa: any) -> int:
        return buscaCaixaDeliveryAberto(empresa)

    def gravaNovoClienteDeliveryDireto(self, order: OrderDTO, empresa: any) -> tuple:
        address = order.address

        idEmpresa = empresa.ID_EMPRESA

        ENDERECO_CLIENTE = self.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = 'SN'
        COMPLEMENTO_ENDERECO = ''
        BAIRRO_CLIENTE = self.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.stringMax(empresa.CEP, 9)
        lat = 0.00
        lng = 0.00

        if address is not None:
            ENDERECO_CLIENTE = self.stringMax(
                ', '.join(filter(None, [address.street, address.number, address.complement])),
                200
            )
            NUMERO_ENDERECO = self.stringMax(address.number, 12)
            COMPLEMENTO_ENDERECO = self.stringMax(address.complement, 50)
            BAIRRO_CLIENTE = self.stringMax(address.neighborhood, 150)
            MUNICIPIO_CLIENTE = self.stringMax(address.city, 80)
            UF_CLIENTE = self.stringMax(address.state, 2)
            CEP_CLIENTE = self.stringMax(address.zipcode, 9)
            lat = address.lat
            lng = address.lng

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.stringMax(f'Cliente Delivery Direto #{order.id}', 120).upper(),
                '', '', idEmpresa, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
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

        return (ID_CLIENTE, ID_ENDERECO, ENDERECO_CLIENTE, BAIRRO_CLIENTE, lat, lng)

    def getOrCriaProduto(self, codigo: str, nome: str, preco: float, idEmpresa: int):
        if codigo:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_GOOMER = %s',
                (codigo,),
                map_cls=mapProduto
            )

            if len(rec) > 0:
                return rec[0]

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s',
            (nome,),
            map_cls=mapProduto
        )

        if len(rec) > 0:
            return rec[0]

        idTributo = db.query_one('SELECT * FROM tb_tributo', map_cls=mapTributo).ID_TRIBUTO
        idFamilia = db.query_one('SELECT * FROM tb_familia_produto', map_cls=mapFamiliaProduto).ID_FAMILIA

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
            proximoCodigoProduto(), '', self.stringMax(nome, 150), preco, 0, idTributo, preco, idFamilia, idEmpresa,
            None, None, 0, '', '', 0, '', '', 0, 0, 0, '', 0, 0, 0, '',
            # A tabela de produtos não tem uma coluna própria para a Delivery Direto ainda.
            # CODIGO_GOOMER está livre hoje (nenhuma integração real usa esse campo),
            # então reaproveitamos para guardar o id do item/pizza na Delivery Direto.
            codigo if codigo else '',
            '', 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        return db.query_one(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

    async def gravaPedido(self, order: OrderZion) -> int:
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
