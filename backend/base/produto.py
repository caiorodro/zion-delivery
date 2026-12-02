import infra.db as db


def proximoCodigoProduto() -> str:
    """CODIGO_PRODUTO do produto que as integrações (Zé Delivery, iFood,
    AnotaAi, 99Food, Keeta, Goomer, Delivery Direto) cadastram sozinhas quando o item do pedido não existe
    em tb_produto: MAX(ID_PRODUTO) + 1. Antes ficava vazio e o produto não
    aparecia na busca por código no PDV."""
    rec = db.query_one('SELECT IFNULL(MAX(ID_PRODUTO), 0) + 1 AS PROXIMO FROM tb_produto')

    return f"{int(rec['PROXIMO'])}"
