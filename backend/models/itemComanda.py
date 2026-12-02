from dataclasses import dataclass


@dataclass
class itemComanda:
    DESCRICAO_PRODUTO: str
    QTDE: float
    PRECO_UNITARIO: float
    VALOR_TOTAL: float
    OBS_ITEM: str
