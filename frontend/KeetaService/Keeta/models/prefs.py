from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave (mesmo padrão do IFoodService).
    IMPRIMIR_PEDIDO_INTEGRADO_KEETA: bool = True
    ACEITE_AUTOMATICO_KEETA: bool = True
    NUMERO_VIAS_IMPRESSAO_KEETA: int = 1
