from datetime import datetime
from typing import List

import infra.db as db
from base.mapTable import mapSangria

from models.filtroCAIXA import filtroCAIXA
from models.filtroSangria import filtroSangria
from models.listaSangria import listaSangria
from models.sangria import sangria

from views.caixa import Caixa


class Sangria:

    async def getUsuario(self, ID_USUARIO) -> str:
        rec = db.query_one('SELECT NOME_USUARIO FROM tb_usuario WHERE ID_USUARIO = %s', (ID_USUARIO,))

        return rec['NOME_USUARIO'] if rec else ''

    async def getUsuarioDaAbertura(self, ID_ABERTURA) -> int:
        rec = db.query_one('SELECT ID_USUARIO FROM tb_abertura_caixa WHERE ID_ABERTURA = %s', (ID_ABERTURA,))

        return rec['ID_USUARIO'] if rec else 0

    async def listSangria(self, filtro: filtroSangria) -> List[listaSangria]:
        data = datetime.strptime(filtro.DATA_SANGRIA, '%d/%m/%Y')

        query = db.query_all(
            '''
            SELECT ID_SANGRIA, DATA_SANGRIA, DESCRICAO_SANGRIA, ID_USUARIO, VALOR_SANGRIA,
                   ID_SANGRIA_LOCAL, ID_TERMINAL, ID_ABERTURA
            FROM tb_sangria
            WHERE DATA_SANGRIA >= %s AND ID_ABERTURA = %s
            ''',
            (data, filtro.ID_CAIXA),
            map_cls=mapSangria
        )

        retorno = [
            listaSangria(
                ID_SANGRIA=item.ID_SANGRIA,
                DATA_SANGRIA=datetime.strftime(item.DATA_SANGRIA, '%d/%m/%Y %H:%M') if item.DATA_SANGRIA else '',
                DESCRICAO_SANGRIA=item.DESCRICAO_SANGRIA or '',
                USUARIO=await self.getUsuario(item.ID_USUARIO),
                VALOR_SANGRIA=float(item.VALOR_SANGRIA) if item.VALOR_SANGRIA is not None else 0.00,
                ID_SANGRIA_LOCAL=item.ID_SANGRIA_LOCAL or 0,
                ID_TERMINAL=item.ID_TERMINAL or 0,
                ID_ABERTURA=item.ID_ABERTURA,
            )
            for item in sorted(query, key=lambda e: e.DATA_SANGRIA, reverse=True)
        ]

        return retorno

    async def verificaSeHaDinheiroNoCaixa(self, ID_CAIXA: int, VALOR_SANGRIA: float) -> bool:
        cx = Caixa()
        dados = await cx.getDadosAbertura(filtroCAIXA(ID_CAIXA=ID_CAIXA))

        totalDinheiro = db.query_one(
            '''
            SELECT SUM(pg.VALOR_PAGO) AS TOTAL
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s AND UPPER(pg.FORMA_PAGTO) = 'DINHEIRO'
            ''',
            (3, ID_CAIXA)
        )

        totalPago = float(totalDinheiro['TOTAL']) if totalDinheiro and totalDinheiro['TOTAL'] is not None else 0.00

        disponivel = round(dados.ABERTURA + totalPago + dados.REFORCO - dados.SANGRIA, 2)

        # +0.01 de margem pra arredondamento, mesmo critério do PDV
        # (views/sangria.py::verificaSeHaDinheiroNoCaixa).
        return VALOR_SANGRIA <= disponivel + 0.01

    async def gravaSangria(self, dados: sangria) -> bool:
        ok = await self.verificaSeHaDinheiroNoCaixa(dados.ID_ABERTURA, dados.VALOR_SANGRIA)

        if not ok:
            raise Exception('Não há dinheiro em caixa suficiente para essa sangria')

        idUsuario = await self.getUsuarioDaAbertura(dados.ID_ABERTURA)

        db.execute(
            '''
            INSERT INTO tb_sangria
                (DATA_SANGRIA, DESCRICAO_SANGRIA, ID_USUARIO, VALOR_SANGRIA, ID_SANGRIA_LOCAL, ID_TERMINAL, ID_ABERTURA)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                datetime.strptime(dados.DATA_SANGRIA, '%d/%m/%Y %H:%M'),
                dados.DESCRICAO_SANGRIA,
                idUsuario,
                dados.VALOR_SANGRIA,
                dados.ID_SANGRIA_LOCAL,
                dados.ID_TERMINAL,
                dados.ID_ABERTURA,
            )
        )

        return True
