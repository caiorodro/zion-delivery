from pydantic import BaseModel

from IFood.models.Message import Message

class Validation(BaseModel):
    id: str 
    code: str
    state: str
    message: Message
    