import json


# Configuração opcional por loja. Exemplo de conteúdo:
#
#   {
#       "FORMAS_PAGTO_FECHAMENTO": ["PIX-ONLINE", "PAGAMENTO ONLINE"]
#   }
#
# Sem o arquivo (ou com a lista vazia / JSON inválido) nada muda: o pedido
# entra com o STATUS_PEDIDO que a integração já usa hoje.
ARQUIVO_FECHAMENTO_FORMA_PAGTO = 'cfg/fechamentoFormaPagto.json'

STATUS_FECHADO = 3


def _normaliza(forma: str) -> str:
    return (forma or '').strip().upper()


def formasFechamentoAutomatico(arquivo: str = ARQUIVO_FECHAMENTO_FORMA_PAGTO) -> set:
    """Formas de pagamento (maiúsculas, sem espaços nas pontas) que fecham o
    pedido na integração. Aceita o JSON como objeto com a chave
    FORMAS_PAGTO_FECHAMENTO ou como uma lista simples. Qualquer erro de
    leitura devolve vazio -- não pode derrubar a integração do pedido."""
    try:
        with open(arquivo, 'r', encoding='utf-8') as fi:
            data = json.loads(fi.read())
    except FileNotFoundError:
        return set()
    except Exception as ex:
        print('formasFechamentoAutomatico:', ex.args)
        return set()

    if isinstance(data, dict):
        data = data.get('FORMAS_PAGTO_FECHAMENTO', [])

    if not isinstance(data, list):
        return set()

    return {_normaliza(forma) for forma in data if isinstance(forma, str) and _normaliza(forma) != ''}


def formasPagto(pagamentos: list) -> list:
    """Snapshot das formas como vieram da integração -- chamar ANTES do
    aplicaAgrupamentoFormaPagto, que pode renomear a forma."""
    return [getattr(item, 'FORMA_PAGTO', '') for item in pagamentos]


def aplicaFechamentoFormaPagto(pedido, pagamentos: list, formasOriginais: list = None) -> bool:
    """Coloca pedido.STATUS_PEDIDO = 3 (fechado) quando TODOS os pagamentos
    do pedido estão na lista de cfg/fechamentoFormaPagto.json. A forma é
    comparada pelo nome final (depois do agrupamento) e pelo nome original
    que veio da integração, o que casar primeiro.

    Devolve True só quando trocou o status (pedido que já vinha fechado, ou
    sem a configuração, devolve False), pra integração que não faz baixa de
    estoque/financeiro no insert saber que precisa fazer agora."""

    if len(pagamentos) == 0:
        return False

    if pedido.STATUS_PEDIDO == STATUS_FECHADO:
        return False

    formas = formasFechamentoAutomatico()

    if len(formas) == 0:
        return False

    if formasOriginais is None or len(formasOriginais) != len(pagamentos):
        formasOriginais = [None] * len(pagamentos)

    for item, original in zip(pagamentos, formasOriginais):
        final = _normaliza(getattr(item, 'FORMA_PAGTO', ''))

        if final not in formas and _normaliza(original) not in formas:
            return False

    pedido.STATUS_PEDIDO = STATUS_FECHADO

    return True
