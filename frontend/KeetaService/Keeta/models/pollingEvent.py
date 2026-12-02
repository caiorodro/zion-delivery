from dataclasses import dataclass


@dataclass
class pollingEvent:
    eventId: str
    eventType: str
    orderId: str
    orderURL: str
    createdAt: str
    sourceAppId: str
    virtualBrand: str
    metadata: str
