from typing import List
from dataclasses import dataclass

@dataclass
class filtroPedidoDelivery:
    FILTRO: str
    ORIGEM: str
    STATUS: List[int]
    PERIODO_INICIAL: str
    PERIODO_FINAL: str