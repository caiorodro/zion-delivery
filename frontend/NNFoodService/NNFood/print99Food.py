"""Impressão do cupom de um pedido 99Food (modalidade Food), disparada assim
que o robô recebe o pedido novo no polling.

Mesmo cupom térmico (win32print) do CardapioWebService: número grande no
topo, linha pontilhada entre itens, preço com 2 casas terminando na coluna
27. Traz tudo que o checklist de homologação da 99 confere na nota:
número do pedido (order_index), quem entrega, nome e endereço do cliente,
valor dos itens, valor da entrega, descontos (loja x 99), quanto já foi
pago e quanto falta pagar, observações, código de retirada e localizador.

Config em cfg/impressaoRobo.json (igual aos outros robôs):
    NOME_IMPRESSORA   -> nome da impressora ("" = padrão do Windows)
    VIAS              -> número de cópias
    IMPRESSAO_DINHEIRO-> 1 = tira uma via extra quando há valor a cobrar
    IMPRESSAO_DATA    -> 1 = imprime só a data (sem a hora)
"""

import json
import locale
import os
from datetime import datetime

from NNFood import regras99Food as regras

try:
    from playsound import playsound
except Exception:  # ambiente sem playsound: segue sem som
    playsound = None

CONFIG = os.path.join('cfg', 'impressaoRobo.json')


def _qtde(v) -> str:
    """1.0 -> '1', 0.5 -> '0.5'."""
    try:
        return f'{float(v or 1):g}'
    except (TypeError, ValueError):
        return '1'


class print99Food:

    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_AGENDADO = 'AGENDADO PARA'
    TEXTO_COBRAR = 'COBRAR DO CLIENTE'
    TEXTO_PAGO = 'PAGO - NAO COBRAR'
    PREFIXO_NUMERO = '   99FOOD: '

    def __init__(self, order: dict, loja: str = '', imprimir: bool = True):
        self.order = order
        self.loja = loja
        self.valores = regras.valores(order)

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

        if not imprimir:   # só monta o texto (teste/preview)
            return

        for _ in range(vias):
            self.paint_prn(self._nomeImpressora, paint_each_string=True)

            if self.impressaoDinheiro == 1 and self.valores['A_PAGAR'] > 0:
                self.paint_prn(self._nomeImpressora, paint_each_string=True)

        if playsound is not None:
            try:
                playsound('sound.mp3')
            except Exception:
                pass

    # -- win32 ---------------------------------------------------------

    def paint_dc(self, dc, printer_dc, paint_each_string=True):
        import win32con
        import win32ui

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

        font0 = win32ui.CreateFont({"name": "Lucida Console", "height": scale_factor * font_scale, "weight": 400})

        dc.SelectObject(font0)
        dc.SetBkColor(0x000000FF)
        dc.SetBkMode(win32con.TRANSPARENT)

        textContent = self.montaTexto()
        destaques = (self.TEXTO_RETIRADA, self.TEXTO_AGENDADO, self.TEXTO_COBRAR, self.TEXTO_PAGO)

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in destaques or txt.startswith(('ENTREGA PELA', 'CODIGO RETIRADA', 'FALTA PAGAR')) or (
                    idx > 0 and textContent[idx - 1] == self.TEXTO_AGENDADO   # data do agendamento
                )

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if self.PREFIXO_NUMERO in txt else scale_factor * font_scale,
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
        import win32con
        import win32print
        import win32ui

        printer_name = printer_name or win32print.GetDefaultPrinter()

        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer_name)
        dc.SetMapMode(win32con.MM_TWIPS)
        dc.StartDoc("99FoodPrint")
        dc.StartPage()
        self.paint_dc(dc, True, paint_each_string=paint_each_string)
        dc.EndPage()
        dc.EndDoc()

    # -- formatação ----------------------------------------------------

    def currency(self, _number):
        try:
            locale.setlocale(locale.LC_ALL, 'pt_BR')
            return locale.currency(float(_number), grouping=True)
        except Exception:
            return 'R$ ' + f'{float(_number or 0):.2f}'.replace('.', ',')

    def spacesOnLimit(self, _str1, _width):
        _linha = ""
        _linha1 = ""
        l2 = []

        for item in str(_str1).split(' '):
            _linha1 += item + " "

            if len(_linha1) > _width:
                l2.append(_linha.strip())
                _linha1 = item + " "
                _linha = ""

            _linha += item + " "

        l2.append(_linha.strip())
        return [l for l in l2 if l]

    def linhaPontilhada(self):
        return '-' * 30

    def _linhaProduto(self, qtde: str, nome: str, total: float) -> list:
        # QTDE(4) + DESCRICAO(15) + PRECO(8) = 27 colunas -- mais que isso a
        # 2ª casa decimal do preço cai fora do papel (ajustado na Goomer).
        widthProduto = 15
        _qtde = qtde.rjust(2, ' ') + '  '
        _preco = f'{total:.2f}'.replace('.', ',').rjust(8, ' ')

        linhas = []

        for i, parte in enumerate(self.spacesOnLimit(nome.strip(), widthProduto) or ['']):
            if i > 0:
                _qtde = ' ' * 4
                _preco = ' ' * 8

            linhas.append(''.join((_qtde, parte.ljust(widthProduto, ' '), _preco)))

        return linhas

    def _linhaValor(self, rotulo: str, valor: float) -> str:
        return rotulo.ljust(19, ' ') + self.currency(valor).rjust(11, ' ')

    def _subitens(self, lista, nivel: int = 1) -> list:
        linhas = []

        for sub in lista or []:
            preco = regras.reais(sub.get('total_price'))
            recuo = '  ' * nivel
            texto = f"{_qtde(sub.get('amount'))}x {sub.get('name') or ''}"

            if preco > 0:
                texto += f" +{f'{preco:.2f}'.replace('.', ',')}"

            linhas.extend(recuo + l for l in self.spacesOnLimit(texto, 28 - len(recuo)))
            linhas.extend(self._subitens(sub.get('sub_item_list'), nivel + 1))

        return linhas

    def montaTexto(self) -> list:
        o = self.order
        v = self.valores
        tipo = v['TIPO_ENTREGA']

        _nomeLoja = self.loja or (o.get('shop') or {}).get('shop_name') or ''

        agora = datetime.now()
        _dataHora = agora.strftime('%d/%m/%Y' if self.impressaoData == 1 else '%d/%m/%Y %H:%M')

        _content = [
            '',
            '',
            '',
            'RETIRADA:' if tipo == regras.RETIRADA else 'ENTREGA:',
            f'DELIVERY {_dataHora}',
            '',
            f'{self.PREFIXO_NUMERO}#{o.get("order_index") or ""}',
            f'ID 99: {o.get("order_id") or ""}',
            regras.descricaoEntrega(tipo),
        ]

        if o.get('order_timing') and o.get('expected_arrived_eta'):
            try:
                agenda = datetime.fromtimestamp(int(o['expected_arrived_eta']))
                _content.extend([self.TEXTO_AGENDADO, agenda.strftime('%d/%m/%Y %H:%M')])
            except (TypeError, ValueError, OSError):
                pass

        if _nomeLoja:
            _content.append(_nomeLoja)

        addr = o.get('receive_address') or {}
        nome = ' '.join(p for p in (regras.texto(addr.get('first_name')), regras.texto(addr.get('last_name'))) if p)
        telefone = f"{regras.texto(addr.get('calling_code'))} {regras.texto(addr.get('phone'))}".strip()

        _content.extend([
            self.linhaPontilhada(),
            f'CLIENTE: {nome or regras.texto(addr.get("name"))}',
        ])

        if telefone:
            _content.append(f'TELEFONE: {telefone}')

        if tipo == regras.RETIRADA:
            codigo = regras.texto(o.get('takeaway_code'))

            if codigo:
                _content.append(f'CODIGO RETIRADA: {codigo}')
        else:
            rua = regras.texto(addr.get('street_name') or addr.get('street Name'))
            numero = regras.texto(addr.get('street_number') or addr.get('street number'))
            endereco = ', '.join(p for p in (rua, numero) if p) or \
                regras.texto(addr.get('formatted_address') or addr.get('poi_address'))

            if regras.texto(addr.get('complement')):
                endereco = f"{endereco} - {regras.texto(addr.get('complement'))}"

            if endereco:
                _content.extend(self.spacesOnLimit(f'ENDEREÇO: {endereco}', 30))

            for rotulo, chave in (('BAIRRO', 'district'), ('CIDADE', 'city'), ('CEP', 'postal_code')):
                if regras.texto(addr.get(chave)):
                    _content.append(f'{rotulo}: {regras.texto(addr.get(chave))}')

            if regras.texto(addr.get('reference')):
                _content.extend(self.spacesOnLimit(f'REFERÊNCIA: {regras.texto(addr.get("reference"))}', 30))

            loc = regras.localizador(o)

            if loc:
                _content.append(f'LOCALIZADOR: {loc}')

        _content.append(self.linhaPontilhada())

        if o.get('remark'):
            _content.extend(self.spacesOnLimit(f'OBS. DO PEDIDO: {o["remark"]}', 30))
            _content.append(self.linhaPontilhada())

        if o.get('need_cutlery'):
            _content.extend(['ENVIAR TALHERES', self.linhaPontilhada()])

        for idx, item in enumerate(o.get('order_items') or []):
            if idx > 0:
                _content.append(self.linhaPontilhada())

            _content.extend(self._linhaProduto(_qtde(item.get('amount')), item.get('name') or '',
                                               regras.reais(item.get('total_price'))))
            _content.extend(self._subitens(item.get('sub_item_list')))

            if item.get('remark'):
                _content.extend(self.spacesOnLimit(f'Obs: {item["remark"]}', 28))

        _content.extend([
            self.linhaPontilhada(),
            self._linhaValor('VALOR DOS ITENS:', v['PRODUTOS']),
            self._linhaValor('TAXA DE ENTREGA:', v['TAXA_ENTREGA']),
        ])

        if v['ADICIONAL'] > 0:
            _content.append(self._linhaValor('TAXA DE SERVIÇO:', v['ADICIONAL']))

        _content.extend([
            self._linhaValor('DESCONTO LOJA:', -v['DESCONTO_LOJA']),
            self._linhaValor('DESCONTO 99:', -v['DESCONTO_99']),
            self._linhaValor('TOTAL:', v['TOTAL']),
            self.linhaPontilhada(),
            self._linhaValor('JÁ PAGO (ONLINE):', v['PAGO']),
            self._linhaValor('FALTA PAGAR:', v['A_PAGAR']),
        ])

        if v['A_PAGAR'] > 0:
            _content.append(f"FORMA: {v['FORMA_PAGTO']}")

            if v['TROCO'] > 0:
                _content.append(self._linhaValor('TROCO PARA:', v['TROCO']))
                _content.append(self._linhaValor('TROCO:', max(v['TROCO'] - v['A_PAGAR'], 0)))

            _content.append(self.TEXTO_COBRAR)
        else:
            _content.append(self.TEXTO_PAGO)

        _content.extend([self.linhaPontilhada(), ''])
        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append(self.linhaPontilhada())

        if tipo == regras.RETIRADA:
            _content.append(self.TEXTO_RETIRADA)

        return _content
