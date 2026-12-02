from dataclasses import dataclass

from IFood.models.tokenIFood import OauthTokenResponse

@dataclass
class empresaIFood:
    ID_EMPRESA: int
    TOKEN: OauthTokenResponse
