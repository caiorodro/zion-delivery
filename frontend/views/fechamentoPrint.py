from datetime import datetime
from typing import List

import win32con
import win32ui

from base.utils import utils

LARGURA = 30


def _linhaPontilhada() -> str:
    return '-' * LARGURA


def _spaces(texto: str, tamanho: int, alinhamento: int) -> str:
    texto = str(texto or '')
    retorno = texto.strip().ljust(tamanho) if alinhamento == 0 else texto.strip().rjust(tamanho)
    retorno = retorno.replace(' $', 'R$')

    return retorno[0:tamanho]


def _linhaValor(rotulo: str, valor: float) -> str:
    return ''.join([
        _spaces(rotulo, 15, 0),
        _spaces(utils.currencyFormat(valor), 15, 1)
    ])


def conteudoFechamento(dados: dict) -> List[str]:
    agora = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

    _content = [
        '',
        _linhaPontilhada(),
        '        Resumo de Caixa',
        _linhaPontilhada(),
        '',
        f"De  {dados['DATA_ABERTURA']}",
        f'Até {agora}',
        '',
        f"Caixa: {dados['USUARIO']}",
        '',
        'Resumo por forma de pagamento',
    ]

    for forma in dados['FORMAS']:
        _content.append(_linhaPontilhada())
        _content.append(_linhaValor(forma['FORMA_PAGTO'], forma['VALOR_VENDA']))

        if 'dinheiro' in forma['FORMA_PAGTO'].lower():
            totalCalculado = round(
                (forma['ABERTURA'] + forma['VALOR_VENDA'] + forma['REFORCO']) - forma['SANGRIA'],
                2
            )

            _content.extend([
                '',
                _linhaValor('ABERTURA:', forma['ABERTURA']),
                _linhaValor('VALOR:', forma['VALOR_VENDA']),
                _linhaValor('SANGRIA:', forma['SANGRIA']),
                _linhaValor('REFORÇO:', forma['REFORCO']),
                _linhaValor('TOTAL:', totalCalculado),
                _linhaPontilhada(),
                _linhaValor('FECH DINHEIRO:', forma['VALOR_FECHAMENTO']),
                _linhaValor('DIFERENÇA:', forma['DIFERENCA']),
            ])

    _content.append(_linhaPontilhada())
    _content.append('Por Origem')
    _content.append(_linhaPontilhada())

    for origem in dados['ORIGENS']:
        _content.append(_linhaValor(origem['ORIGEM'], origem['TOTAL']))

    _content.append(_linhaPontilhada())
    _content.append(_linhaValor('Total:', sum(item['TOTAL'] for item in dados['ORIGENS'])))
    _content.append(_linhaPontilhada())
    _content.append('Por Origem e Forma de Pagto')
    _content.append(_linhaPontilhada())

    for item in dados['ORIGENS_FORMAS']:
        _content.extend([
            str(item['ORIGEM'] or ''),
            _linhaValor(item['FORMA_PAGTO'], item['TOTAL']),
        ])
        _content.append(_linhaPontilhada())

    return _content


def conteudoSangria(dados: dict) -> List[str]:
    if not dados['SANGRIAS']:
        return []

    dt = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')

    _content = [
        '',
        f'Sangrias [{dt}]',
        f"Caixa de [{dados['DATA_ABERTURA']}]",
        _linhaPontilhada(),
    ]

    for sangria in dados['SANGRIAS']:
        _content.extend([
            '',
            f"Data / Hora: {sangria['DATA_SANGRIA']}",
            sangria['DESCRICAO_SANGRIA'],
            f"Valor: {utils.currencyFormat(sangria['VALOR_SANGRIA'])}",
            '',
            '',
            _linhaPontilhada(),
        ])

    _content.extend([''] * 6)

    return _content


def imprimeLinhas(impressora: str, linhas: List[str], nomeDoc: str):
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(impressora)
    dc.SetMapMode(win32con.MM_TWIPS)
    dc.StartDoc(nomeDoc)
    dc.StartPage()

    scale_factor = 20
    font_scale = 10
    x, y = 100, 0

    font = win32ui.CreateFont({
        'name': 'Lucida Console',
        'height': scale_factor * font_scale,
        'weight': 400,
    })

    dc.SelectObject(font)
    dc.SetBkColor(0x000000FF)
    dc.SetBkMode(win32con.TRANSPARENT)

    for idx, txt in enumerate(linhas):
        dc.TextOut(x, y - idx * scale_factor * font_scale, txt)

    dc.EndPage()
    dc.EndDoc()


def imprimeFechamentoCaixa(dados: dict, impressora: str):
    imprimeLinhas(impressora, conteudoFechamento(dados), 'Fechamento')

    linhasSangria = conteudoSangria(dados)

    if linhasSangria:
        imprimeLinhas(impressora, linhasSangria, 'Sangria')
