"""Mapeamento do Order cru da Seller Public API do Zé Delivery (GET
/orders/{orderNumber}) para o formato que o backend já aceita em POST
/parseZe (ZeDelivery/models/pedidoZe.py -- o mesmo endpoint que o robô
antigo, baseado em scraping, usava).

Monta um dict {"pedido": {...}, "itemPedido": [...]} pronto pra ser
enviado como JSON -- os nomes de campo abaixo têm que bater exatamente
com ZeDelivery/models/pedido.py e ZeDelivery/models/item.py no backend.

ATENÇÃO: montado a partir do spec OpenAPI publicado em
https://seller-public-api.ze.delivery/docs, sem um pedido real do Zé em
mãos pra validar. Confirmar contra o endpoint de homologação
(POST /flows/v1/homologation/create-order-scenario, ambiente
seller-public-api.release.ze.delivery) antes de ir pra produção.
"""

from datetime import datetime, timedelta


def _money(obj, default: float = 0.0) -> float:
    """{"value": number, "currency": "R$"} -> float. Também aceita
    None/número solto, pra tolerar variação."""
    if obj is None:
        return default

    if isinstance(obj, dict):
        obj = obj.get('value')

    try:
        return float(obj)
    except (TypeError, ValueError):
        return default


def _data_hora_local(created_at: str) -> str:
    """order.createdAt vem em ISO UTC (ex.: "2021-09-15T19:51:57.851343").
    tb_pedido.DATA_HORA é horário de Brasília -- sem offset no texto (a API
    não manda timezone explícito), então assume UTC e subtrai 3h fixo
    (mesma regra simples já usada em outras integrações desse backend)."""
    if not created_at:
        return datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

    texto = created_at.strip()

    for fmt in ('%Y-%m-%dT%H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S'):
        try:
            dt = datetime.strptime(texto[:26], fmt)
            dt -= timedelta(hours=3)
            return datetime.strftime(dt, '%d/%m/%Y %H:%M')
        except ValueError:
            continue

    return datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')


def _forma_pagto(order: dict) -> str:
    metodos = (order.get('payments') or {}).get('methods') or []

    if not metodos:
        return 'ONLINE'

    primeiro = metodos[0]
    metodo = (primeiro.get('method') or '').upper()
    tipo = (primeiro.get('type') or '').upper()

    # PaymentTypeEnum: PREPAID = pago direto na plataforma (não cobrar do
    # cliente na entrega) -- mesma convenção que parseZeDelivery já usa
    # (checa 'online' in FORMA_PAGTO.lower() pra decidir a mensagem no
    # comentário do pedido).
    if tipo == 'PREPAID':
        return f'{metodo or "ONLINE"} ONLINE'.strip()

    if metodo == 'CASH':
        return 'DINHEIRO'
    if metodo == 'CREDIT':
        return 'CREDITO'
    if metodo == 'CREDIT_DEBIT':
        return 'DEBITO'
    if metodo == 'PIX':
        return 'PIX'
    if metodo == 'DIGITAL_WALLET':
        return 'CARTEIRA DIGITAL'

    return metodo or 'ONLINE'


def _fees_por_tipo(order: dict, tipo_procurado: str) -> float:
    total = 0.0

    for fee in order.get('otherFees') or []:
        if (fee.get('type') or '') == tipo_procurado:
            total += _money(fee.get('price'))

    return total


def _troco_para(order: dict, total: float, forma_pagto: str) -> float:
    """tb_pedido.TROCO espera o valor que o cliente entrega (parseZeDelivery
    recalcula o troco de verdade como TROCO - TOTAL) -- o Zé já manda o
    troco calculado em total.change, então reconstrói "troco para" como
    TOTAL + change pra bater com a conta que o backend já faz."""
    if 'DINHEIRO' not in forma_pagto.upper():
        return 0.0

    change = _money((order.get('total') or {}).get('change'))

    if change <= 0:
        return 0.0

    return round(total + change, 2)


def _comentarios(order: dict) -> str:
    comentarios = order.get('extraInfo') or ''

    pickup_code = ((order.get('delivery') or {}).get('pickupCode') or '').strip()

    if pickup_code:
        comentarios = f'{comentarios}, CHAVE: {pickup_code}'.strip(', ')

    return comentarios


def pedido_from_ze(order: dict, order_id) -> dict:
    """Devolve o payload {"pedido": {...}, "itemPedido": [...]} pronto pra
    POST /parseZe. order_id é o identificador numérico usado em
    GET /orders/{orderNumber} -- usado como NUMERO_PEDIDO_ZE em vez de
    order['displayId'] pra garantir que é o mesmo valor usado depois em
    checkOrderZe/finalizaPedidoZe/cancelaPedidoZe."""
    customer = order.get('customer') or {}
    tipo_pedido = order.get('type')

    is_takeout = tipo_pedido == 'TAKEOUT'
    delivery = (order.get('delivery') or {}) if not is_takeout else {}
    endereco = delivery.get('deliveryAddress') or {}

    total = order.get('total') or {}
    total_pedido = _money(total.get('orderAmount'))

    forma_pagto = _forma_pagto(order)

    pedido = {
        'NUMERO_PEDIDO_ZE': str(order_id),
        'DATA_HORA': _data_hora_local(order.get('createdAt')),
        'CPF': customer.get('documentNumber') or '',
        'NOME': customer.get('name') or '',
        'TELEFONE': (customer.get('phone') or {}).get('number') or '',
        'FORMA_PAGTO': forma_pagto,
        # Endereço vazio (pedido de retirada) dispara "PEDIDO DE RETIRADA"
        # no cupom -- mesma convenção já usada pelos outros robôs.
        'ENDERECO': '' if is_takeout else (endereco.get('formattedAddress') or ''),
        'COMPLEMENTO': endereco.get('complement') or '',
        'BAIRRO': endereco.get('neighborhood') or '',
        'CEP': endereco.get('postalCode') or '',
        'CIDADE': endereco.get('city') or '',
        'ESTADO': endereco.get('state') or '',
        'TOTAL_PRODUTOS': str(_money(total.get('itemsPrice'))),
        'DESCONTO': str(_money(total.get('discount'))),
        'TAXA_ENTREGA': str(_fees_por_tipo(order, 'DELIVERY_FEE')),
        'CAIXINHA': str(_fees_por_tipo(order, 'optional_extra_contribution')),
        'TROCO': str(_troco_para(order, total_pedido, forma_pagto)),
        'TOTAL': str(total_pedido),
        'COMENTARIOS': _comentarios(order),
        'ORIGEM': 'Zé delivery',
        'CHAVE': (delivery.get('pickupCode') or ''),
    }

    itens = []

    for item in order.get('items') or []:
        preco = _money(item.get('unitPrice'))
        qtde = item.get('quantity') or 1
        total_item = _money(item.get('totalPrice')) or (qtde * preco)

        itens.append({
            'NUMERO_PEDIDO_ZE': str(order_id),
            'CODIGO_ZE': item.get('externalCode') or str(item.get('id') or ''),
            'DESCRICAO_PRODUTO': item.get('name') or '',
            'QTDE': int(qtde),
            'PRECO': preco,
            'TOTAL': total_item,
        })

    return {'pedido': pedido, 'itemPedido': itens}
