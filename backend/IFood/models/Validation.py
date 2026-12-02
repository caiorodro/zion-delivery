from dataclasses import dataclass

from IFood.models.Message import Message

@dataclass
class Validation:
    id: str 
    code: str
    state: str
    message: Message
    