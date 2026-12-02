from dataclasses import dataclass
from typing import Optional

from IFood.models.merchantStatus import merchantStatus
from IFood.models.OauthTokenResponse import OauthTokenResponse


@dataclass
class empresaIFood:
    ID_EMPRESA: int
    TOKEN: OauthTokenResponse
    STATUS: Optional[merchantStatus] = None
