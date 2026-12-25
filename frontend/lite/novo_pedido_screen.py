"""Lançamento manual de pedido -- mesma lógica de
views/delivery.py::preparaNovoPedido/saveNovoPedido (busca de cliente/
endereço/transporte cadastrados, itens com preço vindo de
buscaPrecoGrade, pagamento) só que tudo guardado localmente até o
"Salvar pedido": nada é postado no backend (addItem/addItemPagamento)
antes disso -- um POST só em /saveOrder no final, igual ao app antigo.

Simplificação consciente: sem a fila de gravação offline
(filaGravacoes.salvarEEnviar) nem a impressão automática do pedido ao
salvar (impressaoFiscal/impressaoNaoFiscal/comboNumeroImpressora,
amarrados à impressora física configurada em prefs.json) -- quem
precisar de DANFE/comanda usa os botões de impressão/NFC-e já
existentes na tela de histórico depois de salvar."""

import time

import flet as ft

from lite import theme
from lite.widgets import primary_button, ghost_button, icon_button, text_field, dropdown, snack, loading_overlay
from lite.api import LiteAPI

from base.utils import utils as _utils
from models.itemPedido import itemPedido

utils = _utils()

LARGURA_ESQUERDA = 380
LARGURA_DIREITA = 540

# Linha de inclusão de item: busca | Qtde | Preço (editável).
LARGURA_QTDE = 70
LARGURA_PRECO = 120

# Linha de pagamento: forma | valor | botão Adicionar.
LARGURA_BTN_PAGTO = 130
LARGURA_JANELA = LARGURA_ESQUERDA + LARGURA_DIREITA + theme.SPACE_LG


def abre_novo_pedido(page: ft.Page, api: LiteAPI, get_id_caixa, ao_salvar=None):
    estado = {
        'produtos': None,
        'formas': None,
        'transportes': None,
        'ultimo_filtro_cliente': None,
        'ultimo_filtro_endereco': None,
        'montado': False,
    }

    itens = []
    pagamentos = []

    def _att(ctrl):
        # Os carregamentos iniciais (transporte/forma/cliente/endereço)
        # rodam enquanto o diálogo ainda mostra só o loading_overlay --
        # chamar .update() num controle que ainda não foi adicionado à
        # página derruba a chamada (AssertionError, silencioso dentro do
        # executor do Flet) e a janela fica parada no loading pra
        # sempre. Os valores já ficam setados no objeto Python de
        # qualquer forma; o dlg.update() do final manda tudo de uma vez.
        if estado['montado']:
            ctrl.update()

    txt_cliente = text_field('Buscar cliente', value='CONSUMIDOR FINAL', width=LARGURA_ESQUERDA)
    combo_cliente = dropdown('Cliente', options=[], width=LARGURA_ESQUERDA)

    txt_endereco = text_field('Filtrar endereço (opcional)', width=LARGURA_ESQUERDA)
    combo_endereco = dropdown('Endereço', options=[], width=LARGURA_ESQUERDA)

    combo_transporte = dropdown('Entregador (opcional)', options=[], width=LARGURA_ESQUERDA)

    txt_info_adicional = text_field('Informações adicionais (opcional)', width=LARGURA_ESQUERDA)

    txt_produto = text_field('Buscar produto', width=LARGURA_DIREITA)
    combo_produto = dropdown('Produto', options=[], width=LARGURA_DIREITA)
    txt_qtde_item = text_field('Qtde', value='1', width=LARGURA_QTDE)
    # Preenchido com o preço do produto (buscaPrecoGrade) ao escolher o
    # produto/mudar a qtde; o usuário pode alterar antes de incluir.
    txt_preco_item = text_field('Preço', width=LARGURA_PRECO)

    lista_itens = ft.Column(spacing=2)

    combo_forma = dropdown('Forma de pagamento', options=[], width=LARGURA_DIREITA - 142 - LARGURA_BTN_PAGTO - 2 * theme.SPACE_SM)
    txt_valor_pagamento = text_field('Valor', width=142)

    lista_pagamentos = ft.Column(spacing=2)

    largura_valor = (LARGURA_DIREITA - 2 * theme.SPACE_SM) // 3
    txt_taxa_entrega = text_field('Taxa de entrega', value='0', width=largura_valor)
    txt_adicional = text_field('Adicional', value='0', width=largura_valor)
    txt_desconto = text_field('Desconto', value='0', width=largura_valor)

    lbl_soma = theme.body('Produtos: R$ 0,00', size=12, color=theme.INK_DIM)
    lbl_total = theme.display('Total: R$ 0,00', size=16)
    lbl_restante = theme.display('', size=16, color=theme.SIGNAL)
    lbl_troco = theme.display('', size=16, color=theme.AGING_HOT, visible=False)

    btn_salvar = primary_button('Salvar pedido')

    # -- totais -----------------------------------------------------

    def _total_produtos() -> float:
        return round(sum(i['item'].VALOR_TOTAL for i in itens), 2)

    def _total_pedido() -> float:
        try:
            taxa = utils.toFloat(txt_taxa_entrega.value)
            adicional = utils.toFloat(txt_adicional.value)
            desconto = utils.toFloat(txt_desconto.value)
        except Exception:
            taxa = adicional = desconto = 0

        return round(_total_produtos() + adicional + taxa - desconto, 2)

    def _restante() -> float:
        pago = sum(p['VALOR_PAGO'] for p in pagamentos)
        return round(_total_pedido() - pago, 2)

    def _recalcula_totais():
        lbl_soma.value = f'Produtos: {utils.currencyFormat(_total_produtos())}'
        lbl_total.value = f'Total: {utils.currencyFormat(_total_pedido())}'

        restante = _restante()
        lbl_restante.value = f'Restante: {utils.currencyFormat(max(restante, 0))}'

        temDinheiro = any('DINHEIRO' in (p['DESCRICAO_FORMA'] or '').upper() for p in pagamentos)
        lbl_troco.visible = restante < 0 and temDinheiro
        lbl_troco.value = f'Troco: {utils.currencyFormat(-restante)}' if lbl_troco.visible else ''

        _att(lbl_soma)
        _att(lbl_total)
        _att(lbl_restante)
        _att(lbl_troco)

    def _recalcula(e=None):
        _recalcula_totais()

    txt_taxa_entrega.on_change = _recalcula
    txt_adicional.on_change = _recalcula
    txt_desconto.on_change = _recalcula

    # -- cliente / endereço / transporte -------------------------------

    def _busca_cliente(e=None):
        termo = (txt_cliente.value or '').strip()

        if len(termo) < 2 or termo == estado['ultimo_filtro_cliente']:
            return

        try:
            resultado = api.buscaCliente(termo)
        except Exception as ex:
            snack(page, f'Não foi possível buscar clientes: {ex}', erro=True)
            return

        combo_cliente.options = [
            ft.dropdown.Option(key=c.ID_CLIENTE, text=f'{c.NOME_CLIENTE}, Tel.: {c.TELEFONE_CLIENTE}')
            for c in resultado
        ]

        if resultado:
            combo_cliente.value = resultado[0].ID_CLIENTE
            estado['ultimo_filtro_cliente'] = termo
            _busca_endereco()
        else:
            combo_cliente.value = None

        _att(combo_cliente)

    def _busca_endereco(e=None):
        if combo_cliente.value is None:
            return

        idCliente = int(combo_cliente.value)
        termo = (txt_endereco.value or '').strip()
        chave = (idCliente, termo)

        if chave == estado['ultimo_filtro_endereco']:
            return

        try:
            resultado = api.buscaEndereco(idCliente, termo)
        except Exception as ex:
            snack(page, f'Não foi possível buscar endereços: {ex}', erro=True)
            return

        combo_endereco.options = [
            ft.dropdown.Option(
                key=end.ID_ENDERECO,
                text=f'{end.ENDERECO} {end.NUMERO_ENDERECO} {end.COMPLEMENTO_ENDERECO}'.strip(),
            )
            for end in resultado
        ]

        if resultado:
            combo_endereco.value = resultado[0].ID_ENDERECO
            estado['ultimo_filtro_endereco'] = chave
        else:
            combo_endereco.value = None

        _att(combo_endereco)

    def _muda_cliente(e):
        combo_endereco.options = []
        combo_endereco.value = None
        estado['ultimo_filtro_endereco'] = None
        _att(combo_endereco)
        _busca_endereco()

    txt_cliente.on_change = _busca_cliente
    txt_endereco.on_change = _busca_endereco
    combo_cliente.on_change = _muda_cliente

    def _carrega_transportes():
        if estado['transportes'] is None:
            try:
                estado['transportes'] = api.listaTodosTransportes()
            except Exception:
                estado['transportes'] = []

            combo_transporte.options = [
                ft.dropdown.Option(key=t.ID_TRANSPORTE, text=t.NOME_TRANSPORTE) for t in estado['transportes']
            ]
            _att(combo_transporte)

    # -- itens ----------------------------------------------------------

    def _carrega_produtos():
        if estado['produtos'] is None:
            try:
                estado['produtos'] = api.getListaDeProdutos()
            except Exception:
                estado['produtos'] = []

    def _sugere_preco(e=None):
        """Preço do produto escolhido para a qtde informada -> campo Preço.
        O usuário pode sobrescrever; vale o que estiver no campo ao incluir."""
        if combo_produto.value is None:
            txt_preco_item.value = ''
            _att(txt_preco_item)
            return

        try:
            qtde = int(utils.toFloat(txt_qtde_item.value)) or 1
        except Exception:
            qtde = 1

        try:
            preco = api.buscaPrecoGrade(int(combo_produto.value), qtde)
        except Exception:
            preco = None

        txt_preco_item.value = f'{float(preco):.2f}' if preco is not None else ''
        _att(txt_preco_item)

    def _filtra_produto(e):
        _carrega_produtos()
        filtro = (txt_produto.value or '').strip().upper()
        anterior = combo_produto.value

        if not filtro:
            combo_produto.options = []
            combo_produto.value = None
        else:
            encontrados = utils.applyManyFilters_itemProduct(filtro, estado['produtos'])
            combo_produto.options = [
                ft.dropdown.Option(key=p.ID_PRODUTO, text=p.DESCRICAO_PRODUTO.upper()) for p in encontrados[:30]
            ]
            combo_produto.value = combo_produto.options[0].key if combo_produto.options else None

        _att(combo_produto)

        # Só busca o preço de novo quando o produto escolhido mudou -- não
        # a cada letra digitada.
        if combo_produto.value != anterior:
            _sugere_preco()

    txt_produto.on_change = _filtra_produto
    def _produto_escolhido(e=None):
        # Escolheu o produto na combo -> preço sugerido e foco na Qtde
        # (o filtro por digitação também troca o produto, mas sem evento
        # on_change -- aí o foco continua na busca).
        _sugere_preco()
        txt_qtde_item.focus()

    combo_produto.on_change = _produto_escolhido
    # Preço de grade pode depender da qtde -- atualiza ao sair do campo.
    txt_qtde_item.on_blur = _sugere_preco

    def _redesenha_itens():
        def _remove(idx):
            def _clique(e):
                itens.pop(idx)
                _redesenha_itens()

            return _clique

        lista_itens.controls = [
            ft.Row(
                controls=[
                    theme.body(f"{int(i['item'].QTDE)}x", size=12, color=theme.INK_DIM, width=32),
                    theme.body(i['descricao'], size=12, expand=True),
                    theme.body(utils.currencyFormat(i['item'].VALOR_TOTAL), size=12, color=theme.INK_DIM),
                    icon_button(ft.icons.CLOSE, 'Remover item', on_click=_remove(idx)),
                ]
            )
            for idx, i in enumerate(itens)
        ] or [theme.body('Nenhum item lançado ainda', size=12, color=theme.INK_DIM)]

        _att(lista_itens)
        _recalcula_totais()

    def _adicionar_item(e):
        if combo_produto.value is None:
            snack(page, 'Selecione um produto', erro=True)
            return

        try:
            qtde = int(utils.toFloat(txt_qtde_item.value))
        except Exception:
            snack(page, 'Quantidade inválida', erro=True)
            return

        if qtde <= 0:
            snack(page, 'Informe uma quantidade maior que zero', erro=True)
            return

        idProduto = int(combo_produto.value)
        produtoEncontrado = next((p for p in (estado['produtos'] or []) if p.ID_PRODUTO == idProduto), None)

        if produtoEncontrado is None:
            snack(page, 'Produto não encontrado', erro=True)
            return

        # Preço digitado/ajustado pelo usuário (sugerido por buscaPrecoGrade).
        try:
            preco = round(utils.toFloat(txt_preco_item.value), 2)
        except Exception:
            snack(page, 'Preço inválido', erro=True)
            return

        if preco <= 0:
            snack(page, 'Informe um preço maior que zero', erro=True)
            return

        itens.append({
            'descricao': produtoEncontrado.DESCRICAO_PRODUTO,
            'item': itemPedido(
                NUMERO_ITEM=0,
                NUMERO_PEDIDO=0,
                ID_PRODUTO=idProduto,
                CODIGO_PRODUTO='',
                QTDE=qtde,
                PRECO_UNITARIO=float(preco),
                VALOR_TOTAL=round(float(preco) * qtde, 2),
                ID_TRIBUTO=0,
                OBS_ITEM='',
                ID_ITEM_LOCAL=0,
                ID_TERMINAL=0,
            ),
        })

        txt_produto.value = ''
        combo_produto.options = []
        combo_produto.value = None
        txt_qtde_item.value = '1'
        txt_preco_item.value = ''
        _att(txt_produto)
        _att(combo_produto)
        _att(txt_qtde_item)
        _att(txt_preco_item)

        _redesenha_itens()

    # -- pagamentos -------------------------------------------------

    def _carrega_formas():
        if estado['formas'] is None:
            try:
                estado['formas'] = api.listaFormaPagto()
            except Exception:
                estado['formas'] = []

            combo_forma.options = [
                ft.dropdown.Option(key=f.ID_FORMA, text=f.DESCRICAO_FORMA) for f in estado['formas']
            ]
            _att(combo_forma)

    def _redesenha_pagamentos():
        def _remove(idx):
            def _clique(e):
                pagamentos.pop(idx)
                _redesenha_pagamentos()

            return _clique

        lista_pagamentos.controls = [
            ft.Row(
                controls=[
                    theme.body(p['DESCRICAO_FORMA'], size=12, expand=True),
                    theme.body(utils.currencyFormat(p['VALOR_PAGO']), size=12, color=theme.INK_DIM),
                    icon_button(ft.icons.CLOSE, 'Remover', on_click=_remove(idx)),
                ]
            )
            for idx, p in enumerate(pagamentos)
        ] or [theme.body('Nenhum pagamento registrado ainda', size=12, color=theme.INK_DIM)]

        _att(lista_pagamentos)
        _recalcula_totais()

    def _adicionar_pagamento(e):
        _carrega_formas()

        if combo_forma.value is None:
            snack(page, 'Selecione a forma de pagamento', erro=True)
            return

        try:
            valor = utils.toFloat(txt_valor_pagamento.value)
        except Exception:
            snack(page, 'Valor inválido', erro=True)
            return

        if valor <= 0:
            snack(page, 'Informe um valor maior que zero', erro=True)
            return

        descricao = next(
            (o.text for o in combo_forma.options if str(o.key) == str(combo_forma.value)), ''
        )

        pagamentos.append({'DESCRICAO_FORMA': descricao, 'VALOR_PAGO': valor})
        _redesenha_pagamentos()

    # -- salvar -------------------------------------------------------

    def _salvar(e):
        idCaixa = get_id_caixa() or 0

        if not idCaixa:
            snack(page, 'É necessário abrir o caixa antes de salvar um pedido novo', erro=True)
            return

        if combo_cliente.value is None:
            snack(page, 'Selecione o cliente antes de salvar', erro=True)
            return

        if combo_endereco.value is None:
            snack(page, 'Selecione o endereço do cliente antes de salvar', erro=True)
            return

        if not itens:
            snack(page, 'Adicione ao menos um item ao pedido antes de salvar', erro=True)
            return

        if not pagamentos:
            snack(page, 'Adicione ao menos um pagamento ao pedido antes de salvar', erro=True)
            return

        if _restante() > 0:
            snack(page, 'Total de pagamento(s) insuficiente para concluir', erro=True)
            return

        nomeCliente = next(
            (o.text for o in combo_cliente.options if str(o.key) == str(combo_cliente.value)), ''
        )
        telefoneCliente = ''

        if 'Tel.:' in nomeCliente:
            partes = nomeCliente.split('Tel.:')
            nomeCliente = partes[0].replace(',', '').strip()
            telefoneCliente = partes[1].strip() if len(partes) > 1 else ''

        enderecoCliente = next(
            (o.text for o in combo_endereco.options if str(o.key) == str(combo_endereco.value)), ''
        )

        idTransporte = int(combo_transporte.value) if combo_transporte.value else 0

        try:
            taxa = utils.toFloat(txt_taxa_entrega.value)
            adicional = utils.toFloat(txt_adicional.value)
            desconto = utils.toFloat(txt_desconto.value)
        except Exception:
            snack(page, 'Verifique os valores de taxa/adicional/desconto', erro=True)
            return

        try:
            api.saveOrder(
                id_caixa=idCaixa,
                id_cliente=int(combo_cliente.value),
                nome_cliente=nomeCliente,
                telefone_cliente=telefoneCliente,
                endereco_cliente=enderecoCliente,
                id_endereco=int(combo_endereco.value),
                id_transporte=idTransporte,
                itens=[i['item'] for i in itens],
                pagamentos=pagamentos,
                taxa_entrega=taxa,
                adicional=adicional,
                desconto=desconto,
                info_adicional=txt_info_adicional.value or '',
                total_produtos=_total_produtos(),
                total_pedido=_total_pedido(),
            )
            page.close(dlg)
            snack(page, 'Pedido salvo')

            if ao_salvar:
                ao_salvar()
        except Exception as ex:
            snack(page, f'Não foi possível salvar o pedido: {ex}', erro=True)

    btn_salvar.on_click = _salvar

    coluna_esquerda = ft.Column(
        controls=[
            theme.label('Cliente'),
            txt_cliente,
            combo_cliente,
            theme.label('Endereço'),
            txt_endereco,
            combo_endereco,
            theme.label('Entregador'),
            combo_transporte,
            ft.Divider(color=theme.BORDER, height=1),
            theme.label('Dados adicionais'),
            txt_info_adicional,
        ],
        spacing=theme.SPACE_SM,
        width=LARGURA_ESQUERDA,
    )

    grid_itens = ft.Container(
        content=lista_itens,
        bgcolor=theme.BORDER,
        border_radius=theme.RADIUS_SM,
        padding=theme.SPACE_SM,
    )

    grid_pagamentos = ft.Container(
        content=lista_pagamentos,
        bgcolor=theme.BORDER,
        border_radius=theme.RADIUS_SM,
        padding=theme.SPACE_SM,
    )

    coluna_direita = ft.Column(
        controls=[
            theme.label('Produtos'),
            # Ordem de lançamento: busca -> produto -> qtde/preço/adicionar
            # -> itens já lançados.
            txt_produto,
            combo_produto,
            ft.Row(
                controls=[
                    txt_qtde_item, txt_preco_item,
                    ghost_button('Adicionar item', on_click=_adicionar_item, icon=ft.icons.ADD),
                ],
                spacing=theme.SPACE_SM,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            grid_itens,
            lbl_soma,
            ft.Divider(color=theme.BORDER, height=1),
            ft.Row(controls=[txt_taxa_entrega, txt_adicional, txt_desconto], spacing=theme.SPACE_SM),
            ft.Divider(color=theme.BORDER, height=1),
            theme.label('Pagamentos'),
            # Ordem: forma/valor/adicionar -> pagamentos já lançados.
            ft.Row(
                controls=[
                    combo_forma, txt_valor_pagamento,
                    ghost_button('Adicionar', on_click=_adicionar_pagamento, icon=ft.icons.ADD),
                ],
                spacing=theme.SPACE_SM,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            grid_pagamentos,
        ],
        spacing=theme.SPACE_SM,
        width=LARGURA_DIREITA,
    )

    conteudo = ft.Container(
        width=LARGURA_JANELA,
        content=ft.Column(
            controls=[
                # Área rolável -- cliente/endereço/entregador/itens/
                # pagamento. Altura fixa pra sobrar espaço garantido pro
                # rodapé (total/restante/Salvar), que fica sempre visível
                # e fora do scroll.
                ft.Container(
                    height=460,
                    content=ft.Column(
                        controls=[
                            theme.display('Novo pedido', size=18),
                            ft.Divider(color=theme.BORDER, height=1),
                            ft.Row(
                                controls=[
                                    coluna_esquerda,
                                    ft.VerticalDivider(color=theme.BORDER, width=theme.SPACE_LG),
                                    coluna_direita,
                                ],
                                spacing=0,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                            ),
                        ],
                        spacing=theme.SPACE_SM,
                        scroll=ft.ScrollMode.AUTO,
                        tight=True,
                    ),
                ),
                ft.Divider(color=theme.BORDER, height=1),
                ft.Row(
                    controls=[lbl_total, ft.Row(controls=[lbl_restante, lbl_troco], spacing=theme.SPACE_SM)],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                btn_salvar,
            ],
            spacing=theme.SPACE_SM,
            tight=True,
        ),
    )

    dlg = ft.AlertDialog(
        bgcolor=theme.SURFACE_RAISED,
        content=ft.Container(width=LARGURA_JANELA, height=240, content=loading_overlay(True)),
        on_dismiss=lambda e: None,
    )

    page.open(dlg)

    # Contra um backend local (latência ~0), o carregamento inteiro termina
    # mais rápido que um frame de tela -- o loading nunca chega a ser
    # pintado antes do conteúdo final substituir. Essa pausa garante que
    # ele apareça de forma perceptível, mesmo contra um backend rápido.
    time.sleep(0.25)

    _carrega_transportes()
    _carrega_formas()
    _busca_cliente()
    _redesenha_itens()
    _redesenha_pagamentos()

    dlg.content = conteudo
    dlg.update()
    estado['montado'] = True

    # Janela aberta: cursor já na busca de produto.
    txt_produto.focus()
