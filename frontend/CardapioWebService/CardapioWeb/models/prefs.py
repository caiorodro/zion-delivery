from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave (mesmo padrão do GoomerService/IFoodService).
    IMPRIMIR_PEDIDO_INTEGRADO_CARDAPIOWEB: bool = True
    ACEITE_AUTOMATICO_CARDAPIOWEB: bool = True
    NUMERO_VIAS_IMPRESSAO_CARDAPIOWEB: int = 1
    # 'producao' ou 'sandbox' (loja de teste do Cardápio Web).
    AMBIENTE_CARDAPIOWEB: str = 'producao'
