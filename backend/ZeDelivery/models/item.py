from dataclasses import dataclass
@dataclass
class ItemPedidoItem:
    NUMERO_PEDIDO_ZE: str
    CODIGO_ZE: str
    DESCRICAO_PRODUTO: str
    QTDE: int
    PRECO: float
    TOTAL: float
