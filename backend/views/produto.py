from decimal import Decimal
import json
from typing import List

import infra.db as db
from base.qBase import qBase

from models.comboProduto import comboProduto
from models.filtroCodigoProduto import filtroCodigoProduto
from models.filtroDescricaoProduto import filtroDescricaoProduto
from models.filtroProduto import filtroProduto
from models.getProduto import getProduto
from models.itemPedidoCaixa import itemPedidoCaixa
from models.itemWhatsApp import itemWhatsApp
from models.listaDeProduto import listaDeProduto
from models.listaProduto import listaProduto
from models.precoAtacado import precoAtacado

class produto:

    def __init__(self, keep=None, idUser=None):
        self.qBase = qBase(keep)

    async def list(self, NOME):
        sql = '''
            SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO, ID_TRIBUTO
            FROM tb_produto
            WHERE PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
        '''
        params = []

        if len(NOME) > 0:
            sql += ' AND DESCRICAO_PRODUTO LIKE %s'
            params.append(f'%{NOME}%')

        sql += ' ORDER BY DESCRICAO_PRODUTO, PRODUTO_ATIVO'

        if len(NOME) == 0:
            sql += ' LIMIT 30'

        rows = db.query_all(sql, tuple(params))

        lista = [
            listaDeProduto(
                ID_PRODUTO=row['ID_PRODUTO'],
                DESCRICAO_PRODUTO=row['DESCRICAO_PRODUTO'],
                PRECO_BALCAO=float(row['PRECO_BALCAO']) if isinstance(row['PRECO_BALCAO'], Decimal) else 0,
                ID_TRIBUTO=row['ID_TRIBUTO']
            ).__dict__ for row in rows]

        return self.qBase.toRoute(
            json.dumps(lista),
            200)

    async def get_Produto(self, filtro: getProduto):
        rows = db.query_all(
            '''
            SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO, PRODUTO_ATIVO, ID_TRIBUTO
            FROM tb_produto
            WHERE ID_PRODUTO = %s
            ''',
            (filtro.ID_PRODUTO,)
        )

        lista = [
            listaDeProduto(
                ID_PRODUTO=row['ID_PRODUTO'],
                DESCRICAO_PRODUTO=row['DESCRICAO_PRODUTO'],
                PRECO_BALCAO=await self.getPrecoAtacado(
                    getProduto(ID_PRODUTO=row['ID_PRODUTO'], QTDE=filtro.QTDE)
                ),
                ID_TRIBUTO=row['ID_TRIBUTO']
            ).__dict__ for row in rows]

        return self.qBase.toRoute(
            lista,
            200)

    async def getPrecoAtacado(self, filtro: getProduto):
        preco = db.query_all(
            'SELECT ID_PRODUTO, PRECO_BALCAO FROM tb_produto WHERE ID_PRODUTO = %s',
            (filtro.ID_PRODUTO,)
        )

        if len(preco) == 0:
            return self.qBase.toRoute('Produto não econtrado', 500)

        precoBalcao = float(preco[0]['PRECO_BALCAO'])

        sql = '''
            SELECT ID_PRODUTO, QTDE_INICIAL, QTDE_FINAL, PRECO_VENDA
            FROM tb_grade_produto
            WHERE ID_PRODUTO = %s AND QTDE_INICIAL <= %s AND QTDE_FINAL > %s
        '''

        rows = db.query_all(sql, (filtro.ID_PRODUTO, filtro.QTDE, filtro.QTDE))

        retorno = precoBalcao

        for item in rows:
            if isinstance(item['PRECO_VENDA'], Decimal):
                retorno = float(item['PRECO_VENDA'])

        return retorno

    async def routePrecoAtacado(self, filtro: getProduto):

        precoBalcao = await self.getPrecoAtacado(filtro)

        return self.qBase.toRoute(
            precoAtacado(PRECO=precoBalcao).__dict__,
            200)

    async def buscaProdutoPorCodigo(self, filtro: filtroCodigoProduto):
        lista = []

        filtro.CODIGO = filtro.CODIGO.strip()

        sql = '''
            SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO, ID_TRIBUTO
            FROM tb_produto
            WHERE CODIGO_PRODUTO_PDV = %s AND PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
        '''

        rec = db.query_one(sql, (filtro.CODIGO,))

        if rec is None:
            sql = '''
                SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO, ID_TRIBUTO
                FROM tb_produto
                WHERE CODIGO_PRODUTO = %s AND PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
            '''

            rec = db.query_one(sql, (filtro.CODIGO,))

        if rec is not None:
            lista = [
                itemPedidoCaixa(
                    NUMERO_PEDIDO=0,
                    NUMERO_ITEM=0,
                    ID_PRODUTO=rec['ID_PRODUTO'],
                    DESCRICAO_PRODUTO=rec['DESCRICAO_PRODUTO'],
                    QTDE=1,
                    PRECO=rec['PRECO_BALCAO'],
                    TOTAL=rec['PRECO_BALCAO'],
                    ID_TRIBUTO=rec['ID_TRIBUTO']
                ).__dict__]

        retorno = self.qBase.toRoute(
            lista,
            200)

        return retorno

    async def buscaProdutosSimilares(self, filtro: filtroDescricaoProduto):
        sql = '''
            SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO, ID_TRIBUTO
            FROM tb_produto
            WHERE PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
        '''
        params = []

        if len(filtro.DESCRICAO) > 0:
            sql += ' AND DESCRICAO_PRODUTO LIKE %s'
            params.append(f'%{filtro.DESCRICAO}%')

        sql += ' ORDER BY DESCRICAO_PRODUTO, PRODUTO_ATIVO'

        if len(filtro.DESCRICAO) == 0:
            sql += ' LIMIT 50'

        rows = db.query_all(sql, tuple(params))

        lista = [
            listaProduto(
                ID_PRODUTO=row['ID_PRODUTO'],
                DESCRICAO_PRODUTO=row['DESCRICAO_PRODUTO'],
                PRECO_BALCAO=float(row['PRECO_BALCAO']) if isinstance(row['PRECO_BALCAO'], Decimal) else 0,
                ID_TRIBUTO=row['ID_TRIBUTO'],
                SALDO=await self.buscaSaldoProduto(
                    filtroProduto(
                        ID_PRODUTO=row['ID_PRODUTO']
                    )
                )
            ).__dict__ for row in rows]

        retorno = self.qBase.toRoute(
            json.dumps(lista),
            200)

        return retorno

    async def buscaSaldoProduto(self, filtro: filtroProduto) -> float:
        entradas = db.query_one(
            'SELECT SUM(QTDE_ESTOQUE) AS TOTAL FROM tb_estoque WHERE ID_PRODUTO = %s AND MOVIMENTO = 0',
            (filtro.ID_PRODUTO,)
        )

        saidas = db.query_one(
            'SELECT SUM(QTDE_ESTOQUE) AS TOTAL FROM tb_estoque WHERE ID_PRODUTO = %s AND MOVIMENTO = 1',
            (filtro.ID_PRODUTO,)
        )

        e = entradas['TOTAL'] if entradas is not None else None
        s = saidas['TOTAL'] if saidas is not None else None

        if e is None:
            e = 0

        if s is None:
            s = 0

        saldo = float(e) - float(s)

        return saldo

    async def get_Lista_de_Produtos(self) -> List[comboProduto]:
        sql = '''
            SELECT ID_PRODUTO, CODIGO_PRODUTO, DESCRICAO_PRODUTO
            FROM tb_produto
            WHERE PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
            ORDER BY DESCRICAO_PRODUTO
        '''

        rows = db.query_all(sql)

        lista = [
            comboProduto(
                ID_PRODUTO=row['ID_PRODUTO'],
                DESCRICAO_PRODUTO=f"{row['DESCRICAO_PRODUTO'].upper()}, [{row['CODIGO_PRODUTO']}]"
            ) for row in rows
        ]

        return lista

    async def search_items_for_whatsapp(self, filtro: filtroDescricaoProduto) -> List[itemWhatsApp]:

        items = []
        br = '\n'
        comma = ','

        if br in filtro.DESCRICAO:
            items = filtro.DESCRICAO.split(br)

        elif comma in filtro.DESCRICAO:
            items = filtro.DESCRICAO.split(comma)

        elif br in filtro.DESCRICAO and comma in filtro.DESCRICAO:
            items = filtro.DESCRICAO.split(br)

        items = [item.strip() for item in items if len(item.strip()) > 0]
        retorno = []

        [
            retorno.extend(
                await self.get_items_for_whatsapp(item)
            )
            for item in items
        ]

        return retorno

    async def get_items_for_whatsapp(self, filtro: str) -> List[itemWhatsApp]:
        sql = '''
            SELECT ID_PRODUTO, DESCRICAO_PRODUTO, PRECO_BALCAO
            FROM tb_produto
            WHERE PRECO_BALCAO > 0.00 AND PRODUTO_ATIVO = 1
        '''
        params = []

        if len(filtro) > 0:
            sql += ' AND DESCRICAO_PRODUTO LIKE %s'
            params.append(f'%{filtro}%')

        sql += ' ORDER BY DESCRICAO_PRODUTO, PRODUTO_ATIVO'

        rows = db.query_all(sql, tuple(params))

        retorno = [
            itemWhatsApp(
                ID_PRODUTO=item['ID_PRODUTO'],
                DESCRICAO_PRODUTO=item['DESCRICAO_PRODUTO'],
                PRECO_BALCAO=float(item['PRECO_BALCAO'])
            )
            for item in rows
        ]

        return retorno
