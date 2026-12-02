from dataclasses import dataclass
from typing import List

@dataclass
class Doc:
    _id: str
    check: int
    from_: str
    salesChannel: str
    updatedAt: str

    # "from" é palavra reservada em Python — a chave real no JSON da AnotaAi é
    # "from", mapeada para o campo `from_` (ver base/dataclass_utils.from_dict).
    _ALIASES = {"from_": "from"}

@dataclass
class InfoOrder:
    docs: List[Doc]
    count: int
    limit: int
    currentpage: int

@dataclass
class ModelInfoOrder:
    success: bool
    info: InfoOrder
