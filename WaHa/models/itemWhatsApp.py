from pydantic import BaseModel

class itemWhatsApp(BaseModel):
    ID_PRODUTO: int
    DESCRICAO_PRODUTO: str
    PRECO_BALCAO: float