from dataclasses import dataclass
from typing import List

from models.itemComanda import itemComanda
from models.pagamentoComanda import pagamentoComanda


@dataclass
class comandaParaImprimir:
    NUMERO_PEDIDO: int
    ORIGEM: str
    NUMERO_PEDIDO_ZE_DELIVERY: int
    NUMERO_PEDIDO_DELIVERY: str
    NUMERO_PEDIDO_IFOOD: str
    ID_PEDIDO_IFOOD: str
    DATA_HORA: str
    CPF: str
    NOME_CLIENTE: str
    ENDERECO_CLIENTE: str
    BAIRRO_CLIENTE: str
    CIDADE_CLIENTE: str
    TELEFONE_CLIENTE: str
    TOTAL_PRODUTOS: float
    DESCONTO: float
    TAXA_ENTREGA: float
    ADICIONAL: float
    TROCO: float
    TOTAL_PEDIDO: float
    INFO_ADICIONAL: str
    ITEMS: List[itemComanda]
    PAGAMENTOS: List[pagamentoComanda]
    # Campos novos com default -- quem já consome a rota não quebra.
    ORDER_NUMBER_GOOMER: str = ''
    DATA_HORA_AGENDA: str = ''
    TIPO_PEDIDO_IFOOD: int = 0    # Goomer também usa: 0 = entrega, 1 = retirada
