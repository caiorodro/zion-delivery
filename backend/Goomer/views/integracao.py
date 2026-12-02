from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import infra.db as db
from base.gravaPedidoComum import gravaPedidoComum
from base.produto import proximoCodigoProduto
from base.mapTable import mapEmpresa, mapProduto, mapTransporte, mapCliente, mapEnderecoCliente

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from Goomer.models.prefs import prefs

ORIGEM_GOOMER = 'Goomer'


class integracao:
    """Gravação do pedido da Goomer (chamado por POST integrarPedidoGoomer,
    ver routePedido.py). Espelha Keeta/views/integracao.py -- reaproveita
    base/gravaPedidoComum.py pra não duplicar a parte genérica de gravação
    (tb_pedido/tb_item_pedido/... + baixa de estoque/financeiro).

    Mapeamento de campos porta o parseGoomer() de
    C:\\Projetos\\ZionPDVLocal\\DC_Dados\\Views\\DC_Delivery.cs (sistema
    antigo, já validado em produção) -- só troca Entity Framework/C# por
    SQL direto/Python, e ID_PEDIDO_IFOOD/NUMERO_PEDIDO (que o código antigo
    reaproveitava genericamente) pelas colunas dedicadas
    ID_PEDIDO_GOOMER/ORDER_NUMBER_GOOMER que esse schema já tem."""

    def __init__(self):
        self.gravador = gravaPedidoComum()
        self.prefsGoomer = None

    def _money(self, v, default: float = 0.0) -> float:
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    async def integrarPedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Idempotente: se o pedido já estava gravado, devolve o
        NUMERO_PEDIDO existente (não None) -- assim o robô tira do outbox
        em vez de retentar pra sempre. None só quando de fato não gravou."""
        self.prefsGoomer = pref

        orderId = order.get('id')

        existente = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_GOOMER = %s',
            (orderId,)
        )

        if existente is not None:
            return existente['NUMERO_PEDIDO']

        return await self.parseGoomer(order)

    async def getProduto(self, item: dict, idEmpresa: int):
        codigoGoomer = item.get('code') or ''
        nome = item.get('name') or ''

        if codigoGoomer:
            rec = db.query_all(
                'SELECT * FROM tb_produto WHERE CODIGO_GOOMER = %s',
                (codigoGoomer,),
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

        preco = self._money(item.get('price'))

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
            proximoCodigoProduto(), '', nome if len(nome) < 151 else nome[0:150], preco,
            0, idTributo, preco, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, '', codigoGoomer, '', 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        rec = db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )

        return rec[0]

    async def gravaNovoCliente(self, cpf: str, nome: str, telefone: str,
                                endereco: str, numeroEndereco: str, complemento: str,
                                bairro: str, cidade: str, uf: str, empresa: any) -> tuple:
        idEmpresa = empresa.ID_EMPRESA

        with db.transaction() as conn:
            sqlCliente = '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsCliente = (
                self.gravador.stringMax(nome, 120).upper(), "",
                self.gravador.stringMax(telefone, 20), idEmpresa,
                self.gravador.stringMax(endereco, 200), self.gravador.stringMax(numeroEndereco, 12),
                self.gravador.stringMax(complemento, 50), '',
                self.gravador.stringMax(bairro, 150), self.gravador.stringMax(cidade, 80),
                self.gravador.stringMax(uf, 2), self.gravador.stringMax(cpf, 15),
            )

            ID_CLIENTE = db.execute_in(conn, sqlCliente, paramsCliente)

            sqlEndereco = '''
                INSERT INTO tb_endereco_cliente
                    (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                     BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            paramsEndereco = (
                ID_CLIENTE, self.gravador.stringMax(endereco, 200),
                self.gravador.stringMax(numeroEndereco, 12), self.gravador.stringMax(complemento, 50),
                '', self.gravador.stringMax(bairro, 150), self.gravador.stringMax(cidade, 80),
                self.gravador.stringMax(uf, 2), idEmpresa, 0.0, 0.0,
            )

            ID_ENDERECO = db.execute_in(conn, sqlEndereco, paramsEndereco)

        return (ID_CLIENTE, ID_ENDERECO)

    async def parseGoomer(self, order: dict) -> Optional[int]:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)
        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        PRODUTOS = self._money(order.get('subtotal'))
        DESCONTO = self._money(order.get('discount'))
        TAXA_ENTREGA = self._money(order.get('deliveryFee'))
        CAIXINHA = 0.0
        TROCO = self._money(order.get('paymentChange'))
        TOTAL = self._money(order.get('total'))

        customer = order.get('customer') or {}
        address = order.get('address')

        cpf = order.get('cpfFiscal') or 'ISENTO'
        nome = customer.get('name') or ''
        telefone = customer.get('phone') or ''

        payments = order.get('payments') or []
        formaPagto = (payments[0].get('type') or '').upper() if payments else ''

        if not formaPagto and payments:
            formaPagto = (payments[0].get('method') or '').upper()

        formaPagto = self.gravador.stringMax(formaPagto, 30)

        if address:
            street = address.get('street') or ''
            streetNumber = address.get('streetNumber')
            enderecoTxt = f"{street}, {streetNumber}" if streetNumber else street
            complemento = address.get('complement') or ''
            bairro = address.get('neighborhood') or ''
            cidade = address.get('city') or ''
            uf = address.get('state') or ''
            comentarios = address.get('reference') or ''
        else:
            # Sem endereço = retirada/consumo local -- mesmo fallback do
            # DC_Delivery.cs original (usa o endereço da própria empresa).
            enderecoTxt = empresa.ENDERECO
            complemento = ''
            bairro = empresa.BAIRRO
            cidade = empresa.CIDADE
            uf = empresa.UF
            comentarios = 'PEDIDO PARA RETIRADA NO LOCAL'

        numeroEndereco = ''

        if ',' in enderecoTxt:
            partes = enderecoTxt.split(',', 1)
            enderecoTxt = partes[0].strip()
            numeroEndereco = self.gravador.stringMax(partes[1].strip(), 12)

        enderecoTxt = self.gravador.stringMax(enderecoTxt.strip(), 200)

        # DATA_HORA = chegada do pedido, DATA_HORA_AGENDA = horário agendado
        # (mesmo padrão do IFood). Antes as duas recebiam o agendamento e a
        # impressão não tinha como saber que o pedido era agendado.
        scheduled = order.get('scheduled')
        scheduledDateTime = order.get('scheduledDateTime')

        dHora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        dAgenda = dHora

        if scheduled and scheduledDateTime:
            try:
                dt = datetime.fromisoformat(scheduledDateTime.replace('Z', '+00:00'))

                # Com fuso (ex.: 'Z') converte pro horário de Brasília --
                # o servidor pode estar em UTC.
                if dt.tzinfo:
                    dt = dt.astimezone(ZoneInfo('America/Sao_Paulo')).replace(tzinfo=None)

                dAgenda = datetime.strftime(dt, '%d/%m/%Y %H:%M')
            except (TypeError, ValueError):
                pass

        qCliente = []

        if cpf != 'ISENTO':
            qCliente = db.query_all(
                'SELECT * FROM tb_cliente WHERE CPF = %s', (cpf,), map_cls=mapCliente
            )
        elif telefone:
            qCliente = db.query_all(
                'SELECT * FROM tb_cliente WHERE TELEFONE_CLIENTE = %s', (telefone,), map_cls=mapCliente
            )

        if len(qCliente) > 0:
            cliente = qCliente[0]
            idCliente = cliente.ID_CLIENTE

            endereco = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND ENDERECO = %s',
                (idCliente, enderecoTxt),
                map_cls=mapEnderecoCliente
            )

            if len(endereco) > 0:
                clienteEndereco = (idCliente, endereco[0].ID_ENDERECO)
            else:
                idEndereco = await self._gravaNovoEndereco(
                    idCliente, enderecoTxt, numeroEndereco, complemento, bairro, cidade, uf, empresa
                )
                clienteEndereco = (idCliente, idEndereco)
        else:
            clienteEndereco = await self.gravaNovoCliente(
                cpf, nome, telefone, enderecoTxt, numeroEndereco, complemento, bairro, cidade, uf, empresa
            )

        idCaixa = await self.gravador.buscaCaixaDelivery(datetime.now(), empresa)

        deliveryWay = order.get('deliveryWay')

        pedido = pedidoZion(
            NUMERO_PEDIDO=0,
            DATA_HORA=dHora,
            DATA_ENTREGA=dHora,
            DATA_HORA_AGENDA=dAgenda,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA='',
            TEMPO_MOTOBOY_CAMINHO='',
            ID_CLIENTE=clienteEndereco[0],
            ID_ENDERECO=clienteEndereco[1],
            CPF=self.gravador.stringMax(cpf, 15),
            IE='',
            NOME_CLIENTE=self.gravador.stringMax(nome, 120),
            ENDERECO_CLIENTE=enderecoTxt,
            BAIRRO_CLIENTE=self.gravador.stringMax(bairro, 150),
            TELEFONE_CLIENTE=self.gravador.stringMax(telefone, 20),
            LATITUDE=0.0,
            LONGITUDE=0.0,
            ORIGEM=ORIGEM_GOOMER,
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
            INFO_ADICIONAL=self.gravador.stringMax(comentarios, 250),
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=0 if deliveryWay == 'delivery' else 1,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=order.get('orderNumber') or 0,
            ID_PEDIDO_GOOMER=order.get('id') or 0,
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
        )

        items = []

        for item in order.get('products') or []:
            rec = await self.getProduto(item, empresa.ID_EMPRESA)

            quantity = int(self._money(item.get('quantity'), 1))
            preco = self._money(item.get('price'))
            total = quantity * preco

            observacoes = item.get('observations') or []
            obsTexto = ', '.join(observacoes) if observacoes else ''

            # tb_item_pedido.OBS_ITEM é varchar(200) -- item com muitas
            # observações estourava "Data too long for column 'OBS_ITEM'",
            # o pedido inteiro não gravava e o robô retentava pra sempre.
            obsTexto = self.gravador.stringMax(obsTexto, 200)

            items.append(
                itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=rec.ID_PRODUTO,
                    CODIGO_PRODUTO=item.get('code') or '',
                    QTDE=quantity,
                    PRECO_UNITARIO=preco,
                    VALOR_TOTAL=total,
                    ID_TRIBUTO=rec.ID_TRIBUTO,
                    OBS_ITEM=obsTexto,
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                )
            )

            for extra in item.get('extras') or []:
                recExtra = await self.getProduto(extra, empresa.ID_EMPRESA)

                qtdeExtra = int(self._money(extra.get('quantity'), 1))
                precoExtra = self._money(extra.get('price'))

                items.append(
                    itemPedido(
                        NUMERO_ITEM=0,
                        NUMERO_PEDIDO=0,
                        ID_PRODUTO=recExtra.ID_PRODUTO,
                        CODIGO_PRODUTO=extra.get('code') or '',
                        QTDE=qtdeExtra,
                        PRECO_UNITARIO=precoExtra,
                        VALOR_TOTAL=qtdeExtra * precoExtra,
                        ID_TRIBUTO=recExtra.ID_TRIBUTO,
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
                FORMA_PAGTO=formaPagto or 'ONLINE',
                VALOR_PAGO=self._money(p.get('value')),
                ORIGEM=ORIGEM_GOOMER,
                ID_CAIXA=idCaixa,
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
                CODIGO_NSU=p.get('nsu') or '',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=p.get('flag') or ''
            )
            for p in payments
        ] or [
            pedidoPagamento(
                ID_PAGAMENTO=0, NUMERO_PEDIDO=0, DATA_HORA=dHora,
                FORMA_PAGTO='ONLINE', VALOR_PAGO=TOTAL, ORIGEM=ORIGEM_GOOMER,
                ID_CAIXA=idCaixa, ID_PAGAMENTO_LOCAL=0, ID_TERMINAL=0,
                CODIGO_NSU='', VALOR_PAGO_STONE=0, DATA_AUTORIZACAO='', BANDEIRA=''
            )
        ]

        prefsAtual = self.prefsGoomer

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1 if prefsAtual and prefsAtual.IMPRIMIR_PEDIDO_INTEGRADO_GOOMER else 0,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=prefsAtual.NUMERO_VIAS_IMPRESSAO_GOOMER if prefsAtual else 1,
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        return await self.gravador.gravaPedido(orderZion)

    async def _gravaNovoEndereco(self, ID_CLIENTE, endereco, numeroEndereco, complemento,
                                  bairro, cidade, uf, empresa: any) -> int:
        return db.execute(
            '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                ID_CLIENTE, self.gravador.stringMax(endereco, 200),
                self.gravador.stringMax(numeroEndereco, 12), self.gravador.stringMax(complemento, 50),
                '', self.gravador.stringMax(bairro, 150), self.gravador.stringMax(cidade, 80),
                self.gravador.stringMax(uf, 2), empresa.ID_EMPRESA, 0.0, 0.0,
            )
        )
