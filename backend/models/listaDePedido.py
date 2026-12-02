from datetime import datetime
from dataclasses import dataclass
from typing import Optional

@dataclass
class listaDePedido:
    NUMERO_PEDIDO: int
    NUMERO_PEDIDO_IFOOD: str
    NUMERO_PEDIDO_ZE: int
    DATA_HORA: str
    NOME_CLIENTE: str
    ORIGEM: str
    STATUS_PEDIDO: str
    NOME_CLIENTE: str
    TRANSPORTE: str
    TOTAL_PEDIDO: float
    TAXA_ENTREGA: float
    PAGAMENTOS: str
    ENDERECO: str
    TELEFONE: str
    ITEMS: str
    ID_CAIXA: int
    NUMERO_PEDIDO_DELIVERY: int
    STATUS_NFE: int
    ID_TRANSPORTE: int = 0
    ORDEM: Optional[datetime] = None
    BAIRRO: str = ''