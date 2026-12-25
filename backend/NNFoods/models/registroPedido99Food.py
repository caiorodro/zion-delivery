from dataclasses import dataclass, field

from NNFoods.models.prefs99Food import prefs99Food


@dataclass
class registroPedido99Food:
    # `order` é o order_info cru do /v1/order/order/detail (o robô
    # NNFoodService já buscou) -- vai como dict, tolerante a campo
    # faltando/extra (mesmo motivo do Cardápio Web/Goomer).
    order: dict
    pref: prefs99Food = field(default_factory=prefs99Food)
