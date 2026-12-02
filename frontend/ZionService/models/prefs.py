from pydantic import BaseModel

class prefs(BaseModel):
    IMPRESSAO_PEDIDO: bool
    IMPRESSAO_FISCAL: bool
    NUMERO_IMPRESSORA: int
    ACEITAR_IMPRIMIR: bool
    NUMERO_VIAS_IMPRESSAO: int