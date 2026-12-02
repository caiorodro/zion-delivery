from dataclasses import dataclass
from typing import Optional, List

@dataclass
class Package:
    drybag: int
    coldbag: int

@dataclass
class SalesChannel:
    name: str

@dataclass
class Address:
    streetName: str
    city: str
    district: str
    latitude: float
    longitude: float
    state: str
    streetNumber: str
    zipCode: str
    complement: Optional[str] = None
    country: Optional[str] = None

@dataclass
class Phone:
    phone: Optional[str] = None

@dataclass
class Merchant:
    id: str
    name: str
    cnpj: str
    address: Address
    phones: List[Phone]

@dataclass
class Identification:
    value: str
    type: str

@dataclass
class TaxPayer:
    identification: Optional[Identification] = None

@dataclass
class Document:
    type: str
    value: str

@dataclass
class Localizer:
    code: str
    phone: str

@dataclass
class Customer:
    id: str
    name: str
    phones: List[Phone]
    email: str
    document: Document
    billingAddress: Address
    type: str
    localizer: Localizer
    birthDate: Optional[str] = None

@dataclass
class Weight:
    value: float

@dataclass
class PriceValue:
    value: float
    currency: str

@dataclass
class Prices:
    unitValue: PriceValue
    grossValue: PriceValue
    salePriceKg: Optional[PriceValue] = None

@dataclass
class Product:
    plu: str
    isVariableWeight: bool

@dataclass
class Item_Grocery:
    uniqueId: str
    quantity: int
    name: str
    ean: str
    weight: Weight
    prices: Prices
    product: Product
    unavailable: bool
    note: Optional[str] = None

@dataclass
class BagPrices:
    grossValue: PriceValue

@dataclass
class ReplacementOptions:
    mode: str

@dataclass
class Bag:
    items: List[Item_Grocery]
    prices: BagPrices
    replacementOptions: ReplacementOptions

@dataclass
class DeliveryWindow:
    from_: str
    to: str

    # "from" é palavra reservada em Python — a chave real no JSON do IFood é
    # "from", mapeada para o campo `from_` (ver base/dataclass_utils.from_dict).
    _ALIASES = {"from_": "from"}

@dataclass
class DeliveryTime:
    window: DeliveryWindow

@dataclass
class Destination:
    id: str
    streetName: str
    city: str
    complement: str
    country: str
    district: str
    latitude: float
    longitude: float
    state: str
    streetNumber: str
    zipCode: str

@dataclass
class DeliveryPrices:
    grossValue: PriceValue

@dataclass
class Delivery:
    provider: str
    type: str
    destination: Destination
    prices: DeliveryPrices
    deliveryTime: DeliveryTime
    code: str

@dataclass
class Preparation:
    start: str
    end: str

@dataclass
class OperationMode:
    type: str
    schedulingType: str
    delivery: Delivery
    preparation: Preparation
    takeout: Optional[str] = None

@dataclass
class Amount:
    value: float
    currency: str

@dataclass
class PaymentMethod:
    name: str
    inPerson: bool
    liability: str
    amount: Amount
    cash: Optional[str] = None
    card: Optional[str] = None
    wallet: Optional[str] = None
    digital: Optional[str] = None
    uniqueId: Optional[str] = None

@dataclass
class Payment:
    methods: List[PaymentMethod]

@dataclass
class Sponsorship:
    liability: str
    amount: Amount

@dataclass
class BenefitItem:
    targetId: str
    target: str
    sponsorships: List[Sponsorship]

@dataclass
class Benefit:
    benefits: List[BenefitItem]

@dataclass
class Order_Grocery:
    id: str
    shortCode: str
    package: Package
    test: bool
    createdAt: str
    category: str
    salesChannel: SalesChannel
    merchant: Merchant
    taxPayer: TaxPayer
    customer: Customer
    bag: Bag
    operationMode: OperationMode
    payment: Payment
    benefit: Benefit
    invoiceInformation: Optional[str] = None
    fees: Optional[str] = None
