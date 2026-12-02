from dataclasses import dataclass


@dataclass
class orderIdIFood:
    orderId: str
    # Usado por ConcluiPedido quando o pedido ainda não existe no banco
    # (pedido finalizado que o robô nunca viu como PLACED/CONFIRMED) --
    # sem isso não dá pra saber de qual loja buscar o pedido na merchant-api.
    idEmpresa: int = 0
