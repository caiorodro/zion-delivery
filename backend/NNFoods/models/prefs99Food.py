from dataclasses import dataclass


@dataclass
class prefs99Food:
    # Defaults: robô com cfg/prefs.json antigo/incompleto não toma 422.
    IMPRIMIR_PEDIDO_INTEGRADO_99FOOD: bool = True
    NUMERO_VIAS_IMPRESSAO_99FOOD: int = 1
    # Além da impressão local do robô, manda para a fila do botImpressao
    # (tb_fila_comanda). Desligado por padrão para não imprimir 2 vezes.
    IMPRIMIR_PELA_FILA_99FOOD: bool = False
