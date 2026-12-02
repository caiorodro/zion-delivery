"""Impressão do cupom de um pedido (Zé Delivery ou iFood), disparada
quando o botImpressao encontra um registro pendente em tb_fila_comanda
(via GET listFilaComandaZe -- o nome do endpoint ficou do Zé, mas hoje
filtra por várias origens, ver views/filaComanda.py no backend).

Layout base é cópia fiel de C:\\Projetos\\robo_zeDelivery\\printZe.py
(linhas em negrito, QR Code extraído de "CHAVE: ..." no comentário do
pedido -- só existe pro Zé, não pro iFood). Pedido do iFood usa um
cabeçalho próprio ("IFOOD: <displayId>") e duas linhas a mais
(PEDIDO IFOOD: <id completo> / TELEFONE), sem número em grupos de 3 e
sem QR Code (mesmo cupom que IFoodService/IFood/printIFood.py já
imprime localmente -- aqui é impressão adicional, intencional, em
paralelo, não substitui aquela).

Porte pro frontend do Zion Delivery: impressora e número de vias vêm de
quem chama; sem leitura de cfg/impressaoRobo.json nem som.
"""

import locale
import os
import re

from datetime import datetime, timedelta

import win32con
import win32print
import win32ui

from PIL import ImageWin, Image

from views.zionQr import Zion_Qr


class ITEM_PEDIDO:
    def __init__(self, DESCRICAO_PRODUTO, QTDE, PRECO, TOTAL):
        self.DESCRICAO_PRODUTO = DESCRICAO_PRODUTO
        self.QTDE = QTDE
        self.PRECO = PRECO
        self.TOTAL = TOTAL


class PEDIDO:
    def __init__(self, ORIGEM, NUMERO_PEDIDO, NUMERO_PEDIDO_ZE, NUMERO_PEDIDO_DELIVERY, NUMERO_PEDIDO_IFOOD, ID_PEDIDO_IFOOD,
                 DATA_HORA, NOME, TELEFONE, FORMA_PAGTO, PAGAMENTOS,
                 ENDERECO, BAIRRO, CIDADE, PRODUTOS, DESCONTO, TAXA_ENTREGA,
                 CAIXINHA, TROCO, TOTAL, COMENTARIOS):
        self.ORIGEM = ORIGEM
        self.NUMERO_PEDIDO = NUMERO_PEDIDO
        self.NUMERO_PEDIDO_ZE = NUMERO_PEDIDO_ZE
        self.NUMERO_PEDIDO_DELIVERY = NUMERO_PEDIDO_DELIVERY
        self.NUMERO_PEDIDO_IFOOD = NUMERO_PEDIDO_IFOOD
        self.ID_PEDIDO_IFOOD = ID_PEDIDO_IFOOD
        self.DATA_HORA = DATA_HORA
        self.NOME = NOME
        self.TELEFONE = TELEFONE
        self.FORMA_PAGTO = FORMA_PAGTO
        # Lista crua de {'FORMA_PAGTO', 'VALOR_PAGO'} de tb_pedido_pagamento
        # -- pedidos com mais de uma forma (ex.: parte dinheiro, parte
        # cartão) precisam sair com uma linha por forma, não só a primeira.
        self.PAGAMENTOS = PAGAMENTOS
        self.ENDERECO = ENDERECO
        self.BAIRRO = BAIRRO
        self.CIDADE = CIDADE
        self.PRODUTOS = PRODUTOS
        self.DESCONTO = DESCONTO
        self.TAXA_ENTREGA = TAXA_ENTREGA
        self.CAIXINHA = CAIXINHA
        self.TROCO = TROCO
        self.TOTAL = TOTAL
        self.COMENTARIOS = COMENTARIOS


# -- mapeamento comandaParaImprimir (backend) -> PEDIDO / ITEM_PEDIDO ------

def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def pedido_from_comanda(comanda: dict):
    """Devolve (PEDIDO, [ITEM_PEDIDO]) a partir do JSON de
    comandaParaImprimir devolvido por GET listFilaComandaZe."""
    pagamentos = comanda.get('PAGAMENTOS') or []
    formaPagto = pagamentos[0].get('FORMA_PAGTO') if pagamentos else 'ONLINE'

    pedido = PEDIDO(
        ORIGEM=comanda.get('ORIGEM') or '',
        NUMERO_PEDIDO=str(comanda.get('NUMERO_PEDIDO') or ''),
        NUMERO_PEDIDO_ZE=str(comanda.get('NUMERO_PEDIDO_ZE_DELIVERY') or ''),
        NUMERO_PEDIDO_DELIVERY=comanda.get('NUMERO_PEDIDO_DELIVERY') or '',
        NUMERO_PEDIDO_IFOOD=comanda.get('NUMERO_PEDIDO_IFOOD') or '',
        ID_PEDIDO_IFOOD=comanda.get('ID_PEDIDO_IFOOD') or '',
        DATA_HORA=comanda.get('DATA_HORA') or '',
        NOME=comanda.get('NOME_CLIENTE') or '',
        TELEFONE=comanda.get('TELEFONE_CLIENTE') or '',
        FORMA_PAGTO=formaPagto,
        PAGAMENTOS=pagamentos,
        ENDERECO=comanda.get('ENDERECO_CLIENTE') or '',
        BAIRRO=comanda.get('BAIRRO_CLIENTE') or '',
        CIDADE=comanda.get('CIDADE_CLIENTE') or '',
        PRODUTOS=_num(comanda.get('TOTAL_PRODUTOS')),
        DESCONTO=_num(comanda.get('DESCONTO')),
        TAXA_ENTREGA=_num(comanda.get('TAXA_ENTREGA')),
        CAIXINHA=_num(comanda.get('ADICIONAL')),
        TROCO=_num(comanda.get('TROCO')),
        TOTAL=_num(comanda.get('TOTAL_PEDIDO')),
        COMENTARIOS=comanda.get('INFO_ADICIONAL') or '',
    )

    itens = []

    for item in comanda.get('ITEMS') or []:
        nome = item.get('DESCRICAO_PRODUTO') or ''
        obs = item.get('OBS_ITEM')

        if obs:
            nome = f'{nome} {obs}'.strip()

        itens.append(
            ITEM_PEDIDO(
                DESCRICAO_PRODUTO=nome,
                QTDE=item.get('QTDE') or 0,
                PRECO=_num(item.get('PRECO_UNITARIO')),
                TOTAL=_num(item.get('VALOR_TOTAL')),
            )
        )

    return pedido, itens


# -- impressão -------------------------------------------------------------

class printComanda:

    TEXTO_TAXA_EXTRA = 'Pode conter TAXA EXTRA'
    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_TURBO = 'TURBO'

    def __init__(self, comanda: dict, impressora: str, vias: int = 1, loja: str = ''):
        self.pedido, self.itemPedido = pedido_from_comanda(comanda)
        self.loja = loja
        self.textQrCode = ''
        self._linhasNegrito = []

        self._nomeImpressora = impressora or None
        self.vias = vias
        self.impressaoDinheiro = 0
        self.impressaoData = 0

    def imprime(self):
        i = 0
        while i < self.vias:
            self.paint_prn(self._nomeImpressora, paint_each_string=True)
            i += 1

            pagoEmDinheiro = any(
                'DINHEIRO' in str(item.get('FORMA_PAGTO') or '').upper()
                for item in (self.pedido.PAGAMENTOS or [{'FORMA_PAGTO': self.pedido.FORMA_PAGTO}])
            )

            if self.impressaoDinheiro == 1 and pagoEmDinheiro:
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
                _negrito = (
                    txt in (self.TEXTO_TAXA_EXTRA, self.TEXTO_RETIRADA, self.TEXTO_TURBO)
                    or txt in self._linhasNegrito
                )

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if ('   ZE: ' in txt or '   IFOOD: ' in txt or '   Anota ai: ' in txt) else scale_factor * font_scale,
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

    def paint_prn(self, printer_name, paint_each_string=True):
        printer_name = printer_name or win32print.GetDefaultPrinter()

        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer_name)
        dc.SetMapMode(win32con.MM_TWIPS)
        dc.StartDoc("ComandaZePrint")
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

    def printComanda(self):
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        _endereco = f'ENDEREÇO: {self.pedido.ENDERECO}'
        lEndereco = self.spacesOnLimit(_endereco, 30)

        _ehIFood = self.pedido.ORIGEM == 'IFood'
        _ehAnotaAi = self.pedido.ORIGEM == 'AnotaAi'

        _dataHora = self.pedido.DATA_HORA[
            0:self.pedido.DATA_HORA.rfind(' ')
        ] if self.impressaoData == 1 else self.pedido.DATA_HORA

        try:
            _limite = (
                datetime.strptime(self.pedido.DATA_HORA, '%d/%m/%Y %H:%M')
                + timedelta(minutes=8)
            ).strftime('%H:%M')
        except (TypeError, ValueError):
            _limite = ''

        if _ehIFood:
            # iFood não tem número "em grupos de 3" nem QR Code (isso é
            # específico do cupom do Zé Delivery) -- usa o displayId como
            # está e mostra o id completo do pedido junto.
            _content = [
                '',
                '',
                '',
                'ENTREGA:',
                f'DELIVERY {_dataHora}',
                f'LIMITE: {_limite}',
                '',
                f'   IFOOD: {self.pedido.NUMERO_PEDIDO_IFOOD}',
            ]
        elif _ehAnotaAi:
            # AnotaAi usa shortReference (não é numérico puro) -- sem
            # agrupamento em 3 dígitos, nem QR Code (isso é do Zé Delivery).
            _content = [
                '',
                '',
                '',
                'ENTREGA:',
                f'DELIVERY {_dataHora}',
                f'LIMITE: {_limite}',
                '',
                f'   Anota ai: {self.pedido.NUMERO_PEDIDO_DELIVERY}',
            ]
        elif self.pedido.ORIGEM == 'Zé Delivery':
            numeroPedido = self.pedido.NUMERO_PEDIDO_ZE
            numeroPedido = ' '.join((
                numeroPedido[0:3],
                numeroPedido[3:6],
                numeroPedido[6:]
            ))

            _content = [
                '',
                '',
                '',
                'ENTREGA:',
                f'DELIVERY {_dataHora}',
                f'LIMITE: {_limite}',
                '',
                f'   ZE: {numeroPedido}',
            ]
        else:
            _content = [
                '',
                '',
                '',
                'ENTREGA:',
                f'DELIVERY {_dataHora}',
                f'LIMITE: {_limite}',
                '',
                f'   PEDIDO: {self.pedido.NUMERO_PEDIDO}',
            ]

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        _content.append(self.linhaPontilhada())

        if _ehIFood:
            _content.extend([
                'PEDIDO IFOOD:',
                f'{self.pedido.ID_PEDIDO_IFOOD}',
                f'CLIENTE: {self.pedido.NOME}',
                f'TELEFONE: {self.pedido.TELEFONE}',
            ])
        elif self.pedido.ORIGEM != 'Zé Delivery':
            _content.extend([
                f'CLIENTE: {self.pedido.NOME}',
                f'TELEFONE: {self.pedido.TELEFONE}',
            ])
        else:
            _content.append(f'CLIENTE: {self.pedido.NOME}')

        _content.extend(lEndereco)

        _comentarios = f'COMENTÁRIOS: {self.pedido.COMENTARIOS}'
        lComentarios = self.spacesOnLimit(_comentarios, 30)
        lComentarios.append(self.linhaPontilhada())

        if self.pedido.PAGAMENTOS:
            linhasPagamento = [
                f"{str(item.get('FORMA_PAGTO') or '')[0:18]}: {self.currency(_num(item.get('VALOR_PAGO')))}"
                for item in self.pedido.PAGAMENTOS
            ]
        else:
            # Sem PAGAMENTOS (não deveria acontecer) -- mantém o formato
            # antigo como fallback, usando TOTAL como valor pago.
            linhasPagamento = [f'{self.pedido.FORMA_PAGTO[0:21]}: {self.currency(self.pedido.TOTAL)}']

        # tb_pedido.TROCO é o "troco para" (valor que o cliente vai pagar);
        # o troco em si sai no bloco de totais.
        if float(self.pedido.TROCO) > 0.00:
            linhasPagamento.append(f'TROCO PARA: {self.currency(self.pedido.TROCO)}')

        _linhaBairro = f'BAIRRO: {self.pedido.BAIRRO}'

        # Marca bairro e forma(s) de pagamento pra saírem em negrito --
        # lido de volta em paint_dc().
        self._linhasNegrito = [_linhaBairro] + linhasPagamento

        _content.extend([
            '',
            _linhaBairro,
            f'CIDADE: {self.pedido.CIDADE}',
            self.linhaPontilhada(),
        ])
        _content.extend(linhasPagamento)
        _content.append(self.linhaPontilhada())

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

                _linhaProduto = ''.join((_qtde, _produto, _preco))

                self._linhasNegrito.append(_linhaProduto)
                _content.append(_linhaProduto)

        _content.append(self.linhaPontilhada())

        _taxaEntrega = self.currency(self.pedido.TAXA_ENTREGA).rjust(10, ' ')
        _subTotal = self.currency(self.pedido.PRODUTOS).rjust(10, ' ')
        _desconto = self.currency(self.pedido.DESCONTO).rjust(10, ' ')
        _adicional = self.currency(self.pedido.CAIXINHA).rjust(10, ' ')

        pagoEmDinheiro = any(
            'DINHEIRO' in str(item.get('FORMA_PAGTO') or '').upper()
            for item in (self.pedido.PAGAMENTOS or [{'FORMA_PAGTO': self.pedido.FORMA_PAGTO}])
        )

        # tb_pedido.TROCO = "troco para" (integrações gravam assim).
        trocoPara = float(self.pedido.TROCO or 0)
        troco = trocoPara - float(self.pedido.TOTAL)

        # Pedido lançado no appLite/app grava TROCO = 0 e guarda no pagamento
        # o valor RECEBIDO em dinheiro (ex.: DINHEIRO R$ 100,00 num pedido de
        # R$ 80,00) -- o troco sai da diferença, igual a tela calcula.
        if trocoPara <= 0 and pagoEmDinheiro:
            totalPago = sum(_num(item.get('VALOR_PAGO')) for item in (self.pedido.PAGAMENTOS or []))

            if round(totalPago - float(self.pedido.TOTAL), 2) > 0:
                trocoPara = totalPago
                troco = totalPago - float(self.pedido.TOTAL)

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

        # Só imprime o bloco quando há troco de fato (antes saía "TROCO:
        # R$ 0,00" em todo pedido pago em dinheiro).
        if pagoEmDinheiro and troco > 0:
            linhasTroco = [
                'TROCO PARA:'.ljust(_space, ' ') + self.currency(trocoPara).rjust(10, ' '),
                'TROCO:'.ljust(_space, ' ') + _troco,
            ]

            # Troco em negrito -- é o que o entregador precisa levar.
            if troco > 0:
                self._linhasNegrito.extend(linhasTroco)

            _content.extend(linhasTroco)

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

        self.textQrCode = self.extraiChaveQrCode()
        self.textQrCode = self.textQrCode.replace(' ', '')

        return _content

    def extraiChaveQrCode(self):
        """Extrai o conteúdo do QR Code embutido em COMENTARIOS (com ou
        sem colchetes, ex: ', CHAVE: SNT SOU RMV 5' ou ', CHAVE: [WRF 253
        854]').

        Regra original do printZe.py só parava em vírgula/colchete -- lá
        nunca tinha problema porque o robô lia o comentário cru da Zé,
        direto do scraping. Aqui o dado já passou pelo parseZeDelivery do
        backend, que ACRESCENTA ' | PAGO, NAO COBRAR DO CLIENTE' (ou
        ' | *RECEBER O PAGAMENTO NO CLIENTE') no fim do comentário -- sem
        parar em '|' também, a regex engolia esse sufixo inteiro até a
        próxima vírgula (ex.: 'QV1 AF3 KAS G | PAGO' em vez de só
        'QV1 AF3 KAS G'). Confirmado com o pedido 3114233."""
        match = re.search(r'CHAVE:\s*\[?([^\],|]+)\]?', self.pedido.COMENTARIOS or '')

        return match.group(1).strip() if match else ''

    def _desenhaQrCode(self, dc, numLinhasTexto, scale_factor, font_scale):
        """Desenha o QR Code logo abaixo do texto, na mesma página/documento
        de impressão."""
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
