from dataclasses import dataclass, field, fields, asdict
from typing import List, Optional
import json

def from_dict(cls, data: dict):
    """
    Cria uma instância de `cls` a partir de `data`, ignorando chaves do dict
    que não correspondam a nenhum campo da dataclass. Evita que campos extras
    enviados por canais diferentes (ex.: DiDi Food x 99Food nativo) quebrem o
    parse do pedido.
    """
    valid_fields = {f.name for f in fields(cls)}
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)

@dataclass
class ShopPhone:
    calling_code: int
    phone: int
    type: str

@dataclass
class Shop:
    shop_id: int
    app_shop_id: str
    shop_addr: str
    shop_name: str
    shop_phone: List[ShopPhone]

@dataclass
class OthersFees:
    meal_top_up_price: int
    service_price: int

@dataclass
class Price:
    order_price: int
    others_fees: OthersFees
    refund_price: int
    store_charged_delivery_price: int
    in_sale_refund_to_c_fee: int
    items_discount: int
    delivery_discount: int

@dataclass
class ReceiveAddress:
    uid: int
    name: str
    first_name: str
    last_name: str
    calling_code: str
    phone: str
    city: str
    country_code: str
    poi_address: str
    house_number: str
    poi_lat: float
    poi_lng: float
    coordinate_type: str
    poi_display_name: str
    state: str
    district: str
    street_name: str
    street_number: str
    postal_code: str
    complement: str
    reference: str
    cpf: str = ""

@dataclass
class PromotionDetail:
    promo_type: int
    promo_discount: int
    shop_subside_price: int

@dataclass
class Promo:
    promo_type: int
    promo_discount: int
    shop_subside_price: int

@dataclass
class SubItem:
    app_item_id: str
    app_external_id: str
    name: str
    total_price: int
    sku_price: int
    amount: int
    app_content_id: str
    content_app_external_id: str
    sub_item_list: List['SubItem']

@dataclass
class OrderItem:
    app_item_id: str
    app_external_id: str
    name: str
    total_price: int
    sku_price: int
    amount: int
    submit_refund_amount: int
    remark: str
    sub_item_list: List[SubItem]
    sales_type: str
    mdu_id: str
    real_price: int
    promotion_detail: Optional[PromotionDetail] = None
    promo_list: List[Promo] = field(default_factory=list)
    promo_type: int = 0

@dataclass
class ShopperInfo:
    name: str
    phone: str

@dataclass
class OrderInfo:
    order_id: int
    status: int
    order_index: int
    order_channel: str
    remark: str
    city_id: int
    country: str
    timezone: str
    pay_type: int
    delivery_type: int
    expected_cook_eta: int
    expected_arrived_eta: int
    create_time: int
    pay_time: int
    complete_time: int
    cancel_time: int
    shop_confirm_time: int
    price: Price
    shop: Shop
    receive_address: ReceiveAddress
    order_items: List[OrderItem]
    pickup_code: str
    fulfillment_mode: int
    promotions: List[Promo]
    shopper_info: ShopperInfo
    pay_method: int
    pay_channel: int
    handover_code: str
    need_cutlery: bool = False
    order_timing: bool = False
    logistics_cost: int = 0
    bizline: int = 0
    is_test: int = 0
    takeaway_code: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

@dataclass
class Root:
    errno: int
    errmsg: str
    requestId: str
    time: int
    data: OrderInfo
