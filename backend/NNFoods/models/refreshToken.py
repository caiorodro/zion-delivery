from dataclasses import dataclass

@dataclass
class genericResponse:
    errno: int
    errmsg: str
    requestId: str
    time: int
    data: bool
