"""Quadro de pedidos -- tela principal da interface lite. Mesma
lógica de agrupamento por status que views/delivery.py já usa
(_splitPedidosByStatus), só que desenhada como 3 colunas de cards em
vez de 3 DataTables densas. Sinal de urgência único: a barra lateral
do card "esquenta" (calma -> âmbar -> vermelha) conforme o pedido
espera, em vez de depender só do relógio escrito no canto."""

import threading
from datetime import datetime, timedelta
from typing import List

import flet as ft

from lite import theme
from lite.widgets import pill, primary_button, ghost_button, icon_button, text_field, card, snack, loading_overlay
from lite.api import LiteAPI
from lite.historico_screen import abre_historico
from lite.novo_pedido_screen import abre_novo_pedido

from base.utils import utils as _utils
from models.listaDePedido import listaDePedido

utils = _utils()

INTERVALO_REFRESH_SEG = 20

# Cards por página em cada coluna. Antes desenhava TODOS os pedidos do
# período -- com um período de vários dias eram centenas de cards
# (cada um com menu, botões...) reconstruídos e reenviados pro Flutter
# a cada refresh de 20s, e a tela inteira ia ficando lenta (abrir um
# card esperava o refresh terminar).
TAMANHO_PAGINA = 12

LANES = (
    ('confirmado', 'Confirmado'),
    ('enviado', 'Enviado'),
    ('finalizado', 'Finalizado'),
)

ORIGEM_LABEL = {
    'ifood': 'iFood',
    'zé delivery': 'Zé',
    'anotaai': 'Anota aí',
    '99food': '99!',
    'goomer': 'Goomer',
    'cardapioweb': 'Cardápio Web',
}

ORIGEM_COR = {
    'ifood': '#EA1D2C',
    'zé delivery': '#FFC400',
    'anotaai': '#5B4FE9',
    '99food': '#E6007A',
    'goomer': '#2BB673',
    'cardapioweb': '#FF7A1A',
}

# Cor do texto do selo de origem -- '#14161C' (quase preto) é o padrão,
# bom contraste nos fundos claros/pastel dos outros parceiros. O
# vermelho do iFood é escuro o bastante pra pedir texto branco em vez
# de preto (contraste mais suave, mais fácil de ler).
ORIGEM_TEXTO = {
    'ifood': '#FFFFFF',
}


def _origem_label(origem: str) -> str:
    return ORIGEM_LABEL.get((origem or '').lower(), 'Zion')


def _origem_cor(origem: str) -> str:
    return ORIGEM_COR.get((origem or '').lower(), theme.SIGNAL)


def _origem_texto(origem: str) -> str:
    return ORIGEM_TEXTO.get((origem or '').lower(), '#14161C')


# reason_id aceitos pela 99Food no /v1/order/order/cancel.
MOTIVOS_CANCELAMENTO_99 = [
    (1010, 'Item esgotado'),
    (1020, 'Loja fechada no momento'),
    (1030, 'Loja com alto volume de pedidos'),
    (1040, 'Acidente grave ou falta de energia/servico'),
    (1050, 'Cancelado por problema com o cliente'),
    (1070, 'Cardapio precisa ser atualizado'),
    (1073, 'Suspeita de fraude ou trote'),
    (1074, 'Duvidas sobre taxas ou promocoes'),
]


def _lane_de(status: str) -> str:
    if status == 'Em rota':
        return 'confirmado'
    if status in ('Motoboy retornando', 'Enviado', 'Pronto'):
        return 'enviado'
    if status in ('Cancelado', 'Finalizado'):
        return 'finalizado'
    return ''


def _idade_minutos(data_hora: str) -> int:
    try:
        dt = datetime.strptime(data_hora, '%d/%m/%Y %H:%M')
        return max(0, int((datetime.now() - dt).total_seconds() // 60))
    except (TypeError, ValueError):
        return 0


def _cor_idade(minutos: int) -> str:
    if minutos >= 30:
        return theme.AGING_HOT
    if minutos >= 15:
        return theme.AGING_WARM
    return theme.AGING_CALM


def _texto_idade(minutos: int) -> str:
    if minutos < 60:
        return f'{minutos} min'
    horas = minutos // 60
    resto = minutos % 60
    return f'{horas}h{resto:02d}'


class PedidosScreen:
    def __init__(self, page: ft.Page, api: LiteAPI, caixa=None):
        self.page = page
        self.api = api
        self.caixa = caixa

        self._transportes_cache = None
        self._parando = threading.Event()

        # Um refresh por vez -- o loop de fundo pula o ciclo se já tiver
        # um em andamento (manual ou dele mesmo), em vez de empilhar.
        self._lock_atualizar = threading.RLock()

        # Pedidos de cada coluna (já ordenados), página atual de cada uma
        # e a "assinatura" do último desenho: se o backend devolveu
        # exatamente a mesma coisa no mesmo minuto (idade dos cards em
        # minutos não mudou), o refresh não redesenha nada.
        self._pedidos_por_lane = {chave: [] for chave, _ in LANES}
        self._pagina = {chave: 0 for chave, _ in LANES}
        self._assinatura = None
        self.paginadores = {}

        hoje = datetime.now()
        self._periodo_inicial = datetime.strftime(hoje - timedelta(days=1), '%d/%m/%Y')
        self._periodo_final = datetime.strftime(hoje, '%d/%m/%Y')

        self.colunas = {}
        self.contadores = {}
        self.loading = loading_overlay()

        self.txt_filtro = text_field('Pedido ou cliente', width=220, on_submit=lambda e: self.atualizar())

        self.combo_origem = ft.Dropdown(
            label='Origem',
            options=[ft.dropdown.Option(key='Todos', text='Todas as origens')],
            value='Todos',
            width=180,
            color=theme.INK,
            label_style=ft.TextStyle(color=theme.INK_DIM, font_family=theme.FONT_BODY),
            bgcolor=theme.SURFACE_RAISED,
            border_color=theme.BORDER,
            focused_border_color=theme.SIGNAL,
            border_radius=theme.RADIUS_SM,
            on_change=lambda e: self.atualizar(),
        )

        self.combo_status = ft.Dropdown(
            label='Status',
            options=[ft.dropdown.Option(key='0', text='Todos os status')],
            value='0',
            width=180,
            color=theme.INK,
            label_style=ft.TextStyle(color=theme.INK_DIM, font_family=theme.FONT_BODY),
            bgcolor=theme.SURFACE_RAISED,
            border_color=theme.BORDER,
            focused_border_color=theme.SIGNAL,
            border_radius=theme.RADIUS_SM,
            on_change=lambda e: self.atualizar(),
        )

        self.btn_periodo = ghost_button(
            self._texto_periodo(), icon=ft.icons.CALENDAR_MONTH, on_click=lambda e: self._abre_periodo()
        )

        self.btn_novo = primary_button('Novo', icon=ft.icons.ADD, on_click=lambda e: self._abre_novo_pedido())
        self.btn_sangria = ghost_button('Sangria', icon=ft.icons.REMOVE_CIRCLE_OUTLINE, on_click=lambda e: self._abre_sangria())
        self.btn_reforco = ghost_button('Reforço', icon=ft.icons.ADD_CIRCLE_OUTLINE, on_click=lambda e: self._abre_reforco())
        self.btn_fechamento = ghost_button('Fechamento', icon=ft.icons.LOCK_OUTLINE, on_click=lambda e: self._abre_fechamento())

        self.barra_filtros = ft.Row(
            controls=[
                self.txt_filtro, self.combo_origem, self.combo_status, self.btn_periodo,
                self.btn_novo, self.btn_sangria, self.btn_reforco, self.btn_fechamento,
            ],
            spacing=theme.SPACE_SM,
            wrap=True,
        )

        for chave, titulo in LANES:
            self.colunas[chave] = ft.Column(spacing=theme.SPACE_MD, scroll=ft.ScrollMode.AUTO, expand=True)
            self.contadores[chave] = ft.Text(
                '0', font_family=theme.FONT_DISPLAY, size=13, weight=ft.FontWeight.BOLD, color=theme.INK_DIM
            )

            lbl_pagina = theme.body('', size=11, color=theme.INK_DIM)
            btn_anterior = icon_button(
                ft.icons.CHEVRON_LEFT, 'Página anterior', on_click=lambda e, c=chave: self._muda_pagina(c, -1)
            )
            btn_proxima = icon_button(
                ft.icons.CHEVRON_RIGHT, 'Próxima página', on_click=lambda e, c=chave: self._muda_pagina(c, 1)
            )

            self.paginadores[chave] = {
                'row': ft.Row(
                    controls=[btn_anterior, lbl_pagina, btn_proxima],
                    spacing=theme.SPACE_XS,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    visible=False,
                ),
                'label': lbl_pagina,
                'anterior': btn_anterior,
                'proxima': btn_proxima,
            }

        def _lane_header(chave, titulo):
            return ft.Row(
                [
                    theme.label(titulo),
                    ft.Container(
                        content=self.contadores[chave],
                        bgcolor=theme.SURFACE_RAISED,
                        padding=ft.padding.symmetric(horizontal=8, vertical=2),
                        border_radius=theme.RADIUS_PILL,
                    ),
                    ft.Container(expand=True),
                    self.paginadores[chave]['row'],
                ],
                spacing=theme.SPACE_SM,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )

        self.content = ft.Column(
            controls=[
                self.barra_filtros,
                self.loading,
                ft.Row(
                    controls=[
                        ft.Column(
                            controls=[_lane_header(chave, titulo), self.colunas[chave]],
                            spacing=theme.SPACE_MD,
                            expand=True,
                        )
                        for chave, titulo in LANES
                    ],
                    spacing=theme.SPACE_LG,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
            ],
            spacing=theme.SPACE_MD,
            expand=True,
        )

    # -- ciclo de atualização -----------------------------------------

    def iniciar(self):
        self._carrega_filtros_dinamicos()
        self.atualizar()
        threading.Thread(target=self._loop_refresh, daemon=True).start()

    def parar(self):
        self._parando.set()

    def _loop_refresh(self):
        while not self._parando.wait(INTERVALO_REFRESH_SEG):
            # Já tem refresh rodando (botão, filtro, ação num card) --
            # pula esse ciclo em vez de enfileirar outro atrás dele.
            if not self._lock_atualizar.acquire(blocking=False):
                continue

            try:
                self._atualizar(mostraCarregando=False)
            except Exception as ex:
                print(f'[PedidosScreen] falha ao atualizar: {ex}')
            finally:
                self._lock_atualizar.release()

    def _carrega_filtros_dinamicos(self):
        try:
            origens = self.api.getOrigem()
            self.combo_origem.options = [ft.dropdown.Option(key='Todos', text='Todas as origens')] + [
                ft.dropdown.Option(key=o, text=o) for o in origens
            ]
            self.combo_origem.update()
        except Exception as ex:
            print(f'[PedidosScreen] falha ao carregar origens: {ex}')

        try:
            status = self.api.getStatusPedido()
            self.combo_status.options = [ft.dropdown.Option(key='0', text='Todos os status')] + [
                ft.dropdown.Option(key=str(s.ID_STATUS), text=s.DESCRICAO) for s in status
            ]
            self.combo_status.update()
        except Exception as ex:
            print(f'[PedidosScreen] falha ao carregar status: {ex}')

    def _texto_periodo(self) -> str:
        if self._periodo_inicial == self._periodo_final:
            return self._periodo_inicial
        return f'{self._periodo_inicial} - {self._periodo_final}'

    def _abre_periodo(self):
        def _data(valor: str) -> datetime:
            return datetime.strptime(valor, '%d/%m/%Y')

        picker_inicial = ft.DatePicker(
            value=_data(self._periodo_inicial),
            first_date=datetime(2023, 1, 1),
            last_date=datetime.now(),
        )
        picker_final = ft.DatePicker(
            value=_data(self._periodo_final),
            first_date=datetime(2023, 1, 1),
            last_date=datetime.now(),
        )

        btn_inicial = ghost_button(self._periodo_inicial, icon=ft.icons.EVENT, on_click=lambda e: self.page.open(picker_inicial))
        btn_final = ghost_button(self._periodo_final, icon=ft.icons.EVENT, on_click=lambda e: self.page.open(picker_final))

        def _muda_inicial(e):
            if picker_inicial.value:
                btn_inicial.text = datetime.strftime(picker_inicial.value, '%d/%m/%Y')
                btn_inicial.update()

        def _muda_final(e):
            if picker_final.value:
                btn_final.text = datetime.strftime(picker_final.value, '%d/%m/%Y')
                btn_final.update()

        picker_inicial.on_change = _muda_inicial
        picker_final.on_change = _muda_final

        def aplicar(e):
            try:
                ini = picker_inicial.value or _data(self._periodo_inicial)
                fim = picker_final.value or _data(self._periodo_final)
            except Exception:
                snack(self.page, 'Data inválida', erro=True)
                return

            if ini > fim:
                snack(self.page, 'Data inicial não pode ser maior que a final', erro=True)
                return

            self._periodo_inicial = datetime.strftime(ini, '%d/%m/%Y')
            self._periodo_final = datetime.strftime(fim, '%d/%m/%Y')
            self.btn_periodo.text = self._texto_periodo()
            self.btn_periodo.update()
            self.page.close(dlg)
            self.atualizar()

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.display('Período', size=16),
            content=ft.Row(controls=[btn_inicial, theme.body('até'), btn_final], spacing=theme.SPACE_SM),
            actions=[
                ft.TextButton('Cancelar', on_click=lambda e: self.page.close(dlg)),
                ft.TextButton('Aplicar', on_click=aplicar),
            ],
        )

        self.page.open(dlg)

    def atualizar(self, mostraCarregando: bool = True):
        with self._lock_atualizar:
            # Atualização pedida pelo usuário (botão, filtro, período)
            # volta todas as colunas pra primeira página. As automáticas
            # (refresh de fundo, depois de despachar/finalizar...) mantêm
            # a página onde o usuário está.
            if mostraCarregando:
                self._pagina = {chave: 0 for chave, _ in LANES}
                self._assinatura = None

            self._atualizar(mostraCarregando)

    def _atualizar(self, mostraCarregando: bool):
        if mostraCarregando:
            self.loading.visible = True
            self.loading.update()

        try:
            pedidos = self.api.listaPedidos(
                filtro_texto=self.txt_filtro.value or '',
                origem=self.combo_origem.value or 'Todos',
                status_ids=[int(self.combo_status.value or 0)],
                periodo_inicial=self._periodo_inicial,
                periodo_final=self._periodo_final,
            )
        except Exception as ex:
            snack(self.page, f'Não foi possível atualizar os pedidos ({ex})', erro=True)
            pedidos = None
        finally:
            if mostraCarregando:
                self.loading.visible = False
                self.loading.update()

        if pedidos is None:
            return

        # Mesmos pedidos, mesmos dados, mesmo minuto (a idade "x min" do
        # card não mudou) -- nada pra redesenhar.
        assinatura = (
            datetime.now().strftime('%d/%m/%Y %H:%M'),
            tuple(tuple(vars(item).values()) for item in pedidos),
        )

        if assinatura == self._assinatura:
            return

        self._assinatura = assinatura

        agrupado = {chave: [] for chave, _ in LANES}

        for item in pedidos:
            chave = _lane_de(item.STATUS_PEDIDO)

            if chave:
                agrupado[chave].append(item)

        for chave, _ in LANES:
            self._pedidos_por_lane[chave] = sorted(agrupado[chave], key=lambda e: e.ORDEM or '', reverse=True)
            self._desenha_lane(chave)

        self.content.update()

    def _desenha_lane(self, chave: str):
        lista = self._pedidos_por_lane[chave]
        total = len(lista)
        totalPaginas = max(1, (total + TAMANHO_PAGINA - 1) // TAMANHO_PAGINA)
        pagina = min(max(self._pagina[chave], 0), totalPaginas - 1)
        self._pagina[chave] = pagina

        inicio = pagina * TAMANHO_PAGINA
        fim = min(inicio + TAMANHO_PAGINA, total)

        self.colunas[chave].controls = [self._card(item, chave) for item in lista[inicio:fim]]
        self.contadores[chave].value = str(total)

        pag = self.paginadores[chave]
        pag['row'].visible = totalPaginas > 1
        pag['label'].value = f'{inicio + 1}-{fim} de {total}' if total else ''
        pag['anterior'].disabled = pagina == 0
        pag['proxima'].disabled = pagina >= totalPaginas - 1

    def _muda_pagina(self, chave: str, passo: int):
        with self._lock_atualizar:
            self._pagina[chave] += passo
            self._desenha_lane(chave)

            # Só a coluna mexida (cards + cabeçalho com o paginador e o
            # contador) -- não precisa reenviar as outras duas.
            self.colunas[chave].update()
            self.paginadores[chave]['row'].update()
            self.contadores[chave].update()

    # -- card -----------------------------------------------------------

    def _card(self, item: listaDePedido, lane: str) -> ft.Container:
        minutos = _idade_minutos(item.DATA_HORA)
        corIdade = _cor_idade(minutos) if lane != 'finalizado' else theme.BORDER

        numero = item.NUMERO_PEDIDO_IFOOD or item.NUMERO_PEDIDO_DELIVERY or item.NUMERO_PEDIDO_ZE or item.NUMERO_PEDIDO

        corpo = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        pill(_origem_label(item.ORIGEM), _origem_texto(item.ORIGEM), _origem_cor(item.ORIGEM)),
                        ft.Container(expand=True),
                        theme.body(_texto_idade(minutos), size=11, color=theme.INK_DIM),
                    ],
                ),
                ft.Row(
                    controls=[
                        theme.display(f'#{numero}', size=15),
                        icon_button(
                            ft.icons.COPY_ROUNDED, 'Copiar número do pedido',
                            on_click=lambda e, n=numero: self._copiar_numero(n),
                        ),
                    ],
                    spacing=theme.SPACE_XS,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                theme.body(item.NOME_CLIENTE or 'Cliente não informado', size=13, weight=ft.FontWeight.W_600),
                theme.body(
                    f'{item.DATA_HORA} · {item.BAIRRO}' if item.BAIRRO else item.DATA_HORA,
                    size=11, color=theme.INK_DIM,
                ),
            ]
            + ([
                ft.Row(
                    controls=[
                        ft.Icon(ft.icons.DELIVERY_DINING, size=14, color=theme.INK_DIM),
                        theme.body(item.TRANSPORTE, size=11, color=theme.INK_DIM),
                    ],
                    spacing=4,
                ),
            ] if item.TRANSPORTE else [])
            + [
                ft.Row(
                    controls=[
                        theme.display(utils.currencyFormat(item.TOTAL_PEDIDO), size=15, color=theme.SIGNAL),
                        ft.Container(expand=True),
                        self._menu_overflow(item),
                    ],
                ),
            ]
            + [
                theme.body(linha, size=11, color=theme.INK_DIM)
                for linha in (item.PAGAMENTOS or '').split('\n')
                if linha
            ],
            spacing=4,
        )

        if lane == 'confirmado':
            corpo.controls.append(
                ft.Row(
                    controls=[
                        primary_button('Despachar', on_click=lambda e, it=item: self._despachar(it), expand=True),
                        ghost_button('Finalizar', on_click=lambda e, it=item: self._finalizar(it), expand=True),
                    ],
                    spacing=theme.SPACE_SM,
                )
            )
        elif lane == 'enviado':
            corpo.controls.append(
                primary_button('Finalizar', on_click=lambda e, it=item: self._finalizar(it), expand=True)
            )

        return ft.Container(
            content=ft.Row(
                controls=[
                    ft.Container(width=4, bgcolor=corIdade, border_radius=2),
                    ft.Container(content=corpo, expand=True, padding=theme.SPACE_MD),
                ],
                spacing=0,
            ),
            bgcolor=theme.SURFACE,
            border=ft.border.all(1, theme.BORDER),
            border_radius=theme.RADIUS_MD,
            on_click=lambda e, it=item: self._abre_detalhes(it),
            ink=True,
        )

    def _menu_overflow(self, item: listaDePedido) -> ft.PopupMenuButton:
        itens = [
            ft.PopupMenuItem(text='Ver detalhes / pagamento', icon=ft.icons.RECEIPT_LONG,
                              on_click=lambda e, it=item: self._abre_detalhes(it)),
            ft.PopupMenuItem(text='Imprimir', icon=ft.icons.PRINT,
                              on_click=lambda e, it=item: self._imprimir(it)),
            ft.PopupMenuItem(text='Trocar entregador', icon=ft.icons.DELIVERY_DINING,
                              on_click=lambda e, it=item: self._abre_trocar_entregador(it)),
        ]

        if item.STATUS_PEDIDO != 'Cancelado':
            itens.append(ft.PopupMenuItem())
            itens.append(
                ft.PopupMenuItem(text='Cancelar pedido', icon=ft.icons.CANCEL,
                                  on_click=lambda e, it=item: self._cancelar(it))
            )

        return ft.PopupMenuButton(
            icon=ft.icons.MORE_HORIZ,
            icon_color=theme.INK_DIM,
            items=itens,
        )

    # -- ações -------------------------------------------------------

    def _copiar_numero(self, numero):
        self.page.set_clipboard(str(numero))
        snack(self.page, f'Número #{numero} copiado')

    def _despachar(self, item: listaDePedido):
        try:
            self.api.despachaPedido(item.NUMERO_PEDIDO, item.ORIGEM)
            snack(self.page, f'Pedido #{item.NUMERO_PEDIDO} despachado')
            self.atualizar(mostraCarregando=False)
        except Exception as ex:
            snack(self.page, f'Não foi possível despachar: {ex}', erro=True)

    def _finalizar(self, item: listaDePedido):
        try:
            self.api.finalizaPedido(item.NUMERO_PEDIDO, item.NOME_CLIENTE)
            snack(self.page, f'Pedido #{item.NUMERO_PEDIDO} finalizado')
            self.atualizar(mostraCarregando=False)
        except Exception as ex:
            snack(self.page, f'Não foi possível finalizar: {ex}', erro=True)

    def _cancelar(self, item: listaDePedido):
        # Pedido 99Food: a 99 exige o motivo da lista dela no cancelamento
        # (mesma lista do views/delivery.py).
        eh99Food = (item.ORIGEM or '').strip().lower() in ('99food', '99 food')

        cb_motivo = ft.Dropdown(
            label='Motivo (99Food)',
            value='1050',
            width=380,
            options=[ft.dropdown.Option(key=str(k), text=f'{k} - {t}') for k, t in MOTIVOS_CANCELAMENTO_99],
        ) if eh99Food else None

        def confirmar(e):
            self.page.close(dlg)
            try:
                self.api.cancelaPedido(
                    item.NUMERO_PEDIDO, item.ORIGEM,
                    reason_id_99=int(cb_motivo.value) if cb_motivo is not None and cb_motivo.value else None
                )
                snack(self.page, f'Pedido #{item.NUMERO_PEDIDO} cancelado')
                self.atualizar(mostraCarregando=False)
            except Exception as ex:
                snack(self.page, f'Não foi possível cancelar: {ex}', erro=True)

        aviso = theme.body('Essa ação não pode ser desfeita.', color=theme.INK_DIM)

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.body(f'Cancelar o pedido #{item.NUMERO_PEDIDO}?', size=15, weight=ft.FontWeight.BOLD),
            content=ft.Column([aviso, cb_motivo], tight=True, spacing=12) if cb_motivo is not None else aviso,
            actions=[
                ft.TextButton('Voltar', on_click=lambda e: self.page.close(dlg)),
                ft.TextButton('Cancelar pedido', on_click=confirmar, style=ft.ButtonStyle(color=theme.STATUS_CANCELADO)),
            ],
        )

        self.page.open(dlg)

    def _imprimir(self, item: listaDePedido):
        try:
            dados = self.api.getComandaPedido(item.NUMERO_PEDIDO)

            if dados is None:
                raise Exception('pedido não encontrado')

            if dados.get('ORIGEM') == 'Goomer':
                # Mesmo cupom que o GoomerService imprime ao integrar.
                from views.comandaGoomerPrint import printComandaGoomer as printComanda
            else:
                from views.comandaPrint import printComanda

            printComanda(dados, impressora=utils.getDefaultPrinter()).imprime()
            snack(self.page, f'Impressão do pedido #{item.NUMERO_PEDIDO} enviada')
        except Exception as ex:
            snack(self.page, f'Não foi possível imprimir: {ex}', erro=True)

    def _abre_detalhes(self, item: listaDePedido):
        abre_historico(self.page, self.api, item, ao_concluir=lambda: self.atualizar(mostraCarregando=False))

    def _abre_novo_pedido(self):
        abre_novo_pedido(
            self.page, self.api, lambda: (self.caixa.id_caixa if self.caixa else 0),
            ao_salvar=lambda: self.atualizar(mostraCarregando=False)
        )

    def _abre_sangria(self):
        if self.caixa:
            self.caixa.abre_sangria()

    def _abre_reforco(self):
        if self.caixa:
            self.caixa.abre_reforco()

    def _abre_fechamento(self):
        if self.caixa:
            self.caixa.abre_fechamento()

    def _abre_trocar_entregador(self, item: listaDePedido):
        if self._transportes_cache is None:
            try:
                self._transportes_cache = self.api.listaTodosTransportes()
            except Exception:
                self._transportes_cache = []

        combo = ft.Dropdown(
            label='Entregador',
            options=[
                ft.dropdown.Option(key=t.ID_TRANSPORTE, text=t.NOME_TRANSPORTE)
                for t in self._transportes_cache
            ],
            value=item.ID_TRANSPORTE if item.ID_TRANSPORTE > 0 else None,
            color=theme.INK,
            bgcolor=theme.SURFACE_RAISED,
            border_color=theme.BORDER,
            focused_border_color=theme.SIGNAL,
            width=280,
        )

        def salvar(e):
            if combo.value is None:
                snack(self.page, 'Selecione um entregador', erro=True)
                return

            try:
                self.api.alteraTransporteDoPedido(item.NUMERO_PEDIDO, int(combo.value))
                self.page.close(dlg)
                snack(self.page, 'Entregador atualizado')
                self.atualizar(mostraCarregando=False)
            except Exception as ex:
                snack(self.page, f'Não foi possível atualizar: {ex}', erro=True)

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.body(f'Entregador do pedido #{item.NUMERO_PEDIDO}', size=15, weight=ft.FontWeight.BOLD),
            content=combo,
            actions=[
                ft.TextButton('Cancelar', on_click=lambda e: self.page.close(dlg)),
                ft.TextButton('Salvar', on_click=salvar),
            ],
        )

        self.page.open(dlg)
