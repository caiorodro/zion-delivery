from dataclasses import dataclass


@dataclass
class OauthTokenResponse:
    accessToken: str
    type: str
    expiresIn: int
