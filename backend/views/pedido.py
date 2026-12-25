import asyncio
import json
from datetime import datetime
from typing import List

from dateutil.relativedelta import relativedelta

from base.qBase import qBase
import infra.db as db
from base.mapTable import (
    mapPedido, mapItemPedido, mapPedidoPagamento, mapProduto, mapComboProduto,
    mapAssociacaoProduto, mapDoseProduto, mapFormaPagto, mapPlanoConta,
    mapCliente, mapEnderecoCliente, mapTransporte, mapEmpresa, mapPedidoNFe,
    mapTributo, mapFila99,
)

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from models.pedido import pedido
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.produtoQtde import produtoQtde

from NNFoods.models.refreshToken import genericResponse
from NNFoods.views.integracao import integracao as integracao99Food
from NNFoods.views import status99Food

from models.clienteEndereco import clienteEndereco
from models.clientePedido import clientePedido
from models.conclusaoPagamento import conclusaoPagamento
from models.dadosPedido import dadosPedido
from models.dadosZe import dadosZe
from models.editPedido import editPedido, editItemPedido, editPedidoPagamento
from models.emissaoNFCe import emissaoNFCe
from models.filaComanda import filaComanda
from models.filtroDataHora import filtroDataHora
from models.filtroIDPagamento import filtroIDPagamento
from models.filtroNumeroPedido import filtroNumeroPedido
from models.filtroPedido import filtroPedido
from models.itemsNFe import itemsNFe
from models.itemTributo import itemTributo
from models.listaDeEmpresa import listaDeEmpresa
from models.listaFormaPagto import listaFormaPagto
from models.listaDePagamentos import listaDePagamentos
from models.listaDeTributo import listaDeTributo
from models.tributoCompleto import tributoCompleto
from models.notaAutorizada import notaAutorizada
from models.NFCe_Processada import NFCe_Processada
from models.numeroItemPedido import numeroItemPedido
from models.numeroPedido import NUM_PEDIDO
from models.OrderZion import Order
from models.pedido import pedido as ped
from models.pedidoCliente import pedidoCliente
from models.pedidoTransporte import pedidoTransporte
from models.pedidoZe import pedidoZe
from models.pagamentoPedido import pagamentoPedido
from models.TOTAL_PEDIDO import TOTAL_PEDIDO

class pedidoDelivery:

    def __init__(self):
        self.qBase = qBase()
        self.idPlanoPagtoFuturo = "1.0.2"

    def getDescricaoProduto(self, ID_PRODUTO) -> str:
        rec = db.query_one(
            'SELECT DESCRICAO_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
            (ID_PRODUTO,)
        )

        return rec['DESCRICAO_PRODUTO']

    async def deletaPagamento(self, ID_PAGAMENTO: int, conn=None):
        sql = 'DELETE FROM tb_financeiro WHERE NUMERO_COMANDA = %s'

        if conn is not None:
            db.execute_in(conn, sql, (ID_PAGAMENTO,))
        else:
            db.execute(sql, (ID_PAGAMENTO,))

    async def baixaEstoque(self, item: itemPedido, movimento: int, conn=None) -> bool:
        def _insereEstoque(ID_PRODUTO, QTDE_ESTOQUE, SALDO):
            sqlVerifica = '''
                SELECT COUNT(*) AS TOTAL FROM tb_estoque
                WHERE NUMERO_COMANDA = %s AND ID_PRODUTO = %s AND QTDE_ESTOQUE = %s AND MOVIMENTO = 1
            '''
            paramsVerifica = (item.NUMERO_PEDIDO, ID_PRODUTO, QTDE_ESTOQUE)

            if conn is not None:
                existe = db.query_one_in(conn, sqlVerifica, paramsVerifica)
            else:
                existe = db.query_one(sqlVerifica, paramsVerifica)

            if existe['TOTAL'] > 0:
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

        comboProduto = db.query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_COMBO, QTDE_COMBO FROM tb_combo_produto WHERE ID_PRODUTO = %s',
            (item.ID_PRODUTO,)
        )

        for combo in comboProduto:
            exists = db.query_all(
                'SELECT ID_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
                (combo['ID_PRODUTO_COMBO'],)
            )

            if len(exists) == 0:
                continue

            _insereEstoque(combo['ID_PRODUTO_COMBO'], combo['QTDE_COMBO'], combo['QTDE_COMBO'])

        if len(comboProduto) > 0:
            return True

        associacaoProduto = db.query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_ESTOQUE FROM tb_associacao_produto WHERE ID_PRODUTO = %s',
            (item.ID_PRODUTO,)
        )

        for item1 in associacaoProduto:
            exists = db.query_all(
                'SELECT ID_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
                (item1['ID_PRODUTO_ESTOQUE'],)
            )

            if len(exists) == 0:
                continue

            _insereEstoque(item1['ID_PRODUTO_ESTOQUE'], item.QTDE, item.QTDE)

        if len(associacaoProduto) > 0:
            return True

        doseProduto = db.query_all(
            'SELECT ID_PRODUTO, ID_PRODUTO_DOSE, DOSE_ML FROM tb_dose_produto WHERE ID_PRODUTO_DOSE = %s',
            (item.ID_PRODUTO,)
        )

        for item1 in doseProduto:
            exists = db.query_all(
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

    async def cancelaPedido(self, filtro: filtroPedido, avisaPlataformas: bool = True):
        # avisaPlataformas=False: o cancelamento VEIO da plataforma (ex.:
        # Cardápio Web cancelou e o robô replicou) -- não devolve o aviso.
        numeroPedido = int(filtro.FILTRO)

        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedido
        )

        if pedido is None:
            raise Exception('Atualize a lista antes de cancelar esse pedido')

        if pedido.STATUS_PEDIDO == 5:
            return

        itens = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapItemPedido
        )

        _status = pedido.STATUS_PEDIDO

        with db.transaction() as conn:
            db.execute_in(
                conn,
                'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE NUMERO_PEDIDO = %s',
                (5, numeroPedido)
            )

            if _status == 3:
                for item in itens:
                    await self.baixaEstoque(
                        itemPedido(
                            NUMERO_ITEM=item.NUMERO_ITEM,
                            NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                            ID_PRODUTO=item.ID_PRODUTO,
                            CODIGO_PRODUTO=item.CODIGO_PRODUTO,
                            QTDE=item.QTDE,
                            PRECO_UNITARIO=item.PRECO_UNITARIO,
                            VALOR_TOTAL=item.VALOR_TOTAL,
                            ID_TRIBUTO=item.ID_TRIBUTO,
                            OBS_ITEM=item.OBS_ITEM,
                            ID_ITEM_LOCAL=0,
                            ID_TERMINAL=0
                        ), 0, conn=conn
                    )

            pagamentos = db.query_all_in(
                conn,
                'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
                (numeroPedido,),
                map_cls=mapPedidoPagamento
            )

            for item in pagamentos:
                await self.deletaPagamento(item.ID_PAGAMENTO, conn=conn)

        if avisaPlataformas:
            self.cancelaPedidoEmPlataformas(pedido, filtro)

    def cancelaPedidoEmPlataformas(self, pedido: mapPedido, filtro: filtroPedido) -> bool | genericResponse:
        if pedido.ORIGEM == 'IFood':
            return False

        elif pedido.ORIGEM == 'Zé Delivery':
            return False

        elif pedido.ORIGEM == 'CardapioWeb':
            # Assíncrono e à prova de falha (ver CardapioWeb/views/statusCardapioWeb.py).
            from CardapioWeb.views import statusCardapioWeb

            # filtroPedido não traz motivo -- vai um texto fixo.
            statusCardapioWeb.cancelaPedido(pedido.NUMERO_PEDIDO, 'Cancelado pelo estabelecimento')
            return True

        elif pedido.ORIGEM == '99Food' and status99Food.ativo():
            # Modalidade Food (credenciais FOOD99_* no .env): assíncrono e à
            # prova de falha (NNFoods/views/status99Food.py).
            status99Food.cancelaPedido(pedido.NUMERO_PEDIDO, filtro.REASON_ID_99)
            return True

        elif pedido.ORIGEM == '99Food':
            try:
                order_id = pedido.ORDER_NUMBER_WABIZ

                if order_id and order_id > 0:
                    integracao_99 = integracao99Food()

                    resultado = integracao_99.cancelOrder(
                        order_id=str(order_id),
                        reason_id=filtro.REASON_ID_99 if filtro.REASON_ID_99 is not None else 1050,
                        reason=""
                    )

                    return resultado
            except Exception as e:
                return False

    def _getDadosCancelamentoParcial99Food(
        self,
        order_id: str,
        codigo_produtos: List[str],
        cancel_amount: int
    ) -> tuple[list[dict], list[str]]:
        recFila = db.query_one(
            '''
            SELECT ID_FILA, ORDER_CONTENT FROM tb_fila99
            WHERE ORDER_ID = %s
            ORDER BY ID_FILA DESC
            LIMIT 1
            ''',
            (str(order_id),)
        )

        if recFila is None or recFila['ORDER_CONTENT'] is None:
            return [], []

        try:
            data = json.loads(recFila['ORDER_CONTENT'])
            order_items = data.get('order_items', [])
        except Exception:
            return [], []

        items = []
        app_item_ids = []

        for codigo in codigo_produtos:
            encontrado = next(
                (
                    item for item in order_items
                    if str(item.get('app_item_id', '')) == str(codigo)
                ),
                None
            )

            if encontrado is None:
                continue

            mdu_id = encontrado.get('mdu_id')

            if mdu_id is None or len(str(mdu_id).strip()) == 0:
                continue

            items.append({
                'app_item_id': str(codigo),
                'mdu_id': str(mdu_id),
                'cancel_amount': int(cancel_amount)
            })
            app_item_ids.append(str(codigo))

        return items, app_item_ids

    def cancelaParcialItemPedido99Food(
        self,
        numero_pedido: int,
        codigo_produtos: List[str],
        cancel_amount: int = 1
    ) -> bool | genericResponse:
        """
        Cancela parcialmente items de um pedido da 99Food

        Args:
            numero_pedido (int): Número do pedido no sistema Zion
            codigo_produtos (List[str]): Lista de códigos dos produtos a cancelar

        Returns:
            bool | genericResponse: Resultado da operação
        """
        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numero_pedido,),
            map_cls=mapPedido
        )

        if pedido is None or pedido.ORIGEM != '99Food':
            return False

        try:
            order_id = pedido.ORDER_NUMBER_WABIZ

            if order_id and order_id > 0 and len(codigo_produtos) > 0:
                integracao_99 = integracao99Food()

                items, app_item_ids = self._getDadosCancelamentoParcial99Food(
                    order_id=str(order_id),
                    codigo_produtos=codigo_produtos,
                    cancel_amount=cancel_amount
                )

                if len(items) == 0:
                    return False

                resultado = integracao_99.partialCancelOrder(
                    order_id=str(order_id),
                    items=items
                )

                return resultado
        except Exception as e:
            print(f"Erro ao cancelar parcialmente item na 99Food: {str(e)}")
            return False

        return False

    async def despachaPedido(self, filtro: filtroPedido):
        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (int(filtro.FILTRO),),
            map_cls=mapPedido
        )

        if pedido is None:
            raise Exception('Atualize a lista antes de despachar esse pedido')

        if pedido.STATUS_PEDIDO == 1 or pedido.STATUS_PEDIDO == 16:
            return

        status = 16 if filtro.ORIGEM == 'IFood' else 1

        db.execute(
            'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE NUMERO_PEDIDO = %s',
            (status, int(filtro.FILTRO))
        )

        if pedido.ORIGEM == 'CardapioWeb':
            from CardapioWeb.views import statusCardapioWeb

            statusCardapioWeb.despachaPedido(pedido.NUMERO_PEDIDO)

        elif pedido.ORIGEM == '99Food' and status99Food.ativo():
            # Despachar = "pedido pronto" na 99 (na entrega pela 99 é o que
            # chama o motoboy).
            status99Food.despachaPedido(pedido.NUMERO_PEDIDO)

    async def finalizaPedido(self, record: pedidoCliente):
        recPedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (record.NUMERO_PEDIDO,),
            map_cls=mapPedido
        )

        if recPedido is None:
            raise Exception('Atualize a lista antes de finalizar esse pedido')

        if recPedido.STATUS_PEDIDO == 3:
            return

        pedido = pedidoCliente(
            NUMERO_PEDIDO=record.NUMERO_PEDIDO,
            NOME_CLIENTE=record.NOME_CLIENTE
        )

        with db.transaction() as conn:
            db.execute_in(
                conn,
                'UPDATE tb_pedido SET STATUS_PEDIDO = %s WHERE NUMERO_PEDIDO = %s',
                (3, record.NUMERO_PEDIDO)
            )

            recItems = db.query_all_in(
                conn,
                'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
                (record.NUMERO_PEDIDO,),
                map_cls=mapItemPedido
            )

            items = [
                itemPedido(
                    NUMERO_ITEM=item.NUMERO_ITEM,
                    NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                    ID_PRODUTO=item.ID_PRODUTO,
                    CODIGO_PRODUTO=item.CODIGO_PRODUTO,
                    QTDE=item.QTDE,
                    PRECO_UNITARIO=item.PRECO_UNITARIO,
                    VALOR_TOTAL=item.VALOR_TOTAL,
                    ID_TRIBUTO=item.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
                for item in recItems
            ]

            for item in items:
                await self.baixaEstoque(item, 1, conn=conn)

            recPagamentos = db.query_all_in(
                conn,
                'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
                (record.NUMERO_PEDIDO,),
                map_cls=mapPedidoPagamento
            )

            pagamentos = [
                pedidoPagamento(
                    ID_PAGAMENTO=item.ID_PAGAMENTO,
                    NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                    DATA_HORA='',
                    FORMA_PAGTO=item.FORMA_PAGTO,
                    VALOR_PAGO=float(item.VALOR_PAGO),
                    ID_CAIXA=0,
                    ORIGEM='',
                    ID_PAGAMENTO_LOCAL=0,
                    ID_TERMINAL=0,
                    CODIGO_NSU='',
                    VALOR_PAGO_STONE=0,
                    DATA_AUTORIZACAO='',
                    BANDEIRA=''
                )
                for item in recPagamentos
            ]

            for pagamento in pagamentos:
                await self.gravaFinanceiro(pedido, items, pagamento, conn=conn)

        if recPedido.ORIGEM == 'CardapioWeb':
            from CardapioWeb.views import statusCardapioWeb

            statusCardapioWeb.finalizaPedido(record.NUMERO_PEDIDO)

        elif recPedido.ORIGEM == '99Food' and status99Food.ativo():
            status99Food.finalizaPedido(record.NUMERO_PEDIDO)

    async def gravaFinanceiro(
        self, pedido: pedido, itemsPedido: List[itemPedido], pagamento: pedidoPagamento, conn=None
    ) -> bool:
        formaPagto = db.query_all(
            'SELECT * FROM tb_forma_pagto WHERE DESCRICAO_FORMA = %s',
            (pagamento.FORMA_PAGTO,),
            map_cls=mapFormaPagto
        )

        if len(formaPagto) > 0:
            if formaPagto[0].PAGTO_FUTURO == 1:
                await self.inserePagtoFuturo(pedido, itemsPedido, pagamento, conn=conn)

                return True

            await self.inserePagtoCartao(pedido, itemsPedido, pagamento, conn=conn)

        return True

    async def inserePagtoFuturo(
        self, pedido: pedido, itemsPedido: List[itemPedido], pagamento: pedidoPagamento, conn=None
    ) -> bool:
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

        _vencimento = datetime(ano, mes, 7, hoje.hour, hoje.minute, 0)

        _exec(
            'DELETE FROM tb_financeiro WHERE NUMERO_COMANDA = %s',
            (pagamento.ID_PAGAMENTO,)
        )

        items = [
            produtoQtde(
                DESCRICAO_PRODUTO=self.getDescricaoProduto(item.ID_PRODUTO),
                QTDE=item.QTDE
                )
            for item in itemsPedido
        ]

        strItems = ", ".join(
            [f"[{item.DESCRICAO_PRODUTO}, Qtde: {str(item.QTDE)}]" for item in items]
        )

        idCliente = await self.getID_Cliente(pedido.NUMERO_PEDIDO)

        nomeCliente = await self.getNomeCliente(idCliente)

        descricao = "".join(
            [
                f"Recebimento futuro {nomeCliente} - Nr. Pedido {pedido.NUMERO_PEDIDO}",
                f", ITENS: {strItems}",
            ]
        )

        if len(descricao) > 250:
            descricao = descricao[0: 250]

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

    async def inserePagtoCartao(
        self, pedido: pedido, itemsPedido: List[itemPedido], pagamento: pedidoPagamento, conn=None
    ) -> bool:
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

        _vencimento = datetime(ano, mes, 7, hoje.hour, hoje.minute, 0)

        _exec(
            'DELETE FROM tb_financeiro WHERE NUMERO_COMANDA = %s',
            (pagamento.ID_PAGAMENTO,)
        )

        items = [
            produtoQtde(
                **{
                    "DESCRICAO_PRODUTO": self.getDescricaoProduto(
                        item.ID_PRODUTO
                    ),
                    "QTDE": item.QTDE,
                }
            )
            for item in itemsPedido
        ]

        strItems = ", ".join(
            [f"[{item.DESCRICAO_PRODUTO}, Qtde: {str(item.QTDE)}]" for item in items]
        )

        idCliente = await self.getID_Cliente(pedido.NUMERO_PEDIDO)

        nomeCliente = await self.getNomeCliente(idCliente)

        descricao = "".join(
            [
                f"Recebimento futuro {nomeCliente} - Nr. Pedido {pedido.NUMERO_PEDIDO}",
                f", ITENS: {strItems}",
            ]
        )

        if len(descricao) > 250:
            descricao = descricao[0: 250]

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

    async def getNomeCliente(self, ID_CLIENTE: int) -> str:
        rec = db.query_one(
            'SELECT NOME_CLIENTE FROM tb_cliente WHERE ID_CLIENTE = %s',
            (ID_CLIENTE,)
        )

        return rec['NOME_CLIENTE'] if rec is not None else ""

    async def imprimePedido(self, record: pedidoCliente, impressao: IMPRESSAO_PEDIDO):
        exists = db.query_all(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (record.NUMERO_PEDIDO,)
        )

        if not any(exists):
            raise Exception('Atualize a lista antes de imprimir esse pedido')

        db.execute(
            'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
            (record.NUMERO_PEDIDO, impressao.NUMERO_IMPRESSORA)
        )

    async def copiaDadosPedido(self, filtro: filtroPedido) -> str:
        numeroPedido = int(filtro.FILTRO)

        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedido
        )

        items = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapItemPedido
        )

        pagamentos = db.query_all(
            'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedidoPagamento
        )

        dadosPedido = [
            f'Numero Zion:\t {pedido.NUMERO_PEDIDO}',
            f'Numero IFood:\t {pedido.NUMERO_PEDIDO_IFOOD}',
            f'Numero Zé:\t {pedido.NUMERO_PEDIDO_ZE_DELIVERY}',
            f'Data e hora:\t {datetime.strftime(pedido.DATA_HORA, "%d/%m/%Y %H:%M")}',
            f'Cliente:\t {pedido.NOME_CLIENTE}',
            f'Endereço:\t {pedido.ENDERECO_CLIENTE}',
            f'Telefone:\t {pedido.TELEFONE_CLIENTE}',
            f'Itens:'
        ]

        async def getItem(item):
            retorno = [
                f'{self.getDescricaoProduto(item.ID_PRODUTO)}',
                f'\tQtde:\t{int(item.QTDE)}',
                f'\tPreço:\t{self.qBase.currency(float(item.PRECO_UNITARIO))}',
                f'\tTotal:\t{self.qBase.currency(float(item.VALOR_TOTAL))}'
            ]

            return ''.join(retorno)

        dadosItens = [
            await getItem(item)
            for item in items
        ]

        dadosPedido.extend(dadosItens)
        dadosPedido.append('Pagamento(s)')

        dadosPagamento = [
            f'{item.FORMA_PAGTO}:\tValor:\t{self.qBase.currency(item.VALOR_PAGO)}'
            for item in pagamentos
        ]

        dadosPedido.extend(dadosPagamento)

        toCopy = '\n'.join(dadosPedido)

        return toCopy

    async def listaFormaPagto(self):
        rows = db.query_all(
            'SELECT ID_FORMA, DESCRICAO_FORMA FROM tb_forma_pagto ORDER BY DESCRICAO_FORMA'
        )

        lista = [
            listaFormaPagto(
                ID_FORMA=row['ID_FORMA'],
                DESCRICAO_FORMA=row['DESCRICAO_FORMA']
            ).__dict__ for row in rows]

        return self.qBase.toRoute(
            lista,
            200)

    async def getNomeTransporte(self, ID_TRANSPORTE: int) -> str:
        rec = db.query_one(
            'SELECT NOME_TRANSPORTE FROM tb_transporte WHERE ID_TRANSPORTE = %s',
            (ID_TRANSPORTE,)
        )

        return rec['NOME_TRANSPORTE'] if rec is not None else ''

    async def alteraTransporteDoPedido(self, dados: pedidoTransporte):
        db.execute(
            'UPDATE tb_pedido SET ID_TRANSPORTE = %s WHERE NUMERO_PEDIDO = %s',
            (dados.ID_TRANSPORTE, dados.NUMERO_PEDIDO)
        )

    async def getPedido(self, filtro: filtroPedido) -> editPedido:
        numeroPedido = 0

        try:
            numeroPedido = int(filtro.FILTRO)
        except:
            pass

        if numeroPedido == 0:
            raise Exception('Numero de pedido inválido')

        pedido = db.query_all(
            '''
            SELECT NUMERO_PEDIDO, ID_CLIENTE, ID_ENDERECO, NOME_CLIENTE, ID_TRANSPORTE,
                   ID_CAIXA, ORIGEM, TAXA_ENTREGA, ADICIONAL, DESCONTO, INFO_ADICIONAL,
                   DATA_HORA
            FROM tb_pedido
            WHERE NUMERO_PEDIDO = %s
            ''',
            (numeroPedido,)
        )

        if len(pedido) == 0:
            raise Exception('Pedido não encontrado na base do sistema')

        items = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapItemPedido
        )

        itemsPedido = [
            editItemPedido(
                NUMERO_ITEM=item.NUMERO_ITEM,
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                ID_PRODUTO=item.ID_PRODUTO,
                ID_TRIBUTO=item.ID_TRIBUTO,
                # Só tb_produto.DESCRICAO_PRODUTO -- esse retorno é usado
                # na emissão da NFC-e, e o OBS_ITEM concatenado (ex.: "sem
                # gelo") quebrava a nota.
                DESCRICAO_PRODUTO=self.getDescricaoProduto(item.ID_PRODUTO),
                QTDE=int(item.QTDE),
                PRECO=float(item.PRECO_UNITARIO),
                TOTAL=float(item.VALOR_TOTAL)
            )
            for item in items
        ]

        pag = db.query_all(
            'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedidoPagamento
        )

        pagamentos = [
            editPedidoPagamento(
                ID_PAGAMENTO=item.ID_PAGAMENTO,
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                FORMA_PAGTO=item.FORMA_PAGTO,
                ID_CAIXA=item.ID_CAIXA,
                VALOR_PAGO=item.VALOR_PAGO,
                CODIGO_NSU='' if item.CODIGO_NSU is None else item.CODIGO_NSU
            )
            for item in pag
        ]

        rec = pedido[0]

        retorno = editPedido(
            NUMERO_PEDIDO=rec['NUMERO_PEDIDO'],
            ID_CLIENTE=rec['ID_CLIENTE'],
            NOME_CLIENTE=rec['NOME_CLIENTE'],
            ID_TRANSPORTE=0 if rec['ID_TRANSPORTE'] is None else rec['ID_TRANSPORTE'],
            NOME_TRANSPORTE=await self.getNomeTransporte(rec['ID_TRANSPORTE']),
            ORIGEM=rec['ORIGEM'],
            TAXA_ENTREGA=float(rec['TAXA_ENTREGA']) if rec['TAXA_ENTREGA'] is not None else 0.00,
            VALOR_ADICIONAL=float(rec['ADICIONAL']) if rec['ADICIONAL'] is not None else 0.00,
            VALOR_DESCONTO=float(rec['DESCONTO']) if rec['DESCONTO'] is not None else 0.00,
            INFO_ADICIONAL=rec['INFO_ADICIONAL'],
            ID_CAIXA=rec['ID_CAIXA'],
            ITEMS=itemsPedido,
            PAGAMENTOS=pagamentos,
            ID_ENDERECO=rec['ID_ENDERECO'],
            DATA_HORA=datetime.strftime(rec['DATA_HORA'], '%d/%m/%Y %H:%M') if rec['DATA_HORA'] else '',
        )

        return retorno

    async def getPedidoZe(self, filtro: filtroPedido) -> pedidoZe:
        numeroPedido = 0

        try:
            numeroPedido = int(filtro.FILTRO)
        except:
            pass

        if numeroPedido == 0:
            raise Exception('Numero de pedido inválido')

        pedido = db.query_all(
            '''
            SELECT NUMERO_PEDIDO, ID_CLIENTE, ID_ENDERECO, NOME_CLIENTE, ID_TRANSPORTE,
                   ID_CAIXA, ORIGEM, TAXA_ENTREGA, ADICIONAL, DESCONTO, INFO_ADICIONAL
            FROM tb_pedido
            WHERE NUMERO_PEDIDO = %s
            ''',
            (numeroPedido,)
        )

        if len(pedido) == 0:
            raise Exception('Pedido não encontrado na base do sistema')

        idEndereco = pedido[0]['ID_ENDERECO']

        endereco = db.query_one(
            'SELECT * FROM tb_endereco_cliente WHERE ID_ENDERECO = %s',
            (idEndereco,),
            map_cls=mapEnderecoCliente
        )

        items = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapItemPedido
        )

        itemsPedido = [
            editItemPedido(
                NUMERO_ITEM=item.NUMERO_ITEM,
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                ID_PRODUTO=item.ID_PRODUTO,
                ID_TRIBUTO=item.ID_TRIBUTO,
                DESCRICAO_PRODUTO=self.getDescricaoProduto(item.ID_PRODUTO),
                QTDE=int(item.QTDE),
                PRECO=float(item.PRECO_UNITARIO),
                TOTAL=float(item.VALOR_TOTAL)
            )
            for item in items
        ]

        pag = db.query_all(
            'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedidoPagamento
        )

        pagamentos = [
            editPedidoPagamento(
                ID_PAGAMENTO=item.ID_PAGAMENTO,
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                FORMA_PAGTO=item.FORMA_PAGTO,
                ID_CAIXA=item.ID_CAIXA,
                VALOR_PAGO=item.VALOR_PAGO,
                CODIGO_NSU='' if item.CODIGO_NSU is None else item.CODIGO_NSU
            )
            for item in pag
        ]

        rec = pedido[0]

        retorno = pedidoZe(
            NUMERO_PEDIDO=rec['NUMERO_PEDIDO'],
            ID_CLIENTE=rec['ID_CLIENTE'],
            NOME_CLIENTE=rec['NOME_CLIENTE'],
            ID_ENDERECO=rec['ID_ENDERECO'],
            ENDERECO=endereco.ENDERECO if endereco.ENDERECO is not None else '',
            NUMERO_ENDERECO=endereco.NUMERO_ENDERECO if endereco.NUMERO_ENDERECO is not None else 'SN',
            COMPLEMENTO=endereco.COMPLEMENTO_ENDERECO if endereco.COMPLEMENTO_ENDERECO is not None else '',
            BAIRRO=endereco.BAIRRO if endereco.BAIRRO is not None else '',
            CEP=endereco.CEP if endereco.CEP is not None else '',
            CIDADE=endereco.MUNICIPIO if endereco.MUNICIPIO is not None else '',
            UF=endereco.UF if endereco.UF is not None else '',
            ID_TRANSPORTE=0 if rec['ID_TRANSPORTE'] is None else rec['ID_TRANSPORTE'],
            NOME_TRANSPORTE=await self.getNomeTransporte(rec['ID_TRANSPORTE']),
            ORIGEM=rec['ORIGEM'],
            TAXA_ENTREGA=float(rec['TAXA_ENTREGA']) if rec['TAXA_ENTREGA'] is not None else 0.00,
            VALOR_ADICIONAL=float(rec['ADICIONAL']) if rec['ADICIONAL'] is not None else 0.00,
            VALOR_DESCONTO=float(rec['DESCONTO']) if rec['DESCONTO'] is not None else 0.00,
            INFO_ADICIONAL=rec['INFO_ADICIONAL'],
            ID_CAIXA=rec['ID_CAIXA'],
            ITEMS=itemsPedido,
            PAGAMENTOS=pagamentos
        )

        return retorno

    async def getPedidosZe(self, filtro: filtroDataHora) -> List[pedidoZe]:
        d1 = datetime.strptime(filtro.DATA_HORA, '%d/%m/%Y')

        rows = db.query_all(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE DATA_HORA >= %s AND STATUS_PEDIDO = %s',
            (d1, 3)
        )

        retorno = [
            await self.getPedidoZe(
                filtroPedido(
                    FILTRO=str(item['NUMERO_PEDIDO']),
                    ORIGEM='',
                    STATUS=[]
                )
            )

            for item in rows
        ]

        return retorno

    async def deletaItemPedido(self, item: numeroItemPedido):
        # Obter informações do item antes de deletar
        itemData = db.query_one(
            'SELECT NUMERO_ITEM, NUMERO_PEDIDO, CODIGO_PRODUTO, ID_PRODUTO, QTDE FROM tb_item_pedido WHERE NUMERO_ITEM = %s',
            (item.NUMERO_ITEM,)
        )

        if itemData is None:
            return

        numeroPedido = itemData['NUMERO_PEDIDO']
        codigoProduto = itemData['CODIGO_PRODUTO']
        qtdeProduto = itemData['QTDE']

        pedido = db.query_one(
            'SELECT NUMERO_PEDIDO, ORIGEM FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,)
        )

        # Se for pedido da 99Food, cancelar parcialmente antes de deletar
        if pedido and pedido['ORIGEM'] == '99Food':
            try:
                self.cancelaParcialItemPedido99Food(
                    numero_pedido=numeroPedido,
                    codigo_produtos=[codigoProduto],
                    cancel_amount=int(float(qtdeProduto)) if qtdeProduto is not None else 1
                )
            except Exception as e:
                print(f"Aviso: Não foi possível cancelar item na 99Food: {str(e)}")

        with db.transaction() as conn:
            db.execute_in(
                conn,
                'DELETE FROM tb_item_pedido WHERE NUMERO_ITEM = %s',
                (item.NUMERO_ITEM,)
            )

            db.execute_in(
                conn,
                '''
                DELETE FROM tb_atendimento_comanda
                WHERE NUMERO_COMANDA = %s AND ID_PRODUTO = %s AND QTDE = %s
                ''',
                (pedido['NUMERO_PEDIDO'], itemData['ID_PRODUTO'], qtdeProduto)
            )

        await self.recalculaTotaisPedido(numeroPedido)

    async def get_ID_forma_pagamento(self, DESCRICAO: str) -> int:
        rec = db.query_one(
            'SELECT ID_FORMA FROM tb_forma_pagto WHERE DESCRICAO_FORMA = %s',
            (DESCRICAO,)
        )

        return rec['ID_FORMA'] if rec is not None else 0

    async def getTotalPedido(self, filtro: filtroNumeroPedido) -> TOTAL_PEDIDO:
        record = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (filtro.NUMERO_PEDIDO,),
            map_cls=mapPedido
        )

        items = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (filtro.NUMERO_PEDIDO,),
            map_cls=mapItemPedido
        )

        somaProdutos = 0.00

        try:
            somaProdutos = sum(
                [float(item.VALOR_TOTAL) for item in items]
            )
        except:
            pass

        totalPedido = round(
            (somaProdutos + float(record.TAXA_ENTREGA or 0) + float(record.ADICIONAL or 0)) - float(record.DESCONTO or 0),
            2
        )

        retorno = TOTAL_PEDIDO(
            TOTAL_PRODUTOS=somaProdutos,
            # Pedido gravado por fora (ex.: Zion_Delivery_Cliente) pode vir com
            # ADICIONAL/DESCONTO NULL -- float(None) derrubava a rota com 500.
            VALOR_ADICIONAL=float(record.ADICIONAL or 0),
            VALOR_DESCONTO=float(record.DESCONTO or 0),
            TAXA_ENTREGA=float(record.TAXA_ENTREGA or 0),
            TOTAL_PEDIDO=totalPedido
        )

        return retorno

    async def listaPagamentos(self, filtro: filtroNumeroPedido) -> List[pagamentoPedido]:
        rows = db.query_all(
            'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (filtro.NUMERO_PEDIDO,),
            map_cls=mapPedidoPagamento
        )

        retorno = [
            pagamentoPedido(
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                ID_PAGAMENTO=item.ID_PAGAMENTO,
                ID_FORMA=await self.get_ID_forma_pagamento(item.FORMA_PAGTO),
                DESCRICAO_FORMA=item.FORMA_PAGTO,
                VALOR_PAGO=0.00 if item.VALOR_PAGO is None else float(item.VALOR_PAGO),
                CODIGO_AUTORIZACAO='' if item.CODIGO_NSU is None else item.CODIGO_NSU
            )
            for item in rows
        ]

        return retorno

    async def concluiPagamento(self, dados: conclusaoPagamento):
        with db.transaction() as conn:
            if dados.IMPRESSAO == True:
                db.execute_in(
                    conn,
                    'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                    (dados.NUMERO_PEDIDO, dados.NUMERO_IMPRESSORA)
                )

            if dados.FISCAL == True:
                sql = '''
                    INSERT INTO tb_pedido_nfe
                        (NUMERO_PEDIDO, XML_NOTA, RESPOSTA_SEFAZ, NUMERO_NF, SERIE_NF,
                         CHAVE_ACESSO_NF, PROTOCOLO_AUTORIZACAO, PROCESSADO, ASSINATURA_NFCE,
                         DATA_AUTORIZACAO_NFCE, CHAVE_PEDIDO, XML_DEVOLUCAO, NUMERO_NF_DEVOLUCAO,
                         GERAR_DANFE, ID_EMPRESA, CHAVE_NF_DEVOLUCAO, ID_PEDIDO_NFE_LOCAL, ID_TERMINAL)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                params = (
                    dados.NUMERO_PEDIDO, "", "", 0, '1', "", "", 1, "", "", "", "", 0,
                    0, 1, "", 0, 0,
                )

                db.execute_in(conn, sql, params)

    async def savePedido(self, record: dadosPedido):
        totalPedido = round(
            (record.TOTAL_PRODUTOS + record.TAXA_ENTREGA + record.ADICIONAL) - record.DESCONTO,
            2
        )

        qPg = db.query_all(
            'SELECT NUMERO_PEDIDO, VALOR_PAGO FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (record.NUMERO_PEDIDO,)
        )

        somaPagamentos = sum(
            [float(item['VALOR_PAGO']) for item in qPg if item['VALOR_PAGO'] is not None]
        )

        troco = 0.00

        if somaPagamentos > totalPedido:
            troco = round(somaPagamentos - totalPedido, 2)

        sql = '''
            UPDATE tb_pedido
            SET ID_CLIENTE = %s, ID_ENDERECO = %s, ID_TRANSPORTE = %s, TOTAL_PRODUTOS = %s,
                TAXA_ENTREGA = %s, ADICIONAL = %s, DESCONTO = %s, INFO_ADICIONAL = %s,
                TOTAL_PEDIDO = %s, TROCO = %s
            WHERE NUMERO_PEDIDO = %s
        '''
        params = (
            record.ID_CLIENTE, record.ID_ENDERECO, record.ID_TRANSPORTE, record.TOTAL_PRODUTOS,
            record.TAXA_ENTREGA, record.ADICIONAL, record.DESCONTO, record.INFO_ADICIONAL,
            totalPedido, troco, record.NUMERO_PEDIDO,
        )

        db.execute(sql, params)

    async def recalculaTotaisPedido(self, NUMERO_PEDIDO: int):
        record = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (NUMERO_PEDIDO,),
            map_cls=mapPedido
        )

        items = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (NUMERO_PEDIDO,),
            map_cls=mapItemPedido
        )

        somaProdutos = 0.00

        try:
            somaProdutos = sum(
                [float(item.VALOR_TOTAL) for item in items]
            )
        except:
            pass

        totalPedido = round(
            (somaProdutos + float(record.TAXA_ENTREGA or 0) + float(record.ADICIONAL or 0)) - float(record.DESCONTO or 0),
            2
        )

        qPg = db.query_all(
            'SELECT NUMERO_PEDIDO, VALOR_PAGO FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (record.NUMERO_PEDIDO,)
        )

        somaPagamentos = sum(
            [float(item['VALOR_PAGO']) for item in qPg if item['VALOR_PAGO'] is not None]
        )

        troco = 0.00

        if somaPagamentos > totalPedido:
            troco = round(somaPagamentos - totalPedido, 2)

        db.execute(
            'UPDATE tb_pedido SET TOTAL_PRODUTOS = %s, TOTAL_PEDIDO = %s, TROCO = %s WHERE NUMERO_PEDIDO = %s',
            (somaProdutos, totalPedido, troco, record.NUMERO_PEDIDO)
        )

    def addItem(self, record: itemPedido):
        produto = db.query_one(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (record.ID_PRODUTO,),
            map_cls=mapProduto
        )

        record.CODIGO_PRODUTO = produto.CODIGO_PRODUTO
        record.ID_TRIBUTO = produto.ID_TRIBUTO

        # Preço digitado na tela (appLite permite editar ao incluir o item)
        # é respeitado; 0/ausente = preço de balcão do produto, como antes
        # (o app.py manda sempre 0).
        if not record.PRECO_UNITARIO or float(record.PRECO_UNITARIO) <= 0:
            record.PRECO_UNITARIO = float(produto.PRECO_BALCAO)
        else:
            record.PRECO_UNITARIO = round(float(record.PRECO_UNITARIO), 2)

        record.VALOR_TOTAL = round(
            record.QTDE * record.PRECO_UNITARIO,
            2
        )

        self.gravaItensPedido(record)
        asyncio.run(self.recalculaTotaisPedido(record.NUMERO_PEDIDO))

    def deleteItemPagamento(self, filtro: filtroIDPagamento):
        rec = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido_pagamento WHERE ID_PAGAMENTO = %s',
            (filtro.ID_PAGAMENTO,)
        )

        numeroPedido = rec['NUMERO_PEDIDO']

        db.execute(
            'DELETE FROM tb_pedido_pagamento WHERE ID_PAGAMENTO = %s',
            (filtro.ID_PAGAMENTO,)
        )

        asyncio.run(self.recalculaTotaisPedido(numeroPedido))

    def addItemPagamento(self, dados: pagamentoPedido):
        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (dados.NUMERO_PEDIDO,),
            map_cls=mapPedido
        )

        sql = '''
            INSERT INTO tb_pedido_pagamento
                (NUMERO_PEDIDO, DATA_HORA, FORMA_PAGTO, VALOR_PAGO, ID_CAIXA, ORIGEM,
                 ID_PAGAMENTO_LOCAL, ID_TERMINAL, CODIGO_NSU, VALOR_PAGO_STONE,
                 DATA_AUTORIZACAO, BANDEIRA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            dados.NUMERO_PEDIDO, pedido.DATA_HORA, dados.DESCRICAO_FORMA, dados.VALOR_PAGO,
            pedido.ID_CAIXA, pedido.ORIGEM, 0, 0, '', 0, None, '',
        )

        db.execute(sql, params)

        asyncio.run(self.recalculaTotaisPedido(dados.NUMERO_PEDIDO))

    async def emiteNFCe(self, dados: emissaoNFCe):
        existingQueue = db.query_all(
            'SELECT * FROM tb_pedido_nfe WHERE NUMERO_PEDIDO = %s AND PROCESSADO = %s',
            (dados.NUMERO_PEDIDO, 0),
            map_cls=mapPedidoNFe
        )

        if len(existingQueue) > 0:
            return

        with db.transaction() as conn:
            if len(dados.CPF) > 0:
                db.execute_in(
                    conn,
                    'UPDATE tb_pedido SET CPF = %s WHERE NUMERO_PEDIDO = %s',
                    (dados.CPF, dados.NUMERO_PEDIDO)
                )

            empresa = db.query_all_in(conn, 'SELECT * FROM tb_empresa', map_cls=mapEmpresa)

            sql = '''
                INSERT INTO tb_pedido_nfe
                    (NUMERO_PEDIDO, XML_NOTA, RESPOSTA_SEFAZ, NUMERO_NF, SERIE_NF,
                     CHAVE_ACESSO_NF, PROTOCOLO_AUTORIZACAO, PROCESSADO, ASSINATURA_NFCE,
                     DATA_AUTORIZACAO_NFCE, CHAVE_PEDIDO, XML_DEVOLUCAO, NUMERO_NF_DEVOLUCAO,
                     GERAR_DANFE, ID_EMPRESA, CHAVE_NF_DEVOLUCAO, ID_PEDIDO_NFE_LOCAL, ID_TERMINAL)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            params = (
                dados.NUMERO_PEDIDO, "", "", 0, empresa[0].SERIE_NFCE, "", "", 1, "", "", "",
                "", 0, 0, empresa[0].ID_EMPRESA, "", 0, 0,
            )

            db.execute_in(conn, sql, params)

    async def finalizaNFCe_V2(self, nota: notaAutorizada):
        # Substitui o par emiteNFCe (insere PROCESSADO=1 pendente) +
        # checaEmissaoNFCe (fica em polling) -- a emissão agora acontece
        # localmente no frontend via Zeus/nfceZeus.py, e essa chamada só
        # persiste o resultado JÁ autorizado. Mesmo endpoint/formato do
        # Zion_PDV_Nativo. getStatusNFe (IFood/views/integracao.py:3037)
        # já deriva STATUS_NFE checando PROCESSADO=10 aqui, então não
        # precisa atualizar mais nada em tb_pedido.
        #
        # A checagem de duplicidade fica dentro da trava: fora dela, dois
        # envios simultâneos da mesma nota (a fila do frontend reenvia)
        # passavam juntos e gravavam em dobro.
        with db.transaction(lock_name=f"nfce:pedido:{nota.NUMERO_PEDIDO}") as conn:
            existente = db.query_one_in(
                conn,
                'SELECT ID_PEDIDO_NFE FROM tb_pedido_nfe '
                'WHERE NUMERO_PEDIDO = %s AND PROCESSADO = %s LIMIT 1',
                (nota.NUMERO_PEDIDO, 10)
            )

            if existente is not None:
                return

            empresa = db.query_all_in(conn, 'SELECT * FROM tb_empresa', map_cls=mapEmpresa)

            sql = '''
                INSERT INTO tb_pedido_nfe
                    (NUMERO_PEDIDO, XML_NOTA, RESPOSTA_SEFAZ, NUMERO_NF, SERIE_NF,
                     CHAVE_ACESSO_NF, PROTOCOLO_AUTORIZACAO, PROCESSADO, ASSINATURA_NFCE,
                     DATA_AUTORIZACAO_NFCE, CHAVE_PEDIDO, XML_DEVOLUCAO, NUMERO_NF_DEVOLUCAO,
                     GERAR_DANFE, ID_EMPRESA, CHAVE_NF_DEVOLUCAO, ID_PEDIDO_NFE_LOCAL, ID_TERMINAL)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            params = (
                nota.NUMERO_PEDIDO, nota.XML_AUTORIZADO, 'Autorizado o uso da NF-e',
                nota.NUMERO_NF, nota.SERIE_NF, nota.CHAVE_ACESSO, nota.PROTOCOLO_AUTORIZACAO,
                10, "", datetime.now().strftime("%d/%m/%Y %H:%M"), "", "", 0, 0, empresa[0].ID_EMPRESA, "", 0, 0,
            )

            db.execute_in(conn, sql, params)

    async def checaEmissaoNFCe(self, filtro: filtroNumeroPedido) -> NFCe_Processada:
        query = db.query_all(
            'SELECT * FROM tb_pedido_nfe WHERE NUMERO_PEDIDO = %s AND PROCESSADO IN (%s, %s)',
            (filtro.NUMERO_PEDIDO, 10, 2),
            map_cls=mapPedidoNFe
        )

        autorizado = list(
            filter(lambda e: e.PROCESSADO == 10, query)
            )

        recusada = list(
            filter(lambda e: e.PROCESSADO == 2, query)
            )

        if len(autorizado) > 0:
            rec = autorizado[0]

            dataAutorizacao = datetime.strftime(
                rec.DATA_AUTORIZACAO_NFCE, "%d/%m/%Y %H:%M"
            ) if isinstance(rec.DATA_AUTORIZACAO_NFCE, datetime) else ''

            return NFCe_Processada(
                NUMERO_PEDIDO=rec.NUMERO_PEDIDO,
                NUMERO_NF=rec.NUMERO_NF,
                PROTOCOLO_AUTORIZACAO=rec.PROTOCOLO_AUTORIZACAO,
                DATA_AUTORIZACAO=dataAutorizacao,
                MENSAGEM=rec.RESPOSTA_SEFAZ
            )

        if len(recusada) > 0:
            rec = recusada[0]

            return NFCe_Processada(
                NUMERO_PEDIDO=rec.NUMERO_PEDIDO,
                NUMERO_NF=rec.NUMERO_NF,
                PROTOCOLO_AUTORIZACAO='',
                DATA_AUTORIZACAO='',
                MENSAGEM=rec.RESPOSTA_SEFAZ
            )

        return NFCe_Processada(
            NUMERO_PEDIDO=filtro.NUMERO_PEDIDO,
            NUMERO_NF=0,
            PROTOCOLO_AUTORIZACAO='',
            DATA_AUTORIZACAO='',
            MENSAGEM='Aguardando resposta'
        )

    async def listaEmpresa(self) -> List[listaDeEmpresa]:
        rows = db.query_all(
            'SELECT ID_EMPRESA, NOME_FANTASIA, CNPJ, MERCHANT_ID_IFOOD FROM tb_empresa'
        )

        retorno = [
            listaDeEmpresa(
                ID_EMPRESA=item['ID_EMPRESA'],
                NOME_FANTASIA='' if item['NOME_FANTASIA'] is None else item['NOME_FANTASIA'],
                CNPJ=item['CNPJ'],
                MERCHANT_ID_IFOOD='' if item['MERCHANT_ID_IFOOD'] is None else item['MERCHANT_ID_IFOOD']
            )
            for item in rows
        ]

        return retorno

    async def atualizaMerchantID(self, record: listaDeEmpresa):
        sql = '''
            UPDATE tb_empresa
            SET MERCHANT_ID_IFOOD = %s, GRANT_TYPE_IFOOD = %s, CLIENT_ID_IFOOD = %s,
                CLIENT_SECRET_IFOOD = %s
            WHERE ID_EMPRESA = %s
        '''
        params = (
            record.MERCHANT_ID_IFOOD,
            'client_credentials',
            '7fb7a216-2c42-46cf-9720-2b43f8ab29a2',
            '36vh4ie991co0t88o0i6j7577h7ksuja4iriilu4y7w63o1ocn158423b64o9wpjd0wqc39cive5tt590l3qyolbrjha7y2rsls',
            record.ID_EMPRESA,
        )

        db.execute(sql, params)

    async def getLoginZe(self) -> dadosZe:
        rows = db.query_all('SELECT EMAIL_LOGIN_ZE, SENHA_LOGIN_ZE FROM tb_empresa')

        retorno = dadosZe(
            EMAIL='',
            SENHA=''
        )

        f1 = [item for item in rows if item['EMAIL_LOGIN_ZE'] is not None]

        f2 = [item for item in f1 if len(item['EMAIL_LOGIN_ZE']) > 0]

        return dadosZe(EMAIL=f2[0]['EMAIL_LOGIN_ZE'], SENHA=f2[0]['SENHA_LOGIN_ZE']) if len(f2) > 0 else retorno

    async def atualizaDadosZe(self, dados: dadosZe):
        db.execute(
            'UPDATE tb_empresa SET EMAIL_LOGIN_ZE = %s, SENHA_LOGIN_ZE = %s',
            (dados.EMAIL, dados.SENHA)
        )

    def gravaItensPedido(self, item: itemPedido, conn=None) -> bool:
        rec = (db.query_one_in(conn, 'SELECT ID_PRODUTO, ID_TRIBUTO FROM tb_produto WHERE ID_PRODUTO = %s', (item.ID_PRODUTO,))
               if conn is not None else
               db.query_one('SELECT ID_PRODUTO, ID_TRIBUTO FROM tb_produto WHERE ID_PRODUTO = %s', (item.ID_PRODUTO,)))

        idTributo = rec['ID_TRIBUTO']

        sql = '''
            INSERT INTO tb_item_pedido
                (NUMERO_PEDIDO, ID_PRODUTO, CODIGO_PRODUTO, QTDE, PRECO_UNITARIO, VALOR_TOTAL,
                 ID_TRIBUTO, OBS_ITEM, ID_ITEM_LOCAL, ID_TERMINAL)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            item.NUMERO_PEDIDO, item.ID_PRODUTO, item.CODIGO_PRODUTO, item.QTDE,
            item.PRECO_UNITARIO, item.VALOR_TOTAL, idTributo, item.OBS_ITEM,
            item.ID_ITEM_LOCAL, item.ID_TERMINAL,
        )

        descricaoProduto = self.getDescricaoProduto(item.ID_PRODUTO)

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
            datetime.today(), idTributo, "", "", 0, 0, 0, 0, 0, descricaoProduto, 0, 0, 0, "",
        )

        if conn is not None:
            db.execute_in(conn, sql, params)
            db.execute_in(conn, sql1, params1)
        else:
            db.execute(sql, params)
            db.execute(sql1, params1)

    async def listTributo(self) -> List[listaDeTributo]:
        rows = db.query_all('SELECT * FROM tb_tributo', map_cls=mapTributo)

        lista = [
            listaDeTributo(
                ID_TRIBUTO=item.ID_TRIBUTO,
                NOME_OPERACAO=item.NOME_OPERACAO
            )
            for item in rows
        ]

        retorno = sorted(lista, key=lambda e: e.NOME_OPERACAO)

        return retorno

    async def listTributoCompleto(self) -> List[tributoCompleto]:
        # Tabela de tributos inteira (NCM/CFOP/CST/alíquotas), sem filtro
        # por pedido -- usada pelo frontend pra cachear localmente em
        # json_temp/tributos.json e montar a NFC-e sem depender de uma
        # chamada ao backend no momento da emissão (Zeus/nfceZeus.py).
        # Mesmo endpoint/formato usado no Zion_PDV_Nativo.
        rows = db.query_all('SELECT * FROM tb_tributo', map_cls=mapTributo)

        return [
            tributoCompleto(
                ID_TRIBUTO=item.ID_TRIBUTO,
                NCM=item.NCM or '',
                CFOP=item.CFOP or '',
                CST=item.CST or '',
                ALIQ_ICMS=float(item.ALIQ_ICMS) if item.ALIQ_ICMS is not None else 0.0,
                CST_PIS=item.CST_PIS or '',
                ALIQ_PIS=float(item.ALIQ_PIS) if item.ALIQ_PIS is not None else 0.0,
                CST_COFINS=item.CST_COFINS or '',
                ALIQ_COFINS=float(item.ALIQ_COFINS) if item.ALIQ_COFINS is not None else 0.0,
                CEST=item.CEST or '',
                NOME_OPERACAO=item.NOME_OPERACAO or '',
                IBS=float(item.IBS) if item.IBS is not None else 0.0,
                CBS=float(item.CBS) if item.CBS is not None else 0.0
            )
            for item in rows
        ]

    async def listItensParaNFe(self, filtro: filtroNumeroPedido) -> List[itemsNFe]:
        rows = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (filtro.NUMERO_PEDIDO,),
            map_cls=mapItemPedido
        )

        lista = [
            itemsNFe(
                NUMERO_ITEM=item.NUMERO_ITEM,
                DESCRICAO_PRODUTO=self.getDescricaoProduto(item.ID_PRODUTO),
                QTDE=int(item.QTDE),
                PRECO=float(item.PRECO_UNITARIO),
                TOTAL=float(item.VALOR_TOTAL),
                ID_TRIBUTO=int(item.ID_TRIBUTO)
            )
            for item in rows
        ]

        return lista

    async def setTributoItemPedido(self, item: itemTributo):
        db.execute(
            'UPDATE tb_item_pedido SET ID_TRIBUTO = %s WHERE NUMERO_ITEM = %s',
            (item.ID_TRIBUTO, item.NUMERO_ITEM)
        )

    async def conferePagamento(self, record: listaDePagamentos):
        db.execute(
            'UPDATE tb_pedido_pagamento SET VALOR_PAGO_STONE = %s WHERE ID_PAGAMENTO = %s',
            (record.TOTAL_PAGO, record.ID_PAGAMENTO)
        )

    async def getID_Cliente(self, NUMERO_PEDIDO: int) -> int:
        rec = db.query_one(
            'SELECT ID_CLIENTE FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (NUMERO_PEDIDO,)
        )

        return rec['ID_CLIENTE']

    def preencheConsumidorFinal(self, consumidorFinal: clienteEndereco, _pedido: ped) -> ped:
        cliente = db.query_one(
            'SELECT * FROM tb_cliente WHERE ID_CLIENTE = %s',
            (consumidorFinal.ID_CLIENTE,),
            map_cls=mapCliente
        )

        endereco = db.query_one(
            'SELECT * FROM tb_endereco_cliente WHERE ID_ENDERECO = %s',
            (consumidorFinal.ID_ENDERECO,),
            map_cls=mapEnderecoCliente
        )

        _pedido.NOME_CLIENTE = cliente.NOME_CLIENTE
        _pedido.ENDERECO_CLIENTE = ' '.join(
            str(parte).strip() for parte in (
                endereco.ENDERECO,
                endereco.NUMERO_ENDERECO,
                endereco.COMPLEMENTO_ENDERECO
            ) if parte is not None and len(str(parte).strip()) > 0
        )

        _pedido.BAIRRO_CLIENTE = endereco.BAIRRO
        _pedido.TELEFONE_CLIENTE = cliente.TELEFONE_CLIENTE

        return _pedido

    def checaConsumidorFinal(self) -> clienteEndereco:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        endereco_empresa = "ISENTO"
        numero_endereco_empresa = "SN"
        complemento_endereco_empresa = ""
        bairro_empresa = "ISENTO"
        cep_empresa = ""
        municipio_empresa = ""
        uf_empresa = ""
        telefone_empresa = "11"
        id_empresa = 1

        if empresa is not None:
            endereco_raw = (
                empresa.ENDERECO.strip()
                if isinstance(empresa.ENDERECO, str)
                else ""
            )

            if len(endereco_raw) > 0:
                partes_endereco = [item.strip() for item in endereco_raw.split(",")]

                endereco_empresa = partes_endereco[0] if len(partes_endereco[0]) > 0 else "ISENTO"

                if len(partes_endereco) > 1 and len(partes_endereco[1]) > 0:
                    numero_endereco_empresa = self.qBase.onlyNumbers(partes_endereco[1]).strip()

                if len(partes_endereco) > 2 and len(partes_endereco[2]) > 0:
                    complemento_endereco_empresa = partes_endereco[2]

                if len(numero_endereco_empresa) == 0:
                    numero_endereco_empresa = "SN"

            bairro_empresa = (
                empresa.BAIRRO.strip()
                if isinstance(empresa.BAIRRO, str) and len(empresa.BAIRRO.strip()) > 0
                else "ISENTO"
            )
            cep_empresa = "" if empresa.CEP is None else str(empresa.CEP).strip()
            municipio_empresa = "" if empresa.CIDADE is None else str(empresa.CIDADE).strip()
            uf_empresa = "" if empresa.UF is None else str(empresa.UF).strip()
            telefone_empresa = (
                "11"
                if empresa.TELEFONE is None or len(str(empresa.TELEFONE).strip()) == 0
                else str(empresa.TELEFONE).strip()
            )
            id_empresa = 1 if empresa.ID_EMPRESA is None else int(empresa.ID_EMPRESA)

        cliente = db.query_one(
            'SELECT * FROM tb_cliente WHERE NOME_CLIENTE LIKE %s',
            ("%{}%".format("CONSUMIDOR FINAL"),),
            map_cls=mapCliente
        )

        with db.transaction() as conn:
            if cliente is None:
                # NOTA: essa tabela (tb_cliente) não tem colunas SENHA_CLIENTE/NICKNAME/
                # METADE/UM_TERCO no schema mapeado em base/mapTable.py — esse INSERT já
                # falhava (ou dependia de colunas extras fora do schema documentado) antes
                # da migração; preservado 1:1, não é um dos 3 bugs aprovados para correção.
                sql = '''
                    INSERT INTO tb_cliente
                        (NOME_CLIENTE, ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                         BAIRRO_CLIENTE, CEP_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE,
                         TELEFONE_CLIENTE, EMAIL_CLIENTE, ID_EMPRESA, SENHA_CLIENTE, NICKNAME,
                         METADE, UM_TERCO, CPF, IE, TAXA_ENTREGA)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                params = (
                    "CONSUMIDOR FINAL", endereco_empresa, numero_endereco_empresa,
                    complemento_endereco_empresa, bairro_empresa, cep_empresa,
                    municipio_empresa, uf_empresa, telefone_empresa,
                    "consumidorfinal@gmail.com", id_empresa, "", "", 1, 1, "ISENTO",
                    "ISENTO", 0,
                )

                ID_CLIENTE = db.execute_in(conn, sql, params)
            else:
                ID_CLIENTE = int(cliente.ID_CLIENTE)

            endereco = db.query_one_in(
                conn,
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s',
                (ID_CLIENTE,),
                map_cls=mapEnderecoCliente
            )

            if endereco is None:
                sql = '''
                    INSERT INTO tb_endereco_cliente
                        (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, BAIRRO,
                         CEP, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                params = (
                    ID_CLIENTE, endereco_empresa, numero_endereco_empresa,
                    complemento_endereco_empresa, bairro_empresa, cep_empresa,
                    municipio_empresa, uf_empresa, id_empresa, 0, 0,
                )

                ID_ENDERECO = db.execute_in(conn, sql, params)
            else:
                ID_ENDERECO = int(endereco.ID_ENDERECO)

        return clienteEndereco(ID_CLIENTE=ID_CLIENTE, ID_ENDERECO=ID_ENDERECO)

    def getTransporte(self) -> int:
        transporte = db.query_all('SELECT ID_TRANSPORTE, NOME_TRANSPORTE FROM tb_transporte')

        if len(transporte) == 0:
            return None

        ID_TRANSPORTE = transporte[0]['ID_TRANSPORTE']

        return int(ID_TRANSPORTE)

    def clienteEnderecoExiste(self, idCliente: int, idEndereco: int) -> bool:
        sql = '''
            SELECT 1 FROM tb_endereco_cliente e
            INNER JOIN tb_cliente c ON c.ID_CLIENTE = e.ID_CLIENTE
            WHERE e.ID_CLIENTE = %s AND e.ID_ENDERECO = %s
        '''
        return db.query_one(sql, (idCliente, idEndereco)) is not None

    def getClientePedido(self, idCliente: int, idEndereco: int) -> clientePedido:
        sql = '''
            SELECT c.CPF, c.NOME_CLIENTE, e.ENDERECO, e.NUMERO_ENDERECO, e.COMPLEMENTO_ENDERECO,
                   e.BAIRRO, c.TELEFONE_CLIENTE, e.MUNICIPIO, e.UF, c.EMAIL_CLIENTE
            FROM tb_endereco_cliente e
            INNER JOIN tb_cliente c ON c.ID_CLIENTE = e.ID_CLIENTE
            WHERE e.ID_CLIENTE = %s AND e.ID_ENDERECO = %s
        '''

        cliente = db.query_one(sql, (idCliente, idEndereco))

        retorno = clientePedido(
            CPF=cliente['CPF'] if cliente['CPF'] is not None else 'ISENTO',
            NOME_CLIENTE=cliente['NOME_CLIENTE'] if cliente['NOME_CLIENTE'] is not None else 'CONSUMIDOR FINAL',
            ENDERECO=cliente['ENDERECO'] if cliente['ENDERECO'] is not None else 'ISENTO',
            NUMERO_ENDERECO=cliente['NUMERO_ENDERECO'] if cliente['NUMERO_ENDERECO'] is not None else 'SN',
            COMPLEMENTO=cliente['COMPLEMENTO_ENDERECO'] if cliente['COMPLEMENTO_ENDERECO'] is not None else '',
            BAIRRO=cliente['BAIRRO'] if cliente['BAIRRO'] is not None else 'ISENTO',
            TELEFONE=cliente['TELEFONE_CLIENTE'] if cliente['TELEFONE_CLIENTE'] is not None else '9999999999',
            CIDADE=cliente['MUNICIPIO'] if cliente['MUNICIPIO'] is not None else 'ISENTO',
            UF=cliente['UF'] if cliente['UF'] is not None else 'SP',
            EMAIL=cliente['EMAIL_CLIENTE'] if cliente['EMAIL_CLIENTE'] is not None else 'c'
        )

        return retorno

    def saveOrderDelivery(self, order: Order):
        consumidorFinal = self.checaConsumidorFinal()

        if not isinstance(consumidorFinal, clienteEndereco):
            raise Exception('Cliente consumidor final não cadastrado')

        order.pedido.ID_CLIENTE = consumidorFinal.ID_CLIENTE if order.pedido.ID_CLIENTE in[0, -1] else order.pedido.ID_CLIENTE
        order.pedido.ID_ENDERECO = consumidorFinal.ID_ENDERECO if order.pedido.ID_ENDERECO in[0, -1] else order.pedido.ID_ENDERECO

        # Cliente/endereço que não existe (mais) no banco -- o frontend da
        # loja manda um ID_CLIENTE local que nunca sincronizou ou foi
        # excluído. Grava como consumidor final em vez de quebrar em
        # getClientePedido (o pedido ficava sendo reenviado sem parar).
        if not self.clienteEnderecoExiste(order.pedido.ID_CLIENTE, order.pedido.ID_ENDERECO):
            order.pedido.ID_CLIENTE = consumidorFinal.ID_CLIENTE
            order.pedido.ID_ENDERECO = consumidorFinal.ID_ENDERECO

        order.pedido = self.preencheConsumidorFinal(
            consumidorFinal,
            order.pedido
        )

        idTransporte = self.getTransporte()

        if not isinstance(idTransporte, int):
            raise Exception('Transporte não definido')

        order.pedido.ID_TRANSPORTE = idTransporte

        numeroPedido = self.gravaPedido(order)

        if isinstance(numeroPedido, str):
            return numeroPedido

        return NUM_PEDIDO(NUMERO_PEDIDO=numeroPedido)

    def gravaPedido(self, order: Order) -> dict | str:
        with db.transaction() as conn:
            numeroPedido = self.insereNovoPedido(order.pedido, conn=conn)

            assert isinstance(numeroPedido, int)

            assert numeroPedido > 0

            order.pedido.NUMERO_PEDIDO = numeroPedido

            for item in order.itemsPedido:
                item.NUMERO_PEDIDO = numeroPedido

            for item in order.pagamento:
                item.NUMERO_PEDIDO = numeroPedido

            [self.gravaItensPedido(item, conn=conn) for item in order.itemsPedido]
            [self.gravaPagamentos(item, conn=conn) for item in order.pagamento]

            if order.impressaoPedido.IMPRESSAO_NAO_FISCAL == 1:
                db.execute_in(
                    conn,
                    'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                    (numeroPedido, order.impressaoPedido.NUMERO_IMPRESSORA)
                )

            if order.impressaoPedido.IMPRESSAO_FISCAL == 1:
                self.test_gravaImpressaoFiscal(numeroPedido, conn=conn)

        return numeroPedido

    def insereNovoPedido(self, pedido: pedido, conn=None) -> int:

        cliente = self.getClientePedido(pedido.ID_CLIENTE, pedido.ID_ENDERECO)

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
            datetime.strptime(pedido.DATA_HORA, "%d/%m/%Y %H:%M"),
            datetime.strptime(pedido.DATA_ENTREGA, "%d/%m/%Y %H:%M"),
            datetime.strptime(pedido.DATA_HORA_AGENDA, "%d/%m/%Y %H:%M"),
            pedido.TEMPO_ENTREGA,
            datetime.strptime(pedido.TEMPO_RETIRADA_LOJA, "%d/%m/%Y %H:%M"),
            datetime.strptime(pedido.TEMPO_MOTOBOY_CAMINHO, "%d/%m/%Y %H:%M"),
            pedido.ID_CLIENTE,
            pedido.ID_ENDERECO,
            pedido.CPF,
            pedido.IE,
            cliente.NOME_CLIENTE,
            cliente.ENDERECO,
            cliente.BAIRRO,
            cliente.TELEFONE,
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
            datetime.strptime(pedido.TEMPO_ATENDIMENTO_ROBO, "%d/%m/%Y %H:%M"),
            datetime.strptime(pedido.TEMPO_ENTREGA_PEDIDO, "%d/%m/%Y %H:%M"),
            pedido.ID_PEDIDO_LOCAL,
            pedido.ID_TERMINAL,
        )

        if conn is not None:
            return db.execute_in(conn, sql, params)

        return db.execute(sql, params)

    def gravaPagamentos(self, item: pedidoPagamento, conn=None) -> bool:

        formaPagto = item.FORMA_PAGTO

        if '.' in formaPagto:
            formaPagto = formaPagto[formaPagto.index('.') + 1:].strip()

        sql = '''
            INSERT INTO tb_pedido_pagamento
                (NUMERO_PEDIDO, DATA_HORA, FORMA_PAGTO, VALOR_PAGO, ID_CAIXA, ORIGEM,
                 ID_PAGAMENTO_LOCAL, ID_TERMINAL, CODIGO_NSU, VALOR_PAGO_STONE,
                 DATA_AUTORIZACAO, BANDEIRA)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            item.NUMERO_PEDIDO,
            datetime.strptime(item.DATA_HORA, "%d/%m/%Y %H:%M"),
            formaPagto,
            item.VALOR_PAGO,
            item.ID_CAIXA,
            item.ORIGEM,
            item.ID_PAGAMENTO_LOCAL,
            item.ID_TERMINAL,
            item.CODIGO_NSU,
            item.VALOR_PAGO_STONE,
            datetime.strptime('01/01/1901 00:00', "%d/%m/%Y %H:%M"),
            item.BANDEIRA,
        )

        if conn is not None:
            db.execute_in(conn, sql, params)
        else:
            db.execute(sql, params)

    def buscaProximaNF(self):
        # Síncrona: é chamada de dentro do /saveOrder, que já roda no event
        # loop do FastAPI -- o asyncio.run() que havia aqui falhava sempre
        # ("cannot be called from a running event loop").
        _empresa = db.query_all('SELECT ID_EMPRESA, NUMERO_NFCE, SERIE_NFCE FROM tb_empresa')

        NF = 0 if _empresa[0]['NUMERO_NFCE'] == None else _empresa[0]['NUMERO_NFCE']

        retorno = [
            NF,
            "1" if _empresa[0]['SERIE_NFCE'] == None else _empresa[0]['SERIE_NFCE'],
        ]

        return retorno

    async def test_gravaImpressaoNaoFiscal(
        self, impressaoNaoFiscal: filaComanda
    ) -> bool:
        assert self.gravaImpressaoNaoFiscal(impressaoNaoFiscal) == True

        return True

    def gravaImpressaoNaoFiscal(self, impressaoNaoFiscal: filaComanda) -> bool:
        db.execute(
            'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
            (impressaoNaoFiscal.NUMERO_COMANDA, 0)
        )

    def test_gravaImpressaoFiscal(self, numeroPedido: int, conn=None) -> bool:
        assert self.gravaImpressaoFiscal(numeroPedido, conn=conn) == True

        return True

    def gravaImpressaoFiscal(self, numeroPedido: int, conn=None) -> bool:
        _nf = self.buscaProximaNF()

        sql = '''
            INSERT INTO tb_pedido_nfe
                (NUMERO_PEDIDO, XML_NOTA, RESPOSTA_SEFAZ, NUMERO_NF, SERIE_NF,
                 CHAVE_ACESSO_NF, PROTOCOLO_AUTORIZACAO, PROCESSADO, ASSINATURA_NFCE,
                 DATA_AUTORIZACAO_NFCE, CHAVE_PEDIDO, XML_DEVOLUCAO, NUMERO_NF_DEVOLUCAO,
                 GERAR_DANFE, ID_EMPRESA, CHAVE_NF_DEVOLUCAO, ID_PEDIDO_NFE_LOCAL, ID_TERMINAL)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            numeroPedido, "", "", _nf[0], _nf[1], "", "", 1, "", "", "", "", 0, 0, 1, "", 0, 0,
        )

        if conn is not None:
            db.execute_in(conn, sql, params)
        else:
            db.execute(sql, params)

        return True
