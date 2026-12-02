import asyncio
import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from typing import List, Optional

import requests

import infra.db as db
from base.produto import proximoCodigoProduto
from base.dataclass_utils import from_dict
from base.gravaPedidoComum import gravaPedidoComum
from base.mapTable import mapEmpresa, mapProduto, mapTransporte, mapCliente, mapEnderecoCliente

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from Keeta.models.accessToken import accessToken
from Keeta.models.endPoint import EndPoint
from Keeta.models.errorAuth import errorAuth
from Keeta.models.Order import Order
from Keeta.models.pollingEvents import pollingEvent
from Keeta.models.endPointRegister import GetMerchantURL, EndPointRegister
from Keeta.models.prefs import prefs
from Keeta.models.Signature import Signature

class integracao:

    def __init__(self):
        self.urlBase = 'https://open.mykeeta.com/api/open/opendelivery/'

        self.clientId = __import__('os').getenv('KEETA_CLIENT_ID', '')
        self.clientSecret = __import__('os').getenv('KEETA_CLIENT_SECRET', '')

        self.token = None
        self.apiKey = __import__('os').getenv('KEETA_API_KEY', '')

        # Gravação de pedido (tb_pedido/tb_item_pedido/... e baixa de
        # estoque/financeiro) reaproveitada de base/gravaPedidoComum.py --
        # ver o comentário na classe pra saber por que não duplica
        # IFood/views/integracao.py aqui.
        self.gravador = gravaPedidoComum()
        self.prefsKeeta = None

    def getAuthentication(self) -> accessToken | errorAuth:

        url = f"{self.urlBase}oauth/token"

        payload = {
            "client_id": self.clientId,
            "client_secret": self.clientSecret,
            "grant_type": "client_credentials"
        }

        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        response = requests.post(
            url=url, 
            data=payload, 
            headers=headers
        )

        data = response.json()

        try:
            self.token = accessToken(**data)
        except:
            self.token = errorAuth(**data)

        return self.token

    def getPolling(self, token: accessToken):

        self.token = token

        url = f"{self.urlBase}v1/events:polling"

        query = {
            "eventType": "CREATED"
        }

        signature = self.generate_signature(
            Signature(
                url=url,
                query_params=query,
                request_body='',
                client_secret=self.clientSecret
            )
        )

        #https://api.example.com/v1/users&limit=10&page=2&sort=name

        headers = {
            "x-polling-merchants": self.apiKey,
            "Authorization": f"Bearer {self.token.access_token}",
            "X-App-Signature": f"{signature}"
        }

        response = requests.get(
            url, 
            headers=headers, 
            params=query
        )

        if response.status_code in [200, 204]:

            data = response.json()

            events = [pollingEvent(**item) for item in data]

            self.ackEvent(events)

        if response.status_code not in [200, 204]:
            print(response.status_code, response.text)

    def generate_signature(self, sig: Signature) -> str:
        sb = sig.url

        if sig.query_params:
            sorted_params = dict(sorted(sig.query_params.items()))

            for key, value in sorted_params.items():
                value_str = str(value) if value is not None else ''
                sb += f"&{key}={value_str}"

        if len(sig.request_body) > 0:
            sb += f"&{sig.request_body}"

        try:
            mac = hmac.new(
                key=sig.client_secret.encode('utf-8'),
                msg=sb.encode('utf-8'),
                digestmod=hashlib.sha256
            )

            signature = base64.b64encode(mac.digest()).decode('utf-8')

            return signature
        except Exception as e:
            raise RuntimeError(f"Error on generating  signature: {e}")

    def getMerchantID(self) -> dict:
        url = "https://open.mykeeta.com/api/open/opendelivery/v1/merchant"

        #headers = { "X-API-KEY": self.apiKey }
        headers = { "X-API-KEY": self.apiKey }

        response = requests.get(url, headers=headers)

        data = response.json()

        return data

    def registerEndpoint(self, key: EndPoint) -> bool:
        # ATENÇÃO -- confirmado contra a API real da Keeta (testado
        # manualmente) que isto ainda não está pronto pra uso:
        #   1) query["merchantId"] abaixo é literalmente a string "string"
        #      (placeholder nunca preenchido com o MERCHANT_ID_KEETA real).
        #   2) getMerchantURL.baseURL manda a própria URL da Keeta --
        #      precisa ser uma URL NOSSA, pública, que a Keeta chama pra
        #      puxar dados de cardápio/loja (endpoint que ainda não existe
        #      no backend).
        #   3) keetaMerchantId=0 é sempre inválido -- a Keeta valida de
        #      verdade (confirmado: "Keeta MerchantId is invalid" quando
        #      testado com 0). Só existe no portal de lojista da Keeta.
        #   4) Authorization abaixo usa key.apiKey como Bearer -- deveria
        #      ser o access_token de getAuthentication(), não o apiKey/
        #      merchant id.
        # O que FOI corrigido e confirmado certo: a canonicalização do
        # corpo pra assinatura (json compacto, sem espaço, ordem natural
        # das chaves -- json.dumps(payload) puro, com espaço, gera 401).

        url = "https://open.mykeeta.com/api/open/opendelivery/v1/merchantOnboarding"

        query = {
            "merchantId": "string"
        }

        payload = EndPointRegister(
            getMerchantURL=GetMerchantURL(
                baseURL=url,
                apiKey=f'{self.apiKey}'
            ).__dict__,
            ordersWebhookURL=key.urlWebHook,
            keetaMerchantId=0
        ).__dict__

        body = json.dumps(payload, separators=(',', ':'))

        signature = self.generate_signature(
            Signature(
                url=url,
                query_params=query,
                request_body=body,
                client_secret=self.clientSecret
            )
        )

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key.apiKey}",
            "X-App-Signature": f"{signature}"
        }

        # data=body (não json=payload) -- o corpo que vai pra rede precisa
        # ser BYTE A BYTE o mesmo que foi assinado; deixar o requests
        # reserializar via json= usa formatação com espaço e quebra a
        # assinatura mesmo com o cálculo acima corrigido.
        response = requests.put(
            url,
            data=body,
            headers=headers,
            params=query
        )

        data = response.json()

        return response.status_code == 201
    
    def ackEvent(self, data: List[pollingEvent]) -> bool:
        
        url = f"{self.urlBase}v1/events/acknowledgment"

        payload = [
            {
                "id": item.eventId,
                "orderId": item.orderId,
                "eventType": item.eventType
            }
            for item in data
        ]

        # X-App-Signature abaixo estava mandando self.apiKey direto (não é
        # uma assinatura de verdade) -- corrigido pra HMAC de verdade,
        # mesmo algoritmo validado em registerEndpoint (corpo compacto,
        # data= em vez de json= pra não reserializar).
        body = json.dumps(payload, separators=(',', ':'))

        signature = self.generate_signature(
            Signature(
                url=url,
                query_params={},
                request_body=body,
                client_secret=self.clientSecret
            )
        )

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token.access_token}",
            "X-App-Signature": signature
        }

        response = requests.post(
            url,
            data=body,
            headers=headers
            )

        data = response.json()

        return response.status_code == 200

    async def getOrder(self, orderId: str) -> Order:

        url = f"{self.urlBase}v1/orders/{orderId}"

        headers = {
            "Authorization": f"Bearer {self.token.access_token}",
            "X-App-Signature": self.apiKey
        }

        response = requests.get(
            url=url, 
            headers=headers
            )

        data = response.json()

        retorno = from_dict(Order, data)

        return retorno

    # ------------------------------------------------------------------
    # Gravação do pedido (chamado por POST integrarPedidoKeeta, ver
    # routePedido.py). Trabalha em cima do JSON cru do pedido (dict), não
    # do dataclass Order tipado acima -- schema da Keeta ainda não foi
    # validado contra um pedido real, e .get() em cascata tolera campo
    # faltando/None sem derrubar a gravação (mesmo espírito defensivo do
    # KeetaService/Keeta/printKeeta.py no frontend).

    async def integrarPedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Grava um pedido da Keeta já buscado pelo robô (o robô é quem fala
        com a opendelivery agora). Idempotente: se o pedido já estava
        gravado, devolve o NUMERO_PEDIDO existente (não None) -- assim o
        robô tira do outbox em vez de retentar pra sempre. None só quando
        de fato não gravou."""
        self.prefsKeeta = pref

        orderId = order.get('id') or ''

        existente = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_KEETA = %s',
            (orderId,)
        )

        if existente is not None:
            return existente['NUMERO_PEDIDO']

        return await self.parseKeeta(order)

    def _money(self, v, default: float = 0.0) -> float:
        """{"value": int, "currency": "BRL"} -> reais (OpenDelivery usa
        centavos). Aceita None/dict/número solto."""
        if v is None:
            return default

        if isinstance(v, dict):
            v = v.get('value')

        try:
            return float(v) / 100.0
        except (TypeError, ValueError):
            return default

    def _taxaEntrega(self, order: dict) -> float:
        # Total.py (Keeta) não tem campo dedicado de taxa de entrega -- o
        # valor mora em otherFees (lista no nível raiz do pedido), num item
        # cujo type/name indica entrega. Mesma heurística do printKeeta.py.
        for fee in order.get('otherFees') or []:
            tipo = (fee.get('type') or '').upper()
            nome = (fee.get('name') or '').upper()

            if 'DELIVERY' in tipo or 'DELIVERY' in nome or 'ENTREGA' in nome:
                return self._money(fee.get('price'))

        return 0.0

    def _formaPagtoKeeta(self, order: dict) -> str:
        metodos = (order.get('payments') or {}).get('methods') or []

        if not metodos:
            return 'ONLINE'

        metodo = (metodos[0].get('method') or '').upper()

        if metodo == 'CASH':
            forma = 'DINHEIRO'
        elif metodo == 'CREDIT':
            forma = 'CREDITO'
        elif 'DEB' in metodo:
            forma = 'DEBITO'
        else:
            forma = metodo or 'ONLINE'

        if (metodos[0].get('type') or '').upper() == 'ONLINE':
            forma = 'ONLINE'

        return forma

    def trataDataHoraKeeta(self, date_string: str) -> str:
        """createdAt da Keeta vem em ISO-8601 (padrão OpenDelivery) --
        diferente do formato legado /Date(ms)/ que IFood/views/integracao.py
        trata em trataDataHoraIFood."""
        if date_string:
            try:
                dt = datetime.fromisoformat(date_string.replace('Z', '+00:00'))
                return datetime.strftime(dt, '%d/%m/%Y %H:%M')
            except (TypeError, ValueError):
                pass

        return datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

    async def getProduto(self, item: dict, idEmpresa: int):
        codigoKeeta = item.get('externalCode') or ''
        nome = item.get('name') or ''

        if codigoKeeta:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_KEETA = %s',
                (codigoKeeta,),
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

        idTributo = db.query_one('SELECT * FROM tb_tributo')['ID_TRIBUTO']
        idFamilia = db.query_one('SELECT * FROM tb_familia_produto')['ID_FAMILIA']

        preco = self._money(item.get('unitPrice'))

        sql = '''
            INSERT INTO tb_produto (
                CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, PRECO_BALCAO,
                PRODUTO_ATIVO, ID_TRIBUTO, PRECO_VENDA, ID_FAMILIA, ID_EMPRESA, FOTO_PRODUTO,
                FOTO2_PRODUTO, PRECO_CUSTO, ARQUIVO_FOTO, ARQUIVO2_FOTO, ORDEM_RELEVANCIA, NCM,
                CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE, PRECO_ATACADO,
                PRECO_DELIVERY, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ,
                DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI,
                CODIGO_KEETA
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            proximoCodigoProduto(), '', nome if len(nome) < 151 else nome[0:150], preco,
            0, idTributo, preco, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, '', '', '', 0, '', '', '', 0, '', '',
            codigoKeeta,
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def gravaNovoCliente(self, order: dict, empresa: any) -> tuple:
        customer = order.get('customer') or {}
        address = (order.get('delivery') or {}).get('deliveryAddress') or {}
        coords = address.get('coordinates') or {}

        idEmpresa = empresa.ID_EMPRESA

        ENDERECO_CLIENTE = self.gravador.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.gravador.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.gravador.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.gravador.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.gravador.stringMax(empresa.CEP, 9)

        if address:
            ENDERECO_CLIENTE = self.gravador.stringMax(address.get('formattedAddress') or '', 200)
            NUMERO_ENDERECO = self.gravador.stringMax(address.get('number') or 'SN', 12)
            COMPLEMENTO_ENDERECO = self.gravador.stringMax(address.get('complement') or '', 50)
            BAIRRO_CLIENTE = self.gravador.stringMax(address.get('district') or '', 150)
            MUNICIPIO_CLIENTE = self.gravador.stringMax(address.get('city') or '', 80)
            UF_CLIENTE = self.gravador.stringMax(address.get('state') or '', 2)
            CEP_CLIENTE = self.gravador.stringMax(address.get('postalCode') or '', 9)

        lat = coords.get('latitude') or 0.00
        lng = coords.get('longitude') or 0.00

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.gravador.stringMax(customer.get('name') or '', 120).upper(), "",
                self.gravador.stringMax((customer.get('phone') or {}).get('number') or '', 20),
                idEmpresa, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE,
                self.gravador.stringMax(customer.get('documentNumber') or '', 15),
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

    async def parseKeeta(self, order: dict) -> Optional[int]:
        merchantId = (order.get('merchant') or {}).get('id') or ''

        empresa = db.query_one(
            'SELECT * FROM tb_empresa WHERE MERCHANT_ID_KEETA = %s',
            (merchantId,),
            map_cls=mapEmpresa
        )

        if empresa is None:
            empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        total = order.get('total') or {}
        discount = total.get('discount') or {}
        customer = order.get('customer') or {}
        address = (order.get('delivery') or {}).get('deliveryAddress') or {}

        PRODUTOS = self._money(total.get('itemsPrice'))
        DESCONTO = self._money(discount.get('amount'))
        TAXA_ENTREGA = self._taxaEntrega(order)
        CAIXINHA = self._money(total.get('otherFees'))
        TOTAL = self._money(total.get('orderAmount'))
        TROCO = 0.00

        try:
            TROCO = self._money(order['payments']['methods'][0].get('changeFor'))
            if TROCO > 0.00:
                TROCO -= TOTAL
            if TROCO < 0.00:
                TROCO = 0
        except (KeyError, IndexError, TypeError):
            TROCO = 0.00

        dHora = self.trataDataHoraKeeta(order.get('createdAt'))

        documentNumber = customer.get('documentNumber') or 'ISENTO'

        comentarios = []

        referencia = address.get('reference')
        if referencia:
            comentarios.append(referencia)

        extraInfo = order.get('extraInfo')
        if extraInfo:
            comentarios.append(extraInfo)

        COMENTARIOS = '|'.join(comentarios)

        clienteEndereco = None

        qCliente = db.query_all(
            'SELECT * FROM tb_cliente WHERE CPF = %s',
            (documentNumber,),
            map_cls=mapCliente
        ) if documentNumber != 'ISENTO' else []

        coords = address.get('coordinates') or {}
        lat = coords.get('latitude') or 0.00
        lng = coords.get('longitude') or 0.00

        if len(documentNumber) > 0 and documentNumber != 'ISENTO' and len(qCliente) > 0:
            cliente = qCliente[0]
            idCliente = cliente.ID_CLIENTE

            endereco = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND LATITUDE = %s AND LONGITUDE = %s',
                (idCliente, lat, lng),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)
            else:
                idEndereco = await self._gravaNovoEndereco(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente(order, empresa)

        origem = 'Keeta'

        idCaixa = await self.gravador.buscaCaixaDelivery(datetime.now(), empresa)

        ENDERECO_CLIENTE = self.gravador.stringMax(empresa.ENDERECO, 200)
        BAIRRO_CLIENTE = self.gravador.stringMax(empresa.BAIRRO, 150)

        if address:
            ENDERECO_CLIENTE = self.gravador.stringMax(address.get('formattedAddress') or '', 200)
            BAIRRO_CLIENTE = self.gravador.stringMax(address.get('district') or '', 150)

        prefsAtual = self.prefsKeeta

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dHora,
            DATA_HORA_AGENDA=dHora,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=clienteEndereco[0],
            ID_ENDERECO=clienteEndereco[1],
            CPF=self.gravador.stringMax(documentNumber, 15),
            IE='',
            NOME_CLIENTE=self.gravador.stringMax(customer.get('name') or '', 120),
            ENDERECO_CLIENTE=ENDERECO_CLIENTE,
            BAIRRO_CLIENTE=BAIRRO_CLIENTE,
            TELEFONE_CLIENTE=self.gravador.stringMax((customer.get('phone') or {}).get('number') or '', 20),
            LATITUDE=lat,
            LONGITUDE=lng,
            ORIGEM=origem,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=8,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL='% geral',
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
            ID_TERMINAL=0,
            ID_PEDIDO_KEETA=self.gravador.stringMax(order.get('id') or '', 100),
            NUMERO_PEDIDO_KEETA=self.gravador.stringMax(str(order.get('displayId') or ''), 50),
        )

        items = []

        for item in order.get('items') or []:
            rec = await self.getProduto(item, empresa.ID_EMPRESA)

            itemObservations = ''
            unitPrice = self._money(item.get('unitPrice'))

            opcoes = item.get('options') or []
            if opcoes:
                itemObservations += ', '.join([o.get('name') or '' for o in opcoes])
                unitPrice += sum(self._money(o.get('unitPrice')) for o in opcoes)

            quantity = item.get('quantity') or 1
            totalItem = self._money(item.get('totalPrice')) or (quantity * unitPrice)

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.get('externalCode') or '',
                    QTDE=quantity,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=totalItem,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM=' '.join((itemObservations, item.get('specialInstructions') or '')).strip(),
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

        formaPagto = self._formaPagtoKeeta(order)

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=dHora,
                FORMA_PAGTO=formaPagto,
                VALOR_PAGO=TOTAL,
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
            IMPRESSAO_NAO_FISCAL=1 if prefsAtual and prefsAtual.IMPRIMIR_PEDIDO_INTEGRADO_KEETA else 0,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=prefsAtual.NUMERO_VIAS_IMPRESSAO_KEETA if prefsAtual else 1,
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        return await self.gravador.gravaPedido(orderZion)

    async def _gravaNovoEndereco(self, ID_CLIENTE, order: dict, empresa: any) -> int:
        address = (order.get('delivery') or {}).get('deliveryAddress') or {}
        coords = address.get('coordinates') or {}

        idEmpresa = empresa.ID_EMPRESA

        lat = coords.get('latitude') or 0.00
        lng = coords.get('longitude') or 0.00

        ENDERECO_CLIENTE = self.gravador.stringMax(empresa.ENDERECO, 200)
        NUMERO_ENDERECO = "SN"
        COMPLEMENTO_ENDERECO = ""
        BAIRRO_CLIENTE = self.gravador.stringMax(empresa.BAIRRO, 150)
        MUNICIPIO_CLIENTE = self.gravador.stringMax(empresa.CIDADE, 80)
        UF_CLIENTE = self.gravador.stringMax(empresa.UF, 2)
        CEP_CLIENTE = self.gravador.stringMax(empresa.CEP, 9)

        if address:
            ENDERECO_CLIENTE = self.gravador.stringMax(address.get('formattedAddress') or '', 200)
            NUMERO_ENDERECO = self.gravador.stringMax(address.get('number') or 'SN', 12)
            COMPLEMENTO_ENDERECO = self.gravador.stringMax(address.get('complement') or '', 50)
            BAIRRO_CLIENTE = self.gravador.stringMax(address.get('district') or '', 150)
            MUNICIPIO_CLIENTE = self.gravador.stringMax(address.get('city') or '', 80)
            UF_CLIENTE = self.gravador.stringMax(address.get('state') or '', 2)
            CEP_CLIENTE = self.gravador.stringMax(address.get('postalCode') or '', 9)

        return db.execute(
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

    # ------------------------------------------------------------------
    # Webhook (POST /v1/newEvent, ver routes/routeKeeta.py). Substitui o
    # polling do robô KeetaService: a Keeta manda só o evento (eventId,
    # eventType, orderId...), o backend busca o pedido, grava com o
    # integrarPedido de sempre e confirma automaticamente na Keeta.

    def carregaCredenciais(self, merchantId: str = ''):
        """client_id/secret da tb_empresa (empresa do MERCHANT_ID_KEETA do
        header X-App-MerchantId, senão a primeira com credencial). Vazio =
        mantém os do Software Service Zion definidos no __init__ (a Keeta
        usa o mesmo client pra todas as lojas)."""
        try:
            rows = db.query_all(
                'SELECT CLIENT_ID_KEETA, CLIENT_SECRET_KEETA, MERCHANT_ID_KEETA FROM tb_empresa'
            )
        except Exception:
            return

        rows = [r for r in rows if r['CLIENT_ID_KEETA'] and r['CLIENT_SECRET_KEETA']]

        rec = next((r for r in rows if merchantId and r['MERCHANT_ID_KEETA'] == merchantId), None)

        if rec is None and rows:
            rec = rows[0]

        if rec is not None:
            self.clientId = rec['CLIENT_ID_KEETA']
            self.clientSecret = rec['CLIENT_SECRET_KEETA']

    def validaAssinaturaWebhook(self, body: bytes, signature: str) -> bool:
        """X-App-Signature do newEvent = HMAC-SHA256 do corpo cru com o
        client secret, em base64 (doc OpenAPI da Keeta, /v1/newEvent)."""
        if not signature:
            return False

        mac = hmac.new(self.clientSecret.encode('utf-8'), body, hashlib.sha256).digest()

        return hmac.compare_digest(base64.b64encode(mac).decode('utf-8'), signature.strip())

    def _tokenValido(self) -> str:
        """access_token em cache por client_id (por worker) até 60s antes
        de expirar -- evita um oauth/token por evento."""
        cache = _TOKENS_KEETA.get(self.clientId)

        if cache and cache[1] > datetime.now().timestamp() + 60:
            return cache[0]

        token = self.getAuthentication()

        if not isinstance(token, accessToken):
            raise RuntimeError(f'Keeta oauth/token falhou: {token}')

        _TOKENS_KEETA[self.clientId] = (
            token.access_token,
            datetime.now().timestamp() + float(token.expires_in or 0)
        )

        return token.access_token

    def _requisicaoAssinada(self, metodo: str, url: str, payload=None) -> requests.Response:
        # Corpo serializado uma vez só e enviado com data= (byte a byte o
        # mesmo que foi assinado -- ver registerEndpoint). sort_keys deixa
        # no formato canônico (RFC 8785) que a doc da Keeta pede.
        body = '' if payload is None else json.dumps(
            payload, separators=(',', ':'), sort_keys=True, ensure_ascii=False
        )

        signature = self.generate_signature(
            Signature(url=url, query_params={}, request_body=body, client_secret=self.clientSecret)
        )

        headers = {
            "Authorization": f"Bearer {self._tokenValido()}",
            "X-App-Signature": signature
        }

        if payload is not None:
            headers["Content-Type"] = "application/json"

        return requests.request(
            metodo,
            url,
            data=body.encode('utf-8') if body else None,
            headers=headers,
            timeout=20
        )

    def buscaPedidoKeeta(self, orderId: str) -> dict:
        response = self._requisicaoAssinada('GET', f"{self.urlBase}v1/orders/{orderId}")

        if response.status_code != 200:
            raise RuntimeError(f'Keeta GET order {orderId}: {response.status_code} {response.text}')

        return response.json()

    def confirmaPedidoKeeta(self, orderId: str, numeroPedido: int) -> bool:
        payload = {
            "createdAt": datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'),
            "orderExternalCode": str(numeroPedido),
            "reason": "Aceite automatico Zion"
        }

        response = self._requisicaoAssinada(
            'POST', f"{self.urlBase}v1/orders/{orderId}/confirm", payload
        )

        if response.status_code not in (200, 202, 204):
            raise RuntimeError(f'Keeta confirm {orderId}: {response.status_code} {response.text}')

        return True

    def prefsWebhook(self) -> prefs:
        """Sem o robô, as prefs de impressão vêm do cfg/prefs.json (chaves
        acrescentadas pelo PREFS_DEFAULTS do main.py). Aceite sempre
        automático no webhook."""
        data = {}

        try:
            with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
                data = json.loads(fi.read())
        except Exception:
            pass

        return prefs(
            IMPRIMIR_PEDIDO_INTEGRADO_KEETA=bool(data.get('IMPRIMIR_PEDIDO_INTEGRADO_KEETA', True)),
            ACEITE_AUTOMATICO_KEETA=True,
            NUMERO_VIAS_IMPRESSAO_KEETA=int(data.get('NUMERO_VIAS_IMPRESSAO_KEETA', 1) or 1)
        )

    def gravaJsonKeeta(self, nome: str, data):
        try:
            pasta = os.path.normpath(f'{os.getcwd()}/Keeta/json')
            os.makedirs(pasta, exist_ok=True)

            with open(os.path.join(pasta, nome), 'w', encoding='utf-8') as fi:
                fi.write(json.dumps(data, ensure_ascii=False, default=str))
        except Exception:
            pass

    def _travaPedido(self, orderId: str) -> Optional[str]:
        """Trava entre os workers do uvicorn (arquivo criado com O_EXCL),
        pra Keeta reenviando o mesmo CREATED não gravar o pedido 2x.
        Trava com mais de 5 min é considerada abandonada."""
        pasta = os.path.normpath(f'{os.getcwd()}/Keeta/json')
        os.makedirs(pasta, exist_ok=True)

        nomeSeguro = ''.join(c for c in orderId if c.isalnum() or c in '-_')[:100]
        arquivo = os.path.join(pasta, f'lock_{nomeSeguro}')

        try:
            if os.path.exists(arquivo) and datetime.now().timestamp() - os.path.getmtime(arquivo) > 300:
                os.remove(arquivo)

            fd = os.open(arquivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)

            return arquivo
        except FileExistsError:
            return None

    def processaEventoWebhook(self, evento: dict, merchantId: str = ''):
        """Roda em background (thread do BackgroundTasks) depois do 204.
        Síncrono de propósito: as chamadas HTTP pra Keeta são bloqueantes e
        não podem travar o event loop do uvicorn."""
        eventType = (evento.get('eventType') or '').upper()
        orderId = evento.get('orderId') or ''

        self.gravaJsonKeeta(f'event_{orderId}_{eventType}_{evento.get("eventId") or ""}.json', evento)

        if not orderId:
            return

        self.carregaCredenciais(merchantId)

        if eventType == 'CREATED':
            trava = self._travaPedido(orderId)

            if trava is None:
                return

            try:
                order = self.buscaPedidoKeeta(orderId)

                self.gravaJsonKeeta(f'orderKeeta_{orderId}.json', order)

                numeroPedido = asyncio.run(self.integrarPedido(order, self.prefsWebhook()))

                if numeroPedido is not None:
                    self.confirmaPedidoKeeta(orderId, numeroPedido)
            finally:
                try:
                    os.remove(trava)
                except OSError:
                    pass

        elif eventType == 'CANCELLED':
            rec = db.query_one(
                'SELECT NUMERO_PEDIDO, STATUS_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_KEETA = %s',
                (orderId,)
            )

            if rec is None or rec['STATUS_PEDIDO'] == 5:
                return

            # Import tardio: views.pedido -> ... -> IFood.views.integracao
            # fecha ciclo se importado no topo (mesmo caso do cancelaPedidoZe).
            from views.pedido import pedidoDelivery
            from models.filtroPedido import filtroPedido

            asyncio.run(
                pedidoDelivery().cancelaPedido(
                    filtroPedido(FILTRO=str(rec['NUMERO_PEDIDO']), ORIGEM='Keeta', STATUS=[])
                )
            )


# access_token por client_id: (token, expira_em_timestamp). Por processo.
_TOKENS_KEETA = {}
