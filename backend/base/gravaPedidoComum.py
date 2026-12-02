from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from typing import List

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.mapTable import mapFormaPagto

from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion


class gravaPedidoComum:
    """Gravação de pedido (tb_pedido/tb_item_pedido/tb_pedido_pagamento/
    tb_estoque/tb_financeiro) fatorada de IFood/views/integracao.py --
    100% genérica (opera só em cima de pedidoZion/itemPedido/
    pedidoPagamento/OrderZion, nada específico de iFood), pra não duplicar
    esse tanto de SQL em cada integração nova (Keeta, e as que vierem
    depois). O IFood/views/integracao.py NÃO foi alterado -- continua com
    a própria cópia, testada e em produção; esta classe é usada só pelas
    integrações novas."""

    def __init__(self):
        self.idPlanoPagtoFuturo = "1.0.2"

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1

        return str1[0: max]

    async def getDescricaoProduto(self, ID_PRODUTO) -> str:
        rec = db.query_one(
            'SELECT DESCRICAO_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
            (ID_PRODUTO,)
        )

        return rec['DESCRICAO_PRODUTO']

    async def buscaCaixaDelivery(self, dataPedido: datetime, empresa: any):
        return buscaCaixaDeliveryAberto(empresa)

    async def gravaPedido(self, order: OrderZion, colunasExtras: dict = None) -> int:
        """colunasExtras: {COLUNA: valor} de tb_pedido que não estão no
        INSERT comum (colunas de integração nova, ex.: Cardápio Web).
        Vão num UPDATE na MESMA transação -- assim uma coluna nova não
        entra no INSERT de todas as integrações (banco que ainda não rodou
        o ALTER TABLE quebraria a gravação de qualquer origem). As chaves
        são nomes de coluna fixos no código, nunca vindos de fora."""
        with db.transaction() as conn:
            formasOriginais = formasPagto(order.pagamento)

            await aplicaAgrupamentoFormaPagto(order.pagamento, conn=conn)

            # cfg/fechamentoFormaPagto.json (opcional): fecha (3) o pedido
            # pago só com as formas configuradas.
            aplicaFechamentoFormaPagto(order.pedido, order.pagamento, formasOriginais)

            numeroPedido = await self.insereNovoPedido(order.pedido, conn=conn)

            if colunasExtras:
                sets = ', '.join(f'{coluna} = %s' for coluna in colunasExtras)

                db.execute_in(
                    conn,
                    f'UPDATE tb_pedido SET {sets} WHERE NUMERO_PEDIDO = %s',
                    (*colunasExtras.values(), numeroPedido)
                )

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

            if order.impressaoPedido.IMPRESSAO_NAO_FISCAL == 1:
                for i in range(order.impressaoPedido.NUMERO_VIAS):
                    db.execute_in(
                        conn,
                        'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                        (numeroPedido, order.impressaoPedido.NUMERO_IMPRESSORA)
                    )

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
                TEMPO_ATENDIMENTO_ROBO, TEMPO_ENTREGA_PEDIDO, ID_PEDIDO_LOCAL, ID_TERMINAL,
                ID_PEDIDO_KEETA, NUMERO_PEDIDO_KEETA
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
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
            pedido.ID_PEDIDO_KEETA,
            pedido.NUMERO_PEDIDO_KEETA,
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

        itens = [
            (await self.getDescricaoProduto(item.ID_PRODUTO), item.QTDE)
            for item in itemsPedido
        ]

        strItems = ', '.join(
            [f'[{nome}, Qtde: {str(qtde)}]' for nome, qtde in itens]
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

        itens = [
            (await self.getDescricaoProduto(item.ID_PRODUTO), item.QTDE)
            for item in itemsPedido
        ]

        strItems = ', '.join(
            [f'[{nome}, Qtde: {str(qtde)}]' for nome, qtde in itens]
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
