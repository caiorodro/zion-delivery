from dataclasses import dataclass
from typing import List

@dataclass
class Merchant:
    id: str
    name: str

@dataclass
class Price:
    value: int
    currency: str

@dataclass
class Amount:
    value: int
    currency: str

@dataclass
class SponsorshipValue:
    name: str
    amount: Amount
    discountCode: str

@dataclass
class ItemsPrice:
    value: int
    currency: str

@dataclass
class OtherFees:
    value: int
    currency: str

@dataclass
class OrderAmount:
    value: int
    currency: str

@dataclass
class UnitPrice:
    value: int
    currency: str

@dataclass
class OriginalPrice:
    value: int
    currency: str

@dataclass
class OptionsPrice:
    value: int
    currency: str

@dataclass
class SubtotalPrice:
    value: int
    currency: str

@dataclass
class TotalPrice:
    value: int
    currency: str

@dataclass
class Indoor:
    mode: str
    indoorDateTime: str
    place: str
    tab: str
    seat: str
    waiterCode: str

@dataclass
class Option:
    index: int
    id: str
    name: str
    externalCode: str
    unit: str
    ean: str
    quantity: int
    unitPrice: UnitPrice
    originalPrice: OriginalPrice
    subtotalPrice: SubtotalPrice
    totalPrice: TotalPrice
    specialInstructions: str

@dataclass
class Item:
    id: str
    index: int
    name: str
    externalCode: str
    unit: str
    ean: str
    quantity: int
    specialInstructions: str
    unitPrice: UnitPrice
    originalPrice: OriginalPrice
    scalePriceApplied: bool
    optionsPrice: OptionsPrice
    subtotalPrice: SubtotalPrice
    totalPrice: TotalPrice
    indoor: Indoor
    options: List[Option]

@dataclass
class OtherFee:
    name: str
    type: str
    receivedBy: str
    receiverDocument: str
    price: Price
    observation: str

@dataclass
class Discount:
    amount: Amount
    target: str
    targetId: str
    sponsorshipValues: List[SponsorshipValue]

@dataclass
class Total:
    itemsPrice: ItemsPrice
    otherFees: OtherFees
    discount: Discount
    orderAmount: OrderAmount

@dataclass
class Transaction:
    authorizationCode: str
    acquirerDocument: str

@dataclass
class Method:
    value: int
    currency: str
    type: str
    method: str
    brand: str
    methodInfo: str
    transaction: Transaction
    changeFor: int

@dataclass
class Payments:
    prepaid: int
    pending: int
    methods: List[Method]

@dataclass
class TaxInvoice:
    issued: bool
    taxInvoiceURL: str

@dataclass
class Phone:
    number: str
    extension: str

@dataclass
class Coordinates:
    latitude: float
    longitude: float

@dataclass
class Customer:
    id: str
    name: str
    documentNumber: str
    phone: Phone
    email: str
    ordersCountOnMerchant: int

@dataclass
class Schedule:
    scheduledDateTimeStart: str
    scheduledDateTimeEnd: str

@dataclass
class DeliveryAddress:
    country: str
    state: str
    city: str
    district: str
    street: str
    number: str
    complement: str
    reference: str
    formattedAddress: str
    postalCode: str
    coordinates: Coordinates

@dataclass
class Delivery:
    deliveredBy: str
    deliveryAddress: DeliveryAddress
    estimatedDeliveryDateTime: str
    deliveryDateTime: str
    pickupCode: str

@dataclass
class Takeout:
    mode: str
    takeoutDateTime: str

@dataclass
class Order:
    id: str
    type: str
    displayId: str
    sourceAppId: str
    salesChannel: str
    virtualBrand: str
    category: str
    createdAt: str
    lastEvent: str
    orderTiming: str
    preparationStartDateTime: str
    merchant: Merchant
    items: List[Item]
    otherFees: List[OtherFee]
    discounts: List[Discount]
    total: Total
    payments: Payments
    taxInvoice: TaxInvoice
    customer: Customer
    schedule: Schedule
    orderPriority: str
    delivery: Delivery
    takeout: Takeout
    indoor: Indoor
    sendPreparing: bool
    sendDelivered: bool
    sendPickedUp: bool
    sendTracking: bool
    extraInfo: str