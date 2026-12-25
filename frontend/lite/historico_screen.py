"""Diálogo de detalhes + pagamento de um pedido -- mesma conta que
views/delivery.py::calculaRestanteAPagar já faz (TOTAL_PRODUTOS +
VALOR_ADICIONAL + TAXA_ENTREGA - VALOR_DESCONTO, menos o que já foi
pago, arredondado em 2 casas pra não sofrer de imprecisão de float),
só numa janela mais enxuta: itens, pagamentos e o botão de concluir
na mesma tela, sem abas.

A emissão de NFC-e/NF-e usa exatamente o mesmo motor de
views/delivery.py::emiteNFCe_Zeus (Zeus/nfceZeus.py -- assina e envia
à SEFAZ, imprime o DANFE) -- nenhuma lógica fiscal nova, só um botão
novo chamando o mesmo NFCeZeus.emitirAutomatico."""

import os
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import flet as ft

from lite import theme
from lite.widgets import primary_button, ghost_button, icon_button, text_field, dropdown, snack, loading_overlay
from lite.api import LiteAPI

from base.utils import utils as _utils
from models.listaDePedido import listaDePedido
from models.pagamentoPedido import pagamentoPedido

utils = _utils()

LARGURA_ESQUERDA = 380
LARGURA_DIREITA = 540

# Linha de inclusão de item: busca | Qtde | Preço (editável).
LARGURA_QTDE = 70
LARGURA_PRECO = 120

# Linha de pagamento: forma | valor | botão Adicionar.
LARGURA_BTN_PAGTO = 130
LARGURA_JANELA = LARGURA_ESQUERDA + LARGURA_DIREITA + theme.SPACE_LG


def _so_digitos(texto: str) -> str:
    return ''.join(ch for ch in (texto or '') if ch.isdigit())


def abre_historico(page: ft.Page, api: LiteAPI, item: listaDePedido, ao_concluir=None):
    estado = {'formas': None, 'produtos': None}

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

    try:
        # As três chamadas são independentes -- em paralelo o tempo de
        # abrir o card é o da mais lenta, não a soma das três (cada uma
        # ~0,2-0,5s contra o servidor na nuvem).
        with ThreadPoolExecutor(max_workers=3) as ex_pool:
            f_pedido = ex_pool.submit(api.getPedido, item.NUMERO_PEDIDO)
            f_total = ex_pool.submit(api.getTotalPedido, item.NUMERO_PEDIDO)
            f_pagamentos = ex_pool.submit(api.listaPagamentos, item.NUMERO_PEDIDO)

        pedido = f_pedido.result()
        total = f_total.result()
        pagamentos = f_pagamentos.result()
    except Exception as ex:
        page.close(dlg)
        snack(page, f'Não foi possível carregar o pedido: {ex}', erro=True)
        return

    aPagar = round(
        (total.TOTAL_PRODUTOS or 0) + (total.VALOR_ADICIONAL or 0) + (total.TAXA_ENTREGA or 0) - (total.VALOR_DESCONTO or 0),
        2,
    )

    lista_itens = ft.Column(spacing=2)
    lista_pagamentos = ft.Column(spacing=2)
    lbl_restante = theme.display('', size=16, color=theme.SIGNAL)
    lbl_troco = theme.display('', size=16, color=theme.AGING_HOT, visible=False)
    btn_concluir = primary_button('Concluir pedido')

    combo_forma = dropdown('Forma de pagamento', options=[], width=LARGURA_DIREITA - 142 - LARGURA_BTN_PAGTO - 2 * theme.SPACE_SM)
    txt_valor = text_field('Valor', width=142)

    txt_produto = text_field('Buscar produto', width=LARGURA_DIREITA)
    combo_produto = dropdown('Produto', options=[], width=LARGURA_DIREITA)
    txt_qtde_item = text_field('Qtde', width=LARGURA_QTDE)
    txt_qtde_item.value = '1'
    # Preenchido com o preço do produto (buscaPrecoGrade) ao escolher o
    # produto/mudar a qtde; o usuário pode alterar antes de incluir.
    txt_preco_item = text_field('Preço', width=LARGURA_PRECO)

    txt_adicional = text_field('Adicional', value=str(pedido.VALOR_ADICIONAL or 0), width=130)
    txt_desconto = text_field('Desconto', value=str(pedido.VALOR_DESCONTO or 0), width=130)

    def _restante() -> float:
        pago = sum(p.VALOR_PAGO for p in pagamentos)
        return round(aPagar - pago, 2)

    def _recarrega():
        nonlocal pedido, total, aPagar
        try:
            pedido = api.getPedido(item.NUMERO_PEDIDO)
            total = api.getTotalPedido(item.NUMERO_PEDIDO)
        except Exception as ex:
            snack(page, f'Não foi possível atualizar o pedido: {ex}', erro=True)
            return

        aPagar = round(
            (total.TOTAL_PRODUTOS or 0) + (total.VALOR_ADICIONAL or 0) + (total.TAXA_ENTREGA or 0) - (total.VALOR_DESCONTO or 0),
            2,
        )
        _redesenha()

    def _salvar_valores(e):
        try:
            adicional = utils.toFloat(txt_adicional.value)
            desconto = utils.toFloat(txt_desconto.value)
        except Exception:
            snack(page, 'Valor inválido', erro=True)
            return

        try:
            api.savePedido(
                numero_pedido=item.NUMERO_PEDIDO,
                id_cliente=pedido.ID_CLIENTE,
                id_endereco=pedido.ID_ENDERECO,
                id_transporte=pedido.ID_TRANSPORTE,
                taxa_entrega=pedido.TAXA_ENTREGA,
                adicional=adicional,
                desconto=desconto,
                info_adicional=pedido.INFO_ADICIONAL,
                total_produtos=total.TOTAL_PRODUTOS,
            )
            _recarrega()
            txt_adicional.value = str(pedido.VALOR_ADICIONAL or 0)
            txt_desconto.value = str(pedido.VALOR_DESCONTO or 0)
            txt_adicional.update()
            txt_desconto.update()
            snack(page, 'Valores atualizados')
        except Exception as ex:
            snack(page, f'Não foi possível salvar: {ex}', erro=True)

    def _remove_item(i):
        def _confirma(e):
            page.close(dlg)

            if i.NUMERO_ITEM == 0:
                snack(page, 'Item ainda não sincronizado, aguarde e tente novamente', erro=True)
                return

            try:
                api.deletaItemPedido(i.NUMERO_ITEM)
                _recarrega()
            except Exception as ex:
                snack(page, f'Não foi possível remover o item: {ex}', erro=True)

        dlg = ft.AlertDialog(
            bgcolor=theme.SURFACE_RAISED,
            title=theme.body(f'Remover {i.DESCRICAO_PRODUTO}?', size=15, weight=ft.FontWeight.BOLD),
            content=theme.body('Essa ação não pode ser desfeita.', color=theme.INK_DIM),
            actions=[
                ft.TextButton('Voltar', on_click=lambda e: page.close(dlg)),
                ft.TextButton('Remover item', on_click=_confirma, style=ft.ButtonStyle(color=theme.STATUS_CANCELADO)),
            ],
        )

        return lambda e: page.open(dlg)

    def _redesenha():
        lista_itens.controls = [
            ft.Row(
                controls=[
                    theme.body(f'{int(i.QTDE)}x', size=12, color=theme.INK_DIM, width=32),
                    theme.body(i.DESCRICAO_PRODUTO, size=12, expand=True),
                    theme.body(utils.currencyFormat(i.TOTAL), size=12, color=theme.INK_DIM),
                    icon_button(ft.icons.CLOSE, 'Remover item', on_click=_remove_item(i)),
                ]
            )
            for i in pedido.ITEMS
        ] or [theme.body('Nenhum item lançado ainda', size=12, color=theme.INK_DIM)]

        def _remove(p):
            def _confirma(e):
                try:
                    api.deleteItemPagamento(p.ID_PAGAMENTO)
                    pagamentos.remove(p)
                    _redesenha()
                except Exception as ex:
                    snack(page, f'Não foi possível remover: {ex}', erro=True)

            return _confirma

        lista_pagamentos.controls = [
            ft.Row(
                controls=[
                    theme.body(p.DESCRICAO_FORMA, size=12, expand=True),
                    theme.body(utils.currencyFormat(p.VALOR_PAGO), size=12, color=theme.INK_DIM),
                    icon_button(ft.icons.CLOSE, 'Remover', on_click=_remove(p)),
                ]
            )
            for p in pagamentos
        ] or [theme.body('Nenhum pagamento registrado ainda', size=12, color=theme.INK_DIM)]

        restante = _restante()
        lbl_restante.value = f'Restante: {utils.currencyFormat(max(restante, 0))}'
        txt_valor.value = str(max(restante, 0))

        temDinheiro = any('DINHEIRO' in (p.DESCRICAO_FORMA or '').upper() for p in pagamentos)
        lbl_troco.visible = restante < 0 and temDinheiro
        lbl_troco.value = f'Troco: {utils.currencyFormat(-restante)}' if lbl_troco.visible else ''

        btn_concluir.disabled = restante > 0
        btn_concluir.update()
        lbl_restante.update()
        lbl_troco.update()
        txt_valor.update()
        lista_itens.update()
        lista_pagamentos.update()

    def _carrega_formas():
        if estado['formas'] is None:
            try:
                estado['formas'] = api.listaFormaPagto()
            except Exception:
                estado['formas'] = []

            combo_forma.options = [
                ft.dropdown.Option(key=f.ID_FORMA, text=f.DESCRICAO_FORMA) for f in estado['formas']
            ]
            combo_forma.update()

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
            txt_preco_item.update()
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
        txt_preco_item.update()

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

        combo_produto.update()

        # Só busca o preço de novo quando o produto escolhido mudou.
        if combo_produto.value != anterior:
            _sugere_preco()

    def _produto_escolhido(e=None):
        # Escolheu o produto na combo -> preço sugerido e foco na Qtde
        # (o filtro por digitação também troca o produto, mas sem evento
        # on_change -- aí o foco continua na busca).
        _sugere_preco()
        txt_qtde_item.focus()

    combo_produto.on_change = _produto_escolhido
    txt_qtde_item.on_blur = _sugere_preco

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

        try:
            preco = round(utils.toFloat(txt_preco_item.value), 2)
        except Exception:
            snack(page, 'Preço inválido', erro=True)
            return

        if preco <= 0:
            snack(page, 'Informe um preço maior que zero', erro=True)
            return

        try:
            api.addItem(item.NUMERO_PEDIDO, int(combo_produto.value), qtde, preco)
            txt_produto.value = ''
            combo_produto.options = []
            combo_produto.value = None
            txt_qtde_item.value = '1'
            txt_preco_item.value = ''
            txt_produto.update()
            combo_produto.update()
            txt_qtde_item.update()
            txt_preco_item.update()
            _recarrega()
        except Exception as ex:
            snack(page, f'Não foi possível adicionar o item: {ex}', erro=True)

    txt_produto.on_change = _filtra_produto

    def _adicionar_pagamento(e):
        _carrega_formas()

        if combo_forma.value is None:
            snack(page, 'Selecione a forma de pagamento', erro=True)
            return

        try:
            valor = utils.toFloat(txt_valor.value)
        except Exception:
            snack(page, 'Valor inválido', erro=True)
            return

        if valor <= 0:
            snack(page, 'Informe um valor maior que zero', erro=True)
            return

        descricao = next(
            (o.text for o in combo_forma.options if str(o.key) == str(combo_forma.value)), ''
        )

        try:
            rec = pagamentoPedido(
                NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                ID_PAGAMENTO=0,
                ID_FORMA=int(combo_forma.value),
                DESCRICAO_FORMA=descricao,
                VALOR_PAGO=valor,
                CODIGO_AUTORIZACAO='',
            )
            api.addItemPagamento(rec)
            pagamentos[:] = api.listaPagamentos(item.NUMERO_PEDIDO)
            _redesenha()
        except Exception as ex:
            snack(page, f'Não foi possível registrar o pagamento: {ex}', erro=True)

    def _concluir(e):
        try:
            api.finalizaPedido(item.NUMERO_PEDIDO, item.NOME_CLIENTE)
            page.close(dlg)
            snack(page, f'Pedido #{item.NUMERO_PEDIDO} concluído')

            if ao_concluir:
                ao_concluir()
        except Exception as ex:
            snack(page, f'Não foi possível concluir: {ex}', erro=True)

    btn_concluir.on_click = _concluir

    # -- fiscal (NFC-e/NF-e) -------------------------------------------

    txt_cpf = text_field('CPF/CNPJ na nota (opcional)', width=LARGURA_ESQUERDA)
    lbl_status_nfce = theme.body('', size=12, color=theme.INK_DIM)
    btn_emitir_nfce = ghost_button('Emitir NFC-e', icon=ft.icons.RECEIPT_LONG)
    btn_ver_pdf = ghost_button('Ver PDF', icon=ft.icons.PICTURE_AS_PDF)

    def _emitir_nfce(e):
        digits = _so_digitos(txt_cpf.value)

        if digits and len(digits) not in (11, 14):
            snack(page, 'CPF/CNPJ inválido', erro=True)
            return

        btn_emitir_nfce.disabled = True
        btn_ver_pdf.disabled = True
        lbl_status_nfce.value = 'Emitindo NFC-e...'
        lbl_status_nfce.color = theme.INK_DIM
        btn_emitir_nfce.update()
        btn_ver_pdf.update()
        lbl_status_nfce.update()

        try:
            from Zeus.nfceZeus import NFCeZeus

            pedidoFiscal = api.getPedido(item.NUMERO_PEDIDO)
            # editPedido não tem CPF/VALOR_TROCO -- NFCeZeus.
            # montaDadosLocaisAutomatico lê esses dois direto do objeto
            # (dataclass sem slots aceita atributo novo). Mesmo padrão de
            # views/delivery.py::emiteNFCe_Zeus.
            pedidoFiscal.CPF = digits
            pedidoFiscal.VALOR_TROCO = 0.0

            tributos = api.getTributosCompletos()

            engine = NFCeZeus(None, item.NUMERO_PEDIDO)
            engine.aoAtualizarStatus = lambda texto: _atualiza_status_nfce(texto)

            resultado = engine.emitirAutomatico(pedidoFiscal, cpf=digits, tributos=tributos, imprimir=True)
        except Exception as ex:
            print(f'[historico_screen] Erro ao emitir NFC-e: {ex}\n{traceback.format_exc()}')
            lbl_status_nfce.value = f'Erro: {ex}'
            lbl_status_nfce.color = theme.STATUS_CANCELADO
            lbl_status_nfce.update()
            btn_emitir_nfce.disabled = False
            btn_ver_pdf.disabled = False
            btn_emitir_nfce.update()
            btn_ver_pdf.update()
            return

        btn_emitir_nfce.disabled = False
        btn_ver_pdf.disabled = False
        btn_emitir_nfce.update()
        btn_ver_pdf.update()

        if resultado is None:
            lbl_status_nfce.value = 'Nota recusada pela SEFAZ -- veja o console pro motivo'
            lbl_status_nfce.color = theme.STATUS_CANCELADO
        elif resultado.get('contingencia'):
            try:
                from Zeus.filaContingenciaNFCe import filaContingenciaNFCe

                filaContingenciaNFCe.vinculaPedido(
                    resultado['numeroNF'], resultado['serieNF'], item.NUMERO_PEDIDO
                )
            except Exception:
                pass

            lbl_status_nfce.value = 'SEFAZ indisponível -- nota em contingência, será confirmada automaticamente'
            lbl_status_nfce.color = theme.AGING_WARM
        else:
            lbl_status_nfce.value = f"Autorizada: {resultado.get('dataAutorizacao', '')}"
            lbl_status_nfce.color = theme.STATUS_FINALIZADO

        lbl_status_nfce.update()

        if ao_concluir:
            ao_concluir()

    def _atualiza_status_nfce(texto: str):
        lbl_status_nfce.value = texto
        lbl_status_nfce.color = theme.INK_DIM
        try:
            lbl_status_nfce.update()
        except Exception:
            pass

    def _ver_pdf(e):
        try:
            from Zeus.nfceZeus import NFCeZeus

            caminho = NFCeZeus(None, item.NUMERO_PEDIDO).gerarPdfHistorico(item.NUMERO_PEDIDO)
        except Exception as ex:
            snack(page, f'Erro ao gerar o PDF da NFC-e: {ex}', erro=True)
            return

        if not caminho:
            snack(page, 'Nota não encontrada ou não autorizada', erro=True)
            return

        os.startfile(caminho)

    btn_emitir_nfce.on_click = _emitir_nfce
    btn_ver_pdf.on_click = _ver_pdf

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

    coluna_esquerda = ft.Column(
        controls=[
            theme.body(item.NOME_CLIENTE, size=14, weight=ft.FontWeight.W_600),
            theme.body(item.TELEFONE or '', size=12, color=theme.INK_DIM),
            theme.body(item.ENDERECO or 'Retirada no balcão', size=12, color=theme.INK_DIM),
            ft.Divider(color=theme.BORDER, height=1),
            theme.label('Fiscal'),
            txt_cpf,
            ft.Row(controls=[btn_emitir_nfce, btn_ver_pdf], spacing=theme.SPACE_SM),
            lbl_status_nfce,
        ],
        spacing=theme.SPACE_SM,
        width=LARGURA_ESQUERDA,
    )

    coluna_direita = ft.Column(
        controls=[
            theme.label('Itens'),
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
            ft.Row(
                controls=[
                    txt_adicional, txt_desconto,
                    icon_button(ft.icons.SAVE, 'Salvar adicional/desconto', on_click=_salvar_valores),
                ],
                spacing=theme.SPACE_SM,
            ),
            ft.Divider(color=theme.BORDER, height=1),
            theme.label('Pagamentos'),
            # Ordem: forma/valor/adicionar -> pagamentos já lançados.
            ft.Row(
                controls=[
                    combo_forma, txt_valor,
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
                # Área rolável -- identificação/fiscal + itens/pagamentos.
                # Altura fixa pra sobrar espaço garantido pro rodapé
                # (restante/troco/Concluir), que fica sempre visível e
                # fora do scroll.
                ft.Container(
                    height=460,
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    theme.display(f'Pedido #{item.NUMERO_PEDIDO}', size=18),
                                    ft.Container(expand=True),
                                    theme.body(item.STATUS_PEDIDO, size=12, color=theme.INK_DIM),
                                ]
                            ),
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
                    controls=[
                        ft.Row(controls=[lbl_restante, lbl_troco], spacing=theme.SPACE_SM),
                        btn_concluir,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=theme.SPACE_SM,
            tight=True,
        ),
    )

    dlg.content = conteudo
    dlg.update()
    _carrega_formas()
    _redesenha()

    # Janela aberta: cursor já na busca de produto.
    txt_produto.focus()
