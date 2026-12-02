from dataclasses import dataclass
@dataclass
class comboEndereco:
    ID_ENDERECO: int
    ENDERECO: str
    NUMERO_ENDERECO: str
    COMPLEMENTO_ENDERECO: str
    BAIRRO: str
    CEP: str
    CIDADE: str
    UF: str
    # buscaEndereco não manda (o filtro já leva ID_CLIENTE) -- default
    # pra não quebrar esse endpoint. getTodosEnderecos (cache local
    # offline) manda de verdade, pra dar pra filtrar por cliente sem
    # depender do backend.
    ID_CLIENTE: int = 0