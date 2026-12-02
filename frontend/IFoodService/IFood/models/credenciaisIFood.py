from dataclasses import dataclass


@dataclass
class credenciaisIFood:
    ID_EMPRESA: int
    NOME_FANTASIA: str
    CLIENT_ID_IFOOD: str
    CLIENT_SECRET_IFOOD: str
    GRANT_TYPE_IFOOD: str
    MERCHANT_ID_IFOOD: str
