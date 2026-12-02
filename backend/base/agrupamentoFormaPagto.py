import infra.db as db


# Bandeiras/carteiras/vales que os marketplaces mandam como forma de pagamento
# (vistas em produção). Nessas integrações todas são gravadas como ONLINE.
ORIGENS_FORMA_ONLINE = {'IFOOD', 'GOOMER', 'ANOTAAI', '99FOOD'}

FORMAS_ONLINE = {
    'AMEX', 'CREDIT', 'CREDITO', 'DIGITAL_WALLET', 'ELO', 'ELO_DEBIT',
    'EXTERNAL', 'IFOOD', 'IFOOD_MEAL_VOUCHER', 'MEAL_VOUCHER', 'MOVILE_PAY',
    'NUBANK', 'OTHER', 'OTHER_VOUCHER', 'TICKET', 'TRANSFER', 'VISA',
    'VISA_ELECTRON',
}


def formaOnline(formaPagto: str, origem: str) -> str:
    """ONLINE se a forma (ou todas as partes de uma forma composta, ex.:
    MOVILE_PAY|VISA, que o AnotaAi junta com '|') estiver em FORMAS_ONLINE
    e a origem for iFood, Goomer, AnotaAi ou 99Food. Senão devolve a forma
    como veio (DINHEIRO, DEBITO, PIX... não mudam)."""

    if (origem or '').strip().upper() not in ORIGENS_FORMA_ONLINE:
        return formaPagto

    partes = [
        parte.strip().upper()
        for parte in (formaPagto or '').split('|')
        if parte.strip() != ''
    ]

    if len(partes) > 0 and all(parte in FORMAS_ONLINE for parte in partes):
        return 'ONLINE'

    return formaPagto


async def aplicaAgrupamentoFormaPagto(pagamentos: list, conn=None) -> None:
    """Troca FORMA_PAGTO de cada pagamento pelo nome genérico cadastrado em
    tb_agrupamento_forma_pagto (ex.: CREDITO/DEBITO -> CARTAO). Chamado no
    gravaPedido de todas as integrações, antes de gravar tb_pedido_pagamento
    e tb_financeiro.

    Regra com ORIGEM igual à do pagamento tem prioridade sobre a regra geral
    (ORIGEM = ''). Comparação ignora maiúsculas/minúsculas e espaços nas
    pontas. Sem regra, a forma fica como veio da integração.

    Se a tabela ainda não existir no banco do cliente (sql/
    create_tb_agrupamento_forma_pagto.sql não rodado), não faz nada -- não
    pode derrubar a integração do pedido. No MySQL um SELECT com erro não
    aborta a transação aberta em `conn`."""

    if len(pagamentos) == 0:
        return

    # antes da tabela: vale mesmo no cliente sem tb_agrupamento_forma_pagto,
    # e uma regra cadastrada para ONLINE continua sendo aplicada
    for item in pagamentos:
        item.FORMA_PAGTO = formaOnline(item.FORMA_PAGTO, item.ORIGEM)

    sql ='SELECT FORMA_ORIGINAL, FORMA_AGRUPADA, ORIGEM FROM tb_agrupamento_forma_pagto'

    try:
        rows = db.query_all_in(conn, sql) if conn is not None else db.query_all(sql)
    except Exception as ex:
        print('aplicaAgrupamentoFormaPagto:', ex.args)
        return

    regras = {
        (
            (row['FORMA_ORIGINAL'] or '').strip().upper(),
            (row['ORIGEM'] or '').strip().upper()
        ): row['FORMA_AGRUPADA']
        for row in rows
    }

    if len(regras) == 0:
        return

    for item in pagamentos:
        forma = (item.FORMA_PAGTO or '').strip().upper()
        origem = (item.ORIGEM or '').strip().upper()

        agrupada = regras.get((forma, origem), regras.get((forma, '')))

        if agrupada:
            item.FORMA_PAGTO = agrupada
