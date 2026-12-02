"""Tokens de design da interface nova (lite) -- substitui o estilo
hardcoded e inconsistente de style/zControls.py (misturava BLUE_100,
WHITE70, '#2E3349' sem um sistema por trás) por uma paleta e escala
únicas, pensadas pra uma tela de balcão (bar/adega/restaurante) olhada
de relance o dia inteiro: hierarquia de texto clara, e UM sinal de
urgência (a barra de "idade" do pedido) em vez de cores decorativas
espalhadas.

Modo escuro é o padrão; modo claro é opcional, trocado em tempo real
pelo botão no cabeçalho (ver lite/shell.py::DeliveryLite.alternarTema) --
mesmo mecanismo do Zion PDV lite (C:\\Projetos\\Zion_PDV_Nativo\\frontend\\
lite\\theme.py).

As cores abaixo começam como as do modo escuro (default) e são
sobrescritas por aplicaModo()/aplicaTema() via globals().update(...) --
por isso todo o resto do app lê theme.INK, theme.SURFACE etc. direto
(nunca guarda a cor num default de parâmetro calculado 1x: ver o
comentário em display(), abaixo, sobre por que isso quebraria a troca).
"""

import flet as ft

# -- paletas -------------------------------------------------------------

_ESCURO = {
    'BG': '#14161C',              # fundo da página
    'SURFACE': '#1C1F29',         # cards, painéis
    'SURFACE_RAISED': '#262A38',  # hover, diálogos, itens ativos
    'BORDER': '#30354A',          # bordas sutis

    'INK': '#E8E9EE',             # texto primário (branco suave, não #FFF puro)
    'INK_DIM': '#8B90A3',         # texto secundário / labels
    'INK_FAINT': '#5B6072',       # texto terciário / desabilitado

    'SIGNAL': '#FF7A45',          # único acento "ativo" -- ação primária, urgência
    'SIGNAL_SOFT': '#3A2A22',     # fundo suave do acento (chips, botão fantasma)

    # Estado do pedido -- cor = o que está acontecendo, não decoração.
    'STATUS_CONFIRMADO': '#5B8DEF',   # aceito / em preparo ("Em rota")
    'STATUS_ENVIADO': '#D9A54B',      # despachado / pronto
    'STATUS_FINALIZADO': '#4E9A6F',   # concluído
    'STATUS_CANCELADO': '#C9564F',    # cancelado

    # Barra de "idade" do pedido (sinal de urgência, ver OrderCard) --
    # calmo -> aceso -> quente, conforme o tempo sem ação.
    'AGING_CALM': '#5B6072',          # == INK_FAINT deste modo
    'AGING_WARM': '#D9A54B',
    'AGING_HOT': '#E5564B',
}

_CLARO = {
    'BG': '#F3F4F8',               # fundo da página
    'SURFACE': '#FFFFFF',          # cards, painéis
    'SURFACE_RAISED': '#EBEEF6',   # hover, diálogos, itens ativos
    'BORDER': '#D8DBE6',           # bordas sutis

    'INK': '#1D2236',              # texto primário (não #000 puro)
    'INK_DIM': '#565D7C',          # texto secundário / labels
    'INK_FAINT': '#8B91AC',        # texto terciário / desabilitado

    'SIGNAL': '#E2591F',           # mesmo acento, mais escuro pra manter
                                    # contraste sobre fundo claro
    'SIGNAL_SOFT': '#FBE2D2',      # fundo suave do acento

    'STATUS_CONFIRMADO': '#2F6FDB',
    'STATUS_ENVIADO': '#A6761B',
    'STATUS_FINALIZADO': '#2E8753',
    'STATUS_CANCELADO': '#B8392F',

    'AGING_CALM': '#8B91AC',       # == INK_FAINT deste modo
    'AGING_WARM': '#A6761B',
    'AGING_HOT': '#C23B30',
}

_PALETAS = {'escuro': _ESCURO, 'claro': _CLARO}

MODO_ATUAL = 'escuro'

globals().update(_ESCURO)

# -- tipografia ----------------------------------------------------------

FONT_DISPLAY = 'Space Grotesk'   # números, títulos -- tem caráter próprio
FONT_BODY = 'Inter'              # UI, texto corrido -- neutra, legível

FONT_URLS = {
    FONT_DISPLAY: 'https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf',
    FONT_BODY: 'https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf',
}

# -- espaçamento / forma ---------------------------------------------

SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16
SPACE_XL = 24

RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_PILL = 999


def aplicaModo(modo: str):
    """Troca a paleta ativa -- globals().update() afeta toda referência
    theme.X feita DEPOIS desta chamada (bgcolor=theme.SURFACE dentro de
    função, por exemplo, lê o atributo de novo a cada chamada). Não
    redesenha nada sozinho: quem chama precisa reconstruir a árvore de
    controles depois pra enxergar a cor nova (ver
    lite/shell.py::DeliveryLite.alternarTema)."""
    global MODO_ATUAL

    if modo not in _PALETAS:
        modo = 'escuro'

    globals().update(_PALETAS[modo])
    MODO_ATUAL = modo


def aplicaTema(page: ft.Page, modo: str = None):
    """Aplica a paleta/fontes à página. Chamado no startup do appLite.py
    e de novo (mesma page) toda vez que o tema é alternado."""
    aplicaModo(modo or MODO_ATUAL)

    page.fonts = dict(FONT_URLS)
    page.theme_mode = ft.ThemeMode.DARK if MODO_ATUAL == 'escuro' else ft.ThemeMode.LIGHT
    page.bgcolor = BG
    page.padding = 0

    page.theme = ft.Theme(font_family=FONT_BODY)
    page.dark_theme = ft.Theme(font_family=FONT_BODY)


def display(texto: str, size: int = 16, weight=ft.FontWeight.BOLD, color: str = None, **kwargs) -> ft.Text:
    # color=None (não color=INK) de propósito: um default de parâmetro é
    # calculado 1x, na definição da função -- com color=INK ele travava
    # no tom escuro pra sempre, mesmo depois de aplicaModo() trocar INK
    # pro claro. Resolvendo "color or INK" aqui dentro, a cada chamada,
    # ele sempre pega o tom atual.
    return ft.Text(
        texto,
        font_family=FONT_DISPLAY,
        size=size,
        weight=weight,
        color=color or INK,
        **kwargs,
    )


def body(texto: str, size: int = 13, weight=ft.FontWeight.NORMAL, color: str = None, **kwargs) -> ft.Text:
    return ft.Text(
        texto,
        font_family=FONT_BODY,
        size=size,
        weight=weight,
        color=color or INK,
        **kwargs,
    )


def label(texto: str, color: str = None, **kwargs) -> ft.Text:
    """Rótulo pequeno, maiúsculo, espaçado -- usado como "eyebrow" de
    seção (ex.: acima de um total, de uma lista)."""
    return ft.Text(
        texto.upper(),
        style=ft.TextStyle(
            font_family=FONT_BODY,
            size=11,
            weight=ft.FontWeight.W_600,
            color=color or INK_DIM,
            letter_spacing=0.6,
        ),
        **kwargs,
    )
