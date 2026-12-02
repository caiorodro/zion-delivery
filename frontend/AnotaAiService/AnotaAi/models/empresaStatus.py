from pydantic import BaseModel

from IFood.models.merchantStatus import merchantStatus

class empresaStatus(BaseModel):
    ID_EMPRESA: int
    STATUS: merchantStatus