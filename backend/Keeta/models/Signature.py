from dataclasses import dataclass

@dataclass
class Signature:
    url: str
    query_params: dict
    request_body: str
    client_secret: str
