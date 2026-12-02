from dataclasses import dataclass

@dataclass
class OAuthClientCredentialsGrant:
    expires_in: int
    access_token: str
    token_type: str

@dataclass
class OAuthPasswordGrant:
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str

@dataclass
class OAuthError:
    error: str
    error_description: str
