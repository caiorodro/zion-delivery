from typing import List

import infra.db as db

from models.dadosAgrupamentoFormaPagto import dadosAgrupamentoFormaPagto
from models.filtroAgrupamentoFormaPagto import filtroAgrupamentoFormaPagto

class agrupamentoFormaPagto:
    """Cadastro de tb_agrupamento_forma_pagto -- regras usadas por
    base/agrupamentoFormaPagto.py no gravaPedido das integrações."""

    def __init__(self):
        pass

    async def listaAgrupamentoFormaPagto(self) -> List[dadosAgrupamentoFormaPagto]:
        rows = db.query_all(
            '''
            SELECT ID_AGRUPAMENTO, FORMA_ORIGINAL, FORMA_AGRUPADA, ORIGEM
            FROM tb_agrupamento_forma_pagto
            ORDER BY FORMA_AGRUPADA, ORIGEM, FORMA_ORIGINAL
            '''
        )

        return [
            dadosAgrupamentoFormaPagto(
                ID_AGRUPAMENTO=item['ID_AGRUPAMENTO'],
                FORMA_ORIGINAL=item['FORMA_ORIGINAL'],
                FORMA_AGRUPADA=item['FORMA_AGRUPADA'],
                ORIGEM=item['ORIGEM']
            )
            for item in rows
        ]

    async def gravaAgrupamentoFormaPagto(self, dados: dadosAgrupamentoFormaPagto) -> int:
        formaOriginal = (dados.FORMA_ORIGINAL or '').strip().upper()
        formaAgrupada = (dados.FORMA_AGRUPADA or '').strip().upper()
        origem = (dados.ORIGEM or '').strip()

        if len(formaOriginal) == 0 or len(formaAgrupada) == 0:
            raise Exception('Informe a forma de pagamento original e a forma agrupada')

        if len(formaAgrupada) > 30:
            raise Exception('Forma agrupada deve ter no máximo 30 caracteres')

        if dados.ID_AGRUPAMENTO == 0:
            return db.execute(
                '''
                INSERT INTO tb_agrupamento_forma_pagto (FORMA_ORIGINAL, FORMA_AGRUPADA, ORIGEM)
                VALUES (%s, %s, %s)
                ''',
                (formaOriginal, formaAgrupada, origem)
            )

        db.execute(
            '''
            UPDATE tb_agrupamento_forma_pagto
            SET FORMA_ORIGINAL = %s, FORMA_AGRUPADA = %s, ORIGEM = %s
            WHERE ID_AGRUPAMENTO = %s
            ''',
            (formaOriginal, formaAgrupada, origem, dados.ID_AGRUPAMENTO)
        )

        return dados.ID_AGRUPAMENTO

    async def excluiAgrupamentoFormaPagto(self, filtro: filtroAgrupamentoFormaPagto):
        db.execute(
            'DELETE FROM tb_agrupamento_forma_pagto WHERE ID_AGRUPAMENTO = %s',
            (filtro.ID_AGRUPAMENTO,)
        )
