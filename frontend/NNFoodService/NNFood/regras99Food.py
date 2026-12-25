# CÓPIA de backend/NNFoods/views/regras99Food.py -- o robô é instalado
# separado do backend. Mudou lá, copie aqui (e vice-versa).
"""Leitura do pedido 99Food (order_info cru) -- regras usadas na gravação
(integracaoFood.py) e no envio de status (status99Food.py).

Valores da 99 vêm em CENTAVOS (int). Mapeamento de preços conforme o
Roteiro de Integração 99Food (págs. 40-41):
    - desconto da loja = soma de promotions[].shop_subside_price
    - desconto da 99   = soma de promotions[].promo_discount - desconto da loja

Tipo de entrega:
    - retirada na loja: fulfillment_mode != 0 (ou veio takeaway_code)
    - delivery_type 2 = entrega feita pela loja ("zipeisong" nos exemplos
      da 99; traz delivery_price, customer_need_paying_money e o
      localizador); delivery_type 1 = entrega pela 99 (pedidos reais da
      loja de teste, com pickup_code/handover_code para o motoboy da 99).
      Localizador presente também indica entrega da loja.
"""

ENTREGA_99 = '99'
ENTREGA_LOJA = 'LOJA'
RETIRADA = 'RETIRADA'

# pay_type -> FORMA_PAGTO quando o cliente paga na entrega (mesma tabela
# da integração Grocery).
FORMAS_PAGTO = {
    1: 'ONLINE',
    2: 'DINHEIRO',
    3: 'DEBITO',
    4: 'CARTEIRA DIGITAL',
}

# Valor que a 99 manda mascarado nos dados do cliente.
MASCARA_PRIVACIDADE = 'privacy protection'


def reais(centavos) -> float:
    try:
        return round(float(centavos or 0) / 100, 2)
    except (TypeError, ValueError):
        return 0.0


def texto(valor) -> str:
    valor = '' if valor is None else str(valor).strip()
    return '' if valor.lower() == MASCARA_PRIVACIDADE else valor


def _int(valor, padrao: int = 0) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def localizador(order: dict) -> str:
    """locator do pedido com entrega da loja (pode vir no topo ou num
    sub-objeto, conforme a versão da API)."""
    for chave in ('locator',):
        if order.get(chave):
            return str(order[chave])

    for valor in order.values():
        if isinstance(valor, dict) and valor.get('locator'):
            return str(valor['locator'])

    return ''


def tipoEntrega(order: dict) -> str:
    if _int(order.get('fulfillment_mode')) != 0 or texto(order.get('takeaway_code')):
        return RETIRADA

    if _int(order.get('delivery_type')) == 2 or localizador(order):
        return ENTREGA_LOJA

    return ENTREGA_99


def descricaoEntrega(tipo: str) -> str:
    return {
        ENTREGA_99: 'ENTREGA PELA 99',
        ENTREGA_LOJA: 'ENTREGA PELA LOJA',
        RETIRADA: 'RETIRADA NA LOJA',
    }.get(tipo, tipo)


def valores(order: dict) -> dict:
    """Totais do pedido em reais.

    TOTAL = o que o cliente paga (itens + entrega + taxas - todos os
    descontos), igual às outras integrações. PAGO/A_PAGAR seguem a regra
    da 99: entrega pela 99 é SEMPRE pago (a loja recebe tudo online)."""
    price = order.get('price') or {}
    fees = price.get('others_fees') or {}
    promocoes = order.get('promotions') or []
    tipo = tipoEntrega(order)

    produtos = reais(price.get('order_price'))

    if not produtos:
        produtos = sum(reais(i.get('total_price')) for i in order.get('order_items') or [])

    taxaEntrega = reais(price.get('delivery_price') or price.get('store_charged_delivery_price'))

    # price.items_discount + delivery_discount é o total oficial; a soma de
    # promotions só quando o price não traz esses campos.
    if 'items_discount' in price or 'delivery_discount' in price:
        descontoTotal = reais(_int(price.get('items_discount')) + _int(price.get('delivery_discount')))
    else:
        descontoTotal = reais(sum(_int(p.get('promo_discount')) for p in promocoes))

    descontoLoja = min(reais(sum(_int(p.get('shop_subside_price')) for p in promocoes)), descontoTotal)
    desconto99 = round(max(descontoTotal - descontoLoja, 0.0), 2)

    adicional = reais(_int(fees.get('service_price')) + _int(fees.get('small_order_price')))

    total = round(produtos + taxaEntrega + adicional - descontoTotal, 2)

    pagoOnline = _int(order.get('pay_method')) == 1 or tipo == ENTREGA_99

    if pagoOnline:
        aPagar = 0.0
    elif price.get('customer_need_paying_money') is not None:
        aPagar = reais(price.get('customer_need_paying_money'))
    else:
        aPagar = total

    troco = 0.0 if pagoOnline else reais(order.get('change_for'))

    return {
        'TIPO_ENTREGA': tipo,
        'PRODUTOS': produtos,
        'TAXA_ENTREGA': taxaEntrega,
        'ADICIONAL': adicional,
        'DESCONTO': descontoTotal,
        'DESCONTO_LOJA': descontoLoja,
        'DESCONTO_99': desconto99,
        'TOTAL': total,
        'PAGO': round(total - aPagar, 2),
        'A_PAGAR': aPagar,
        'PAGO_ONLINE': pagoOnline,
        'TROCO': troco,
        'GORJETA': reais(fees.get('total_tip_money')),
        'FORMA_PAGTO': 'ONLINE' if pagoOnline else FORMAS_PAGTO.get(_int(order.get('pay_type')), 'DINHEIRO'),
    }
