from typing import Optional
from pydantic import BaseModel

from IFood.models.merchantStatus import merchantStatus
from IFood.models.OauthTokenResponse import OauthTokenResponse

class empresaIFood(BaseModel):
    ID_EMPRESA: int
    TOKEN: OauthTokenResponse
    STATUS: Optional[merchantStatus]
