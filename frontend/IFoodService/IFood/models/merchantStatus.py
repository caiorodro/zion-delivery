from dataclasses import dataclass
from typing import List

from IFood.models.Message import Message
from IFood.models.Reopenable import Reopenable
from IFood.models.Validation import Validation


@dataclass
class merchantStatus:
    operation: str
    salesChannel: str
    available: bool
    state: str
    reopenable: Reopenable
    validations: List[Validation]
    message: Message
