from dataclasses import dataclass

@dataclass
class comboEndereco:
    ID_ENDERECO: int
    ENDERECO: str
    NUMERO_ENDERECO: str
    COMPLEMENTO_ENDERECO: str
    BAIRRO: str
    CIDADE: str
    UF: str
    # Backend passou a devolver CEP em /buscaEndereco -- faltava aqui,
    # e isso quebrava comboEndereco(**item) com TypeError (unexpected
    # keyword argument 'CEP') pra TODA resposta, silenciosamente (a
    # exceção sobe dentro do thread executor do Flet e vira só um
    # "Future exception was never retrieved" no console -- a tela de
    # endereço ficava vazia sem nenhum erro visível pro usuário).
    CEP: str = ""
    # buscaEndereco não manda (o filtro já leva ID_CLIENTE) -- default
    # pra não quebrar esse endpoint. getTodosEnderecos (cache local
    # offline) manda de verdade, pra dar pra filtrar por cliente sem
    # depender do backend.
    ID_CLIENTE: int = 0