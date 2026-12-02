from dataclasses import dataclass
@dataclass
class formasDePagamento:
    name: str
    provider: str
    value: float
    flag: str
