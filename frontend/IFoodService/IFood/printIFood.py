"""Impressão do cupom de um pedido do iFood, disparada assim que o robô
detecta um pedido novo no polling.

Baseado em IFood/printZeSample.py (o cupom do Zé Delivery): mesmo layout
térmico via win32print, trocando 'ZE:' por 'IFOOD:' e alimentado com os
dados do Order cru do iFood. Sem QR Code (pedido iFood não tem chave).

Config em cfg/impressaoRobo.json:
    NOME_IMPRESSORA   -> nome da impressora ("" = padrão do Windows)
    VIAS              -> número de cópias
    IMPRESSAO_DINHEIRO-> 1 = tira uma via extra quando o pagamento é dinheiro
    IMPRESSAO_DATA    -> 1 = imprime só a data (sem a hora)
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
    def __init__(self, CODIGO_IFOOD, DESCRICAO_PRODUTO, QTDE, PRECO, TOTAL):
        self.CODIGO_IFOOD = CODIGO_IFOOD
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.PRECO = PRECO
        self.TOTAL = TOTAL


class PEDIDO:
    def __init__(self, NUMERO_PEDIDO_IFOOD, ID_PEDIDO_IFOOD, DATA_HORA, CPF, NOME, TELEFONE,
                 FORMA_PAGTO, ENDERECO, COMPLEMENTO, BAIRRO, CEP, CIDADE, ESTADO,
                 PRODUTOS, DESCONTO, TAXA_ENTREGA, CAIXINHA, TROCO, TOTAL,
                 COMENTARIOS):
        self.NUMERO_PEDIDO_IFOOD = NUMERO_PEDIDO_IFOOD
        self.ID_PEDIDO_IFOOD = ID_PEDIDO_IFOOD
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



# -- mapeamento Order cru do iFood -> PEDIDO / ITEM_PEDIDO -------------------

def _num(v, default=0.0) -> float:
    try:
        return float(v)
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

    if any(m.get('prepaid') for m in metodos):
        forma = 'ONLINE'

    return forma


def _troco(order: dict) -> float:
    try:
        return _num(order['payments']['methods'][0]['cash']['changeFor'])
    except (KeyError, IndexError, TypeError):
        return 0.0


def pedido_from_ifood(order: dict):
    """Devolve (PEDIDO, [ITEM_PEDIDO]) a partir do JSON cru do pedido iFood."""
    cliente = order.get('customer') or {}
    endereco = (order.get('delivery') or {}).get('deliveryAddress') or {}
    total = order.get('total') or {}

    tipo = order.get('orderType')
    endereco_txt = endereco.get('formattedAddress') or ''

    if tipo == 'TAKEOUT':
        endereco_txt = ''          # dispara 'PEDIDO DE RETIRADA' no cupom
    elif tipo == 'INDOOR':
        endereco_txt = (order.get('indoor') or {}).get('table') or ''

    comentarios = order.get('observations') or ''
    referencia = endereco.get('reference')
    if referencia:
        comentarios = f'{comentarios} {referencia}'.strip()

    pedido = PEDIDO(
        NUMERO_PEDIDO_IFOOD=str(order.get('displayId') or order.get('id') or ''),
        ID_PEDIDO_IFOOD=str(order.get('id') or ''),
        DATA_HORA=datetime.now().strftime('%d/%m/%Y %H:%M'),
        CPF=cliente.get('documentNumber') or 'ISENTO',
        NOME=cliente.get('name') or '',
        TELEFONE=(cliente.get('phone') or {}).get('number') or '',
        FORMA_PAGTO=_forma_pagto(order),
        ENDERECO=endereco_txt,
        COMPLEMENTO=endereco.get('complement') or '',
        BAIRRO=endereco.get('neighborhood') or '',
        CEP=endereco.get('postalCode') or '',
        CIDADE=endereco.get('city') or '',
        ESTADO=endereco.get('state') or '',
        PRODUTOS=_num(total.get('subTotal')),
        DESCONTO=_num(total.get('benefits')),
        TAXA_ENTREGA=_num(total.get('deliveryFee')),
        CAIXINHA=_num(total.get('additionalFees')),
        TROCO=_troco(order),
        TOTAL=_num(total.get('orderAmount')),
        COMENTARIOS=comentarios,
    )

    itens = []

    for item in order.get('items') or []:
        nome = item.get('name') or ''
        preco = _num(item.get('unitPrice'))

        opcoes = item.get('options') or []
        if opcoes:
            nome = f"{nome} {', '.join(o.get('name') or '' for o in opcoes)}".strip()
            preco += sum(_num(o.get('unitPrice')) for o in opcoes)

        qtde = item.get('quantity') or 1
        total_item = _num(item.get('totalPrice')) or (qtde * preco)

        itens.append(
            ITEM_PEDIDO(
                CODIGO_IFOOD=item.get('externalCode') or '',
                DESCRICAO_PRODUTO=nome,
                QTDE=qtde,
                PRECO=preco,
                TOTAL=total_item,
            )
        )

    return pedido, itens


# -- impressão -------------------------------------------------------------

class printIFood:

    TEXTO_TAXA_EXTRA = 'Pode conter TAXA EXTRA'
    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_TURBO = 'TURBO'

    def __init__(self, order: dict, loja: str = ''):
        self.pedido, self.itemPedido = pedido_from_ifood(order)
        self.loja = loja

        self._nomeImpressora = None
        vias = 1
        self.impressaoDinheiro = 0
        self.impressaoData = 0

        if os.path.exists(CONFIG):
            with open(CONFIG, 'r', encoding='utf-8') as fi:
                rec = json.loads(fi.read())

            self._nomeImpressora = rec.get('NOME_IMPRESSORA') or None
            vias = rec.get('VIAS', vias)
            self.impressaoDinheiro = rec.get('IMPRESSAO_DINHEIRO', 0)
            self.impressaoData = rec.get('IMPRESSAO_DATA', 0)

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

        textContent = self.printIFood()

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in (self.TEXTO_TAXA_EXTRA, self.TEXTO_RETIRADA, self.TEXTO_TURBO)

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if '   IFOOD: ' in txt else scale_factor * font_scale,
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
        dc.StartDoc("IFoodPrint")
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

    def printIFood(self):
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        _endereco = f'ENDEREÇO: {self.pedido.ENDERECO} - {self.pedido.COMPLEMENTO}'
        lEndereco = self.spacesOnLimit(_endereco, 30)

        numero = str(self.pedido.NUMERO_PEDIDO_IFOOD)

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
            f'   IFOOD: {numero}',
        ]

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        _content.extend([
            self.linhaPontilhada(),
            'PEDIDO IFOOD:',
            f'{self.pedido.ID_PEDIDO_IFOOD}',
            f'CLIENTE: {self.pedido.NOME}',
            f'TELEFONE: {self.pedido.TELEFONE}',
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

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if float(self.pedido.CAIXINHA) > 0:
            _content.append(self.TEXTO_TAXA_EXTRA)

        if not self.pedido.ENDERECO.strip():
            _content.append(self.TEXTO_RETIRADA)

        if 'TURBO' in self.pedido.COMENTARIOS.upper():
            _content.append(self.TEXTO_TURBO)

        return _content
