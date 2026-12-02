from dataclasses import dataclass
from typing import List

from models.pedido import pedido
from models.itemPedido import itemPedido
from models.pedidoPagamento import pedidoPagamento

@dataclass
class Order:
    Pedido: pedido
    items: List[itemPedido]
    pagamentos: List[pedidoPagamento]
