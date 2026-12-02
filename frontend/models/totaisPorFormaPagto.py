from dataclasses import dataclass

@dataclass
class totaisPorFormaPagto:
    FORMA_PAGTO: str
    TROCO: float
    TOTAL_PAGTO: float
    DESCONTO: float
    SANGRIA: float
    REFORCO: float 
    TOTAL_FINAL: float
    VALOR_FECHAMENTO: float
    DIFERENCA: float
    TOTAL_GERAL: float
    # Backend devolve VALOR_ABERTURA em get_Totais_Por_Forma_Pagto, mas o
    # dataclass não tinha esse campo -- totaisPorFormaPagto(**message)
    # quebrava com TypeError (unexpected keyword argument
    # 'VALOR_ABERTURA') pra toda resposta, e como isso roda no thread
    # executor do Flet, a exceção só aparecia como "Future exception was
    # never retrieved" no console (o fechamento de caixa ficava sem
    # totais, sem erro visível). Não é usado no código hoje (o valor de
    # abertura exibido vem de itemCaixa.VALOR_ABERTURA), mas precisa
    # existir aqui pra aceitar a resposta.
    VALOR_ABERTURA: float = 0.00