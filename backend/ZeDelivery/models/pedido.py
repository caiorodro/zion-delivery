from dataclasses import dataclass
@dataclass
class Pedido:
    NUMERO_PEDIDO_ZE: str
    DATA_HORA: str
    CPF: str
    NOME: str
    TELEFONE: str
    FORMA_PAGTO: str
    ENDERECO: str
    COMPLEMENTO: str
    BAIRRO: str
    CEP: str
    CIDADE: str
    ESTADO: str
    TOTAL_PRODUTOS: str
    DESCONTO: str
    TAXA_ENTREGA: str
    CAIXINHA: str
    TROCO: str
    TOTAL: str
    COMENTARIOS: str
    ORIGEM: str
    CHAVE: str
