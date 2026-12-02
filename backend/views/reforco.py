from datetime import datetime
from typing import List

import infra.db as db
from base.mapTable import mapReforco

from models.filtroReforco import filtroReforco
from models.listaReforco import listaReforco
from models.reforco import reforco


class Reforco:

    async def getUsuario(self, ID_USUARIO) -> str:
        rec = db.query_one('SELECT NOME_USUARIO FROM tb_usuario WHERE ID_USUARIO = %s', (ID_USUARIO,))

        return rec['NOME_USUARIO'] if rec else ''

    async def getUsuarioDaAbertura(self, ID_ABERTURA) -> int:
        rec = db.query_one('SELECT ID_USUARIO FROM tb_abertura_caixa WHERE ID_ABERTURA = %s', (ID_ABERTURA,))

        return rec['ID_USUARIO'] if rec else 0

    async def listReforco(self, filtro: filtroReforco) -> List[listaReforco]:
        data = datetime.strptime(filtro.DATA_REFORCO, '%d/%m/%Y')

        query = db.query_all(
            '''
            SELECT ID_REFORCO, DATA_REFORCO, DESCRICAO_REFORCO, ID_USUARIO, VALOR_REFORCO,
                   ID_REFORCO_LOCAL, ID_TERMINAL, ID_ABERTURA
            FROM tb_reforco_caixa
            WHERE DATA_REFORCO >= %s AND ID_ABERTURA = %s
            ''',
            (data, filtro.ID_CAIXA),
            map_cls=mapReforco
        )

        retorno = [
            listaReforco(
                ID_REFORCO=item.ID_REFORCO,
                DATA_REFORCO=datetime.strftime(item.DATA_REFORCO, '%d/%m/%Y %H:%M') if item.DATA_REFORCO else '',
                DESCRICAO_REFORCO=item.DESCRICAO_REFORCO or '',
                USUARIO=await self.getUsuario(item.ID_USUARIO),
                VALOR_REFORCO=float(item.VALOR_REFORCO) if item.VALOR_REFORCO is not None else 0.00,
                ID_REFORCO_LOCAL=item.ID_REFORCO_LOCAL or 0,
                ID_TERMINAL=item.ID_TERMINAL or 0,
                ID_ABERTURA=item.ID_ABERTURA,
            )
            for item in sorted(query, key=lambda e: e.DATA_REFORCO, reverse=True)
        ]

        return retorno

    async def gravaReforco(self, dados: reforco) -> bool:
        idUsuario = await self.getUsuarioDaAbertura(dados.ID_ABERTURA)

        db.execute(
            '''
            INSERT INTO tb_reforco_caixa
                (DATA_REFORCO, DESCRICAO_REFORCO, ID_USUARIO, VALOR_REFORCO, ID_REFORCO_LOCAL, ID_TERMINAL, ID_ABERTURA)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ''',
            (
                datetime.strptime(dados.DATA_REFORCO, '%d/%m/%Y %H:%M'),
                dados.DESCRICAO_REFORCO,
                idUsuario,
                dados.VALOR_REFORCO,
                dados.ID_REFORCO_LOCAL,
                dados.ID_TERMINAL,
                dados.ID_ABERTURA,
            )
        )

        return True
