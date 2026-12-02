from typing import List, Optional
from dataclasses import dataclass

@dataclass
class filtroPedido:
    FILTRO: str
    ORIGEM: str
    STATUS: List[int]
    REASON_ID_99: Optional[int] = None