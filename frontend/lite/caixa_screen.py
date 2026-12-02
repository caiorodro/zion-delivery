"""Abertura/fechamento de caixa -- mesmos endpoints de views/caixa.py
(listCaixaAbertos, gravaAberturaCaixa, listUsuario, getCaixa,
getResumoImpressaoFechamento, gravaFechamentoCaixa), reorganizados numa
tela só em vez do fluxo antigo (selecionar forma de pagamento numa
combo, buscar o total daquela forma, fechar, repetir pra próxima
forma). Aqui todas as formas aparecem de uma vez, com o valor esperado
ao lado -- o operador só confere e digita o que contou."""

from datetime import datetime

import flet as ft

from lite import theme
from lite.widgets import primary_button, ghost_button, text_field, dropdown, snack

from base.utils import utils as _utils
from views.fechamentoPrint import imprimeFechamentoCaixa

utils = _utils()


class CaixaWidget:
    def __init__(self, page: ft.Page, api, ao_mudar=None):
        self.page = page
        self.api = api
        self.ao_mudar = ao_mudar
        self.id_caixa = None
        self.info_caixa = None

        self.botao = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.icons.POINT_OF_SALE, size=16, color=theme.INK_DIM),
                    theme.body('Verificando caixa...', size=12, color=theme.INK_DIM),
                ],
                spacing=6,
            ),
            bgcolor=theme.SURFACE_RAISED,
            padding=ft.padding.symmetric(horizontal=12, vertical=8),
            border_radius=theme.RADIUS_SM,
            border=ft.border.all(1, theme.BORDER),
            on_click=lambda e: self._clique(),
            ink=True,
        )

    def verificar(self):
        try:
            caixas = self.api.listCaixa()
        except Exception as ex:
            snack(self.page, f'Não foi possível verificar o caixa: {ex}', erro=True)
            return

        if caixas:
            item = caixas[-1]
            self.id_caixa = item.ID_ABERTURA
            self.info_caixa = item
            self._seta_texto(f'Caixa aberto · {item.USUARIO} · {item.DATA_ABERTURA}', theme.STATUS_FINALIZADO)
        else:
            self.id_caixa = None
            self.info_caixa = None
            self._seta_texto('Abrir caixa', theme.SIGNAL)

    def _seta_texto(self, texto, cor):
        self.botao.content.controls[0].color = cor
        self.botao.content.controls[1].value = texto
        self.botao.content.controls[1].color = cor
        self.botao.update()

    def _clique(self):
        if self.id_caixa is None:
            self._abre_abertura()
        else:
            self._abre_lista_caixas()

    # -- abertura --------------------------------------------------

    def _abre_abertura(self):
        try:
            usuarios = self.api.listUsuario()
        except Exception as ex:
            snack(self.page, f'Não foi possível carregar os usuários: {ex}', erro=True)
            return

        combo_usuario = dropdown(
            'Usuário',
            options=[ft.dropdown.Option(key=u.ID_USUARIO, text=u.NOME_USUARIO) for u in usuarios],
            value=usuarios[0].ID_USUARIO if usuarios else None,
            width=280,
        )
        txt_valor = text_field('Valor de abertura', value='0', width=280)

        def confirmar(e):
            if combo_usuario.value is None:
                snack(self.page, 'Selecione o usuário', erro=True)
                return

            try:
                valor = utils.toFloat(txt_valor.value)
            except Exception:
                snack(self.page, 'Valor inválido', erro=True)
                return

            if valor < 0:
                snack(self.page, 'Valor de abertura inválido', erro=True)
                return

            try:
                self.api.gravaAberturaCaixa(
                    int(combo_usuario.value), valor,
                    datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
                )
                self.page.close(dlg)
                snack(self.page, 'Caixa aberto')
                self.verificar()

                if self.ao_mudar:
                    self.ao_mudar()
            except Exception as ex:
                snack(self.page, f'Não foi possível abrir o caixa: {ex}', erro=True)

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.display('Abrir caixa', size=16),
            content=ft.Column(controls=[combo_usuario, txt_valor], spacing=theme.SPACE_SM, tight=True, width=280),
            actions=[
                ft.TextButton('Cancelar', on_click=lambda e: self.page.close(dlg)),
                ft.TextButton('Abrir', on_click=confirmar),
            ],
        )

        self.page.open(dlg)

    # -- caixas abertos (trocar o caixa atual / abrir outro) -----------

    def _abre_lista_caixas(self):
        try:
            caixas = self.api.listCaixa()
        except Exception as ex:
            snack(self.page, f'Não foi possível listar os caixas: {ex}', erro=True)
            return

        def _selecionar(c):
            def _clique(e):
                self.id_caixa = c.ID_ABERTURA
                self.info_caixa = c
                self._seta_texto(f'Caixa aberto · {c.USUARIO} · {c.DATA_ABERTURA}', theme.STATUS_FINALIZADO)
                self.page.close(dlg)
                snack(self.page, f'Caixa de {c.USUARIO} selecionado')

                if self.ao_mudar:
                    self.ao_mudar()

            return _clique

        def _abrir_novo(e):
            self.page.close(dlg)
            self._abre_abertura()

        linhas = ft.Column(spacing=theme.SPACE_SM)

        for c in caixas:
            atual = c.ID_ABERTURA == self.id_caixa

            linhas.controls.append(
                ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                theme.body(
                                    c.USUARIO, size=13, weight=ft.FontWeight.W_600,
                                    color=theme.SIGNAL if atual else theme.INK,
                                ),
                                theme.body(
                                    f'{c.DATA_ABERTURA} · {utils.currencyFormat(c.VALOR_ABERTURA)}',
                                    size=11, color=theme.INK_DIM,
                                ),
                            ],
                            spacing=0,
                            expand=True,
                        ),
                        theme.body('Em uso', size=11, color=theme.INK_DIM) if atual
                        else ghost_button('Usar este', on_click=_selecionar(c)),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )

        if not caixas:
            linhas.controls.append(theme.body('Nenhum caixa aberto', size=12, color=theme.INK_DIM))

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.display('Caixas abertos', size=16),
            content=ft.Container(
                width=360,
                content=ft.Column(
                    controls=[
                        linhas,
                        ft.Divider(color=theme.BORDER, height=1),
                        primary_button('Abrir outro caixa', icon=ft.icons.ADD, on_click=_abrir_novo, expand=True),
                    ],
                    spacing=theme.SPACE_SM,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
            ),
            actions=[
                ft.TextButton('Fechar', on_click=lambda e: self.page.close(dlg)),
            ],
        )

        self.page.open(dlg)

    # -- sangria / reforço / fechamento -- chamados pelos botões da
    # barra de filtros de PedidosScreen, ao lado do "Novo". ----------

    def _exige_caixa_aberto(self) -> bool:
        if self.id_caixa is None:
            snack(self.page, 'Abra o caixa antes', erro=True)
            return False

        return True

    def abre_sangria(self):
        if self._exige_caixa_aberto():
            self._abre_sangria()

    def abre_reforco(self):
        if self._exige_caixa_aberto():
            self._abre_reforco()

    def abre_fechamento(self):
        if self._exige_caixa_aberto():
            self._abre_fechamento()

    def _abre_lancamento_caixa(self, titulo, listar, gravar):
        lista = ft.Column(spacing=2)
        txt_descricao = text_field('Descrição', width=300)
        txt_valor = text_field('Valor', width=140)

        def _redesenha():
            try:
                itens = listar()
            except Exception as ex:
                snack(self.page, f'Não foi possível carregar os lançamentos: {ex}', erro=True)
                itens = []

            lista.controls = [
                ft.Row(
                    controls=[
                        theme.body(item[0], size=12, color=theme.INK_DIM, width=110),
                        theme.body(item[1], size=12, expand=True),
                        theme.body(utils.currencyFormat(item[2]), size=12, color=theme.INK_DIM),
                    ]
                )
                for item in itens
            ] or [theme.body('Nenhum lançamento ainda', size=12, color=theme.INK_DIM)]

            lista.update()

        def _registrar(e):
            descricao = (txt_descricao.value or '').strip().upper()

            if not descricao:
                snack(self.page, 'Informe a descrição', erro=True)
                return

            try:
                valor = utils.toFloat(txt_valor.value)
            except Exception:
                snack(self.page, 'Valor inválido', erro=True)
                return

            if valor <= 0:
                snack(self.page, 'Informe um valor maior que zero', erro=True)
                return

            try:
                gravar(descricao, valor)
            except Exception as ex:
                snack(self.page, f'Não foi possível registrar: {ex}', erro=True)
                return

            txt_descricao.value = ''
            txt_valor.value = ''
            txt_descricao.update()
            txt_valor.update()
            txt_descricao.focus()
            _redesenha()
            snack(self.page, f'{titulo} registrada')

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.display(titulo, size=16),
            content=ft.Container(
                width=500,
                content=ft.Column(
                    controls=[
                        lista,
                        ft.Divider(color=theme.BORDER, height=1),
                        ft.Row(controls=[txt_descricao, txt_valor], spacing=theme.SPACE_SM),
                        primary_button(f'Registrar {titulo.lower()}', icon=ft.icons.SAVE, on_click=_registrar, expand=True),
                    ],
                    spacing=theme.SPACE_SM,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
            ),
            actions=[
                ft.TextButton('Fechar', on_click=lambda e: self.page.close(dlg)),
            ],
        )

        self.page.open(dlg)
        _redesenha()

    def _abre_sangria(self):
        self._abre_lancamento_caixa(
            'Sangria',
            listar=lambda: [
                (item.DATA_SANGRIA, item.DESCRICAO_SANGRIA, item.VALOR_SANGRIA)
                for item in self.api.listaSangria(self.id_caixa, self.info_caixa.DATA_ABERTURA)
            ],
            gravar=lambda descricao, valor: self.api.gravaSangria(self.id_caixa, descricao, valor),
        )

    def _abre_reforco(self):
        self._abre_lancamento_caixa(
            'Reforço',
            listar=lambda: [
                (item.DATA_REFORCO, item.DESCRICAO_REFORCO, item.VALOR_REFORCO)
                for item in self.api.listaReforco(self.id_caixa, self.info_caixa.DATA_ABERTURA)
            ],
            gravar=lambda descricao, valor: self.api.gravaReforco(self.id_caixa, descricao, valor),
        )

    # -- fechamento --------------------------------------------------

    def _abre_fechamento(self):
        try:
            resumo = self.api.getResumoImpressaoFechamento(self.id_caixa)
        except Exception as ex:
            snack(self.page, f'Não foi possível carregar o resumo do caixa: {ex}', erro=True)
            return

        todasFormas = resumo.get('FORMAS') or []
        formas = [f for f in todasFormas if not f.get('VALOR_FECHAMENTO')]

        if not todasFormas:
            snack(self.page, 'Nenhuma venda registrada nesse caixa ainda -- não há forma de pagamento para fechar')
            return

        if not formas:
            snack(self.page, 'Esse caixa já está totalmente fechado')
            self.verificar()
            return

        combo_impressora = dropdown(
            'Impressora',
            options=[ft.dropdown.Option(key=p, text=p) for p in utils.getPrinters()],
            value=utils.getDefaultPrinter(),
            width=380,
        )

        linhas = ft.Column(spacing=theme.SPACE_SM)
        campos = {}

        for f in formas:
            txt = text_field('Valor contado', value=str(round(f.get('TOTAL') or 0, 2)), width=140)
            campos[f['FORMA_PAGTO']] = txt

            linhas.controls.append(
                ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                theme.body(f['FORMA_PAGTO'], size=13, weight=ft.FontWeight.W_600),
                                theme.body(f'Esperado: {utils.currencyFormat(f.get("TOTAL") or 0)}', size=11, color=theme.INK_DIM),
                            ],
                            spacing=0,
                            expand=True,
                        ),
                        txt,
                    ],
                )
            )

        def confirmar(e):
            if not combo_impressora.value:
                snack(self.page, 'Selecione a impressora do fechamento', erro=True)
                return

            erros = []

            for forma_pagto, txt in campos.items():
                try:
                    valor = utils.toFloat(txt.value)
                except Exception:
                    erros.append(forma_pagto)
                    continue

                esperado = next((f.get('TOTAL') or 0 for f in formas if f['FORMA_PAGTO'] == forma_pagto), 0)
                diferenca = round(valor - esperado, 2)

                try:
                    self.api.gravaFechamentoCaixa(self.id_caixa, forma_pagto, valor, diferenca)
                except Exception:
                    erros.append(forma_pagto)

            self.page.close(dlg)

            if erros:
                snack(self.page, f'Falha ao fechar: {", ".join(erros)}', erro=True)
            else:
                try:
                    resumoAtual = self.api.getResumoImpressaoFechamento(self.id_caixa)
                    imprimeFechamentoCaixa(resumoAtual, combo_impressora.value)
                except Exception as ex:
                    print(f'[CaixaWidget] Falha ao imprimir o fechamento (já registrado): {ex}')
                    snack(self.page, 'Caixa fechado, mas não foi possível imprimir o resumo agora', erro=True)
                else:
                    snack(self.page, 'Caixa fechado')

            self.verificar()

            if self.ao_mudar:
                self.ao_mudar()

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.display('Fechar caixa', size=16),
            content=ft.Container(
                width=380,
                content=ft.Column(controls=[combo_impressora, ft.Divider(color=theme.BORDER, height=1), linhas], spacing=theme.SPACE_SM),
            ),
            actions=[
                ft.TextButton('Cancelar', on_click=lambda e: self.page.close(dlg)),
                ft.TextButton('Confirmar fechamento', on_click=confirmar),
            ],
        )

        self.page.open(dlg)
