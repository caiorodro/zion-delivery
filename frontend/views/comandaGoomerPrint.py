"""Impressão manual (appLite) do cupom de um pedido da Goomer.

Mesmo layout do cupom que o robô imprime sozinho ao integrar
(GoomerService/Goomer/printGoomer.py) -- item com linha pontilhada entre
um e outro, observações quebradas uma por bloco com "1x" quando não têm
quantidade, "AGENDADO PARA" quando o pedido é agendado. A diferença é a
fonte dos dados: aqui vem do JSON de comandaParaImprimir (GET
getComandaPedido no backend), não do Order cru da Goomer.

Impressora e número de vias vêm de quem chama (igual views/comandaPrint).
"""

import locale
import os
import re
from datetime import datetime

import win32con
import win32print
import win32ui

TEXTO_RETIRADA_BACKEND = 'PEDIDO PARA RETIRADA NO LOCAL'   # Goomer/views/integracao.py


class ITEM_PEDIDO:
    def __init__(self, DESCRICAO_PRODUTO, QTDE, TOTAL, OBS):
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.TOTAL = TOTAL
        self.OBS = OBS


class PEDIDO:
    def __init__(self, NUMERO_PEDIDO_GOOMER, DATA_HORA, DATA_HORA_AGENDA, CPF, NOME, TELEFONE,
                 PAGAMENTOS, ENDERECO, BAIRRO, CIDADE, PRODUTOS, DESCONTO, TAXA_ENTREGA,
                 TROCO, TOTAL, COMENTARIOS, RETIRADA):
        self.NUMERO_PEDIDO_GOOMER = NUMERO_PEDIDO_GOOMER
        self.DATA_HORA = DATA_HORA                # datetime ou None
        self.DATA_HORA_AGENDA = DATA_HORA_AGENDA  # datetime ou None
        self.CPF = CPF
        self.NOME = NOME
        self.TELEFONE = TELEFONE
        self.PAGAMENTOS = PAGAMENTOS              # [(forma, valor)]
        self.ENDERECO = ENDERECO
        self.BAIRRO = BAIRRO
        self.CIDADE = CIDADE
        self.PRODUTOS = PRODUTOS
        self.DESCONTO = DESCONTO
        self.TAXA_ENTREGA = TAXA_ENTREGA
        self.TROCO = TROCO
        self.TOTAL = TOTAL
        self.COMENTARIOS = COMENTARIOS
        self.RETIRADA = RETIRADA


# -- mapeamento comandaParaImprimir (backend) -> PEDIDO / ITEM_PEDIDO ------

def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _data(v):
    try:
        return datetime.strptime(v, '%d/%m/%Y %H:%M')
    except (TypeError, ValueError):
        return None


def _forma_pagto(forma: str) -> str:
    forma = (forma or '').upper()

    if forma in ('CASH', 'MONEY', 'DINHEIRO'):
        return 'DINHEIRO'

    return forma or 'ONLINE'


def pedido_from_comanda(comanda: dict):
    comentarios = (comanda.get('INFO_ADICIONAL') or '').strip()

    # TIPO_PEDIDO_IFOOD = 1 é retirada (Goomer grava assim). Backend sem o
    # campo novo: cai no texto que o parseGoomer grava no comentário.
    retirada = int(comanda.get('TIPO_PEDIDO_IFOOD') or 0) == 1 or comentarios == TEXTO_RETIRADA_BACKEND

    if comentarios == TEXTO_RETIRADA_BACKEND:
        comentarios = ''   # já sai "PEDIDO DE RETIRADA" em negrito no fim

    pagamentos = [
        (_forma_pagto(p.get('FORMA_PAGTO')), _num(p.get('VALOR_PAGO')))
        for p in (comanda.get('PAGAMENTOS') or [])
    ] or [('ONLINE', _num(comanda.get('TOTAL_PEDIDO')))]

    pedido = PEDIDO(
        NUMERO_PEDIDO_GOOMER=str(comanda.get('ORDER_NUMBER_GOOMER') or comanda.get('NUMERO_PEDIDO') or ''),
        DATA_HORA=_data(comanda.get('DATA_HORA')),
        DATA_HORA_AGENDA=_data(comanda.get('DATA_HORA_AGENDA')),
        CPF=comanda.get('CPF') or 'ISENTO',
        NOME=comanda.get('NOME_CLIENTE') or '',
        TELEFONE=comanda.get('TELEFONE_CLIENTE') or '',
        PAGAMENTOS=pagamentos,
        # Retirada: o backend grava o endereço da própria loja -- não imprime.
        ENDERECO='' if retirada else (comanda.get('ENDERECO_CLIENTE') or ''),
        BAIRRO=comanda.get('BAIRRO_CLIENTE') or '',
        CIDADE=comanda.get('CIDADE_CLIENTE') or '',
        PRODUTOS=_num(comanda.get('TOTAL_PRODUTOS')),
        DESCONTO=_num(comanda.get('DESCONTO')),
        TAXA_ENTREGA=_num(comanda.get('TAXA_ENTREGA')),
        TROCO=_num(comanda.get('TROCO')),
        TOTAL=_num(comanda.get('TOTAL_PEDIDO')),
        COMENTARIOS=comentarios,
        RETIRADA=retirada,
    )

    itens = [
        ITEM_PEDIDO(
            DESCRICAO_PRODUTO=item.get('DESCRICAO_PRODUTO') or '',
            QTDE=int(_num(item.get('QTDE'), 1)),
            TOTAL=_num(item.get('VALOR_TOTAL')),
            OBS=item.get('OBS_ITEM') or '',
        )
        for item in (comanda.get('ITEMS') or [])
    ]

    return pedido, itens


# -- impressão -------------------------------------------------------------

class printComandaGoomer:

    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_AGENDADO = 'AGENDADO PARA'

    def __init__(self, comanda: dict, impressora: str, vias: int = 1, loja: str = ''):
        self.pedido, self.itemPedido = pedido_from_comanda(comanda)
        self.loja = loja
        self._nomeImpressora = impressora or None
        self.vias = vias
        self.impressaoData = 0

    def imprime(self):
        for _ in range(self.vias):
            self.paint_prn(self._nomeImpressora, paint_each_string=True)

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

        textContent = self.printComanda()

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

    def printComanda(self):
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        dataHora = self.pedido.DATA_HORA
        _dataHora = dataHora.strftime(
            '%d/%m/%Y' if self.impressaoData == 1 else '%d/%m/%Y %H:%M'
        ) if dataHora else ''

        _content = [
            '',
            '',
            '',
            'RETIRADA:' if self.pedido.RETIRADA else 'ENTREGA:',
            f'DELIVERY {_dataHora}',
            '',
            f'   GOOMER: {self.pedido.NUMERO_PEDIDO_GOOMER}',
        ]

        # Agendado pra depois da chegada do pedido: destaca abaixo do número.
        agenda = self.pedido.DATA_HORA_AGENDA

        if agenda is not None and dataHora is not None and agenda > dataHora:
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
            _content.extend(self.spacesOnLimit(f'ENDEREÇO: {self.pedido.ENDERECO}', 30))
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
            if idx > 0:
                _content.append(self.linhaPontilhada())

            _qtde = str(item.QTDE).rjust(2, ' ') + '  '
            _preco = f'{item.TOTAL:.2f}'.replace('.', ',').rjust(8, ' ')

            lProduto = [l for l in self.spacesOnLimit(item.DESCRICAO_PRODUTO.strip(), widthProduto) if l] or ['']

            for i, item1 in enumerate(lProduto):
                _produto = item1.ljust(widthProduto, ' ')

                if i > 0:
                    _qtde = ' ' * 4
                    _preco = ' ' * 8

                _content.append(''.join((_qtde, _produto, _preco)))

            # Uma observação por bloco, cada uma precedida de pontilhada; a
            # pontilhada depois da última já é a separação do próximo item.
            if item.OBS:
                for parte in self.separaObservacoes(item.OBS):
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

        if float(self.pedido.TROCO) > 0:
            _content.append('TROCO:'.ljust(_space, ' ') + self.currency(self.pedido.TROCO).rjust(10, ' '))

        _content.extend([self.linhaPontilhada(), ''])

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if self.pedido.RETIRADA:
            _content.append(self.TEXTO_RETIRADA)

        return _content
