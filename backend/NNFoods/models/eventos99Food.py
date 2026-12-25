from dataclasses import dataclass, field
from typing import List


@dataclass
class eventos99Food:
    # [{"event_id": ..., "order_id": ...}] -- eventos já gravados no outbox
    # do robô NNFoodService, para o ACK na 99.
    EVENTOS: List[dict] = field(default_factory=list)


@dataclass
class pedidoId99Food:
    ORDER_ID: str
