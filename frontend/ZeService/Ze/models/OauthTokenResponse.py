from dataclasses import dataclass


@dataclass
class OauthTokenResponse:
    # Formato real da resposta de POST /auth do Zé (AuthOutput no OpenAPI):
    # {"access_token": "...", "expire_in": 86400, "token_type": "Bearer"}.
    # "expire_in", não "expires_in" -- confirmado no spec.
    access_token: str
    token_type: str
    expire_in: float = 0
