from dataclasses import dataclass

from Goomer.models.prefs import prefs


@dataclass
class registroPedidoGoomer:
    # `order` é o JSON cru do pedido vindo da API da Goomer (o robô já
    # buscou via GET orders/v1.1/details/{id}); o handler passa pra
    # parseGoomer como dict, sem reconstruir um dataclass Order rígido
    # (mesmo motivo do Keeta: schema tolerante a campo faltando/extra).
    order: dict
    pref: prefs
