from datetime import datetime, date, timedelta
from typing import List

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO

from Zion.models.Order import Order
from Zion.models.pedidoPagamento import pedidoPagamento as pedidoPagamentoDelivery
from Zion.models.itemPedido import itemPedido as itemPedidoDelivery
from Zion.models.pedido import pedido as pedidoDelivery

import infra.db as db
from base.caixaDelivery import buscaCaixaDeliveryAberto
from base.agrupamentoFormaPagto import aplicaAgrupamentoFormaPagto
from base.fechamentoFormaPagto import aplicaFechamentoFormaPagto, formasPagto
from base.gravaPedidoComum import gravaPedidoComum
from base.mapTable import mapEmpresa, mapCliente, mapEnderecoCliente
from base.qBase import qBase

class integracaoZion:
    def __init__(self):
        self.empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        self.utils = qBase()

    async def integraPedidos(self, dados: List[Order]):
        for item in dados:
            await self.parseZionDelivery(item)

    async def parseZionDelivery(self, order: Order):
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        transporte = db.query_one('SELECT * FROM tb_transporte')

        PRODUTOS = sum([item.VALOR_TOTAL for item in order.items])
        DESCONTO = order.Pedido.DESCONTO
        TAXA_ENTREGA = order.Pedido.TAXA_ENTREGA
        CAIXINHA = 0
        TROCO = order.Pedido.TROCO
        TOTAL = order.Pedido.TOTAL_PEDIDO

        TROCO = TROCO - TOTAL if TROCO > TOTAL else 0

        dHora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        dEntrega = dHora

        idCaixa = await self.buscaCaixaDelivery(date.today(), empresa)

        COMENTARIOS = order.Pedido.INFO_ADICIONAL if isinstance(order.Pedido.INFO_ADICIONAL, str) else ''

        clienteEndereco = None

        cpf = order.Pedido.CPF

        isDocument = len(self.utils.onlyNumbers(cpf)) > 0

        if isDocument and len(cpf) > 0:
            cpf = self.utils.onlyNumbers(order.Pedido.CPF)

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
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND CEP = %s',
                (idCliente, order.CEP),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)

            elif len(endereco) == 0:
                idEndereco = await self.gravaNovoEndereco(idCliente, order, empresa)
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente(order, empresa)

        origem = 'Delivery próprio'

        formaPagto = '|'.join([item.DESCRICAO_FORMA for item in order.pagamentos])

        if len(formaPagto) > 30:
            formaPagto = formaPagto[0:30]

        receber = " | *RECEBER O PAGAMENTO NO CLIENTE"
        COMENTARIOS += receber

        lat = 0.00
        lng = 0.00

        address = order.Pedido

        endereco = address.ENDERECO_CLIENTE if address is not None else empresa.ENDERECO
        numeroEndereco = address.NUMERO_ENDERECO if address is not None else 'SN'
        complemento = address.COMPLEMENTO_ENDERECO if address is not None else ''
        bairro = address.BAIRRO_CLIENTE if address is not None else empresa.BAIRRO

        endereco = ''.join([
            endereco, ', ',
            numeroEndereco, ' ',
            complemento
        ])

        pedido = pedidoDelivery(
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
            NOME_CLIENTE=self.stringMax(order.Pedido.NOME_CLIENTE, 120),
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
            NUMERO_PEDIDO_DELIVERY=order.Pedido.NUMERO_PEDIDO,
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

        items = [
            itemPedidoDelivery(
                NUMERO_ITEM=0,
                NUMERO_PEDIDO=0,
                ID_PRODUTO=item.ID_PRODUTO,
                CODIGO_PRODUTO='',
                QTDE=item.QTDE,
                PRECO_UNITARIO=item.PRECO_UNITARIO,
                VALOR_TOTAL=item.VALOR_TOTAL,
                ID_TRIBUTO=item.ID_TRIBUTO,
                OBS_ITEM='',
                ID_ITEM_LOCAL=0,
                ID_TERMINAL=0
            )

            for item in order.items
        ]

        pagamentos = [
            pedidoPagamentoDelivery(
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

        orderZion = Order(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        await self.gravaPedido(orderZion)

    async def gravaNovoCliente(self, order: pedidoDelivery, empresa: any) -> tuple:
        customer = order.NOME_CLIENTE
        idEmpresa = empresa.ID_EMPRESA

        endereco = order.ENDERECO_CLIENTE
        numeroEndereco = order.NUMERO_ENDERECO
        complemento = order.COMPLEMENTO_ENDERECO
        bairro = order.BAIRRO_CLIENTE
        cidade = order.CIDADE
        uf = order.UF
        cep = order.CEP

        lat = 0.00
        lng = 0.00

        try:
            lat = order.LATITUDE
            lng = order.LONGITUDE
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
                self.stringMax(customer, 120).upper(),
                "",
                self.stringMax(order.TELEFONE_CLIENTE, 20),
                idEmpresa,
                self.stringMax(endereco, 200),
                self.stringMax(numeroEndereco, 12),
                self.stringMax(complemento, 50),
                self.stringMax(bairro, 150),
                self.stringMax(cep, 9),
                self.stringMax(cidade, 80),
                self.stringMax(uf, 2),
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

    def stringMax(self, str1: str, max: int) -> str:
        if str1 is None:
            str1 = ''

        if len(str1) <= max:
            return str1

        return str1[0: max]

    async def gravaNovoEndereco(self, ID_CLIENTE, order: pedidoDelivery, empresa: any) -> int:
        idEmpresa = empresa.ID_EMPRESA

        endereco = order.ENDERECO_CLIENTE
        numeroEndereco = order.NUMERO_ENDERECO
        complemento = order.COMPLEMENTO_ENDERECO
        bairro = order.BAIRRO_CLIENTE
        cidade = order.CIDADE
        uf = order.UF
        cep = order.CEP

        lat = 0.00
        lng = 0.00

        try:
            lat = order.LATITUDE
            lng = order.LONGITUDE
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

    async def buscaCaixaDelivery(self, dataPedido: datetime, empresa: any):
        return buscaCaixaDeliveryAberto(empresa)

    async def gravaPedido(self, order: Order):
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

            if order.impressaoPedido.IMPRESSAO_NAO_FISCAL == 1:
                for i in range(order.impressaoPedido.NUMERO_VIAS):
                    db.execute_in(
                        conn,
                        'INSERT INTO tb_fila_comanda (NUMERO_COMANDA, PROCESSADO) VALUES (%s, %s)',
                        (numeroPedido, order.impressaoPedido.NUMERO_IMPRESSORA)
                    )

        return numeroPedido

    async def insereNovoPedido(self, pedido: pedidoDelivery, conn=None) -> int:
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

    async def gravaItensPedido(self, item: itemPedidoDelivery, conn=None) -> bool:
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

    async def gravaPagamentos(self, item: pedidoPagamentoDelivery, conn=None) -> bool:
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
