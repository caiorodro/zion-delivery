from dataclasses import dataclass

@dataclass
class Original:
    currency: str
    value: str

@dataclass
class Quote:
    original: Original
    discount: Original
    final: Original

@dataclass
class Metadata:
    ORIGIN: str
    CLIENT_ID: str
    available: bool
    quote: Quote

@dataclass
class Event:
    code: str
    createdAt: str
    id: str
    fullCode: str
    orderId: str
    metadata: Metadata
