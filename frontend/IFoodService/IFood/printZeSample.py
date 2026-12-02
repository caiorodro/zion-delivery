import json
import os
import re
import locale
import win32ui
import win32con
import win32print
from playsound import playsound

from utils.Zion_Qr import Zion_Qr
from PIL import Image, ImageWin

class ITEM_PEDIDO:
    def __init__(self, CODIGO_ZE, DESCRICAO_PRODUTO, QTDE, PRECO, TOTAL):
        self.CODIGO_ZE = CODIGO_ZE
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.PRECO = PRECO
        self.TOTAL = TOTAL

class PEDIDO:
    def __init__(self, NUMERO_PEDIDO_ZE, DATA_HORA, CPF, NOME, TELEFONE, FORMA_PAGTO, 
        ENDERECO, COMPLEMENTO, BAIRRO, CEP, CIDADE, ESTADO, PRODUTOS, DESCONTO, 
        TAXA_ENTREGA, CAIXINHA, TROCO, TOTAL, COMENTARIOS, TEMPO_ATENDIMENTO_ROBO,
        TEMPO_ENTREGA_PEDIDO, CHAVE_PEDIDO, IMPRESSAO):

        self.NUMERO_PEDIDO_ZE = NUMERO_PEDIDO_ZE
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
        self.TEMPO_ATENDIMENTO_ROBO = TEMPO_ATENDIMENTO_ROBO
        self.TEMPO_ENTREGA_PEDIDO = TEMPO_ENTREGA_PEDIDO
        self.CHAVE_PEDIDO = CHAVE_PEDIDO
        self.IMPRESSAO = IMPRESSAO

class RATEIO(object):

    def __init__(self, VALOR_2_PESSOAS, VALOR_3_PESSOAS, VALOR_4_PESSOAS, VALOR_5_PESSOAS, VALOR_6_PESSOAS):
        self.VALOR_2_PESSOAS = VALOR_2_PESSOAS
        self.VALOR_3_PESSOAS = VALOR_3_PESSOAS
        self.VALOR_4_PESSOAS = VALOR_4_PESSOAS
        self.VALOR_5_PESSOAS = VALOR_5_PESSOAS
        self.VALOR_6_PESSOAS = VALOR_6_PESSOAS

class zionPrint:

    TEXTO_TAXA_EXTRA = 'Pode conter TAXA EXTRA'
    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_TURBO = 'TURBO'

    def __init__(self):
        self._nomeImpressora = None
        _vias = 1
        self.impressaoDinheiro = 0
        self.impressaoData = 0
        self.textQrCode = ''
        self.resumo = 1

        if os.path.exists('impressaoRobo.json'):
            with open('impressaoRobo.json', 'r') as fi:
                rec = json.loads(
                    fi.read()
                )

                self._nomeImpressora = rec['NOME_IMPRESSORA']
                
                try:
                    _vias = rec['VIAS']
                except:
                    pass

                try:
                    self.impressaoDinheiro = rec['IMPRESSAO_DINHEIRO']
                except:
                    pass

                try:
                    self.impressaoData = rec['IMPRESSAO_DATA']
                except:
                    pass

                try:
                    self.resumo = rec['RESUMO']
                except:
                    pass

        self.paint_func = self.paint_prn
        self.paint_func_dc_arg = self._nomeImpressora

        json1 = None

        self._files = [
            os.path.normpath('c:/ZionPrint/pedido.json'), 
            os.path.normpath('c:/ZionPrint/itemPedido.json')
            ]

        if os.path.exists(self._files[0]) and os.path.exists(self._files[1]):

            with open(self._files[0], 'r') as fi:
                _json = json.loads(fi.read())
                json1 = self.dictToClass(_json, PEDIDO)
                fi.close()

            json2 = None

            with open(self._files[1], 'r') as fi:
                _json = json.loads(fi.read())
                json2 = self.dictToClass(_json, ITEM_PEDIDO)
                fi.close()

            self.pedido = json1
            self.itemPedido = json2
            i = 0

            while i < _vias:
                self.paint_func(
                    self.paint_func_dc_arg, 
                    paint_each_string=True
                    )
                i += 1

                if self.impressaoDinheiro == 1 and 'DINHEIRO' in self.pedido.FORMA_PAGTO.upper():
                    self.paint_func(
                        self.paint_func_dc_arg, 
                        paint_each_string=True
                        )

            try:
                playsound('sound.mp3')
            except:
                pass

    def paint_dc(self, dc, printer_dc, paint_each_string=True):
        scale_factor = 20

        x_y = 100, 150  # TopLeft from wnd's client area
        font_scale = 1
        y_direction_scale = 1
        y_ellipsis = 100

        if printer_dc:
            x_y = 100, 0  # TopLeft of the page. In order to move away from the point, X increases to positives, while Y to negatives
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

        textContent = self.printZe()

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in (self.TEXTO_TAXA_EXTRA, self.TEXTO_RETIRADA, self.TEXTO_TURBO)

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if '   ZE: ' in txt else scale_factor * font_scale,
                    "weight": 700 if _negrito else 400,
                })

                dc.SelectObject(font0)
                dc.TextOut(x_y[0], x_y[1] + idx * scale_factor * font_scale * y_direction_scale, txt)
        else:
            dc.TextOut(*x_y, textContent)

        pen = win32ui.CreatePen(0, 0, 0)
        dc.SelectObject(pen)
        dc.Ellipse((50, y_ellipsis, *x_y))

        if printer_dc and len(self.textQrCode) > 0:
            self._desenhaQrCode(dc, len(textContent), scale_factor, font_scale)

    def paint_wnd(self, wnd, paint_each_string=True):
        dc = wnd.GetWindowDC()
        self.paint_dc(dc, False, paint_each_string=paint_each_string)
        wnd.ReleaseDC(dc)

    def paint_prn(self, printer_name, paint_each_string=True):
        printer_name = printer_name or win32print.GetDefaultPrinter()
        
        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer_name)
        dc.SetMapMode(win32con.MM_TWIPS)
        dc.StartDoc("Win32print")
        dc.StartPage()
        self.paint_dc(dc, True, paint_each_string=paint_each_string)
        dc.EndPage()
        dc.EndDoc()

    def onlyNumbers(self, _str):
        digits = '0123456789'
        retorno = ''

        for i in range(0, len(_str)):
            if _str[i: i+1] in digits:
                retorno += _str[i: i+1]

        return retorno

    def currency(self, _number):
        try:
            if isinstance(_number, str):
                _number = float(_number)

            locale.setlocale(locale.LC_ALL, 'pt_BR')
            _number = locale.currency(_number, grouping=True)

            x = _number.split(' ')

            _sign = ''
            _value = ''

            for item in x:
                if len(self.onlyNumbers(item)) == 0:
                    _sign = item
                elif len(self.onlyNumbers(item)) > 0:
                    _value = item

            return ' '.join((_sign, _value))
        except:
            return str(_number).replace('.', ',')

    def spacesOnLimit(self, _str1, _width):
        l1 = _str1.split(' ')
        _linha = ""
        _linha1 = ""
        
        l2 = []

        for item in l1:
            _linha1 += item + " "

            if len(_linha1) > _width:
                l2.append(_linha.strip())
                _linha1 = item + " "
                _linha = ""

            _linha += item + " "

        l2.append(_linha.strip())

        return l2

    def printZe(self):

        _nomeLoja = ''

        if os.path.exists('loja.txt'):
            with open('loja.txt', 'r') as fi:
                _nomeLoja = fi.read()
                fi.close()

        _endereco =  f'ENDEREÇO: {self.pedido.ENDERECO} - {self.pedido.COMPLEMENTO}'

        lEndereco = self.spacesOnLimit(_endereco, 30)

        numeroZe = self.pedido.NUMERO_PEDIDO_ZE
        numeroZe = ' '.join((
            numeroZe[0:3],
            numeroZe[3:6],
            numeroZe[6:]
        ))

        _dataHora = self.pedido.DATA_HORA[
            0: 
            self.pedido.DATA_HORA.rfind(' ')
            ] if self.impressaoData == 1 else self.pedido.DATA_HORA

        _content = [
            '',
            '',
            '',
            'ENTREGA:',
            f'DELIVERY {_dataHora}',
            '',
            f'   ZE: {numeroZe}'
        ]

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        _content.extend([
            self.linhaPontilhada(),
            f'CLIENTE: {self.pedido.NOME}',
        ])

        _content.extend(
            lEndereco
        )

        _comentarios =  f'COMENTÁRIOS: {self.pedido.COMENTARIOS}'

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

        _content.extend(
            lComentarios
        )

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

                _content.append(
                    ''.join((
                        _qtde,
                        _produto,
                        _preco
                    ))
                )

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

        _chavePedido = ''

        try:
            _chavePedido = self.pedido.CHAVE_PEDIDO
        except:
            pass

        _space = 19

        _content.extend(
            [
                'SUB TOTAL:'.ljust(_space, ' ') + _subTotal,
                'TAXA DE ENTREGA:'.ljust(_space, ' ') + _taxaEntrega,
                'DESCONTO:'.ljust(_space, ' ') + _desconto,
                'ADICIONAL:'.ljust(_space, ' ') + _adicional,
                'TOTAL A PAGAR:'.ljust(_space, ' ') + _total,
            ])
        
        if 'DINHEIRO' in _pagto.upper():
            _content.extend(
                [
                'TROCO:'.ljust(_space, ' ') + _troco,
                'TROCO PARA:'.ljust(_space, ' ') + self.currency(self.pedido.TROCO).rjust(10, ' '),
                ]
            )

        _content.extend(
            [self.linhaPontilhada(), '']
        )

        if self.resumo == 1:

            _totalx = float(self.pedido.TOTAL)

            rateio = RATEIO(
                    round(_totalx / 2, 2),
                    round(_totalx / 3, 2),
                    round(_totalx / 4, 2),
                    round(_totalx / 5, 2),
                    round(_totalx / 6, 2)
                    )

            _content.append(
                "     2 Pessoas:" + self.currency(rateio.VALOR_2_PESSOAS)
            )
            _content.append(
                "     3 Pessoas:" + self.currency(rateio.VALOR_3_PESSOAS)
            )
            _content.append(
                "     4 Pessoas:" + self.currency(rateio.VALOR_4_PESSOAS)
            )
            _content.append(
                "     5 Pessoas:" + self.currency(rateio.VALOR_5_PESSOAS)
            )
            _content.append(
                "     6 Pessoas:" + self.currency(rateio.VALOR_6_PESSOAS)
            )

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if float(self.pedido.CAIXINHA) > 0:
            _content.append(self.TEXTO_TAXA_EXTRA)

        if not self.pedido.ENDERECO.strip():
            _content.append(self.TEXTO_RETIRADA)

        if 'TURBO' in self.pedido.COMENTARIOS.upper():
            _content.append(self.TEXTO_TURBO)

        self.textQrCode = self.extraiChaveQrCode()
        self.textQrCode = self.textQrCode.replace(' ', '')

        return _content

    def extraiChaveQrCode(self):
        """Extrai o conteudo do QR Code a partir de 'CHAVE_PEDIDO' ou, quando
        vazio, do trecho 'CHAVE: ...' embutido em COMENTARIOS (com ou sem
        colchetes, ex: ', CHAVE: SNT SOU RMV 5' ou ', CHAVE: [WRF 253 854]')."""

        match = re.search(r'CHAVE:\s*\[?([^\],]+)\]?', self.pedido.COMENTARIOS or '')

        return match.group(1).strip() if match else ''

    def _desenhaQrCode(self, dc, numLinhasTexto, scale_factor, font_scale):
        """Desenha o QR Code logo abaixo do texto, na mesma página/documento de impressão."""

        LOGPIXELSX = 88
        LOGPIXELSY = 90
        HORZRES = 8

        # Lado do QR Code impresso, em polegadas (~3 cm). O tamanho da
        # página física (PHYSICALWIDTH/PHYSICALHEIGHT) não serve de
        # referência aqui: em impressoras de bobina contínua a altura da
        # página não guarda proporção com a largura do papel, e usá-la
        # distorce a imagem.
        TAMANHO_QRCODE_POLEGADAS = 1.2

        qr = Zion_Qr()
        file_name = qr.createQrCode(self.textQrCode)

        bmp = Image.open(file_name)

        if bmp.size[0] < bmp.size[1]:
            bmp = bmp.rotate(90)

        dpiX = dc.GetDeviceCaps(LOGPIXELSX)
        dpiY = dc.GetDeviceCaps(LOGPIXELSY)

        printer_size = (
            int(TAMANHO_QRCODE_POLEGADAS * dpiX),
            int(TAMANHO_QRCODE_POLEGADAS * dpiY)
        )

        # Converte a altura ocupada pelo texto (em twips) para pixels de
        # dispositivo, já que o QR é desenhado com MM_TEXT, mas o texto foi
        # escrito com MM_TWIPS.
        pixelsPorLinha = (scale_factor * font_scale / 1440) * dpiY
        margemTopo = int(numLinhasTexto * pixelsPorLinha) + 20

        margemEsquerda = int((dc.GetDeviceCaps(HORZRES) - printer_size[0]) / 2)

        dc.SetMapMode(win32con.MM_TEXT)

        dib = ImageWin.Dib(bmp)
        dib.draw(
            dc.GetHandleOutput(),
            (margemEsquerda, margemTopo, margemEsquerda + printer_size[0], margemTopo + printer_size[1])
        )

    def linhaPontilhada(self):
        return '-' * 30

    def dictToClass(self, _dict, _object):
        retorno = json.loads(str(_dict).replace("'", '"'), object_hook=lambda x: _object(**x))

        return retorno

    def __del__(self):
        pass
