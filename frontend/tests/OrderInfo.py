from dataclasses import dataclass
from typing import List, Optional, Any

@dataclass
class Clientdetails:
    browser_ip: str
    user_agent: str

@dataclass
class Assignedlocation:
    location_id: str
    name: str

@dataclass
class Trackinginfo:
    code: str

@dataclass
class Utmparameters:
    utm_campaign: Any
    utm_content: Any
    utm_medium: Any
    utm_source: Any
    utm_term: Any

@dataclass
class Customervisit:
    created_at: str
    landing_page: str
    utm_parameters: Utmparameters

@dataclass
class Extra:
    someField: Optional[str] = None

@dataclass
class Image:
    id: int
    product_id: int
    src: str
    position: int
    alt: List
    height: int
    width: int
    thumbnails_generated: int
    created_at: str
    updated_at: str

@dataclass
class Product:
    id: int
    depth: str
    height: str
    name: str
    name_without_variants: Any
    price: str
    compare_at_price: str
    product_id: int
    image: Image
    quantity: int
    free_shipping: bool
    weight: str
    width: str
    variant_id: int
    variant_values: List
    properties: List
    sku: Any
    barcode: Any
    has_promotional_price: bool
    cost: str


@dataclass
class Option:
    name: str

@dataclass
class Carrier:
    name: str

@dataclass
class Extras:
    shippable: bool

@dataclass
class Shipping:
    type: str
    extras: Extras
    carrier: Carrier
    option: Option

@dataclass
class Shippingaddress:
    address: str
    city: str
    country: str
    created_at: str
    default: bool
    floor: str
    id: int
    locality: str
    name: str
    number: str
    phone: str
    province: str
    updated_at: str
    zipcode: str
    customs: Any

@dataclass
class Fulfillment:
    id: str
    number: str
    assigned_location: Assignedlocation
    status: str
    shipping: Shipping
    tracking_info: Trackinginfo

@dataclass
class Addresse:
    address: str
    city: str
    country: str
    created_at: str
    default: bool
    floor: str
    id: int
    locality: str
    name: str
    number: str
    phone: str
    province: str
    updated_at: str
    zipcode: str

@dataclass
class Defaultaddress:
    address: str
    city: str
    country: str
    created_at: str
    default: bool
    floor: str
    id: int
    locality: str
    name: str
    number: str
    phone: str
    province: str
    updated_at: str
    zipcode: str

@dataclass
class Customer:
    id: int
    name: str
    email: str
    identification: str
    phone: str
    note: Any
    default_address: Defaultaddress
    addresses: List[Addresse]
    billing_name: str
    billing_phone: str
    billing_address: str
    billing_number: str
    billing_floor: str
    billing_locality: str
    billing_zipcode: str
    billing_city: str
    billing_province: str
    billing_country: str
    extra: Extra
    total_spent: str
    total_spent_currency: str
    last_order_id: int
    active: bool
    first_interaction: str
    created_at: str
    updated_at: str
    customer_type: str
    business_name: str
    trade_name: str
    state_registration: str
    fiscal_regime: str
    invoice_use: str
    document_type: str
    business_activity: str
    accepts_marketing: bool
    accepts_marketing_updated_at: str

@dataclass
class Paymentdetails:
    method: str
    credit_card_company: Any
    installments: int

@dataclass
class Completedat:
    date: str
    timezone_type: int
    timezone: str

@dataclass
class Promotionaldiscount:
    id: Any
    store_id: int
    order_id: int
    created_at: str
    total_discount_amount: str
    contents: List
    promotions_applied: List

@dataclass
class Order:
    id: int
    token: str
    store_id: int
    contact_email: str
    contact_name: str
    contact_phone: str
    contact_identification: str
    shipping_min_days: Any
    shipping_max_days: Any
    billing_name: str
    billing_phone: str
    billing_address: str
    billing_number: str
    billing_floor: str
    billing_locality: str
    billing_zipcode: str
    billing_city: str
    billing_province: str
    billing_country: str
    billing_customer_type: Any
    billing_business_name: Any
    billing_trade_name: Any
    billing_state_registration: Any
    billing_fiscal_regime: Any
    billing_business_activity: Any
    billing_invoice_use: Any
    billing_document_type: Any
    shipping_cost_owner: str
    shipping_cost_customer: str
    coupon: List
    promotional_discount: Promotionaldiscount
    subtotal: str
    discount: str
    discount_coupon: Any
    discount_gateway: str
    total: str
    total_usd: str
    checkout_enabled: bool
    weight: str
    currency: str
    language: str
    gateway: str
    gateway_id: Any
    gateway_name: str
    shipping: str
    shipping_option: str
    shipping_option_code: str
    shipping_option_reference: Any
    shipping_pickup_details: Any
    shipping_tracking_number: Any
    shipping_tracking_url: Any
    shipping_store_branch_name: Any
    shipping_store_branch_extra: Any
    shipping_pickup_type: str
    shipping_suboption: List
    extra: Extra
    storefront: str
    note: str
    created_at: str
    updated_at: str
    completed_at: Completedat
    next_action: str
    payment_details: Paymentdetails
    attributes: List
    free_shipping_config: Any
    payment_count: int
    payment_status: str
    order_origin: Any
    same_billing_and_shipping_address: bool
    customer: Customer
    products: List[Product]
    customer_visit: Customervisit
    fulfillments: List[Fulfillment]
    number: int
    cancel_reason: Any
    owner_note: Any
    cancelled_at: Any
    closed_at: Any
    read_at: Any
    status: str
    gateway_link: Any
    has_shippable_products: bool
    shipping_carrier_name: Any
    shipping_address: Shippingaddress
    shipping_status: str
    shipped_at: Any
    paid_at: Any
    landing_url: str
    client_details: Clientdetails
    app_id: Any
