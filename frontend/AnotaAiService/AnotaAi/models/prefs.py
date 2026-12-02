from pydantic import BaseModel

class prefs(BaseModel):
    IMPRESSAO_PEDIDO: bool
    IMPRESSAO_FISCAL: bool
    NUMERO_IMPRESSORA: int
    ACEITE_AUTOMATICO_IFOOD: bool
    DESCPACHO_AUTOMATICO_IFOOD: bool
    NUMERO_VIAS_IMPRESSAO_IFOOD: int
    IMPRIMIR_PEDIDO_INTEGRADO_IFOOD: bool
    ACEITAR_IMPRIMIR_ZE: bool
    NUMERO_VIAS_IMPRESSAO_ZE: int
    NOME_IMPRESSORA: str = ''
    NUMERO_VIAS_IMPRESSAO_ANOTAAI: int = 1
    # false = não imprime o pedido recém-integrado. Default True: cfg/
    # prefs.json antigo, sem a chave, continua imprimindo como antes.
    IMPRIMIR_PEDIDO_INTEGRADO_ANOTAAI: bool = True
