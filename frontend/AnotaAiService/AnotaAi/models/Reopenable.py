from pydantic import BaseModel

class Reopenable(BaseModel):
    identifier: str
    type: str
    reopenable: bool