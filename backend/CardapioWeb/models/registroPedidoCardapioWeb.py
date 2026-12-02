from dataclasses import dataclass

from CardapioWeb.models.prefs import prefs


@dataclass
class registroPedidoCardapioWeb:
    # `order` é o JSON cru do pedido (GET /api/partner/v1/orders/{id}, o
    # robô já buscou) -- vai como dict pro parse, sem dataclass rígido
    # (mesmo motivo de Keeta/Goomer: tolerante a campo faltando/extra).
    order: dict
    pref: prefs
