from dataclasses import dataclass
from typing import List

from ZeDelivery.models.pedido import Pedido
from ZeDelivery.models.item import ItemPedidoItem

@dataclass
class pedidoZe:
    pedido: Pedido
    itemPedido: List[ItemPedidoItem]
