from dataclasses import dataclass


@dataclass
class Reopenable:
    identifier: str
    type: str
    reopenable: bool
