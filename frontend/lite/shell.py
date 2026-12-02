"""Casca da interface lite do Zion Delivery: cabeçalho (caixa, atualizar,
tema) + o quadro de pedidos como corpo único. Existe separado de
appLite.py pra poder reconstruir a interface inteira em troca de tema
(ver alternarTema) -- mesmo padrão do Zion PDV lite
(C:\\Projetos\\Zion_PDV_Nativo\\frontend\\lite\\shell.py::PdvLite)."""

import flet as ft

from lite import theme
from lite.api import LiteAPI
from lite.caixa_screen import CaixaWidget
from lite.pedidos_screen import PedidosScreen
from lite.widgets import icon_button


class DeliveryLite:
    def __init__(self, page: ft.Page):
        self.page = page
        self.api = LiteAPI()

        self.caixa = CaixaWidget(
            page, self.api, ao_mudar=lambda: self.pedidos.atualizar(mostraCarregando=False)
        )
        self.pedidos = PedidosScreen(page, self.api, caixa=self.caixa)

        self.botao_tema = icon_button(
            ft.icons.LIGHT_MODE_OUTLINED if theme.MODO_ATUAL == 'escuro' else ft.icons.DARK_MODE_OUTLINED,
            'Tema claro' if theme.MODO_ATUAL == 'escuro' else 'Tema escuro',
            on_click=lambda e: self.alternarTema(),
        )

        self.header = ft.Container(
            content=ft.Row(
                controls=[
                    theme.display('Zion Delivery', size=18),
                    ft.Container(expand=True),
                    self.caixa.botao,
                    icon_button(ft.icons.REFRESH, 'Atualizar', on_click=lambda e: self.pedidos.atualizar()),
                    self.botao_tema,
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=theme.SURFACE,
            padding=ft.padding.symmetric(horizontal=theme.SPACE_LG, vertical=theme.SPACE_MD),
            border=ft.border.only(bottom=ft.BorderSide(1, theme.BORDER)),
        )

        self.content = ft.Column(
            controls=[
                self.header,
                ft.Container(content=self.pedidos.content, padding=theme.SPACE_LG, expand=True),
            ],
            spacing=0,
            expand=True,
        )

    def iniciar(self):
        self.caixa.verificar()
        self.pedidos.iniciar()

    def alternarTema(self):
        # Flet não tem "recolorir em massa": cada widget já construído
        # guarda sua cor fixada no momento em que foi montado. A única
        # forma confiável de aplicar a paleta nova em tudo é reconstruir
        # a interface inteira do zero (mesmo self, mesma page -- não é
        # um restart de processo).
        from lite import temaLocal

        # Para a thread de auto-refresh do quadro de pedidos antes de
        # descartar essa instância -- sem isso, o __init__ de baixo cria
        # um PedidosScreen novo com a SUA própria thread, e a antiga
        # ficava rodando pra sempre em segundo plano (leak de thread a
        # cada troca de tema).
        self.pedidos.parar()

        novo_modo = 'claro' if theme.MODO_ATUAL == 'escuro' else 'escuro'
        temaLocal.salvar(novo_modo)
        theme.aplicaTema(self.page, modo=novo_modo)

        self.__init__(self.page)

        self.page.controls = [self.content]
        self.page.update()
        self.iniciar()
