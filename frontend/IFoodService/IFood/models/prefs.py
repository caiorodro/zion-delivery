from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave. Os valores refletem o cfg/prefs.json versionado.
    IMPRESSAO_PEDIDO: bool = True
    IMPRESSAO_FISCAL: bool = False
    NUMERO_IMPRESSORA: int = 0
    ACEITE_AUTOMATICO_IFOOD: bool = True
    DESCPACHO_AUTOMATICO_IFOOD: bool = False
    NUMERO_VIAS_IMPRESSAO_IFOOD: int = 1
    IMPRIMIR_PEDIDO_INTEGRADO_IFOOD: bool = True
    ACEITAR_IMPRIMIR_ZE: bool = True
    NUMERO_VIAS_IMPRESSAO_ZE: int = 2
    MODO_INTEGRACAO: str = 'FOOD'
    INICIO_SEPARACAO_IFOOD: bool = False
    FIM_SEPARACAO_IFOOD: bool = False
    INTEGRACAO_ZE: bool = True
    TAXA_ENTREGA_ISENTA: bool = False
    # Campo novo no backend (IFood/models/prefs.py) -- lá é obrigatório,
    # sem default, então POST integrarPedidoIFood rejeita com 422 se essa
    # chave não vier no payload. Default False aqui até decidir o que esse
    # robô deve fazer com faturamento automático.
    FATURAMENTO_AUTOMATICO: bool = False
