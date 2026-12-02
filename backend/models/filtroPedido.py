from dataclasses import dataclass
from typing import List
from typing import Optional

@dataclass
class filtroPedido:
    FILTRO: str
    ORIGEM: str
    STATUS: List[int]
    REASON_ID_99: Optional[int] = None