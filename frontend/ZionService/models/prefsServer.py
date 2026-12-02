from dataclasses import dataclass

@dataclass
class prefsServer:
    PROTOCOL: str
    SERVER: str 
    PORT: int