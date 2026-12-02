from typing import List
from pydantic import BaseModel
from IFood.models.merchantStatus import merchantStatus

class pollingIFood(BaseModel):
    status: List[merchantStatus]
    novosPedidos: bool
