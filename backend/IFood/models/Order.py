from dataclasses import dataclass
from typing import List, Optional, Any

@dataclass
class Coordinates:
    latitude: float
    longitude: float


@dataclass
class DeliveryAddress:
    formattedAddress: str
    country: str
    state: str
    city: str
    coordinates: Coordinates
    neighborhood: str
    streetName: str
    streetNumber: str
    postalCode: Optional[str] = None
    complement: Optional[str] = None
    reference: Optional[str] = None


@dataclass
class Liabilities:
    name: str
    percentage: float


@dataclass
class typeAdditionalFee:
    type: str
    description: str
    fullDescription: str
    value: float
    liabilities: List[Liabilities]


@dataclass
class Total:
    subTotal: float
    deliveryFee: float
    benefits: float
    orderAmount: float
    additionalFees: Optional[float] = None


@dataclass
class Delivery:
    mode: str
    deliveredBy: str
    deliveryDateTime: str
    deliveryAddress: DeliveryAddress


@dataclass
class Schedule:
    deliveryDateTimeStart: str
    deliveryDateTimeEnd: str


@dataclass
class SponsorshipValues:
    name: str
    value: float
    description: Optional[str] = None


@dataclass
class Benefits:
    value: float
    target: str
    sponsorshipValues: List[SponsorshipValues]
    targetId: Optional[str] = None


@dataclass
class Merchant:
    id: str
    name: str


@dataclass
class Phone:
    number: str
    localizer: str
    localizerExpiration: str


@dataclass
class Indoor:
    mode: str
    deliveryDateTime: str
    table: str


@dataclass
class Customer:
    id: str
    name: str
    phone: Phone
    ordersCountOnMerchant: int
    documentNumber: Optional[str] = None


@dataclass
class Option:
    index: int
    id: str
    name: str
    unit: str
    quantity: int
    unitPrice: float
    addition: float
    price: float


@dataclass
class Item:
    id: str
    index: int
    name: str
    quantity: int
    unit: str
    totalPrice: float
    unitPrice: float
    optionsPrice: float
    price: float
    # Mesmo caso de observations: item sem foto cadastrada no cardápio do
    # iFood vem sem imageUrl e quebrava from_dict com TypeError.
    imageUrl: Optional[str] = None
    # Sem default até agora -- quebrava com TypeError quando o iFood manda
    # um item sem observação (não é opcional em todo pedido, é normal não
    # ter nota nenhuma no item). Confirmado em produção: pedido
    # 0270e9d8-125a-4327-aa00-a634fe19e892 travava em from_dict por causa
    # disso.
    observations: str = ''
    externalCode: Optional[str] = None
    options: Optional[List[Option]] = None


@dataclass
class Card:
    brand: str


@dataclass
class Cash:
    changeFor: Optional[float] = None


@dataclass
class Methods:
    value: float
    currency: str
    method: str
    type: str
    prepaid: bool
    cash: Optional[Cash] = None
    card: Optional[Card] = None


@dataclass
class Payment:
    prepaid: float
    pending: float
    methods: List[Methods]


@dataclass
class Picking:
    picker: str


@dataclass
class Order:
    id: str
    salesChannel: str
    total: Total
    createdAt: str
    category: str
    orderTiming: str
    displayId: str
    preparationStartDateTime: str
    isTest: bool
    orderType: str
    merchant: Merchant
    payments: Payment
    customer: Customer
    items: List[Item]
    schedule: Optional[Schedule] = None
    delivery: Optional[Delivery] = None
    deliveryAddress: Optional[DeliveryAddress] = None
    benefits: Optional[List[Benefits]] = None
    indoor: Optional[Indoor] = None
    statusEvent: Optional[str] = None
    additionalFees: Optional[List[typeAdditionalFee]] = None
    picking: Optional[Picking] = None
