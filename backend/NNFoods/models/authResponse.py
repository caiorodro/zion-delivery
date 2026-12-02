from dataclasses import dataclass
from typing import Optional

@dataclass
class dataAuthentication:
    app_id: int
    app_shop_id: int
    auth_token: str
    token_expiration_time: int

@dataclass
class authResponse:
    errno: int
    errmsg: str
    requestId: str
    time: int
    data: dataAuthentication | dict