from pydantic import BaseModel

class OauthTokenResponse(BaseModel):
    accessToken: str
    type: str
    expiresIn: int