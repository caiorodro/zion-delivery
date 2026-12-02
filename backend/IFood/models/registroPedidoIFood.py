from dataclasses import dataclass

from IFood.models.prefs import prefs


@dataclass
class registroPedidoIFood:
    # `order` é o JSON cru do pedido vindo da merchant-api do iFood (o robô
    # já buscou via GET /orders/{id}); o handler reconstrói o Order com
    # from_dict. `pref` são as preferências do robô (cfg/prefs.json), usadas
    # pelo parseIFood (impressão, taxa isenta, etc).
    order: dict
    pref: prefs
