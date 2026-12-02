from dataclasses import dataclass


@dataclass
class OauthTokenResponse:
    # Confirmado em DC_Dados/classes/Goomer/iToken.cs (sistema antigo):
    # a Goomer não devolve expiresIn -- sem TTL conhecido, o robô só
    # descarta o token em cache quando uma chamada volta 401 (ver
    # handleGoomer.py).
    authToken: str
    refreshToken: str
