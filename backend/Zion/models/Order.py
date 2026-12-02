from dataclasses import dataclass
from typing import List

from Zion.models.pedido import pedido
from Zion.models.itemPedido import itemPedido
from Zion.models.pedidoPagamento import pedidoPagamento

@dataclass
class Order:
    Pedido: pedido
    items: List[itemPedido]
    pagamentos: List[pedidoPagamento]
