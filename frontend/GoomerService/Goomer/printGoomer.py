"""Impressão do cupom de um pedido da Goomer, disparada assim que o robô
detecta um pedido novo no polling.

Mesmo cupom térmico via win32print do IFoodService/IFood/printIFood.py,
trocando 'IFOOD:' por 'GOOMER:' e alimentado com os dados do Order cru da
Goomer (os mesmos campos que o backend lê em Goomer/views/integracao.py
parseGoomer). Sem QR Code.

Config em cfg/impressaoRobo.json:
    NOME_IMPRESSORA   -> nome da impressora ("" = padrão do Windows)
    VIAS              -> número de cópias
    IMPRESSAO_DINHEIRO-> 1 = tira uma via extra quando o pagamento é dinheiro
    IMPRESSAO_DATA    -> 1 = imprime só a data (sem a hora)
"""

import json
import locale
import os
import re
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
    def __init__(self, CODIGO_GOOMER, DESCRICAO_PRODUTO, QTDE, PRECO, TOTAL, OBS, EXTRA=False):
        self.EXTRA = EXTRA   # adicional do item anterior (fica no mesmo bloco)
        self.CODIGO_GOOMER = CODIGO_GOOMER
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.PRECO = PRECO
        self.TOTAL = TOTAL
        self.OBS = OBS


class PEDIDO:
    def __init__(self, NUMERO_PEDIDO_GOOMER, DATA_HORA, DATA_HORA_AGENDA, CPF, NOME, TELEFONE,
                 PAGAMENTOS, ENDERECO, COMPLEMENTO, BAIRRO, CIDADE,
                 PRODUTOS, DESCONTO, TAXA_ENTREGA, TROCO, TOTAL,
                 COMENTARIOS, RETIRADA):
        self.NUMERO_PEDIDO_GOOMER = NUMERO_PEDIDO_GOOMER
        self.DATA_HORA = DATA_HORA                # datetime
        self.DATA_HORA_AGENDA = DATA_HORA_AGENDA  # datetime ou None
        self.CPF = CPF
        self.NOME = NOME
        self.TELEFONE = TELEFONE
        self.PAGAMENTOS = PAGAMENTOS      # [(forma, valor)]
        self.ENDERECO = ENDERECO
        self.COMPLEMENTO = COMPLEMENTO
        self.BAIRRO = BAIRRO
        self.CIDADE = CIDADE
        self.PRODUTOS = PRODUTOS
        self.DESCONTO = DESCONTO
        self.TAXA_ENTREGA = TAXA_ENTREGA
        self.TROCO = TROCO
        self.TOTAL = TOTAL
        self.COMENTARIOS = COMENTARIOS
        self.RETIRADA = RETIRADA


# -- mapeamento Order cru da Goomer -> PEDIDO / ITEM_PEDIDO -----------------

def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _forma_pagto(p: dict) -> str:
    forma = (p.get('type') or p.get('method') or '').upper()

    if forma in ('CASH', 'MONEY', 'DINHEIRO'):
        return 'DINHEIRO'

    return forma or 'ONLINE'


def _data_hora_agenda(order: dict):
    """Horário do agendamento (datetime local, sem fuso) ou None quando o
    pedido não é agendado."""
    agendado = order.get('scheduledDateTime')

    if not (order.get('scheduled') and agendado):
        return None

    try:
        dt = datetime.fromisoformat(agendado.replace('Z', '+00:00'))
    except (TypeError, ValueError, AttributeError):
        return None

    # Com fuso (ex.: 'Z') converte pro horário local da loja.
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def pedido_from_goomer(order: dict):
    """Devolve (PEDIDO, [ITEM_PEDIDO]) a partir do JSON cru do pedido Goomer."""
    cliente = order.get('customer') or {}
    endereco = order.get('address') or {}

    if endereco:
        rua = endereco.get('street') or ''
        numero = endereco.get('streetNumber')
        endereco_txt = f'{rua}, {numero}' if numero else rua
        comentarios = endereco.get('reference') or ''
    else:
        endereco_txt = ''          # dispara 'PEDIDO DE RETIRADA' no cupom
        comentarios = ''

    retirada = not endereco or (order.get('deliveryWay') or 'delivery') != 'delivery'

    pagamentos = [
        (_forma_pagto(p), _num(p.get('value')))
        for p in (order.get('payments') or [])
    ] or [('ONLINE', _num(order.get('total')))]

    pedido = PEDIDO(
        NUMERO_PEDIDO_GOOMER=str(order.get('orderNumber') or order.get('id') or ''),
        DATA_HORA=datetime.now(),
        DATA_HORA_AGENDA=_data_hora_agenda(order),
        CPF=order.get('cpfFiscal') or 'ISENTO',
        NOME=cliente.get('name') or '',
        TELEFONE=cliente.get('phone') or '',
        PAGAMENTOS=pagamentos,
        ENDERECO=endereco_txt,
        COMPLEMENTO=endereco.get('complement') or '',
        BAIRRO=endereco.get('neighborhood') or '',
        CIDADE=endereco.get('city') or '',
        PRODUTOS=_num(order.get('subtotal')),
        DESCONTO=_num(order.get('discount')),
        TAXA_ENTREGA=_num(order.get('deliveryFee')),
        TROCO=_num(order.get('paymentChange')),
        TOTAL=_num(order.get('total')),
        COMENTARIOS=comentarios,
        RETIRADA=retirada,
    )

    itens = []

    for item in order.get('products') or []:
        qtde = int(_num(item.get('quantity'), 1))
        preco = _num(item.get('price'))
        obs = ', '.join(item.get('observations') or [])

        itens.append(
            ITEM_PEDIDO(
                CODIGO_GOOMER=item.get('code') or '',
                DESCRICAO_PRODUTO=item.get('name') or '',
                QTDE=qtde,
                PRECO=preco,
                TOTAL=qtde * preco,
                OBS=obs,
            )
        )

        # Extras saem logo abaixo do item, com '+' na frente.
        for extra in item.get('extras') or []:
            qtdeExtra = int(_num(extra.get('quantity'), 1))
            precoExtra = _num(extra.get('price'))

            itens.append(
                ITEM_PEDIDO(
                    CODIGO_GOOMER=extra.get('code') or '',
                    DESCRICAO_PRODUTO=f"+ {extra.get('name') or ''}",
                    QTDE=qtdeExtra,
                    PRECO=precoExtra,
                    TOTAL=qtdeExtra * precoExtra,
                    OBS='',
                    EXTRA=True,
                )
            )

    return pedido, itens


# -- impressão -------------------------------------------------------------

class printGoomer:

    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_AGENDADO = 'AGENDADO PARA'

    def __init__(self, order: dict, loja: str = ''):
        self.pedido, self.itemPedido = pedido_from_goomer(order)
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

        ehDinheiro = any('DINHEIRO' in forma for forma, _ in self.pedido.PAGAMENTOS)

        i = 0
        while i < vias:
            self.paint_prn(self._nomeImpressora, paint_each_string=True)
            i += 1

            if self.impressaoDinheiro == 1 and ehDinheiro:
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

        textContent = self.printGoomer()

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in (self.TEXTO_RETIRADA, self.TEXTO_AGENDADO) or (
                    idx > 0 and textContent[idx - 1] == self.TEXTO_AGENDADO   # data do agendamento
                )

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if '   GOOMER: ' in txt else scale_factor * font_scale,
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
        dc.StartDoc("GoomerPrint")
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

    def separaObservacoes(self, obs: str) -> list:
        """Quebra OBS_ITEM por vírgula, uma observação por posição.

        Cada sabor da Goomer vem como "[2x ]Nome: descrição" -- a descrição
        pode ter vírgula ("brócolis fresco, queijo e bacon"), então um
        pedaço sem ':' e sem quantidade na frente é continuação da
        observação anterior, não uma nova.
        Sem quantidade na frente ("2x ...") é 1 unidade: ganha "1x"."""
        temQtde = lambda s: re.match(r'^\d+\s*x\b', s, re.IGNORECASE) is not None
        partes = []

        for pedaco in (p.strip() for p in obs.split(',')):
            if not pedaco:
                continue

            if partes and ':' not in pedaco and not temQtde(pedaco):
                partes[-1] = f'{partes[-1]}, {pedaco}'
            else:
                partes.append(pedaco)

        return [p if temQtde(p) else f'1x {p}' for p in partes]

    def linhaPontilhada(self):
        return '-' * 30

    def printGoomer(self):
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        _dataHora = self.pedido.DATA_HORA.strftime(
            '%d/%m/%Y' if self.impressaoData == 1 else '%d/%m/%Y %H:%M'
        )

        _content = [
            '',
            '',
            '',
            'RETIRADA:' if self.pedido.RETIRADA else 'ENTREGA:',
            f'DELIVERY {_dataHora}',
            '',
            f'   GOOMER: {self.pedido.NUMERO_PEDIDO_GOOMER}',
        ]

        # Pedido agendado pra depois de agora: destaca logo abaixo do número.
        agenda = self.pedido.DATA_HORA_AGENDA

        if agenda is not None and agenda > self.pedido.DATA_HORA:
            _content.extend([
                self.TEXTO_AGENDADO,
                agenda.strftime('%d/%m/%Y %H:%M'),
            ])

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        _content.extend([
            self.linhaPontilhada(),
            f'CLIENTE: {self.pedido.NOME}',
            f'TELEFONE: {self.pedido.TELEFONE}',
        ])

        if self.pedido.CPF and self.pedido.CPF != 'ISENTO':
            _content.append(f'CPF: {self.pedido.CPF}')

        if self.pedido.ENDERECO.strip():
            _endereco = f'ENDEREÇO: {self.pedido.ENDERECO}'
            if self.pedido.COMPLEMENTO:
                _endereco = f'{_endereco} - {self.pedido.COMPLEMENTO}'

            _content.extend(self.spacesOnLimit(_endereco, 30))
            _content.extend([
                f'BAIRRO: {self.pedido.BAIRRO}',
                f'CIDADE: {self.pedido.CIDADE}',
            ])

        _content.append(self.linhaPontilhada())

        for forma, valor in self.pedido.PAGAMENTOS:
            _content.append(f'{forma[0:18]}: {self.currency(valor)}')

        _content.append(self.linhaPontilhada())

        if self.pedido.COMENTARIOS:
            _content.extend(self.spacesOnLimit(f'COMENTÁRIOS: {self.pedido.COMENTARIOS}', 30))
            _content.append(self.linhaPontilhada())

        # Linha do item = QTDE(4) + DESCRICAO(15) + PRECO(8) = 27 colunas --
        # mais que isso a 2ª casa decimal do preço cai fora do papel.
        widthProduto = 15
        widthObs = 28

        for idx, item in enumerate(self.itemPedido):
            # Linha pontilhada separando cada produto (com seus extras e
            # observação) do próximo.
            if idx > 0 and not item.EXTRA:
                _content.append(self.linhaPontilhada())

            _qtde = str(item.QTDE).rjust(2, ' ') + '  '
            _preco = f'{item.TOTAL:.2f}'.replace('.', ',').rjust(8, ' ')

            # Quebra a descrição crua (sem o ljust) -- senão o padding vira
            # uma linha em branco extra depois de cada item.
            lProduto = [l for l in self.spacesOnLimit(item.DESCRICAO_PRODUTO.strip(), widthProduto) if l] or ['']

            for i, item1 in enumerate(lProduto):
                _produto = item1.ljust(widthProduto, ' ')

                if i > 0:
                    _qtde = ' ' * 4
                    _preco = ' ' * 8

                _content.append(''.join((_qtde, _produto, _preco)))

            if item.OBS:
                # Uma observação por bloco (split por vírgula), cada uma
                # precedida de linha pontilhada; a que não couber em
                # widthObs quebra nas linhas seguintes. A pontilhada depois
                # da última já é a separação do próximo item.
                for parte in self.separaObservacoes(item.OBS):
                    if parte:
                        _content.append(self.linhaPontilhada())
                        _content.extend(l for l in self.spacesOnLimit(parte, widthObs) if l)

        _content.append(self.linhaPontilhada())

        _space = 19

        _content.extend([
            'SUB TOTAL:'.ljust(_space, ' ') + self.currency(self.pedido.PRODUTOS).rjust(10, ' '),
            'TAXA DE ENTREGA:'.ljust(_space, ' ') + self.currency(self.pedido.TAXA_ENTREGA).rjust(10, ' '),
            'DESCONTO:'.ljust(_space, ' ') + self.currency(self.pedido.DESCONTO).rjust(10, ' '),
            'TOTAL A PAGAR:'.ljust(_space, ' ') + self.currency(self.pedido.TOTAL).rjust(10, ' '),
        ])

        # paymentChange vai cru, igual o backend grava em tb_pedido.TROCO e
        # o botImpressao imprime (sem recalcular "troco para - total").
        if float(self.pedido.TROCO) > 0:
            _content.append('TROCO:'.ljust(_space, ' ') + self.currency(self.pedido.TROCO).rjust(10, ' '))

        _content.extend([self.linhaPontilhada(), ''])

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if self.pedido.RETIRADA:
            _content.append(self.TEXTO_RETIRADA)


        return _content
