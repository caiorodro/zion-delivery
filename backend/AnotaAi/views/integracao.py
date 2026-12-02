from datetime import datetime, date, timedelta
import base64
import json
import platform
import time
import requests

from base.dataclass_utils import from_dict

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from AnotaAi.models.dadosAnotaAi import dadosAnotaAi
from AnotaAi.models.infoOrder import ModelInfoOrder
from AnotaAi.models.Order import Info, Model, Item, Payment

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.gravaPedidoComum import gravaPedidoComum
from base.produto import proximoCodigoProduto
from base.mapTable import mapEmpresa, mapProduto, mapCliente, mapEnderecoCliente

URL_GATEWAY_ANOTAAI = "https://gateway-partners.anota.ai/"
URL_PEDIDOS_ANOTAAI = f"{URL_GATEWAY_ANOTAAI}api-old/partnerauth/v2/"
URL_PEDIDOS_ANOTAAI_V1 = "https://api-parceiros.anota.ai/partnerauth/"
URL_OAUTH_ANOTAAI = f"{URL_GATEWAY_ANOTAAI}integ/integ-oauth-api/oauth-client/token"

# A AnotaAi exige User-Agent identificando o sistema que faz a chamada
# (formato "<serviço>/<versão> (<ambiente>; <runtime>)").
USER_AGENT_ANOTAAI = f"ZionDelivery/2.0 (production; Python/{platform.python_version()})"

# Intervalo mínimo exigido pela AnotaAi entre duas chamadas a /ping/list da
# mesma loja — abaixo disso a API pode bloquear/devolver 429.
INTERVALO_MINIMO_LISTA = 30

# Cache por processo (cada worker do uvicorn tem o seu): o access token OAuth
# vale 1 hora e a rota de token aceita só 15 requisições/minuto, então não dá
# para pedir um token novo a cada polling. Idem para a lista de pedidos, que
# só pode ser consultada a cada 30s — entre uma consulta e outra os pedidos
# pendentes saem do cache.
_cacheToken = {'clientId': None, 'accessToken': None, 'expiraEm': 0.0}
_cacheLista = {'pageId': None, 'consultadoEm': 0.0, 'docs': []}

class OperacaoAnotaAi:
    def __init__(self):
        self.empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        # Na v2 o token da loja (Portal de Integração) não vai mais no
        # Authorization: dele só se usa o claim `idpage`, enviado no header
        # x-page-id. A autenticação é o access token OAuth do parceiro (Zion),
        # com CLIENT_ID_ANOTAAI/CLIENT_SECRET_ANOTAAI da tb_empresa.
        self.idLoja = self.empresa.ID_LOJA_ANOTAAI
        self.token = self.empresa.TOKEN_ANOTAAI if self.empresa.TOKEN_ANOTAAI is not None else ''
        self.pageId = self.getPageId()

        self.clientId = self.empresa.CLIENT_ID_ANOTAAI or ''
        self.clientSecret = self.empresa.CLIENT_SECRET_ANOTAAI or ''

        # Sem as credenciais OAuth preenchidas a loja segue na v1 (token da
        # loja direto no Authorization), para o deploy não parar quem ainda
        # não foi configurado.
        self.v2 = len(self.clientId) > 0 and len(self.clientSecret) > 0

        self.urlBase = URL_PEDIDOS_ANOTAAI if self.v2 else URL_PEDIDOS_ANOTAAI_V1

    def getPageId(self) -> str:
        # O token da loja é um JWT; o payload (parte do meio) traz
        # {"idpartner": ..., "idpage": ..., "iat": ...}.
        try:
            payload = self.token.split('.')[1]
            payload += '=' * (-len(payload) % 4)

            dados = json.loads(base64.urlsafe_b64decode(payload))

            if dados.get('idpage'):
                return dados['idpage']
        except:
            pass

        # Token inválido/vazio: aceita o idpage digitado direto no ID da loja
        return self.idLoja if self.idLoja is not None else ''

    def getAccessToken(self, renovar: bool = False) -> str:
        if not renovar and _cacheToken['clientId'] == self.clientId and \
                _cacheToken['accessToken'] and time.time() < _cacheToken['expiraEm']:
            return _cacheToken['accessToken']

        result = requests.post(
            url=URL_OAUTH_ANOTAAI,
            data={
                "grant_type": "client_credentials",
                "client_id": self.clientId,
                "client_secret": self.clientSecret
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": USER_AGENT_ANOTAAI
            }
        )

        if result.status_code not in [200]:
            print(result.status_code, result.text)

            raise Exception(f'AnotaAi: falha ao obter access token OAuth ({result.status_code}) {result.text}')

        oJson = result.json()

        # Renova 5 minutos antes de expirar
        _cacheToken['clientId'] = self.clientId
        _cacheToken['accessToken'] = oJson['accessToken']
        _cacheToken['expiraEm'] = time.time() + int(oJson.get('expiresIn', 3600)) - 300

        return _cacheToken['accessToken']

    def getHeaders(self, renovarToken: bool = False) -> dict:
        if not self.v2:
            return {
                "Authorization": self.token,
                "Accept": "application/json"
            }

        return {
            "Authorization": f"Bearer {self.getAccessToken(renovarToken)}",
            "x-page-id": self.pageId,
            "Accept": "application/json",
            "User-Agent": USER_AGENT_ANOTAAI,
            # Obrigatório em toda chamada ao gateway, inclusive sem corpo
            "Content-Length": "0"
        }

    def get(self, route: str, params: dict = None) -> requests.Response:
        result = requests.get(
            url=f'{self.urlBase}{route}',
            params=params,
            headers=self.getHeaders()
        )

        # Token revogado/expirado antes do previsto: renova e tenta de novo
        if self.v2 and result.status_code == 401:
            result = requests.get(
                url=f'{self.urlBase}{route}',
                params=params,
                headers=self.getHeaders(renovarToken=True)
            )

        return result

    async def listaPedidos(self) -> list:
        if _cacheLista['pageId'] == self.pageId and \
                time.time() - _cacheLista['consultadoEm'] < INTERVALO_MINIMO_LISTA:
            return _cacheLista['docs']

        _cacheLista['pageId'] = self.pageId
        _cacheLista['consultadoEm'] = time.time()
        _cacheLista['docs'] = []

        result = self.get("ping/list")

        if result.status_code not in [200]:
            print(result.status_code, result.text)

            return []

        oJson = result.json()

        try:
            root = from_dict(ModelInfoOrder, oJson)

            if root.success == False:
                return []
        except:
            return []

        _cacheLista['docs'] = oJson['info']['docs']

        return _cacheLista['docs']

    async def checkNewOrders(self) -> bool:
        if len(self.token) == 0:
            return False

        docs = await self.listaPedidos()

        for item in docs:
            result = await self.getOrderById(item['_id'])

            if result is None:
                continue

            order = result.info

            hoje = datetime.today()

            toAdd = await self.getHoursToAdd(hoje.hour)

            hoje = hoje + timedelta(hours=toAdd)

            existing = db.query_all(
                'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE NUMERO_PEDIDO_DELIVERY = %s AND ORIGEM = %s',
                (order.shortReference, 'Anotaai')
            )

            if any(existing):
                continue

            return await self.parseAnotaAi(order)

        return False

    async def getOrderById(self, id: str) -> Model:

        result = self.get(f"ping/get/{id}")

        if result.status_code not in [200]:
            return None

        oJson = result.json()

        order = from_dict(Model, oJson)

        if order.success == False:
            return None

        return order

    async def buscaCaixaDelivery(self, dataPedido: datetime, empresa: any):
        return buscaCaixaDeliveryAberto(empresa)

    async def gravaNovoCliente(self, order: Info, empresa: any) -> tuple:
        customer = order.customer
        address = order.deliveryAddress

        idEmpresa = empresa.ID_EMPRESA

        endereco = address.formattedAddress if address is not None else empresa.ENDERECO
        numeroEndereco = address.streetNumber if address is not None else 'SN'
        complemento = address.complement if address is not None else ''
        bairro = address.neighborhood if address is not None else empresa.BAIRRO
        cidade = address.city if address is not None else empresa.CIDADE
        uf = address.state if address is not None else empresa.UF
        cep = address.postalCode if address is not None else empresa.CEP

        lat = 0.00
        lng = 0.00

        try:
            lat = order.deliveryAddress.coordinates.latitude
            lng = order.deliveryAddress.coordinates.longitude
        except:
            pass

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                     BAIRRO_CLIENTE, CEP_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.stringMax(customer.name, 120).upper(),
                "",
                self.stringMax(customer.phone, 20),
                idEmpresa,
                self.stringMax(endereco, 200),
                self.stringMax(numeroEndereco, 12),
                self.stringMax(complemento, 50),
                self.stringMax(bairro, 150),
                self.stringMax(cep, 9),
                self.stringMax(cidade, 80),
                self.stringMax(uf, 2),
                self.stringMax(customer.taxPayerIdentificationNumber, 15),
            )

            ID_CLIENTE = db.execute_in(conn, sqlCliente, paramsCliente)

            sqlEndereco = '''
                INSERT INTO tb_endereco_cliente
                    (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                     BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsEndereco = (
                ID_CLIENTE,
                self.stringMax(endereco, 200),
                self.stringMax(numeroEndereco, 12),
                self.stringMax(complemento.upper(), 50),
                cep,
                self.stringMax(bairro, 150),
                self.stringMax(cidade, 80),
                uf,
                idEmpresa,
                lat,
                lng,
            )

            ID_ENDERECO = db.execute_in(conn, sqlEndereco, paramsEndereco)

        return (ID_CLIENTE, ID_ENDERECO)

    async def gravaNovoEndereco(self, ID_CLIENTE, order: Info, empresa: any) -> int:
        address = order.deliveryAddress

        if address is None:
            address = order.deliveryAddress

        idEmpresa = empresa.ID_EMPRESA

        endereco = address.formattedAddress if address is not None else empresa.ENDERECO
        numeroEndereco = address.streetNumber if address is not None else 'SN'
        complemento = address.complement if address is not None else ''
        bairro = address.neighborhood if address is not None else empresa.BAIRRO
        cidade = address.city if address is not None else empresa.CIDADE
        uf = address.state if address is not None else empresa.UF
        cep = address.postalCode if address is not None else empresa.CEP

        lat = 0.00
        lng = 0.00

        try:
            lat = address.coordinates.latitude
            lng = address.coordinates.longitude
        except:
            pass

        sql = '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            ID_CLIENTE,
            self.stringMax(endereco, 200),
            self.stringMax(numeroEndereco, 12),
            self.stringMax(complemento.upper(), 50),
            cep,
            self.stringMax(bairro, 150),
            self.stringMax(cidade, 80),
            uf,
            idEmpresa,
            lat,
            lng,
        )

        ID_ENDERECO = db.execute(sql, params)

        return ID_ENDERECO

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1

        return str1[0: max]

    async def getProdutoAnotaAi(self, item: any, idEmpresa: int):
        code = item.externalId if isinstance(item, Item) else ''

        if code is None:
            code = ''

        if len(code) > 20:
            code = code[0: 20]

        # Item sem externalId (e todo subitem) chega com code vazio: não pode
        # buscar por CODIGO_ANOTAAI = '', senão casa com qualquer produto
        # que outra integração gravou com código vazio (iFood grava '').
        if len(code) > 0:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_ANOTAAI = %s',
                (code,),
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

        with db.transaction() as conn:
            sql = '''
                INSERT INTO tb_produto (
                    CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, PRECO_BALCAO,
                    PRODUTO_ATIVO, ID_TRIBUTO, PRECO_VENDA, ID_FAMILIA, ID_EMPRESA, FOTO_PRODUTO,
                    FOTO2_PRODUTO, PRECO_CUSTO, ARQUIVO_FOTO, ARQUIVO2_FOTO, ORDEM_RELEVANCIA,
                    NCM, CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE,
                    PRECO_ATACADO, PRECO_DELIVERY, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER,
                    CODIGO_WABIZ, DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP,
                    CODIGO_ZE, CODIGO_ANOTAAI
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
            '''
            params = (
                proximoCodigoProduto(), '', self.stringMax(item.name, 150), item.price, 0, idTributo, item.price,
                idFamilia, idEmpresa, None, None, 0, '', '', 0, '', '', 0, 0, 0, '', 0, 0, 0, '',
                '', '', 0, '', '', '', 0, '', code or None,
            )

            idNovoProduto = db.execute_in(conn, sql, params)

            rec = db.query_all_in(
                conn,
                'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
                (idNovoProduto,),
                map_cls=mapProduto
            )

        return rec[0]

    async def trataFormaPagtoAnotaAi(self, formaPagto: str) -> str:

        if 'ONLINE' in formaPagto.upper() and 'PIX' in formaPagto.upper():
            formaPagto = 'PIX-ONLINE'

        elif 'ONLINE' in formaPagto.upper() and 'NUBANK' in formaPagto.upper():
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

    async def parseAnotaAi(self, order: Info) -> int:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte')

        def adjustChangeFor(item: Payment):
            item.changeFor = 0

        [adjustChangeFor(item) for item in order.payments if item.changeFor is None]

        PRODUTOS = sum([item.total for item in order.items])
        DESCONTO = sum([item.amount for item in order.discounts])
        TAXA_ENTREGA = order.deliveryFee
        CAIXINHA = 0
        TROCO = sum([item.changeFor for item in order.payments])
        TOTAL = order.total

        TROCO = TROCO - TOTAL if TROCO > TOTAL else 0

        dHora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        dEntrega = dHora

        idCaixa = await self.buscaCaixaDelivery(date.today(), empresa)

        COMENTARIOS = order.observation if isinstance(order.observation, str) else ''

        clienteEndereco = None

        isDocument = isinstance(order.customer.taxPayerIdentificationNumber, str)

        cpf = 'ISENTO'

        lat = 0.00
        lng = 0.00

        try:
            lat = order.deliveryAddress.coordinates.latitude
            lng = order.deliveryAddress.coordinates.longitude
        except:
            pass

        if isDocument and len(order.customer.taxPayerIdentificationNumber) > 0:
            cpf = order.customer.taxPayerIdentificationNumber

            cliente = db.query_one(
                'SELECT * FROM tb_cliente WHERE CPF = %s',
                (cpf,),
                map_cls=mapCliente
            )

            if cliente is not None:
                idCliente = cliente.ID_CLIENTE
            else:
                clienteEndereco = await self.gravaNovoCliente(
                    order,
                    empresa
                )

                idCliente = clienteEndereco[0]

            endereco = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND LATITUDE = %s AND LONGITUDE = %s',
                (idCliente, lat, lng),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)

            elif len(endereco) == 0:
                idEndereco = await self.gravaNovoEndereco(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente(order, empresa)

        origem = 'AnotaAi'

        formaPagto = '|'.join([item.name for item in order.payments])

        if len(formaPagto) > 30:
            formaPagto = formaPagto[0:30]

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        if len(list(filter(lambda e: e.prepaid == True, order.payments))) > 0:
            COMENTARIOS = COMENTARIOS.replace(receber, " | PAGO, NAO COBRAR DO CLIENTE")

        lat = 0.00
        lng = 0.00

        address = order.deliveryAddress

        endereco = address.formattedAddress if address is not None else empresa.ENDERECO
        numeroEndereco = address.streetNumber if address is not None else 'SN'
        complemento = address.complement if address is not None else ''
        bairro = address.neighborhood if address is not None else empresa.BAIRRO

        endereco = ''.join([
            endereco, ', ',
            numeroEndereco, ' ',
            complemento
        ])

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
            CPF=self.stringMax(cpf, 15),
            IE='',
            NOME_CLIENTE=self.stringMax(order.customer.name, 120),
            ENDERECO_CLIENTE=self.stringMax(endereco, 200),
            BAIRRO_CLIENTE=self.stringMax(bairro, 150),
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
            TOTAL_PEDIDO=TOTAL,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte['ID_TRANSPORTE'],
            INFO_ADICIONAL=COMENTARIOS,
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=order.shortReference,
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

        for item in order.items:

            rec = await self.getProdutoAnotaAi(
                item,
                empresa.ID_EMPRESA
                )

            unitPrice = item.price

            if item.externalId is None:
                item.externalId = ''

            if len(item.externalId) > 25:
                item.externalId = item.externalId[0: 25]

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.externalId,
                    QTDE=item.quantity,
                    PRECO_UNITARIO=unitPrice,
                    VALOR_TOTAL=item.quantity * unitPrice,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

            for subitem in item.subItems:
                rec = await self.getProdutoAnotaAi(
                    subitem,
                    empresa.ID_EMPRESA
                    )

                if len(subitem.externalCode) > 25:
                    subitem.externalCode = subitem.externalCode[0: 25]

                unitPrice = subitem.price

                items.append(
                    itemPedido(
                        NUMERO_ITEM=0,
                        NUMERO_PEDIDO=0,
                        ID_PRODUTO=rec.ID_PRODUTO,
                        CODIGO_PRODUTO=subitem.externalCode,
                        QTDE=subitem.quantity,
                        PRECO_UNITARIO=unitPrice,
                        VALOR_TOTAL=subitem.quantity * unitPrice,
                        ID_TRIBUTO=rec.ID_TRIBUTO,
                        OBS_ITEM=subitem.name,
                        ID_ITEM_LOCAL=0,
                        ID_TERMINAL=0
                    )
                )

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=dHora,
                FORMA_PAGTO=await self.trataFormaPagtoAnotaAi(formaPagto),
                VALOR_PAGO=pedido.TROCO if pedido.TROCO > pedido.TOTAL_PEDIDO else pedido.TOTAL_PEDIDO,
                ORIGEM=origem,
                ID_CAIXA=idCaixa,
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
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

        # Fila do botImpressao: respeita tb_empresa.SEM_IMPRESSAO_PEDIDO.
        # Só deixa de enfileirar quando está marcado '1' -- NULL/vazio
        # continua imprimindo, como sempre foi.
        if str(empresa.SEM_IMPRESSAO_PEDIDO or '').strip() != '1':
            db.execute(
                'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                (numeroPedido, 0)
            )

        return numeroPedido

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
            # pago só com as formas configuradas.
            fechado = aplicaFechamentoFormaPagto(order.pedido, order.pagamento, formasOriginais)

            numeroPedido = await self.insereNovoPedido(order.pedido, conn=conn)

            for item in order.itemsPedido:
                item.NUMERO_PEDIDO = numeroPedido

            for item in order.pagamento:
                item.NUMERO_PEDIDO = numeroPedido

            for item in order.itemsPedido:
                await self.gravaItensPedido(item, conn=conn)

            for item in order.pagamento:
                await self.gravaPagamentos(item, conn=conn)

            # Aqui o estoque/financeiro só são gravados no finalizaPedido;
            # pedido que já entra fechado não passa por lá, então faz agora.
            if fechado:
                gravador = gravaPedidoComum()

                for item in order.itemsPedido:
                    await gravador.baixaEstoque(item, 1, conn=conn)

                for pagamento in order.pagamento:
                    await gravador.gravaFinanceiro(order.pedido, order.itemsPedido, pagamento, conn=conn)

        return numeroPedido

    async def insereNovoPedido(self, pedido: pedidoZion, conn=None) -> int:
        # NUMERO_VENDA é sequencial por ID_CAIXA + ORIGEM (mesmo
        # comentário/lock de IFood/views/integracao.py).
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

    async def buscaDadosAnotaAi(self) -> dadosAnotaAi:
        query = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        retorno = dadosAnotaAi(
            URL=URL_PEDIDOS_ANOTAAI,
            ID_LOJA='' if query.ID_LOJA_ANOTAAI is None else query.ID_LOJA_ANOTAAI,
            TOKEN='' if query.TOKEN_ANOTAAI is None else query.TOKEN_ANOTAAI
        )

        return retorno

    async def salvaDadosAnotaAi(self, dados: dadosAnotaAi):
        db.execute(
            'UPDATE tb_empresa SET ID_LOJA_ANOTAAI = %s, TOKEN_ANOTAAI = %s',
            (dados.ID_LOJA, dados.TOKEN)
        )

    async def getHoursToAdd(self, currentHour: int) -> int:
        table1 = [
            (0, -16),
            (1, -17),
            (2, -18),
            (3, -19),
            (23, -15),
            (22, -14),
            (21, -13),
            (20, -12),
            (19, -11),
            (18, -10),
            (17, -9),
            (16, -8),
            (15, -7),
            (14, -6),
            (13, -5),
            (12, -4),
            (11, -3),
            (10, -2),
            (9, -1),
            (8, 0)
        ]

        retorno = list(
            filter(lambda e: e[0] == currentHour, table1)
        )

        return retorno[0][1] if len(retorno) > 0 else 0
