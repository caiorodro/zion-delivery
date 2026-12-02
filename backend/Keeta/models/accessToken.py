from dataclasses import dataclass

@dataclass
class accessToken:
    access_token: str
    token_type: str
    expires_in: float