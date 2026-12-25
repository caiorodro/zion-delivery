from datetime import datetime
from typing import List, Optional

import infra.db as db
from base.gravaPedidoComum import gravaPedidoComum
from base.produto import proximoCodigoProduto
from base.mapTable import mapEmpresa, mapProduto, mapTransporte, mapCliente, mapEnderecoCliente

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.OrderZion import OrderZion
from IFood.models.pedidoPagamento import pedidoPagamento
from IFood.models.pedidoZion import pedidoZion

from NNFoods.models.prefs99Food import prefs99Food
from NNFoods.views import regras99Food as regras

# Mesma ORIGEM da Grocery: fila do botImpressao, relatórios, ícone e o
# diálogo de motivo de cancelamento da 99 já reconhecem '99Food'.
ORIGEM_99FOOD = '99Food'

# Pedido novo entra como os da Grocery (8) -- a loja despacha (= "pronto"
# na 99) e finaliza pelo Zion.
STATUS_NOVO = 8

# tb_produto.CODIGO_WABIZ é varchar(20).
TAM_CODIGO = 20


class integracaoFood:
    """Gravação do pedido 99Food modalidade Food (POST
    /integrarPedido99Food). O robô NNFoodService faz o polling, o ACK e o
    aceite na 99 e manda o order_info cru; aqui só converte pro modelo do
    Zion e grava via base/gravaPedidoComum (mesmo desenho do Cardápio Web).

    Chave do pedido: tb_pedido.ORDER_NUMBER_WABIZ = order_id (bigint, mesma
    coluna da Grocery). Número exibido: NUMERO_PEDIDO_DELIVERY = order_index.
    Produto: tb_produto.CODIGO_WABIZ = app_item_id (mesma coluna da Grocery)."""

    def __init__(self):
        self.gravador = gravaPedidoComum()
        self.prefs: Optional[prefs99Food] = None

    def _s(self, valor, tamanho: int) -> str:
        return self.gravador.stringMax(regras.texto(valor), tamanho)

    async def integrarPedido(self, order: dict, pref: prefs99Food) -> Optional[int]:
        """Idempotente: pedido já gravado devolve o NUMERO_PEDIDO existente."""
        self.prefs = pref

        orderId = order.get('order_id')

        if orderId is None:
            raise ValueError('pedido 99Food sem order_id')

        existente = db.query_one(
            'SELECT NUMERO_PEDIDO FROM tb_pedido WHERE ORDER_NUMBER_WABIZ = %s AND ORIGEM = %s',
            (int(orderId), ORIGEM_99FOOD)
        )

        if existente is not None:
            return existente['NUMERO_PEDIDO']

        return await self.parsePedido(order)

    async def cancelaPedido(self, orderId, motivo: str = '') -> dict:
        """Replica no Zion um cancelamento feito na 99 (cliente/99/loja pelo
        app 99Store). Mesma rotina do cancelamento manual, SEM avisar a 99
        de volta. ENCONTRADO=False = pedido ainda não gravado (o robô tenta
        de novo)."""
        from views.pedido import pedidoDelivery
        from models.filtroPedido import filtroPedido

        pedido = db.query_one(
            'SELECT NUMERO_PEDIDO, STATUS_PEDIDO FROM tb_pedido WHERE ORDER_NUMBER_WABIZ = %s AND ORIGEM = %s',
            (int(orderId), ORIGEM_99FOOD)
        )

        if pedido is None:
            return {'ENCONTRADO': False, 'NUMERO_PEDIDO': None, 'JA_CANCELADO': False}

        numeroPedido = pedido['NUMERO_PEDIDO']

        if pedido['STATUS_PEDIDO'] == 5:
            return {'ENCONTRADO': True, 'NUMERO_PEDIDO': numeroPedido, 'JA_CANCELADO': True}

        await pedidoDelivery().cancelaPedido(
            filtroPedido(FILTRO=str(numeroPedido), ORIGEM=ORIGEM_99FOOD, STATUS=[]),
            avisaPlataformas=False
        )

        db.execute(
            'UPDATE tb_pedido SET MOTIVO_CANCELAMENTO = %s WHERE NUMERO_PEDIDO = %s',
            (self.gravador.stringMax(f'Cancelado na 99Food: {motivo}' if motivo else 'Cancelado na 99Food', 200),
             numeroPedido)
        )

        return {'ENCONTRADO': True, 'NUMERO_PEDIDO': numeroPedido, 'JA_CANCELADO': False}

    # -- produto / cliente ---------------------------------------------

    async def getProduto(self, codigo: str, nome: str, preco: float, idEmpresa: int):
        codigo = self.gravador.stringMax(str(codigo or ''), TAM_CODIGO)
        nome = (nome or '').strip() or 'ITEM 99FOOD'

        if codigo:
            rec = db.query_all('SELECT * FROM tb_produto WHERE CODIGO_WABIZ = %s', (codigo,), map_cls=mapProduto)

            if len(rec) > 0:
                return rec[0]

        rec = db.query_all('SELECT * FROM tb_produto WHERE DESCRICAO_PRODUTO = %s', (nome,), map_cls=mapProduto)

        if len(rec) > 0:
            return rec[0]

        # Não achou: cadastra inativo com o código da 99 (mesma regra das
        # outras integrações -- base/produto.py).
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
            proximoCodigoProduto(), '', nome[0:150], preco,
            0, idTributo, preco, idFamilia, idEmpresa, None, None, 0, '', '', 0, '',
            '', 0, 0, 0, '', 0, 0, 0, '', '', codigo, 0, '', '', '', 0, '', '',
        )

        idNovoProduto = db.execute(sql, params)

        return db.query_all('SELECT * FROM tb_produto WHERE ID_PRODUTO = %s', (idNovoProduto,), map_cls=mapProduto)[0]

    def _insereEndereco(self, ID_CLIENTE, end: dict, empresa, conn=None) -> int:
        sql = '''
            INSERT INTO tb_endereco_cliente
                (ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP,
                 BAIRRO, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        '''
        params = (
            ID_CLIENTE, self.gravador.stringMax(end['ENDERECO'], 200), self.gravador.stringMax(end['NUMERO'], 12),
            self.gravador.stringMax(end['COMPLEMENTO'], 50), self.gravador.stringMax(end['CEP'], 10),
            self.gravador.stringMax(end['BAIRRO'], 150), self.gravador.stringMax(end['CIDADE'], 80),
            self.gravador.stringMax(end['UF'], 2), empresa.ID_EMPRESA, end['LAT'], end['LNG'],
        )

        if conn is not None:
            return db.execute_in(conn, sql, params)

        return db.execute(sql, params)

    async def _clienteEndereco(self, nome, telefone, cpf, end: dict, empresa) -> tuple:
        qCliente = []

        if telefone:
            qCliente = db.query_all('SELECT * FROM tb_cliente WHERE TELEFONE_CLIENTE = %s', (telefone,),
                                    map_cls=mapCliente)

        if len(qCliente) > 0:
            idCliente = qCliente[0].ID_CLIENTE

            enderecos = db.query_all(
                'SELECT * FROM tb_endereco_cliente WHERE ID_CLIENTE = %s AND ENDERECO = %s',
                (idCliente, self.gravador.stringMax(end['ENDERECO'], 200)),
                map_cls=mapEnderecoCliente
            )

            if len(enderecos) > 0:
                return (idCliente, enderecos[0].ID_ENDERECO)

            return (idCliente, self._insereEndereco(idCliente, end, empresa))

        with db.transaction() as conn:
            idCliente = db.execute_in(
                conn,
                '''
                INSERT INTO tb_cliente
                    (NOME_CLIENTE, EMAIL_CLIENTE, TELEFONE_CLIENTE, ID_EMPRESA,
                     ENDERECO_CLIENTE, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, CEP_CLIENTE,
                     BAIRRO_CLIENTE, MUNICIPIO_CLIENTE, UF_CLIENTE, CPF)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''',
                (
                    self.gravador.stringMax(nome, 120).upper(), '', self.gravador.stringMax(telefone, 20),
                    empresa.ID_EMPRESA, self.gravador.stringMax(end['ENDERECO'], 200),
                    self.gravador.stringMax(end['NUMERO'], 12), self.gravador.stringMax(end['COMPLEMENTO'], 50),
                    self.gravador.stringMax(end['CEP'], 10), self.gravador.stringMax(end['BAIRRO'], 150),
                    self.gravador.stringMax(end['CIDADE'], 80), self.gravador.stringMax(end['UF'], 2),
                    self.gravador.stringMax(cpf, 15),
                )
            )

            idEndereco = self._insereEndereco(idCliente, end, empresa, conn)

        return (idCliente, idEndereco)

    def _endereco(self, order: dict, tipo: str, empresa) -> dict:
        """Endereço de entrega. Retirada (ou endereço vazio, que a 99 manda
        na retirada) usa o endereço da própria loja."""
        addr = order.get('receive_address') or {}

        def campo(*chaves):
            for chave in chaves:
                valor = regras.texto(addr.get(chave))

                if valor:
                    return valor

            return ''

        rua = campo('street_name', 'street Name')
        numero = campo('street_number', 'street number', 'house_number')
        logradouro = rua or campo('formatted_address', 'formatted Address', 'poi_address', 'poi_display_name')

        if tipo == regras.RETIRADA or not logradouro:
            return {
                'ENDERECO': empresa.ENDERECO or '', 'NUMERO': '', 'COMPLEMENTO': '', 'CEP': '',
                'BAIRRO': empresa.BAIRRO or '', 'CIDADE': empresa.CIDADE or '', 'UF': empresa.UF or '',
                'REFERENCIA': '', 'LAT': 0.0, 'LNG': 0.0, 'VAZIO': True,
            }

        def coord(chave):
            try:
                return float(addr.get(chave) or 0)
            except (TypeError, ValueError):
                return 0.0

        return {
            'ENDERECO': logradouro, 'NUMERO': numero if rua else '',
            'COMPLEMENTO': campo('complement'), 'CEP': campo('postal_code', 'postalCode'),
            'BAIRRO': campo('district'), 'CIDADE': campo('city'), 'UF': campo('state'),
            'REFERENCIA': campo('reference'), 'LAT': coord('poi_lat'), 'LNG': coord('poi_lng'), 'VAZIO': False,
        }

    # -- itens ----------------------------------------------------------

    def _subitens(self, lista, multiplicador: float, prefixo: str = '') -> List[tuple]:
        """Achata sub_item_list (modificadores, podem ter sub-níveis) em
        (codigo, nome, qtde, precoUnitario)."""
        saida = []

        for sub in lista or []:
            qtde = multiplicador * float(sub.get('amount') or 1)
            nome = f"{prefixo}{sub.get('name') or ''}"
            saida.append((sub.get('app_item_id') or '', nome, qtde, regras.reais(sub.get('sku_price'))))
            saida.extend(self._subitens(sub.get('sub_item_list'), qtde, prefixo=f'{nome} > '))

        return saida

    async def _itens(self, order: dict, idEmpresa: int) -> List[itemPedido]:
        """Item com preço base na linha dele; modificador com preço vira
        linha própria (como as opções do Cardápio Web/Goomer); modificador
        sem preço vai no OBS do item. A soma das linhas bate com o
        total_price do item (o que sobrar/faltar ajusta a linha principal)."""
        items = []

        for item in order.get('order_items') or []:
            qtde = float(item.get('amount') or 1)
            precoBase = regras.reais(item.get('sku_price'))
            totalItem = regras.reais(item.get('total_price'))

            subs = self._subitens(item.get('sub_item_list'), qtde)
            pagos = [s for s in subs if s[3] > 0]
            gratis = [s for s in subs if s[3] <= 0]

            totalSubs = round(sum(s[2] * s[3] for s in pagos), 2)

            if totalItem and qtde and abs(precoBase * qtde + totalSubs - totalItem) > 0.01:
                ajustado = (totalItem - totalSubs) / qtde

                if ajustado >= 0:
                    precoBase = round(ajustado, 2)

            obs = [f"{s[2] / qtde:g}x {s[1]}" for s in gratis]

            if item.get('remark'):
                obs.append(str(item['remark']))

            if item.get('sales_type') == 'weight' and item.get('weight'):
                obs.append(f"{item.get('weight')}{'g' if item.get('weight_unit') == 'gram' else ''}")

            rec = await self.getProduto(item.get('app_item_id'), item.get('name'), precoBase, idEmpresa)

            items.append(itemPedido(
                NUMERO_ITEM=0, NUMERO_PEDIDO=0, ID_PRODUTO=rec.ID_PRODUTO,
                CODIGO_PRODUTO=self.gravador.stringMax(str(item.get('app_item_id') or ''), TAM_CODIGO),
                QTDE=qtde, PRECO_UNITARIO=precoBase, VALOR_TOTAL=round(qtde * precoBase, 2),
                ID_TRIBUTO=rec.ID_TRIBUTO,
                # tb_item_pedido.OBS_ITEM é varchar(200).
                OBS_ITEM=self.gravador.stringMax(', '.join(obs), 200),
                ID_ITEM_LOCAL=0, ID_TERMINAL=0
            ))

            for codigo, nome, qtdeSub, precoSub in pagos:
                recSub = await self.getProduto(codigo, nome, precoSub, idEmpresa)

                items.append(itemPedido(
                    NUMERO_ITEM=0, NUMERO_PEDIDO=0, ID_PRODUTO=recSub.ID_PRODUTO,
                    CODIGO_PRODUTO=self.gravador.stringMax(str(codigo), TAM_CODIGO),
                    QTDE=qtdeSub, PRECO_UNITARIO=precoSub, VALOR_TOTAL=round(qtdeSub * precoSub, 2),
                    ID_TRIBUTO=recSub.ID_TRIBUTO, OBS_ITEM='', ID_ITEM_LOCAL=0, ID_TERMINAL=0
                ))

        return items

    # -- pedido ---------------------------------------------------------

    def _comentarios(self, order: dict, v: dict) -> str:
        partes = [regras.descricaoEntrega(v['TIPO_ENTREGA'])]

        if v['TIPO_ENTREGA'] == regras.RETIRADA and regras.texto(order.get('takeaway_code')):
            partes.append(f"CODIGO RETIRADA {regras.texto(order.get('takeaway_code'))}")

        loc = regras.localizador(order)

        if loc:
            partes.append(f'LOCALIZADOR {loc}')

        if v['PAGO_ONLINE']:
            partes.append('PAGO, NAO COBRAR DO CLIENTE')
        else:
            cobrar = f"COBRAR R$ {v['A_PAGAR']:.2f} ({v['FORMA_PAGTO']})"

            if v['TROCO'] > 0:
                cobrar += f" TROCO P/ R$ {v['TROCO']:.2f}"

            partes.append(cobrar)

        if v['DESCONTO'] > 0:
            partes.append(f"DESC. LOJA R$ {v['DESCONTO_LOJA']:.2f} / DESC. 99 R$ {v['DESCONTO_99']:.2f}")

        if order.get('remark'):
            partes.append(f"OBS: {order['remark']}")

        if order.get('need_cutlery'):
            partes.append('ENVIAR TALHERES')

        return ' | '.join(partes)

    async def parsePedido(self, order: dict) -> Optional[int]:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)
        transporte = db.query_one('SELECT * FROM tb_transporte', map_cls=mapTransporte)

        v = regras.valores(order)
        tipo = v['TIPO_ENTREGA']
        end = self._endereco(order, tipo, empresa)

        addr = order.get('receive_address') or {}
        nome = ' '.join(p for p in (regras.texto(addr.get('first_name')), regras.texto(addr.get('last_name'))) if p)
        nome = nome or regras.texto(addr.get('name')) or 'CLIENTE 99FOOD'

        telefone = f"{regras.texto(addr.get('calling_code'))}{regras.texto(addr.get('phone'))}"
        telefone = telefone.replace('+', '').strip()

        # A 99 mascara o telefone ("317***5359") -- não serve para achar
        # cliente: grava sempre como cliente novo nesse caso.
        telefoneBusca = '' if '*' in telefone else telefone

        cpf = regras.texto(addr.get('cpf')) or 'ISENTO'

        clienteEndereco = await self._clienteEndereco(nome, telefoneBusca, cpf, end, empresa)

        idCaixa = await self.gravador.buscaCaixaDelivery(datetime.now(), empresa)

        dHora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        dAgenda = dHora

        if order.get('order_timing') and order.get('expected_arrived_eta'):
            try:
                dAgenda = datetime.strftime(datetime.fromtimestamp(int(order['expected_arrived_eta'])), '%d/%m/%Y %H:%M')
            except (TypeError, ValueError, OSError):
                pass

        enderecoPedido = end['ENDERECO']

        if end['NUMERO']:
            enderecoPedido = f"{enderecoPedido}, {end['NUMERO']}"

        if end['COMPLEMENTO']:
            enderecoPedido = f"{enderecoPedido} - {end['COMPLEMENTO']}"

        comentarios = self._comentarios(order, v)

        if end['REFERENCIA']:
            comentarios = f"{comentarios} | REF: {end['REFERENCIA']}"

        items = await self._itens(order, empresa.ID_EMPRESA)

        # TOTAL_PRODUTOS = soma das linhas gravadas (é o que o
        # recalculaTotaisPedido do Zion usa ao editar o pedido).
        produtosLinhas = round(sum(i.VALOR_TOTAL for i in items), 2)
        total = round(produtosLinhas + v['TAXA_ENTREGA'] + v['ADICIONAL'] - v['DESCONTO'], 2)
        aPagar = min(v['A_PAGAR'], total) if not v['PAGO_ONLINE'] else 0.0
        pago = round(total - aPagar, 2)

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
            BAIRRO_CLIENTE=self.gravador.stringMax(end['BAIRRO'], 150),
            TELEFONE_CLIENTE=self.gravador.stringMax(telefone, 20),
            LATITUDE=end['LAT'],
            LONGITUDE=end['LNG'],
            ORIGEM=ORIGEM_99FOOD,
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=STATUS_NOVO,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=1,
            TIPO_ADICIONAL='% geral',
            TOTAL_PRODUTOS=produtosLinhas,
            TROCO=v['TROCO'],
            DESCONTO=v['DESCONTO'],
            ADICIONAL=v['ADICIONAL'],
            TAXA_ENTREGA=v['TAXA_ENTREGA'],
            TOTAL_PEDIDO=total,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=transporte.ID_TRANSPORTE,
            INFO_ADICIONAL=self.gravador.stringMax(comentarios, 250),
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=int(order.get('order_index') or 0),
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=1 if tipo == regras.RETIRADA else 0,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=int(order.get('order_id')),
            INTERNAL_KEY_WABIZ='',
            ORDER_NUMBER_RAPPI=0,
            REQUEST_ID_FATTORINO='',
            INTERNAL_KEY_ZION='',
            MOTIVO_CANCELAMENTO='',
            COMENTARIOS_AVALIACAO='',
            NOTA_AVALIACAO=0,
            ORDEM_ROTEIRO=0,
            TEMPO_ATENDIMENTO_ROBO=dHora,
            TEMPO_ENTREGA_PEDIDO=datetime.strftime(datetime(1901, 1, 1, 0, 0, 0), '%d/%m/%Y %H:%M'),
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0,
        )

        def _pagto(forma: str, valor: float) -> pedidoPagamento:
            return pedidoPagamento(
                ID_PAGAMENTO=0, NUMERO_PEDIDO=0, DATA_HORA=dHora, FORMA_PAGTO=self.gravador.stringMax(forma, 30),
                VALOR_PAGO=valor, ORIGEM=ORIGEM_99FOOD, ID_CAIXA=idCaixa, ID_PAGAMENTO_LOCAL=0, ID_TERMINAL=0,
                CODIGO_NSU='', VALOR_PAGO_STONE=0, DATA_AUTORIZACAO='', BANDEIRA=''
            )

        # Pago online (sempre, na entrega pela 99) = ONLINE. Cobrança na
        # entrega pela loja = forma do pay_type pelo valor a receber.
        pagamentos = []

        if pago > 0:
            pagamentos.append(_pagto('ONLINE', pago))

        if aPagar > 0:
            pagamentos.append(_pagto(v['FORMA_PAGTO'], aPagar))

        if not pagamentos:
            pagamentos.append(_pagto('ONLINE', total))

        # O robô imprime localmente (print99Food.py). A fila do botImpressao
        # (99Food está em ORIGENS_FILA_BOT) só se a loja pedir.
        pref = self.prefs

        impressao = IMPRESSAO_PEDIDO(
            IMPRESSAO_NAO_FISCAL=1 if pref and pref.IMPRIMIR_PELA_FILA_99FOOD else 0,
            IMPRESSAO_FISCAL=0,
            NUMERO_IMPRESSORA=0,
            NUMERO_VIAS=pref.NUMERO_VIAS_IMPRESSAO_99FOOD if pref else 1,
        )

        return await self.gravador.gravaPedido(OrderZion(
            pedido=pedido,
            itemsPedido=items,
            pagamento=pagamentos,
            impressaoPedido=impressao
        ))
