from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

@dataclass
class Customer:
    id: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    taxPayerIdentificationNumber: Optional[str] = None

@dataclass
class Item:
    _id: str
    id: int
    name: str
    quantity: int
    price: float
    total: float
    subItems: List[SubItem]
    externalId: Optional[str] = None
    internalId: Optional[str] = None

@dataclass
class SubItem:
    _id: str
    name: str
    quantity: int
    price: float
    total: float
    externalCode: str
    quantityFraction: Optional[float] = None
    valueFraction: Optional[float] = None

@dataclass
class Merchant:
    name: str
    id: str
    unit: str

@dataclass
class Payment:
    name: str
    code: str
    value: str
    cardSelected: str
    externalId: str
    prepaid: bool
    changeFor: Optional[int] = None

@dataclass
class Pdv:
    status: Optional[bool] = None

@dataclass
class Discounts:
    amount: float
    tag: str

@dataclass
class AdditionalFees:
    type: str
    description: str
    value: float

@dataclass
class Coordinates:
    latitude: Optional[float] = None
    longitude: Optional[float] = None

@dataclass
class DeliveryAddress:
    formattedAddress: str
    country: str
    state: str
    city: str
    streetName: str
    streetNumber: str
    postalCode: str
    coordinates: Optional[Coordinates] = None
    neighborhood: Optional[str] = None
    reference: Optional[str] = None
    complement: Optional[str] = None

@dataclass
class Info:
    _id: str
    additionalFees: List[AdditionalFees]
    check: int
    createdAt: str
    deliveryFee: float
    discounts: List[Discounts]
    from_: str
    id: str
    items: List[Item]
    menu_version: int
    merchant: Merchant
    order_automatic_accept: bool
    payments: List[Payment]
    preparationStartDateTime: str
    salesChannel: str
    shortReference: int
    time_max: str
    total: float
    type: str
    updatedAt: str
    customer: Optional[Customer] = None
    deliveryAddress: Optional[DeliveryAddress] = None
    observation: Optional[str] = None
    pdv: Optional[Pdv] = None
    table: Optional[str] = None

    # "from" é palavra reservada em Python — a chave real no JSON da AnotaAi é
    # "from", mapeada para o campo `from_` (ver base/dataclass_utils.from_dict).
    _ALIASES = {"from_": "from"}

@dataclass
class Model:
    success: bool
    info: Info
