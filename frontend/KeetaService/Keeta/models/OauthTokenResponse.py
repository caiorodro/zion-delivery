from dataclasses import dataclass


@dataclass
class OauthTokenResponse:
    # snake_case de propósito -- é o formato real da resposta de
    # POST oauth/token da Keeta (confirmado em Keeta/models/accessToken.py
    # do backend), diferente do camelCase do iFood.
    access_token: str
    token_type: str
    expires_in: float
