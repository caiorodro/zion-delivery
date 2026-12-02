from datetime import datetime

import infra.db as db


def buscaCaixaDeliveryAberto(empresa: any) -> int:
    """Caixa onde os pedidos das integrações (Zé Delivery, iFood, AnotaAi,
    NNFoods, DeliveryDireto, Keeta, Goomer, Zion) são gravados: o último
    caixa aberto (DATA_FECHAMENTO IS NULL), por DATA_ABERTURA, do usuário
    marcado com CAIXA_DELIVERY = 1. Sem janela de datas -- o cliente às
    vezes só fecha o caixa no dia seguinte, e a janela antiga fazia criar
    um caixa novo mesmo com um caixa aberto. Só abre um caixa novo se não
    houver nenhum aberto."""
    usuario = db.query_one(
        'SELECT ID_USUARIO FROM tb_usuario WHERE CAIXA_DELIVERY = %s',
        (1,)
    )

    usuarioCaixaDelivery = usuario['ID_USUARIO'] if usuario else 0

    caixa = db.query_one(
        '''
        SELECT ID_ABERTURA FROM tb_abertura_caixa
        WHERE ID_USUARIO = %s AND DATA_FECHAMENTO IS NULL
        ORDER BY DATA_ABERTURA DESC, ID_ABERTURA DESC
        LIMIT 1
        ''',
        (usuarioCaixaDelivery,)
    )

    if caixa:
        return caixa['ID_ABERTURA']

    sql = '''
        INSERT INTO tb_abertura_caixa
            (ID_EMPRESA, DATA_ABERTURA, VALOR_ABERTURA, ID_USUARIO, VALOR_SANGRIA, VALOR_FECHAMENTO)
        VALUES (%s, %s, %s, %s, %s, %s)
    '''
    params = (empresa.ID_EMPRESA, datetime.now(), 0, usuarioCaixaDelivery, 0, 0)

    return db.execute(sql, params)
