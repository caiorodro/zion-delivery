from dataclasses import dataclass
from typing import List

from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.itemPedido import itemPedido
from IFood.models.pedidoZion import pedidoZion
from IFood.models.pedidoPagamento import pedidoPagamento

@dataclass
class OrderZion:
    pedido: pedidoZion
    itemsPedido: List[itemPedido]
    pagamento: List[pedidoPagamento]
    impressaoPedido: IMPRESSAO_PEDIDO
