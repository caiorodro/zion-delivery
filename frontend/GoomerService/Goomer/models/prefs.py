from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave (mesmo padrão do IFoodService/KeetaService).
    IMPRIMIR_PEDIDO_INTEGRADO_GOOMER: bool = True
    ACEITE_AUTOMATICO_GOOMER: bool = True
    NUMERO_VIAS_IMPRESSAO_GOOMER: int = 1
