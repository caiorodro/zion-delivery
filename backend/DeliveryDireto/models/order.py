from dataclasses import dataclass
from typing import List, Optional

@dataclass
class Money:
    value: int
    currency: str

@dataclass
class PaginationDTO:
    currentOffset: int
    limit: int
    totalItems: int

@dataclass
class AddressDTO:
    street: str
    number: str
    zipcode: str
    neighborhood: str
    city: str
    state: str
    complement: str
    lat: float
    lng: float
    id: int
    reference_point: Optional[str] = None

@dataclass
class OrderOptionDTO:
    optionId: int
    amount: int
    price: Money

@dataclass
class OrderPropertyDTO:
    propertyId: int
    options: List[OrderOptionDTO]

@dataclass
class OrderOnlinePaymentDTO:
    type: str
    paymentDetails: dict

@dataclass
class OrderOfflinePaymentDTO:
    type: str
    paymentFormId: int
    requiredChange: Optional[Money] = None

@dataclass
class ItemWithDetailsDTO:
    id: int
    name: str
    price: Money
    type: str
    status: str
    encodedName: str
    image: str
    description: Optional[str] = None

@dataclass
class OrderItemWithDetailsDTO:
    itemId: int
    amount: int
    properties: List[OrderPropertyDTO]
    totalPrice: Money
    item: ItemWithDetailsDTO

@dataclass
class OrderPizzaFlavorDTO:
    pizzaFlavorId: int

@dataclass
class PizzaSizeWithDetailsDTO:
    id: int
    name: str

@dataclass
class OrderPizzaItemWithDetailsDTO:
    pizzaSizeId: int
    amount: int
    flavors: List[OrderPizzaFlavorDTO]
    properties: List[OrderPropertyDTO]
    totalPrice: Money
    pizzaSize: PizzaSizeWithDetailsDTO

@dataclass
class OrderValuesDTO:
    subtotal: Money
    discount: Money
    deliveryFee: Money
    total: Money
    serviceFee: Optional[Money] = None

@dataclass
class OrderDTO:
    status: str
    payment: OrderOnlinePaymentDTO | OrderOfflinePaymentDTO
    createdAt: str
    expectedTime: str
    source: str
    id: int
    statusReason: str
    values: OrderValuesDTO
    items: List[OrderItemWithDetailsDTO]
    pizzaItems: List[OrderPizzaItemWithDetailsDTO]
    type: Optional[str] = None
    address: Optional[AddressDTO] = None
    approvedAt: Optional[str] = None
    requiredChange: Optional[Money] = None
    apiSource: Optional[str] = None

@dataclass
class CustomerOrdersDTO:
    orders: List[OrderDTO]
    pagination: PaginationDTO
