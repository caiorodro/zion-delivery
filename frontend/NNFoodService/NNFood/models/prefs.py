from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave (mesmo padrão do CardapioWebService/IFoodService).
    IMPRIMIR_PEDIDO_INTEGRADO_99FOOD: bool = True
    NUMERO_VIAS_IMPRESSAO_99FOOD: int = 1
    # Também manda para a fila do botImpressao (tb_fila_comanda). Desligado:
    # o robô já imprime localmente.
    IMPRIMIR_PELA_FILA_99FOOD: bool = False
    ACEITE_AUTOMATICO_99FOOD: bool = True
    INTERVALO_POLLING_SEG: int = 15

    def paraBackend(self) -> dict:
        return {
            'IMPRIMIR_PEDIDO_INTEGRADO_99FOOD': self.IMPRIMIR_PEDIDO_INTEGRADO_99FOOD,
            'NUMERO_VIAS_IMPRESSAO_99FOOD': self.NUMERO_VIAS_IMPRESSAO_99FOOD,
            'IMPRIMIR_PELA_FILA_99FOOD': self.IMPRIMIR_PELA_FILA_99FOOD,
        }
