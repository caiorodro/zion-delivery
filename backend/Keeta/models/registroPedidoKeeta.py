from dataclasses import dataclass

from Keeta.models.prefs import prefs


@dataclass
class registroPedidoKeeta:
    # `order` é o JSON cru do pedido vindo da opendelivery da Keeta (o
    # robô já buscou via GET /v1/orders/{id}); o handler passa pra
    # parseKeeta como dict (schema ainda não validado contra pedido real,
    # então evita reconstruir um dataclass Order rígido aqui). `pref` são
    # as preferências do robô (cfg/prefs.json do KeetaService).
    order: dict
    pref: prefs
