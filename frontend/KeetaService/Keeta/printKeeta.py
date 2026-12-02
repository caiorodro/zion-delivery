"""Impressão do cupom de um pedido da Keeta, disparada assim que o robô
detecta um pedido novo no polling.

Baseado em IFoodService/IFood/printIFood.py (mesmo layout térmico via
win32print), trocando 'IFOOD:' por 'KEETA:' e adaptando o mapeamento pros
campos do OpenDelivery/Keeta (ver Keeta/models/Order.py no backend):
valores monetários vêm como {"value": int, "currency": str} em CENTAVOS
(padrão OpenDelivery), não float direto como no iFood.

ATENÇÃO: o mapeamento de taxa de entrega (order.otherFees, filtrando por
tipo/nome "DELIVERY") e de forma de pagamento (payments.methods[].method)
foi montado a partir do dataclass Order.py do backend, sem um pedido real
da Keeta em mãos pra validar -- confirme contra um pedido de teste real
(homologação Keeta) antes de ir pra produção. Sem QR Code (pedido Keeta
não tem chave fiscal).

Config em cfg/impressaoRobo.json:
    NOME_IMPRESSORA   -> nome da impressora ("" = padrão do Windows)
    VIAS              -> número de cópias
    IMPRESSAO_DINHEIRO-> 1 = tira uma via extra quando o pagamento é dinheiro
    IMPRESSAO_DATA    -> 1 = imprime só a data (sem a hora)
    RESUMO            -> 1 = inclui o rateio por número de pessoas
"""

import json
import locale
import os
from datetime import datetime

import win32con
import win32print
import win32ui

try:
    from playsound import playsound
except Exception:  # ambiente sem playsound: segue sem som
    playsound = None

CONFIG = os.path.join('cfg', 'impressaoRobo.json')


class ITEM_PEDIDO:
    def __init__(self, CODIGO_KEETA, DESCRICAO_PRODUTO, QTDE, PRECO, TOTAL):
        self.CODIGO_KEETA = CODIGO_KEETA
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.PRECO = PRECO
        self.TOTAL = TOTAL


class PEDIDO:
    def __init__(self, NUMERO_PEDIDO_KEETA, DATA_HORA, CPF, NOME, TELEFONE,
                 FORMA_PAGTO, ENDERECO, COMPLEMENTO, BAIRRO, CEP, CIDADE, ESTADO,
                 PRODUTOS, DESCONTO, TAXA_ENTREGA, CAIXINHA, TROCO, TOTAL,
                 COMENTARIOS):
        self.NUMERO_PEDIDO_KEETA = NUMERO_PEDIDO_KEETA
        self.DATA_HORA = DATA_HORA
        self.CPF = CPF
        self.NOME = NOME
        self.TELEFONE = TELEFONE
        self.FORMA_PAGTO = FORMA_PAGTO
        self.ENDERECO = ENDERECO
        self.COMPLEMENTO = COMPLEMENTO
        self.BAIRRO = BAIRRO
        self.CEP = CEP
        self.CIDADE = CIDADE
        self.ESTADO = ESTADO
        self.PRODUTOS = PRODUTOS
        self.DESCONTO = DESCONTO
        self.TAXA_ENTREGA = TAXA_ENTREGA
        self.CAIXINHA = CAIXINHA
        self.TROCO = TROCO
        self.TOTAL = TOTAL
        self.COMENTARIOS = COMENTARIOS


class RATEIO:
    def __init__(self, VALOR_2_PESSOAS, VALOR_3_PESSOAS, VALOR_4_PESSOAS,
                 VALOR_5_PESSOAS, VALOR_6_PESSOAS):
        self.VALOR_2_PESSOAS = VALOR_2_PESSOAS
        self.VALOR_3_PESSOAS = VALOR_3_PESSOAS
        self.VALOR_4_PESSOAS = VALOR_4_PESSOAS
        self.VALOR_5_PESSOAS = VALOR_5_PESSOAS
        self.VALOR_6_PESSOAS = VALOR_6_PESSOAS


# -- mapeamento Order cru da Keeta -> PEDIDO / ITEM_PEDIDO -------------------

def _money(v, default=0.0) -> float:
    """{"value": int, "currency": "BRL"} -> reais (OpenDelivery usa
    centavos). Também aceita None/número solto, pra tolerar variação."""
    if v is None:
        return default

    if isinstance(v, dict):
        v = v.get('value')

    try:
        return float(v) / 100.0
    except (TypeError, ValueError):
        return default


def _forma_pagto(order: dict) -> str:
    metodos = (order.get('payments') or {}).get('methods') or []

    if not metodos:
        return 'ONLINE'

    metodo = (metodos[0].get('method') or '').upper()

    if metodo == 'CASH':
        forma = 'DINHEIRO'
    elif metodo == 'CREDIT':
        forma = 'CREDITO'
    elif 'DEB' in metodo:
        forma = 'DEBITO'
    else:
        forma = metodo or 'ONLINE'

    # type == 'ONLINE' no Method da Keeta indica pagamento já feito no
    # app (equivalente ao "prepaid" do iFood) -- não cobrar do cliente.
    if (metodos[0].get('type') or '').upper() == 'ONLINE':
        forma = 'ONLINE'

    return forma


def _troco(order: dict) -> float:
    try:
        return _money(order['payments']['methods'][0].get('changeFor'))
    except (KeyError, IndexError, TypeError):
        return 0.0


def _taxa_entrega(order: dict) -> float:
    """Order.py não tem um campo dedicado de taxa de entrega -- o valor
    fica em otherFees (lista, no nível raiz do pedido), num item cujo
    type/name indica entrega. Varre procurando por "DELIVERY" em type ou
    name; se não achar nenhum, assume 0 (retirada/indoor, ou taxa
    realmente zerada)."""
    for fee in order.get('otherFees') or []:
        tipo = (fee.get('type') or '').upper()
        nome = (fee.get('name') or '').upper()

        if 'DELIVERY' in tipo or 'DELIVERY' in nome or 'ENTREGA' in nome:
            return _money(fee.get('price'))

    return 0.0


def pedido_from_keeta(order: dict):
    """Devolve (PEDIDO, [ITEM_PEDIDO]) a partir do JSON cru do pedido Keeta."""
    cliente = order.get('customer') or {}
    endereco = (order.get('delivery') or {}).get('deliveryAddress') or {}
    total = order.get('total') or {}

    tipo = order.get('type')
    endereco_txt = endereco.get('formattedAddress') or ''

    if tipo == 'TAKEOUT':
        endereco_txt = ''          # dispara 'PEDIDO DE RETIRADA' no cupom
    elif tipo == 'INDOOR':
        endereco_txt = (order.get('indoor') or {}).get('place') or ''

    comentarios = order.get('extraInfo') or ''
    referencia = endereco.get('reference')
    if referencia:
        comentarios = f'{comentarios} {referencia}'.strip()

    discount = total.get('discount') or {}

    pedido = PEDIDO(
        NUMERO_PEDIDO_KEETA=str(order.get('displayId') or order.get('id') or ''),
        DATA_HORA=datetime.now().strftime('%d/%m/%Y %H:%M'),
        CPF=cliente.get('documentNumber') or 'ISENTO',
        NOME=cliente.get('name') or '',
        TELEFONE=(cliente.get('phone') or {}).get('number') or '',
        FORMA_PAGTO=_forma_pagto(order),
        ENDERECO=endereco_txt,
        COMPLEMENTO=endereco.get('complement') or '',
        BAIRRO=endereco.get('district') or '',
        CEP=endereco.get('postalCode') or '',
        CIDADE=endereco.get('city') or '',
        ESTADO=endereco.get('state') or '',
        PRODUTOS=_money(total.get('itemsPrice')),
        DESCONTO=_money(discount.get('amount')),
        TAXA_ENTREGA=_taxa_entrega(order),
        CAIXINHA=_money(total.get('otherFees')),
        TROCO=_troco(order),
        TOTAL=_money(total.get('orderAmount')),
        COMENTARIOS=comentarios,
    )

    itens = []

    for item in order.get('items') or []:
        nome = item.get('name') or ''
        preco = _money(item.get('unitPrice'))

        opcoes = item.get('options') or []
        if opcoes:
            nome = f"{nome} {', '.join(o.get('name') or '' for o in opcoes)}".strip()
            preco += sum(_money(o.get('unitPrice')) for o in opcoes)

        qtde = item.get('quantity') or 1
        total_item = _money(item.get('totalPrice')) or (qtde * preco)

        itens.append(
            ITEM_PEDIDO(
                CODIGO_KEETA=item.get('externalCode') or '',
                DESCRICAO_PRODUTO=nome,
                QTDE=qtde,
                PRECO=preco,
                TOTAL=total_item,
            )
        )

    return pedido, itens


# -- impressão -------------------------------------------------------------

class printKeeta:

    TEXTO_TAXA_EXTRA = 'Pode conter TAXA EXTRA'
    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'

    def __init__(self, order: dict, loja: str = ''):
        self.pedido, self.itemPedido = pedido_from_keeta(order)
        self.loja = loja

        self._nomeImpressora = None
        vias = 1
        self.impressaoDinheiro = 0
        self.impressaoData = 0
        self.resumo = 1

        if os.path.exists(CONFIG):
            with open(CONFIG, 'r', encoding='utf-8') as fi:
                rec = json.loads(fi.read())

            self._nomeImpressora = rec.get('NOME_IMPRESSORA') or None
            vias = rec.get('VIAS', vias)
            self.impressaoDinheiro = rec.get('IMPRESSAO_DINHEIRO', 0)
            self.impressaoData = rec.get('IMPRESSAO_DATA', 0)
            self.resumo = rec.get('RESUMO', 1)

        i = 0
        while i < vias:
            self.paint_prn(self._nomeImpressora, paint_each_string=True)
            i += 1

            if self.impressaoDinheiro == 1 and 'DINHEIRO' in self.pedido.FORMA_PAGTO.upper():
                self.paint_prn(self._nomeImpressora, paint_each_string=True)

        if playsound is not None:
            try:
                playsound('sound.mp3')
            except Exception:
                pass

    def paint_dc(self, dc, printer_dc, paint_each_string=True):
        scale_factor = 20

        x_y = 100, 150
        font_scale = 1
        y_direction_scale = 1
        y_ellipsis = 100

        if printer_dc:
            x_y = 100, 0
            font_scale = 11
            y_direction_scale = -1
            y_ellipsis = -100

        font0 = win32ui.CreateFont({
            "name": "Lucida Console",
            "height": scale_factor * font_scale,
            "weight": 400,
        })

        dc.SelectObject(font0)
        dc.SetBkColor(0x000000FF)
        dc.SetBkMode(win32con.TRANSPARENT)

        textContent = self.printKeeta()

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in (self.TEXTO_TAXA_EXTRA, self.TEXTO_RETIRADA)

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if '   KEETA: ' in txt else scale_factor * font_scale,
                    "weight": 700 if _negrito else 400,
                })

                dc.SelectObject(font0)
                dc.TextOut(x_y[0], x_y[1] + idx * scale_factor * font_scale * y_direction_scale, txt)
        else:
            dc.TextOut(*x_y, textContent)

        pen = win32ui.CreatePen(0, 0, 0)
        dc.SelectObject(pen)
        dc.Ellipse((50, y_ellipsis, *x_y))

    def paint_prn(self, printer_name, paint_each_string=True):
        printer_name = printer_name or win32print.GetDefaultPrinter()

        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer_name)
        dc.SetMapMode(win32con.MM_TWIPS)
        dc.StartDoc("KeetaPrint")
        dc.StartPage()
        self.paint_dc(dc, True, paint_each_string=paint_each_string)
        dc.EndPage()
        dc.EndDoc()

    def onlyNumbers(self, _str):
        digits = '0123456789'
        return ''.join(c for c in _str if c in digits)

    def currency(self, _number):
        try:
            if isinstance(_number, str):
                _number = float(_number)

            locale.setlocale(locale.LC_ALL, 'pt_BR')
            _number = locale.currency(_number, grouping=True)

            _sign = ''
            _value = ''

            for item in _number.split(' '):
                if len(self.onlyNumbers(item)) == 0:
                    _sign = item
                elif len(self.onlyNumbers(item)) > 0:
                    _value = item

            return ' '.join((_sign, _value))
        except Exception:
            return str(_number).replace('.', ',')

    def spacesOnLimit(self, _str1, _width):
        _linha = ""
        _linha1 = ""
        l2 = []

        for item in _str1.split(' '):
            _linha1 += item + " "

            if len(_linha1) > _width:
                l2.append(_linha.strip())
                _linha1 = item + " "
                _linha = ""

            _linha += item + " "

        l2.append(_linha.strip())
        return l2

    def linhaPontilhada(self):
        return '-' * 30

    def printKeeta(self):
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        _endereco = f'ENDEREÇO: {self.pedido.ENDERECO} - {self.pedido.COMPLEMENTO}'
        lEndereco = self.spacesOnLimit(_endereco, 30)

        numero = str(self.pedido.NUMERO_PEDIDO_KEETA)

        _dataHora = self.pedido.DATA_HORA[
            0:self.pedido.DATA_HORA.rfind(' ')
        ] if self.impressaoData == 1 else self.pedido.DATA_HORA

        _content = [
            '',
            '',
            '',
            'ENTREGA:',
            f'DELIVERY {_dataHora}',
            '',
            f'   KEETA: {numero}',
        ]

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        _content.extend([
            self.linhaPontilhada(),
            f'CLIENTE: {self.pedido.NOME}',
        ])

        _content.extend(lEndereco)

        _comentarios = f'COMENTÁRIOS: {self.pedido.COMENTARIOS}'
        lComentarios = self.spacesOnLimit(_comentarios, 30)
        lComentarios.append(self.linhaPontilhada())

        _pagto = self.pedido.FORMA_PAGTO
        if len(_pagto) > 21:
            _pagto = _pagto[0:21]

        _troco1 = float(self.pedido.TROCO)
        if _troco1 == 0.00:
            _troco1 = self.pedido.TOTAL

        _content.extend([
            '',
            f'BAIRRO: {self.pedido.BAIRRO}',
            f'CIDADE: {self.pedido.CIDADE}',
            self.linhaPontilhada(),
            f'{_pagto}-{_troco1}',
            self.linhaPontilhada(),
        ])

        _content.extend(lComentarios)

        widthProduto = 17

        for item in self.itemPedido:
            _produto = item.DESCRICAO_PRODUTO.ljust(widthProduto, ' ')
            _qtde = str(item.QTDE).rjust(3, ' ') + ' '
            _preco = str(round(item.PRECO, 2)).rjust(8, ' ')

            lProduto = self.spacesOnLimit(_produto, widthProduto)

            for i, item1 in enumerate(lProduto):
                _produto = item1.ljust(widthProduto, ' ')

                if i > 0:
                    _qtde = ' ' * 4
                    _preco = ' ' * 8

                _content.append(''.join((_qtde, _produto, _preco)))

        _content.append(self.linhaPontilhada())

        _taxaEntrega = self.currency(self.pedido.TAXA_ENTREGA).rjust(10, ' ')
        _subTotal = self.currency(self.pedido.PRODUTOS).rjust(10, ' ')
        _desconto = self.currency(self.pedido.DESCONTO).rjust(10, ' ')
        _adicional = self.currency(self.pedido.CAIXINHA).rjust(10, ' ')

        troco = float(self.pedido.TROCO) - float(self.pedido.TOTAL)
        if troco < 0.00:
            troco = 0

        _troco = self.currency(troco).rjust(10, ' ')
        _total = self.currency(self.pedido.TOTAL).rjust(10, ' ')

        _space = 19

        _content.extend([
            'SUB TOTAL:'.ljust(_space, ' ') + _subTotal,
            'TAXA DE ENTREGA:'.ljust(_space, ' ') + _taxaEntrega,
            'DESCONTO:'.ljust(_space, ' ') + _desconto,
            'ADICIONAL:'.ljust(_space, ' ') + _adicional,
            'TOTAL A PAGAR:'.ljust(_space, ' ') + _total,
        ])

        if 'DINHEIRO' in _pagto.upper():
            _content.extend([
                'TROCO:'.ljust(_space, ' ') + _troco,
                'TROCO PARA:'.ljust(_space, ' ') + self.currency(self.pedido.TROCO).rjust(10, ' '),
            ])

        _content.extend([self.linhaPontilhada(), ''])

        if self.resumo == 1:
            _totalx = float(self.pedido.TOTAL)

            rateio = RATEIO(
                round(_totalx / 2, 2),
                round(_totalx / 3, 2),
                round(_totalx / 4, 2),
                round(_totalx / 5, 2),
                round(_totalx / 6, 2),
            )

            _content.append("     2 Pessoas:" + self.currency(rateio.VALOR_2_PESSOAS))
            _content.append("     3 Pessoas:" + self.currency(rateio.VALOR_3_PESSOAS))
            _content.append("     4 Pessoas:" + self.currency(rateio.VALOR_4_PESSOAS))
            _content.append("     5 Pessoas:" + self.currency(rateio.VALOR_5_PESSOAS))
            _content.append("     6 Pessoas:" + self.currency(rateio.VALOR_6_PESSOAS))

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if float(self.pedido.CAIXINHA) > 0:
            _content.append(self.TEXTO_TAXA_EXTRA)

        if not self.pedido.ENDERECO.strip():
            _content.append(self.TEXTO_RETIRADA)

        return _content
