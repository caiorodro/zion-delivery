import re
import unicodedata
from datetime import datetime
from typing import List

import infra.db as db
from base.mapTable import mapPedido, mapItemPedido, mapPedidoPagamento

from models.comandaParaImprimir import comandaParaImprimir
from models.itemComanda import itemComanda
from models.pagamentoComanda import pagamentoComanda

# Só pedidos dessas origens entram na fila do botImpressao -- os demais
# (PDV, Mesa etc.) já têm impressão própria e continuam gravando em
# tb_fila_comanda pro consumo de sempre (app desktop local via
# NUMERO_IMPRESSORA).
ORIGENS_FILA_BOT = ['Zé Delivery', 'IFood', 'AnotaAi', '99Food']


def _normalizaEndereco(texto: str) -> str:
    """Maiúsculo, sem acento, sem pontuação -- só pra comparar
    logradouro de fontes diferentes (tb_pedido.ENDERECO_CLIENTE é texto
    livre; tb_endereco_cliente.ENDERECO é um campo próprio) sem accent/
    maiúsculas/vírgulas derrubando um match válido."""
    texto = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode('ascii')
    texto = re.sub(r'[^A-Za-z0-9 ]', ' ', texto).upper()

    return re.sub(r'\s+', ' ', texto).strip()


class filaComanda:

    async def getDescricaoProduto(self, ID_PRODUTO) -> str:
        rec = db.query_one(
            'SELECT DESCRICAO_PRODUTO FROM tb_produto WHERE ID_PRODUTO = %s',
            (ID_PRODUTO,)
        )

        return rec['DESCRICAO_PRODUTO'] if rec else ''

    async def getTelefoneCliente(self, ID_CLIENTE) -> str:
        # tb_pedido.TELEFONE_CLIENTE pode vir vazio dependendo da origem
        # (ex.: AnotaAi grava '' no pedido) -- tb_cliente é quem de fato
        # guarda o telefone cadastrado.
        if not ID_CLIENTE:
            return ''

        rec = db.query_one(
            'SELECT TELEFONE_CLIENTE FROM tb_cliente WHERE ID_CLIENTE = %s',
            (ID_CLIENTE,)
        )

        return rec['TELEFONE_CLIENTE'] if rec and rec['TELEFONE_CLIENTE'] else ''

    async def getEnderecoPedido(self, pedido) -> tuple:
        # tb_pedido.ID_ENDERECO aponta pro endereço cadastrado (tb_
        # endereco_cliente) usado nesse pedido -- mais estruturado
        # (bairro/cidade em campos próprios), mas o vínculo pode apontar
        # pro endereço ERRADO do cliente quando o pedido chega sem CEP
        # (origens que casam endereço por CEP acabam linkando outro
        # endereço já cadastrado do mesmo cliente). tb_pedido.
        # ENDERECO_CLIENTE/BAIRRO_CLIENTE são a cópia de texto gravada no
        # momento EXATO desse pedido -- sempre correta pra ele, só que
        # sem cidade separada. Por isso só confia no cadastro
        # (tb_endereco_cliente) quando o logradouro dele bate com o que
        # foi gravado no pedido; senão, cai pro texto cru do pedido.
        enderecoPedido = _normalizaEndereco(pedido.ENDERECO_CLIENTE)

        if pedido.ID_ENDERECO:
            rec = db.query_one(
                '''
                SELECT ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO, BAIRRO, MUNICIPIO
                FROM tb_endereco_cliente WHERE ID_ENDERECO = %s
                ''',
                (pedido.ID_ENDERECO,)
            )

            if rec and rec['ENDERECO']:
                enderecoCadastro = _normalizaEndereco(rec['ENDERECO'])

                compativel = bool(enderecoPedido) and bool(enderecoCadastro) and (
                    enderecoCadastro in enderecoPedido or enderecoPedido in enderecoCadastro
                )

                if compativel:
                    endereco = ' '.join(
                        str(parte).strip()
                        for parte in (rec['ENDERECO'], rec['NUMERO_ENDERECO'], rec['COMPLEMENTO_ENDERECO'])
                        if parte
                    )

                    return endereco, (rec['BAIRRO'] or ''), (rec['MUNICIPIO'] or '')

        return pedido.ENDERECO_CLIENTE or '', pedido.BAIRRO_CLIENTE or '', ''

    async def listFilaComandaZe(self) -> List[comandaParaImprimir]:
        # DISTINCT porque gravaPedido insere uma linha por via de impressão
        # (NUMERO_VIAS) -- pro botImpressao interessa só "esse pedido está
        # pendente", não quantas vias; ele mesmo decide quantas cópias
        # imprimir (cfg/impressaoRobo.json), igual IFoodService/KeetaService.
        placeholders = ', '.join(['%s'] * len(ORIGENS_FILA_BOT))

        pendentes = db.query_all(
            f'''
            SELECT DISTINCT f.NUMERO_COMANDA
            FROM tb_fila_comanda f
            INNER JOIN tb_pedido p ON p.NUMERO_PEDIDO = f.NUMERO_COMANDA
            WHERE p.ORIGEM IN ({placeholders})
            ''',
            tuple(ORIGENS_FILA_BOT)
        )

        retorno = []

        for row in pendentes:
            comanda = await self.montaComanda(row['NUMERO_COMANDA'])

            if comanda is not None:
                retorno.append(comanda)

        return retorno

    async def montaComanda(self, numeroPedido: int) -> comandaParaImprimir | None:
        pedido = db.query_one(
            'SELECT * FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedido
        )

        if pedido is None:
            return None

        itens = db.query_all(
            'SELECT * FROM tb_item_pedido WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapItemPedido
        )

        pagamentos = db.query_all(
            'SELECT * FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s',
            (numeroPedido,),
            map_cls=mapPedidoPagamento
        )

        enderecoCliente, bairroCliente, cidadeCliente = await self.getEnderecoPedido(pedido)

        return comandaParaImprimir(
            NUMERO_PEDIDO=pedido.NUMERO_PEDIDO,
            ORIGEM=pedido.ORIGEM or '',
            NUMERO_PEDIDO_ZE_DELIVERY=pedido.NUMERO_PEDIDO_ZE_DELIVERY or 0,
            NUMERO_PEDIDO_DELIVERY=pedido.NUMERO_PEDIDO_DELIVERY or '',
            NUMERO_PEDIDO_IFOOD=pedido.NUMERO_PEDIDO_IFOOD or '',
            ID_PEDIDO_IFOOD=pedido.ID_PEDIDO_IFOOD or '',
            DATA_HORA=datetime.strftime(pedido.DATA_HORA, '%d/%m/%Y %H:%M'),
            CPF=pedido.CPF or '',
            NOME_CLIENTE=pedido.NOME_CLIENTE or '',
            ENDERECO_CLIENTE=enderecoCliente,
            BAIRRO_CLIENTE=bairroCliente,
            CIDADE_CLIENTE=cidadeCliente,
            TELEFONE_CLIENTE=await self.getTelefoneCliente(pedido.ID_CLIENTE),
            TOTAL_PRODUTOS=float(pedido.TOTAL_PRODUTOS or 0),
            DESCONTO=float(pedido.DESCONTO or 0),
            TAXA_ENTREGA=float(pedido.TAXA_ENTREGA or 0),
            ADICIONAL=float(pedido.ADICIONAL or 0),
            TROCO=float(pedido.TROCO or 0),
            TOTAL_PEDIDO=float(pedido.TOTAL_PEDIDO or 0),
            INFO_ADICIONAL=pedido.INFO_ADICIONAL or '',
            ORDER_NUMBER_GOOMER=str(pedido.ORDER_NUMBER_GOOMER or ''),
            DATA_HORA_AGENDA=datetime.strftime(pedido.DATA_HORA_AGENDA, '%d/%m/%Y %H:%M')
                if isinstance(pedido.DATA_HORA_AGENDA, datetime) else '',
            TIPO_PEDIDO_IFOOD=int(pedido.TIPO_PEDIDO_IFOOD or 0),
            ITEMS=[
                itemComanda(
                    DESCRICAO_PRODUTO=await self.getDescricaoProduto(item.ID_PRODUTO),
                    QTDE=float(item.QTDE),
                    PRECO_UNITARIO=float(item.PRECO_UNITARIO),
                    VALOR_TOTAL=float(item.VALOR_TOTAL),
                    OBS_ITEM=item.OBS_ITEM or ''
                )
                for item in itens
            ],
            PAGAMENTOS=[
                pagamentoComanda(
                    FORMA_PAGTO=item.FORMA_PAGTO,
                    VALOR_PAGO=float(item.VALOR_PAGO)
                )
                for item in pagamentos
            ]
        )

    async def confirmaImpressao(self, numeroComanda: int) -> bool:
        db.execute(
            'DELETE FROM tb_fila_comanda WHERE NUMERO_COMANDA = %s',
            (numeroComanda,)
        )

        return True
