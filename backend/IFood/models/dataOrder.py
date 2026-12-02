from dataclasses import dataclass

from IFood.models.empresaIFood import empresaIFood

@dataclass
class dataOrder:
    empresa: empresaIFood
    orderId: str