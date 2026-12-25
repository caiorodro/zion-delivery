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

from CardapioWeb.models.prefs import prefs

ORIGEM_CARDAPIOWEB = 'CardapioWeb'

TEXTO_RETIRADA = 'PEDIDO PARA RETIRADA NO LOCAL'

# payment_method do Cardápio Web -> FORMA_PAGTO do Zion. payment_type
# 'online' (já pago na plataforma) vira ONLINE, igual o IFood faz com
# prepaid -- não é para cobrar na entrega.
FORMAS_PAGTO = {
    'money': 'DINHEIRO',
    'credit_card': 'CREDITO',
    'debit_card': 'DEBITO',
    'pix': 'PIX',
    'pix_auto': 'PIX',
    'meal_voucher': 'VALE REFEICAO',
    'food_voucher': 'VALE ALIMENTACAO',
    'bank_transfer': 'TRANSFERENCIA',
    'bank_slip': 'BOLETO',
    'picpay': 'PICPAY',
    'debt_book': 'FIADO',
}

# Pagamento que não vale mais (estornado/cancelado/abandonado) não entra.
STATUS_PAGTO_IGNORADO = ('refunded', 'cancelled', 'abandoned')


class integracao:
    """Gravação do pedido do Cardápio Web (POST integrarPedidoCardapioWeb,
    ver routePedido.py). Mesmo desenho de Goomer/views/integracao.py: o
    robô CardapioWebService fala com a API e manda o Order cru; aqui só
    converte pro modelo do Zion e grava via base/gravaPedidoComum.

    Colunas próprias (ID_PEDIDO_CARDAPIOWEB/NUMERO_PEDIDO_CARDAPIOWEB,
    sql/add_cardapioweb_columns.sql) vão por colunasExtras do gravaPedido,
    fora do INSERT comum."""

    def __init__(self):
        self.gravador = gravaPedidoComum()
        self.prefsCardapioWeb = None

    def _money(self, v, default: float = 0.0) -> float:
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    def _dataLocal(self, iso: str) -> Optional[str]:
        """ISO 8601 com fuso (ex.: '2026-11-26T09:52:03.830-03:00') ->
        'dd/mm/aaaa hh:mm' no horário de Brasília (o servidor pode estar
        em UTC)."""
        if not iso:
            return None

        try:
            dt = datetime.fromisoformat(iso.replace('Z', '+00:00'))
        except (TypeError, ValueError):
            return None

        if dt.tzinfo:
            dt = dt.astimezone(ZoneInfo('America/Sao_Paulo')).replace(tzinfo=None)

        return datetime.strftime(dt, '%d/%m/%Y %H:%M')

    async def integrarPedido(self, order: dict, pref: prefs) -> Optional[int]:
        """Idempotente: pedido já gravado devolve o NUMERO_PEDIDO existente
        (não None) -- o robô tira do outbox em vez de retentar pra sempre."""
        self.prefsCardapioWeb = pref

        existente = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_CARDAPIOWEB = %s',
            (str(order.get('id')),)
        )

        if existente is not None:
            return existente['NUMERO_PEDIDO']

        return await self.parseCardapioWeb(order)

    async def cancelaPedido(self, idPedidoCardapioWeb: str, motivo: str = '') -> dict:
        """Replica no Zion um cancelamento feito no Cardápio Web. Usa a mesma
        rotina do cancelamento manual (status 5, estorno de estoque e
        pagamentos -- views/pedido.py::cancelaPedido), SEM avisar o Cardápio
        Web de volta (o pedido já está cancelado lá).

        Devolve ENCONTRADO=False quando o pedido ainda não foi gravado (o
        robô mantém o cancelamento pendente e tenta de novo)."""
        from views.pedido import pedidoDelivery
        from models.filtroPedido import filtroPedido

        pedido = db.query_one(
            'SELECT NUMERO_PEDIDO, STATUS_PEDIDO FROM tb_pedido WHERE ID_PEDIDO_CARDAPIOWEB = %s',
            (str(idPedidoCardapioWeb),)
        )

        if pedido is None:
            return {'ENCONTRADO': False, 'NUMERO_PEDIDO': None, 'JA_CANCELADO': False}

        numeroPedido = pedido['NUMERO_PEDIDO']

        if pedido['STATUS_PEDIDO'] == 5:
            return {'ENCONTRADO': True, 'NUMERO_PEDIDO': numeroPedido, 'JA_CANCELADO': True}

        await pedidoDelivery().cancelaPedido(
            filtroPedido(FILTRO=str(numeroPedido), ORIGEM=ORIGEM_CARDAPIOWEB, STATUS=[]),
            avisaPlataformas=False
        )

        texto = self.gravador.stringMax(
            f'Cancelado no Cardápio Web: {motivo}' if motivo else 'Cancelado no Cardápio Web', 200
        )

        db.execute(
            'UPDATE tb_pedido SET MOTIVO_CANCELAMENTO = %s WHERE NUMERO_PEDIDO = %s',
            (texto, numeroPedido)
        )

        return {'ENCONTRADO': True, 'NUMERO_PEDIDO': numeroPedido, 'JA_CANCELADO': False}

    # -- produto / cliente ---------------------------------------------

    async def getProduto(self, codigo: str, nome: str, preco: float, idEmpresa: int):
        codigo = codigo or ''
        nome = (nome or '').strip()

        # Casa por código + nome e, se não achar, só pelo nome. NÃO casa só
        # pelo código: o external_code não é único no Cardápio Web (a loja
        # de teste usa o mesmo "700" para "1/2 Mussarela" e "1/4
        # Mussarela") e lançava um sabor no lugar do outro. Nome sem
        # produto = cadastra um novo (com o código), como na Goomer.
        buscas = []

        if codigo:
            buscas.append(('SELECT * FROM tb_produto WHERE CODIGO_CARDAPIOWEB = %s AND DESCRICAO_PRODUTO = %s',
                           (codigo, nome)))

        buscas.append(('SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s', (nome,)))

        for sql, params in buscas:
            rec = db.query_all(sql, params, map_cls=mapProduto)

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
                DOSE_ML, DESCRICAO_DETALHADA, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI,
                CODIGO_CARDAPIOWEB
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        '''
        params = (
            proximoCodigoProduto(), '', nome if len(nome) < 151 else nome[0:150], preco,
            0, idTributo, preco, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, '', '', '', 0, '', '', '', 0, '', '', codigo,
        )

        idNovoProduto = db.execute(sql, params)

        return db.query_all(
            'SELECT * FROM tb_produto WHERE ID_PRODUTO = %s',
            (idNovoProduto,),
            map_cls=mapProduto
        )[0]

    async def gravaNovoCliente(self, cpf, nome, telefone, endereco, numeroEndereco,
                               complemento, cep, bairro, cidade, uf, empresa) -> tuple:
        with db.transaction() as conn:
            ID_CLIENTE = db.execute_in(
                conn,
                '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''',
                (
                    self.gravador.stringMax(nome, 120).upper(), '',
                    self.gravador.stringMax(telefone, 20), empresa.ID_EMPRESA,
                    self.gravador.stringMax(endereco, 200), self.gravador.stringMax(numeroEndereco, 12),
                    self.gravador.stringMax(complemento, 50), self.gravador.stringMax(cep, 10),
                    self.gravador.stringMax(bairro, 150), self.gravador.stringMax(cidade, 80),
                    self.gravador.stringMax(uf, 2), self.gravador.stringMax(cpf, 15),
                )
            )

            ID_ENDERECO = self._insereEndereco(
                ID_CLIENTE, endereco, numeroEndereco, complemento, cep, bairro, cidade, uf, empresa, conn
            )

        return (ID_CLIENTE, ID_ENDERECO)

    def _insereEndereco(self, ID_CLIENTE, endereco, numeroEndereco, complemento, cep,
                        bairro, cidade, uf, empresa, conn=None) -> int:
        sql = '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            ID_CLIENTE, self.gravador.stringMax(endereco, 200),
            self.gravador.stringMax(numeroEndereco, 12), self.gravador.stringMax(complemento, 50),
            self.gravador.stringMax(cep, 10), self.gravador.stringMax(bairro, 150),
            self.gravador.stringMax(cidade, 80), self.gravador.stringMax(uf, 2),
            empresa.ID_EMPRESA, 0.0, 0.0,
        )

        if conn is not None:
            return db.execute_in(conn, sql, params)

        return db.execute(sql, params)

    # -- pedido ---------------------------------------------------------

    def _obsItem(self, item: dict) -> str:
        """Observação do item + filhos do combo ("1x Coca, 1x Batata"),
        que viram texto: o combo grava como uma linha só, pelo preço dele."""
        partes = []

        if item.get('kind') == 'combo':
            for filho in item.get('items') or []:
                if filho.get('status') == 'canceled':
                    continue

                qtde = self._money(filho.get('quantity'), 1)
                nomeFilho = filho.get('name') or ''
                opcoes = ', '.join(o.get('name') or '' for o in filho.get('options') or [])
                partes.append(f"{qtde:g}x {nomeFilho}" + (f' ({opcoes})' if opcoes else ''))

        if item.get('observation'):
            partes.append(item['observation'])

        # tb_item_pedido.OBS_ITEM é varchar(200) (ver Goomer/views/integracao.py).
        return self.gravador.stringMax(', '.join(partes), 200)

    async def parseCardapioWeb(self, order: dict) -> Optional[int]:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)
        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        itensValidos = [i for i in (order.get('items') or []) if i.get('status') != 'canceled']

        PRODUTOS = sum(self._money(i.get('total_price')) for i in itensValidos)
        DESCONTO = sum(self._money(d.get('total')) for d in order.get('discounts') or [])
        TAXA_ENTREGA = self._money(order.get('delivery_fee'))

        payments = [
            p for p in (order.get('payments') or [])
            if (p.get('status') or 'pending') not in STATUS_PAGTO_IGNORADO
        ]

        # Taxa de serviço/adicional/taxa de pagamento entram no total do
        # Cardápio Web -- no Zion vão em ADICIONAL.
        ADICIONAL = (
            self._money(order.get('service_fee'))
            + self._money(order.get('additional_fee'))
            + sum(self._money(p.get('payment_fee')) for p in payments)
        )
        TOTAL = self._money(order.get('total'))

        # change_for = "troco para" (só dinheiro). Algumas páginas da doc
        # escrevem change_of -- aceita os dois.
        TROCO = sum(
            self._money(p.get('change_for') if p.get('change_for') is not None else p.get('change_of'))
            for p in payments if p.get('payment_method') == 'money'
        )

        customer = order.get('customer') or {}
        nome = customer.get('name') or 'CLIENTE CARDAPIO WEB'
        telefone = customer.get('phone') or ''
        cpf = order.get('fiscal_document') or 'ISENTO'

        endereco = order.get('delivery_address')
        ehEntrega = order.get('order_type') == 'delivery' and bool(endereco)

        obsPedido = (order.get('observation') or '').strip()

        if ehEntrega:
            enderecoTxt = self.gravador.stringMax((endereco.get('street') or '').strip(), 200)
            numeroEndereco = self.gravador.stringMax(endereco.get('number') or '', 12)
            complemento = endereco.get('complement') or ''
            cep = endereco.get('postal_code') or ''
            bairro = endereco.get('neighborhood') or ''
            cidade = endereco.get('city') or ''
            uf = endereco.get('state') or ''
            referencia = endereco.get('reference') or ''
            comentarios = ' | '.join(p for p in (obsPedido, referencia) if p)
        else:
            # Retirada/consumo no local: mesmo fallback da Goomer (endereço
            # da própria empresa + aviso no comentário).
            enderecoTxt = empresa.ENDERECO
            numeroEndereco = ''
            complemento = ''
            cep = ''
            bairro = empresa.BAIRRO
            cidade = empresa.CIDADE
            uf = empresa.UF
            comentarios = ' | '.join(p for p in (TEXTO_RETIRADA, obsPedido) if p)

        # DATA_HORA = chegada no Zion; DATA_HORA_AGENDA = início do horário
        # agendado (mesmo padrão do IFood/Goomer).
        dHora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        dAgenda = dHora

        schedule = order.get('schedule') or {}

        if order.get('order_timing') == 'scheduled' and schedule.get('scheduled_date_time_start'):
            dAgenda = self._dataLocal(schedule['scheduled_date_time_start']) or dHora

        qCliente = []

        if cpf != 'ISENTO':
            qCliente = db.query_all('SELECT * FROM tb_cliente WHERE CPF = %s', (cpf,), map_cls=mapCliente)
        elif telefone:
            qCliente = db.query_all(
                'SELECT * FROM tb_cliente WHERE TELEFONE_CLIENTE = %s', (telefone,), map_cls=mapCliente
            )

        if len(qCliente) > 0:
            idCliente = qCliente[0].ID_CLIENTE

            enderecos = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND ENDERECO = %s',
                (idCliente, enderecoTxt),
                map_cls=mapEnderecoCliente
            )

            if len(enderecos) > 0:
                clienteEndereco = (idCliente, enderecos[0].ID_ENDERECO)
            else:
                clienteEndereco = (idCliente, self._insereEndereco(
                    idCliente, enderecoTxt, numeroEndereco, complemento, cep, bairro, cidade, uf, empresa
                ))
        else:
            clienteEndereco = await self.gravaNovoCliente(
                cpf, nome, telefone, enderecoTxt, numeroEndereco, complemento, cep, bairro, cidade, uf, empresa
            )

        idCaixa = await self.gravador.buscaCaixaDelivery(datetime.now(), empresa)

        enderecoPedido = f'{enderecoTxt}, {numeroEndereco}' if numeroEndereco else enderecoTxt

        if ehEntrega and complemento:
            enderecoPedido = f'{enderecoPedido} - {complemento}'

        displayId = str(order.get('display_id') or '')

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
            ENDERECO_CLIENTE=self.gravador.stringMax(enderecoPedido, 200),
            BAIRRO_CLIENTE=self.gravador.stringMax(bairro, 150),
            TELEFONE_CLIENTE=self.gravador.stringMax(telefone, 20),
            LATITUDE=self._money((endereco or {}).get('latitude')) if ehEntrega else 0.0,
            LONGITUDE=self._money((endereco or {}).get('longitude')) if ehEntrega else 0.0,
            ORIGEM=ORIGEM_CARDAPIOWEB,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=3,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL='% geral',
            TOTAL_PRODUTOS=PRODUTOS,
            TROCO=TROCO,
            DESCONTO=DESCONTO,
            ADICIONAL=ADICIONAL,
            TAXA_ENTREGA=TAXA_ENTREGA,
            TOTAL_PEDIDO=TOTAL,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=self.gravador.stringMax(comentarios, 250),
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            # display_id também em NUMERO_PEDIDO_DELIVERY (igual o AnotaAi
            # faz com o shortReference) -- é o que as telas de lista mostram.
            NUMERO_PEDIDO_DELIVERY=int(order.get('display_id') or 0),
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=0 if ehEntrega else 1,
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
        )

        items = []

        for item in itensValidos:
            qtde = self._money(item.get('quantity'), 1)
            precoItem = self._money(item.get('unit_price'))

            rec = await self.getProduto(item.get('external_code'), item.get('name'), precoItem, empresa.ID_EMPRESA)

            # Item regular: preço base na linha do item e cada opção em uma
            # linha própria (como os extras da Goomer) -- a soma das linhas
            # bate com total_price. Combo: linha única pelo total_price.
            if item.get('kind') == 'combo':
                totalLinha = self._money(item.get('total_price'))
                precoLinha = totalLinha / qtde if qtde else totalLinha
            else:
                precoLinha = precoItem
                totalLinha = qtde * precoItem

            items.append(itemPedido(
                NUMERO_ITEM=0,
                NUMERO_PEDIDO=0,
                ID_PRODUTO=rec.ID_PRODUTO,
                CODIGO_PRODUTO=item.get('external_code') or '',
                QTDE=qtde,
                PRECO_UNITARIO=precoLinha,
                VALOR_TOTAL=totalLinha,
                ID_TRIBUTO=rec.ID_TRIBUTO,
                OBS_ITEM=self._obsItem(item),
                ID_ITEM_LOCAL=0,
                ID_TERMINAL=0
            ))

            if item.get('kind') == 'combo':
                continue

            for opcao in item.get('options') or []:
                qtdeOpcao = qtde * self._money(opcao.get('quantity'), 1)
                precoOpcao = self._money(opcao.get('unit_price'))

                recOpcao = await self.getProduto(
                    opcao.get('external_code'), opcao.get('name'), precoOpcao, empresa.ID_EMPRESA
                )

                items.append(itemPedido(
                    NUMERO_ITEM=0,
                    NUMERO_PEDIDO=0,
                    ID_PRODUTO=recOpcao.ID_PRODUTO,
                    CODIGO_PRODUTO=opcao.get('external_code') or '',
                    QTDE=qtdeOpcao,
                    PRECO_UNITARIO=precoOpcao,
                    VALOR_TOTAL=qtdeOpcao * precoOpcao,
                    ID_TRIBUTO=recOpcao.ID_TRIBUTO,
                    OBS_ITEM='',
                    ID_ITEM_LOCAL=0,
                    ID_TERMINAL=0
                ))

        def _forma(p: dict) -> str:
            if p.get('payment_type') == 'online':
                return 'ONLINE'

            metodo = p.get('payment_method') or ''
            return FORMAS_PAGTO.get(metodo, metodo.upper() or 'ONLINE')

        pagamentos = [
            pedidoPagamento(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=dHora,
                FORMA_PAGTO=self.gravador.stringMax(_forma(p), 30),
                VALOR_PAGO=self._money(p.get('total')),
                ORIGEM=ORIGEM_CARDAPIOWEB,
                ID_CAIXA=idCaixa,
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA=p.get('card_brand') or ''
            )
            for p in payments
        ] or [
            pedidoPagamento(
                ID_PAGAMENTO=0, NUMERO_PEDIDO=0, DATA_HORA=dHora,
                FORMA_PAGTO='ONLINE', VALOR_PAGO=TOTAL, ORIGEM=ORIGEM_CARDAPIOWEB,
                ID_CAIXA=idCaixa, ID_PAGAMENTO_LOCAL=0, ID_TERMINAL=0,
                CODIGO_NSU='', VALOR_PAGO_STONE=0, DATA_AUTORIZACAO='', BANDEIRA=''
            )
        ]

        prefsAtual = self.prefsCardapioWeb

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1 if prefsAtual and prefsAtual.IMPRIMIR_PEDIDO_INTEGRADO_CARDAPIOWEB else 0,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=prefsAtual.NUMERO_VIAS_IMPRESSAO_CARDAPIOWEB if prefsAtual else 1,
        )

        orderZion = OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        )

        return await self.gravador.gravaPedido(orderZion, colunasExtras={
            'ID_PEDIDO_CARDAPIOWEB': str(order.get('id') or ''),
            'NUMERO_PEDIDO_CARDAPIOWEB': displayId,
        })
