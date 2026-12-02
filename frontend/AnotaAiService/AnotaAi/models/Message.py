from pydantic import BaseModel

class Message(BaseModel):
    title: str
    subtitle: str 
    description: str