from typing import List
from pydantic import BaseModel

from IFood.models.Message import Message
from IFood.models.Reopenable import Reopenable
from IFood.models.Validation import Validation

class merchantStatus(BaseModel):
    operation: str
    salesChannel: str
    available: bool
    state: str
    reopenable: Reopenable
    validations: List[Validation]
    message: Message
