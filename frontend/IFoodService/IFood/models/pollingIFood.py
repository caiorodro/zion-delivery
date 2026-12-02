from dataclasses import dataclass
from typing import List

from IFood.models.merchantStatus import merchantStatus


@dataclass
class pollingIFood:
    status: List[merchantStatus]
    novosPedidos: bool
