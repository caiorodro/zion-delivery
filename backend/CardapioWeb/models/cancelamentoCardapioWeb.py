from dataclasses import dataclass


@dataclass
class cancelamentoCardapioWeb:
    # Enviado pelo robô CardapioWebService quando um pedido já integrado
    # aparece como `canceled` no Cardápio Web.
    ID_PEDIDO_CARDAPIOWEB: str
    MOTIVO: str = ''
