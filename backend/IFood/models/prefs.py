from dataclasses import dataclass
@dataclass
class prefs:
    IMPRESSAO_PEDIDO: bool
    IMPRESSAO_FISCAL: bool
    NUMERO_IMPRESSORA: int
    ACEITE_AUTOMATICO_IFOOD: bool
    DESCPACHO_AUTOMATICO_IFOOD: bool
    NUMERO_VIAS_IMPRESSAO_IFOOD: int
    IMPRIMIR_PEDIDO_INTEGRADO_IFOOD: bool
    ACEITAR_IMPRIMIR_ZE: bool
    NUMERO_VIAS_IMPRESSAO_ZE: int
    MODO_INTEGRACAO: str
    INICIO_SEPARACAO_IFOOD: bool
    FIM_SEPARACAO_IFOOD: bool
    TAXA_ENTREGA_ISENTA: bool
    INTEGRACAO_ZE: bool
    # Default pra não rejeitar (422) robôs que ainda não mandam esse campo.
    FATURAMENTO_AUTOMATICO: bool = False
