"""Cliente de backend da interface lite. Chama exatamente os mesmos
endpoints que views/delivery.py e views/caixa.py já usam -- nenhuma
rota nova, nenhuma lógica de negócio nova. Só reorganiza as chamadas
num lugar só, sem a UI em volta, pra ficar fácil de auditar "isso bate
com o app antigo" endpoint por endpoint.
"""

import json
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import List, Optional

from base.server import zionAPI
from base.utils import utils as _utils
from api.caixa import caixa as apiCaixa

from models.filtroPedidoDelivery import filtroPedidoDelivery
from models.filtroPedido import filtroPedido
from models.listaDePedido import listaDePedido
from models.pedidoCliente import pedidoCliente
from models.filtroNumeroPedido import filtroNumeroPedido
from models.editPedido import editPedido, editItemPedido, editPedidoPagamento
from models.pagamentoPedido import pagamentoPedido
from models.filtroIDPagamento import filtroIDPagamento
from models.comboProduto import comboProduto
from models.numeroItemPedido import numeroItemPedido
from models.itemPedido import itemPedido
from models.comboCliente import comboCliente
from models.comboEndereco import comboEndereco
from models.filtroCliente import filtroCliente
from models.filtroEndereco import filtroEndereco
from models.pedido import pedido as pedidoNovo
from models.pedidoPagamento import pedidoPagamento as pedidoPagamentoNovo
from models.impressaoPedido import IMPRESSAO_PEDIDO
from models.OrderZion import Order
from models.filtroSangria import filtroSangria
from models.filtroReforco import filtroReforco
from models.sangria import sangria as sangriaRec
from models.reforco import reforco as reforcoRec
from models.listaSangria import listaSangria
from models.listaReforco import listaReforco
from models.listaFormaPagto import listaFormaPagto
from models.filtroFormaPagto import filtroFormaPagto
from models.TOTAL_PEDIDO import TOTAL_PEDIDO
from models.comboTransporte import comboTransporte
from models.filtroTransporte import filtroTransporte
from models.pedidoTransporte import pedidoTransporte
from models.aberturaCaixa import aberturaCaixa
from models.listaDeUsuario import listaDeUsuario
from models.listaDeCaixa import listaDeCaixa
from models.filtroCAIXA import filtroCAIXA
from models.fechamentoCaixa import fechamentoCaixa as fCX
from models.dadosFechamento import dadosFechamento
from models.statusDePedido import statusDePedido
from models.dadosPedido import dadosPedido

utils = _utils()


def _extractPriceValue(data) -> Optional[float]:
    """Mesma extração tolerante de views/delivery.py::_extractPriceValue
    -- /buscaPrecoGrade pode responder um número puro, uma string
    (inclusive JSON embutido) ou um dict/lista com a chave do preço em
    nomes variados, dependendo da grade de preço configurada."""
    if isinstance(data, (int, float)):
        return float(data)

    if isinstance(data, str):
        txt = data.strip()

        try:
            return _extractPriceValue(json.loads(txt))
        except Exception:
            pass

        try:
            return utils.toNumber(txt)
        except Exception:
            return None

    if isinstance(data, list):
        for item in data:
            found = _extractPriceValue(item)

            if isinstance(found, (int, float)):
                return float(found)

        return None

    if isinstance(data, dict):
        for key in ('PRECO', 'PRECO_UNITARIO', 'PRECO_BALCAO', 'PRECO_VENDA', 'VALOR'):
            if key in data:
                found = _extractPriceValue(data[key])

                if isinstance(found, (int, float)):
                    return float(found)

        for item in data.values():
            found = _extractPriceValue(item)

            if isinstance(found, (int, float)):
                return float(found)

    return None


class LiteAPI:
    def __init__(self):
        self.api = zionAPI()
        self.cx = apiCaixa()
        self._formasPagtoCache = []

    # -- pedidos ----------------------------------------------------

    def listaPedidos(
        self,
        filtro_texto: str = '',
        origem: str = 'Todos',
        status_ids: Optional[List[int]] = None,
        periodo_inicial: Optional[str] = None,
        periodo_final: Optional[str] = None,
    ) -> List[listaDePedido]:
        hoje = datetime.strftime(datetime.now(), '%d/%m/%Y')
        ontem = datetime.strftime(datetime.now() - timedelta(days=1), '%d/%m/%Y')

        filtro = filtroPedidoDelivery(
            FILTRO=filtro_texto or '',
            ORIGEM=origem or 'Todos',
            STATUS=status_ids if status_ids else [0],
            PERIODO_INICIAL=periodo_inicial or ontem,
            PERIODO_FINAL=periodo_final or hoje,
        )

        result = self.api.makeRequest('get', f'{self.api.url}listaPedidos', filtro.__dict__)

        if result is None or result.status_code != 200:
            raise Exception('Não foi possível carregar os pedidos')

        return [utils.fromDict(listaDePedido, item) for item in (result.json() or [])]

    def getOrigem(self) -> List[str]:
        result = self.api.makeRequest('get', f'{self.api.url}getOrigem', None)

        if result is None or result.status_code != 200:
            return []

        return result.json() or []

    def getStatusPedido(self) -> List[statusDePedido]:
        result = self.api.makeRequest('get', f'{self.api.url}getStatusPedido', None)

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(statusDePedido, item) for item in (result.json() or [])]

    def despachaPedido(self, numero_pedido: int, origem: str):
        result = self.api.makeRequest(
            'post', f'{self.api.url}despachaPedido',
            filtroPedido(FILTRO=str(numero_pedido), ORIGEM=origem, STATUS=[]).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def finalizaPedido(self, numero_pedido: int, nome_cliente: str):
        result = self.api.makeRequest(
            'post', f'{self.api.url}finalizaPedido',
            pedidoCliente(NUMERO_PEDIDO=numero_pedido, NOME_CLIENTE=nome_cliente).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def cancelaPedido(self, numero_pedido: int, origem: str, reason_id_99: Optional[int] = None):
        payload = filtroPedido(FILTRO=str(numero_pedido), ORIGEM=origem, STATUS=[]).__dict__

        # Motivo da lista da 99 (só pedido 99Food); sem ele o backend usa 1050.
        if reason_id_99 is None:
            payload.pop('REASON_ID_99', None)
        else:
            payload['REASON_ID_99'] = int(reason_id_99)

        result = self.api.makeRequest('post', f'{self.api.url}cancelaPedido', payload)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def getComandaPedido(self, numero_pedido: int) -> Optional[dict]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}getComandaPedido',
            {'NUMERO_PEDIDO': numero_pedido}
        )

        if result is None or result.status_code != 200:
            return None

        return result.json()

    def getPedido(self, numero_pedido: int) -> editPedido:
        result = self.api.makeRequest(
            'get', f'{self.api.url}getPedido',
            filtroPedido(FILTRO=str(numero_pedido), ORIGEM='', STATUS=[]).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception('Não foi possível carregar o pedido')

        dados = result.json()
        pedido = utils.fromDict(editPedido, dados)
        pedido.ITEMS = [utils.fromDict(editItemPedido, item) for item in dados.get('ITEMS', [])]
        pedido.PAGAMENTOS = [utils.fromDict(editPedidoPagamento, item) for item in dados.get('PAGAMENTOS', [])]

        return pedido

    def savePedido(
        self,
        numero_pedido: int,
        id_cliente: int,
        id_endereco: int,
        id_transporte: int,
        taxa_entrega: float,
        adicional: float,
        desconto: float,
        info_adicional: str,
        total_produtos: float,
    ):
        rec = dadosPedido(
            NUMERO_PEDIDO=numero_pedido,
            ID_CLIENTE=id_cliente,
            ID_ENDERECO=id_endereco,
            ID_TRANSPORTE=id_transporte,
            TAXA_ENTREGA=taxa_entrega,
            ADICIONAL=adicional,
            DESCONTO=desconto,
            INFO_ADICIONAL=info_adicional,
            TOTAL_PRODUTOS=total_produtos,
        )

        result = self.api.makeRequest('post', f'{self.api.url}savePedido', rec.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def getTotalPedido(self, numero_pedido: int) -> TOTAL_PEDIDO:
        result = self.api.makeRequest(
            'get', f'{self.api.url}getTotalPedido',
            filtroNumeroPedido(NUMERO_PEDIDO=numero_pedido).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception('Não foi possível obter o total do pedido')

        return utils.fromDict(TOTAL_PEDIDO, result.json())

    def listaPagamentos(self, numero_pedido: int) -> List[pagamentoPedido]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}listaPagamentos',
            filtroNumeroPedido(NUMERO_PEDIDO=numero_pedido).__dict__
        )

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(pagamentoPedido, item) for item in (result.json() or [])]

    def addItemPagamento(self, rec: pagamentoPedido):
        result = self.api.makeRequest('post', f'{self.api.url}addItemPagamento', rec.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def deleteItemPagamento(self, id_pagamento: int):
        result = self.api.makeRequest(
            'post', f'{self.api.url}deleteItemPagamento',
            filtroIDPagamento(ID_PAGAMENTO=id_pagamento).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def getListaDeProdutos(self) -> List[comboProduto]:
        result = self.api.makeRequest('get', f'{self.api.url}get_Lista_de_Produtos', None)

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(comboProduto, item) for item in (result.json() or [])]

    def addItem(self, numero_pedido: int, id_produto: int, qtde: int, preco: float = 0):
        # preco > 0: preço digitado na tela (o backend respeita). 0 = o
        # backend usa o PRECO_BALCAO do produto, como sempre foi.
        rec = itemPedido(
            NUMERO_ITEM=0,
            NUMERO_PEDIDO=numero_pedido,
            ID_PRODUTO=id_produto,
            CODIGO_PRODUTO='',
            QTDE=qtde,
            PRECO_UNITARIO=float(preco or 0),
            VALOR_TOTAL=round(float(preco or 0) * qtde, 2),
            ID_TRIBUTO=0,
            OBS_ITEM='',
            ID_ITEM_LOCAL=0,
            ID_TERMINAL=0,
        )

        result = self.api.makeRequest('post', f'{self.api.url}addItem', rec.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def deletaItemPedido(self, numero_item: int):
        result = self.api.makeRequest(
            'post', f'{self.api.url}deletaItemPedido',
            numeroItemPedido(NUMERO_ITEM=numero_item).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def buscaCliente(self, filtro: str) -> List[comboCliente]:
        result = self.api.makeRequest('get', f'{self.api.url}buscaCliente', filtroCliente(FILTRO=filtro).__dict__)

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(comboCliente, item) for item in (result.json() or [])]

    def buscaEndereco(self, id_cliente: int, filtro: str = '') -> List[comboEndereco]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}buscaEndereco',
            filtroEndereco(ID_CLIENTE=id_cliente, FILTRO=filtro).__dict__
        )

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(comboEndereco, item) for item in (result.json() or [])]

    def buscaPrecoGrade(self, id_produto: int, qtde) -> Optional[float]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}buscaPrecoGrade',
            {'ID_PRODUTO': id_produto, 'QTDE': qtde}
        )

        if result is None or result.status_code != 200:
            return None

        try:
            payload = result.json()
        except Exception:
            payload = result.text

        return _extractPriceValue(payload)

    def saveOrder(
        self,
        id_caixa: int,
        id_cliente: int,
        nome_cliente: str,
        telefone_cliente: str,
        endereco_cliente: str,
        id_endereco: int,
        id_transporte: int,
        itens: list,
        pagamentos: list,
        taxa_entrega: float,
        adicional: float,
        desconto: float,
        info_adicional: str,
        total_produtos: float,
        total_pedido: float,
    ):
        agora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

        rec = pedidoNovo(
            NUMERO_PEDIDO=0,
            DATA_HORA=agora,
            DATA_ENTREGA=agora,
            DATA_HORA_AGENDA=agora,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA=agora,
            TEMPO_MOTOBOY_CAMINHO=agora,
            ID_CLIENTE=id_cliente,
            ID_ENDERECO=id_endereco,
            CPF='',
            IE='',
            NOME_CLIENTE=nome_cliente,
            ENDERECO_CLIENTE=endereco_cliente,
            BAIRRO_CLIENTE='',
            TELEFONE_CLIENTE=telefone_cliente,
            LATITUDE=0,
            LONGITUDE=0,
            ORIGEM='Delivery próprio',
            ID_CAIXA=id_caixa,
            STATUS_PEDIDO=8,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=0,
            TIPO_ADICIONAL='% geral',
            TOTAL_PRODUTOS=total_produtos,
            TROCO=0,
            DESCONTO=desconto,
            ADICIONAL=adicional,
            TAXA_ENTREGA=taxa_entrega,
            TOTAL_PEDIDO=total_pedido,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=id_transporte if id_transporte else -1,
            INFO_ADICIONAL=info_adicional,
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
            TEMPO_ATENDIMENTO_ROBO=agora,
            TEMPO_ENTREGA_PEDIDO=agora,
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0,
        )

        pagamentosRec = [
            pedidoPagamentoNovo(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=agora,
                FORMA_PAGTO=p['DESCRICAO_FORMA'],
                VALOR_PAGO=p['VALOR_PAGO'],
                ID_CAIXA=id_caixa,
                ORIGEM='Delivery próprio',
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA='',
            )
            for p in pagamentos
        ]

        order = Order(
            pedido=rec,
            itemsPedido=itens,
            pagamento=pagamentosRec,
            impressaoPedido=IMPRESSAO_PEDIDO(
                IMPRESSAO_NAO_FISCAL=0,
                IMPRESSAO_FISCAL=0,
                NUMERO_IMPRESSORA=0,
                NUMERO_VIAS=1,
            ),
        )

        result = self.api.makeRequest('post', f'{self.api.url}saveOrder', asdict(order))

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def listaFormaPagto(self) -> List[listaFormaPagto]:
        # Formas de pagamento quase nunca mudam -- antes eram buscadas do
        # backend de novo a cada card aberto (abre_historico) e a cada
        # pedido novo. Busca uma vez por sessão; lista vazia (falha) não
        # fica em cache, tenta de novo na próxima.
        if not self._formasPagtoCache:
            self._formasPagtoCache = self.cx.listFormaPagto(filtroFormaPagto(NOME=''))

        return self._formasPagtoCache

    def listaTodosTransportes(self) -> List[comboTransporte]:
        result = self.api.makeRequest('get', f'{self.api.url}buscaTransporte', filtroTransporte(FILTRO='').__dict__)

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(comboTransporte, item) for item in (result.json() or [])]

    def alteraTransporteDoPedido(self, numero_pedido: int, id_transporte: int):
        result = self.api.makeRequest(
            'post', f'{self.api.url}alteraTransporteDoPedido',
            pedidoTransporte(NUMERO_PEDIDO=numero_pedido, ID_TRANSPORTE=id_transporte).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    # -- caixa ----------------------------------------------------

    def listCaixa(self) -> List[listaDeCaixa]:
        import asyncio
        return asyncio.run(self.cx.listCaixa())

    def listUsuario(self) -> List[listaDeUsuario]:
        return self.cx.listUsuario()

    def gravaAberturaCaixa(self, id_usuario: int, valor_abertura: float, data_abertura: str) -> int:
        import asyncio
        return asyncio.run(self.cx.gravaAberturaCaixa(
            aberturaCaixa(
                ID_ABERTURA=0,
                DATA_ABERTURA=data_abertura,
                ID_USUARIO=id_usuario,
                VALOR_ABERTURA=valor_abertura,
            )
        ))

    def getCaixa(self, id_caixa: int) -> listaDeCaixa:
        return self.cx.getCaixa(id_caixa)

    def getResumoImpressaoFechamento(self, id_caixa: int) -> dict:
        result = self.api.makeRequest(
            'get', f'{self.api.url}getResumoImpressaoFechamento',
            filtroCAIXA(ID_CAIXA=id_caixa).__dict__
        )

        if result is None or result.status_code != 200:
            raise Exception('Não foi possível obter o resumo do caixa')

        return result.json()

    def gravaFechamentoCaixa(self, id_abertura: int, forma_pagto: str, valor_fechamento: float, diferenca: float) -> dadosFechamento:
        dados = fCX(
            ID_ABERTURA=id_abertura,
            FORMA_PAGTO=forma_pagto,
            VALOR_FECHAMENTO=valor_fechamento,
            DATA_FECHAMENTO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            DIFERENCA=diferenca,
            ID_FECHAMENTO_LOCAL=0,
            ID_TERMINAL=0,
        )

        result = self.api.makeRequest('post', f'{self.api.url}gravaFechamentoCaixa', dados.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

        return utils.fromDict(dadosFechamento, result.json())

    def listaSangria(self, id_caixa: int, data_abertura: str) -> List[listaSangria]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}listaSangria',
            filtroSangria(DATA_SANGRIA=data_abertura[0:10], ID_CAIXA=id_caixa).__dict__
        )

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(listaSangria, item) for item in (result.json() or [])]

    def gravaSangria(self, id_caixa: int, descricao: str, valor: float):
        rec = sangriaRec(
            ID_SANGRIA=0,
            DATA_SANGRIA=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            DESCRICAO_SANGRIA=descricao,
            ID_USUARIO=0,
            VALOR_SANGRIA=valor,
            ID_SANGRIA_LOCAL=0,
            ID_TERMINAL=0,
            ID_ABERTURA=id_caixa,
        )

        result = self.api.makeRequest('post', f'{self.api.url}gravaSangria', rec.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    def listaReforco(self, id_caixa: int, data_abertura: str) -> List[listaReforco]:
        result = self.api.makeRequest(
            'get', f'{self.api.url}listaReforco',
            filtroReforco(DATA_REFORCO=data_abertura[0:10], ID_CAIXA=id_caixa).__dict__
        )

        if result is None or result.status_code != 200:
            return []

        return [utils.fromDict(listaReforco, item) for item in (result.json() or [])]

    def gravaReforco(self, id_caixa: int, descricao: str, valor: float):
        rec = reforcoRec(
            ID_REFORCO=0,
            DATA_REFORCO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            DESCRICAO_REFORCO=descricao,
            ID_USUARIO=0,
            VALOR_REFORCO=valor,
            ID_REFORCO_LOCAL=0,
            ID_TERMINAL=0,
            ID_ABERTURA=id_caixa,
        )

        result = self.api.makeRequest('post', f'{self.api.url}gravaReforco', rec.__dict__)

        if result is None or result.status_code != 200:
            raise Exception(result.text if result is not None else 'Sem resposta do servidor')

    # -- fiscal (NFC-e via Zeus) --------------------------------------

    def getTributosCompletos(self) -> dict:
        """{ID_TRIBUTO: {...}} pronto pro Zeus (NFCeZeus.emitirAutomatico),
        mesma chamada que views/delivery.py::emiteNFCe_Zeus já faz."""
        return {item.ID_TRIBUTO: item.__dict__ for item in self.cx.getTributosCompletos()}
