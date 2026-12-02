from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults: robô com cfg/prefs.json antigo/incompleto não toma 422.
    IMPRIMIR_PEDIDO_INTEGRADO_CARDAPIOWEB: bool = True
    ACEITE_AUTOMATICO_CARDAPIOWEB: bool = True
    NUMERO_VIAS_IMPRESSAO_CARDAPIOWEB: int = 1
