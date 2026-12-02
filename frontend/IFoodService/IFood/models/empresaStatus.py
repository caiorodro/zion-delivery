from dataclasses import dataclass

from IFood.models.merchantStatus import merchantStatus


@dataclass
class empresaStatus:
    ID_EMPRESA: int
    STATUS: merchantStatus
