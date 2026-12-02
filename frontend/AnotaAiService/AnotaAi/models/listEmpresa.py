from pydantic import BaseModel

class listEmpresa(BaseModel):
    ID_EMPRESA: int
    NOME_FANTASIA: str
    CNPJ: str
    STATUS: str