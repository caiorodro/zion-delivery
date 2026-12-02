"""Impressão do cupom de um pedido do Cardápio Web, disparada assim que o
robô detecta o pedido novo no polling.

Mesmo cupom térmico (win32print) do GoomerService/Goomer/printGoomer.py:
número grande no topo, linha pontilhada entre itens, preço com 2 casas
terminando na coluna 27, "AGENDADO PARA" em pedido agendado. As opções
(adicionais/sabores) vêm estruturadas no pedido (items[].options), então
cada uma sai numa linha "1x ..." abaixo do produto.

Config em cfg/impressaoRobo.json (igual IFoodService/GoomerService):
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

FORMAS_PAGTO = {
    'money': 'DINHEIRO',
    'credit_card': 'CREDITO',
    'debit_card': 'DEBITO',
    'pix': 'PIX',
    'pix_auto': 'PIX',
    'meal_voucher': 'VALE REFEICAO',
    'food_voucher': 'VALE ALIMENTACAO',
    'bank_transfer': 'TRANSFERENCIA',
    'bank_slip': 'BOLETO',
    'picpay': 'PICPAY',
    'debt_book': 'FIADO',
}

STATUS_PAGTO_IGNORADO = ('refunded', 'cancelled', 'abandoned')


def _num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _qtde(v) -> str:
    """1.0 -> '1', 0.5 -> '0.5'."""
    return f'{_num(v, 1):g}'


def _dataLocal(iso: str):
    if not iso:
        return None

    try:
        dt = datetime.fromisoformat(iso.replace('Z', '+00:00'))
    except (TypeError, ValueError, AttributeError):
        return None

    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def _forma(p: dict) -> str:
    metodo = p.get('payment_method') or ''
    forma = FORMAS_PAGTO.get(metodo, metodo.upper() or 'ONLINE')

    # Já pago na plataforma: deixa claro que não é para cobrar.
    if p.get('payment_type') == 'online':
        return f'{forma} (PAGO ONLINE)'

    return forma


class printCardapioWeb:

    TEXTO_RETIRADA = 'PEDIDO DE RETIRADA'
    TEXTO_LOCAL = 'CONSUMO NO LOCAL'
    TEXTO_AGENDADO = 'AGENDADO PARA'

    def __init__(self, order: dict, loja: str = '', imprimir: bool = True):
        self.order = order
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

        if not imprimir:   # só monta o texto (teste/preview)
            return

        ehDinheiro = any(p.get('payment_method') == 'money' for p in self._pagamentos())

        for _ in range(vias):
            self.paint_prn(self._nomeImpressora, paint_each_string=True)

            if self.impressaoDinheiro == 1 and ehDinheiro:
                self.paint_prn(self._nomeImpressora, paint_each_string=True)

        if playsound is not None:
            try:
                playsound('sound.mp3')
            except Exception:
                pass

    # -- dados ---------------------------------------------------------

    def _pagamentos(self) -> list:
        return [
            p for p in (self.order.get('payments') or [])
            if (p.get('status') or 'pending') not in STATUS_PAGTO_IGNORADO
        ]

    def _itens(self) -> list:
        return [i for i in (self.order.get('items') or []) if i.get('status') != 'canceled']

    # -- win32 ---------------------------------------------------------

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

        textContent = self.printCardapioWeb()

        if paint_each_string:
            for idx, txt in enumerate(textContent):
                _negrito = txt in (self.TEXTO_RETIRADA, self.TEXTO_LOCAL, self.TEXTO_AGENDADO) or (
                    idx > 0 and textContent[idx - 1] == self.TEXTO_AGENDADO   # data do agendamento
                )

                font0 = win32ui.CreateFont({
                    "name": "Lucida Console",
                    "height": (scale_factor + 2) * (font_scale + 2) if '   CARDAPIO WEB: ' in txt else scale_factor * font_scale,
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
        dc.StartDoc("CardapioWebPrint")
        dc.StartPage()
        self.paint_dc(dc, True, paint_each_string=paint_each_string)
        dc.EndPage()
        dc.EndDoc()

    # -- formatação ----------------------------------------------------

    def onlyNumbers(self, _str):
        return ''.join(c for c in _str if c in '0123456789')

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

    def printCardapioWeb(self):
        o = self.order
        _nomeLoja = self.loja or ''

        if not _nomeLoja and os.path.exists('loja.txt'):
            with open('loja.txt', 'r', encoding='utf-8') as fi:
                _nomeLoja = fi.read()

        tipo = o.get('order_type')
        ehEntrega = tipo == 'delivery' and bool(o.get('delivery_address'))

        agora = datetime.now()
        _dataHora = agora.strftime('%d/%m/%Y' if self.impressaoData == 1 else '%d/%m/%Y %H:%M')

        cabecalho = 'ENTREGA:' if ehEntrega else ('CONSUMO NO LOCAL:' if tipo == 'onsite' else 'RETIRADA:')

        _content = [
            '',
            '',
            '',
            cabecalho,
            f'DELIVERY {_dataHora}',
            '',
            f'   CARDAPIO WEB: {o.get("display_id") or o.get("id") or ""}',
        ]

        agenda = _dataLocal((o.get('schedule') or {}).get('scheduled_date_time_start'))

        if o.get('order_timing') == 'scheduled' and agenda is not None and agenda > agora:
            _content.extend([self.TEXTO_AGENDADO, agenda.strftime('%d/%m/%Y %H:%M')])

        if len(_nomeLoja) > 0:
            _content.append(_nomeLoja)

        cliente = o.get('customer') or {}

        _content.extend([
            self.linhaPontilhada(),
            f'CLIENTE: {cliente.get("name") or ""}',
            f'TELEFONE: {cliente.get("phone") or ""}',
        ])

        if o.get('fiscal_document'):
            _content.append(f'CPF/CNPJ: {o["fiscal_document"]}')

        if ehEntrega:
            e = o['delivery_address']
            endereco = ', '.join(p for p in (e.get('street'), e.get('number')) if p)

            if e.get('complement'):
                endereco = f'{endereco} - {e["complement"]}'

            _content.extend(self.spacesOnLimit(f'ENDEREÇO: {endereco}', 30))
            _content.extend([
                f'BAIRRO: {e.get("neighborhood") or ""}',
                f'CIDADE: {e.get("city") or ""}',
            ])

            if e.get('reference'):
                _content.extend(self.spacesOnLimit(f'REFERÊNCIA: {e["reference"]}', 30))

        _content.append(self.linhaPontilhada())

        pagamentos = self._pagamentos()

        for p in pagamentos:
            _content.append(f'{_forma(p)[0:18]}: {self.currency(_num(p.get("total")))}')

        troco = sum(
            _num(p.get('change_for') if p.get('change_for') is not None else p.get('change_of'))
            for p in pagamentos if p.get('payment_method') == 'money'
        )

        if troco > 0:
            _content.append(f'TROCO PARA: {self.currency(troco)}')

        _content.append(self.linhaPontilhada())

        if o.get('observation'):
            _content.extend(self.spacesOnLimit(f'OBS. DO PEDIDO: {o["observation"]}', 30))
            _content.append(self.linhaPontilhada())

        widthObs = 28

        for idx, item in enumerate(self._itens()):
            if idx > 0:
                _content.append(self.linhaPontilhada())

            _content.extend(self._linhaProduto(_qtde(item.get('quantity')), item.get('name') or '',
                                               _num(item.get('total_price'))))

            # Opções (sabores/adicionais) e, no combo, os itens filhos.
            for opcao in item.get('options') or []:
                _content.extend(self.spacesOnLimit(f'{_qtde(opcao.get("quantity"))}x {opcao.get("name") or ""}', widthObs))

            for filho in item.get('items') or []:
                if filho.get('status') == 'canceled':
                    continue

                _content.extend(self.spacesOnLimit(f'{_qtde(filho.get("quantity"))}x {filho.get("name") or ""}', widthObs))

                for opcao in filho.get('options') or []:
                    _content.extend(self.spacesOnLimit(f'  {_qtde(opcao.get("quantity"))}x {opcao.get("name") or ""}', widthObs))

            if item.get('observation'):
                _content.extend(self.spacesOnLimit(f'Obs: {item["observation"]}', widthObs))

        _content.append(self.linhaPontilhada())

        subtotal = sum(_num(i.get('total_price')) for i in self._itens())
        desconto = sum(_num(d.get('total')) for d in o.get('discounts') or [])
        adicional = _num(o.get('service_fee')) + _num(o.get('additional_fee')) + \
            sum(_num(p.get('payment_fee')) for p in pagamentos)

        _space = 19

        _content.extend([
            'SUB TOTAL:'.ljust(_space, ' ') + self.currency(subtotal).rjust(10, ' '),
            'TAXA DE ENTREGA:'.ljust(_space, ' ') + self.currency(_num(o.get('delivery_fee'))).rjust(10, ' '),
            'DESCONTO:'.ljust(_space, ' ') + self.currency(desconto).rjust(10, ' '),
        ])

        if adicional > 0:
            _content.append('TAXAS:'.ljust(_space, ' ') + self.currency(adicional).rjust(10, ' '))

        _content.append('TOTAL A PAGAR:'.ljust(_space, ' ') + self.currency(_num(o.get('total'))).rjust(10, ' '))

        _content.extend([self.linhaPontilhada(), ''])

        _content.append("     NÃO TEM VALOR FISCAL")
        _content.append("      BEBA COM MODERAÇÃO")
        _content.append(self.linhaPontilhada())

        if not ehEntrega:
            _content.append(self.TEXTO_LOCAL if tipo == 'onsite' else self.TEXTO_RETIRADA)

        return _content
