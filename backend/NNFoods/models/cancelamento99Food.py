from dataclasses import dataclass


@dataclass
class cancelamento99Food:
    # Enviado pelo robô NNFoodService quando chega o evento de
    # cancelamento de um pedido já integrado.
    ORDER_ID: str
    MOTIVO: str = ''
