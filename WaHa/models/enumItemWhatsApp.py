from pydantic import BaseModel

class enumItemWhatsApp(BaseModel):
    ID: int
    ID_PRODUTO: int
    DESCRICAO_PRODUTO: str
    PRECO_BALCAO: float