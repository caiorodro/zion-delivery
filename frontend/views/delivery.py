import asyncio
from dataclasses import asdict
from datetime import date, datetime, timedelta
import json
import os
import time
import traceback
from typing import List

import flet as ft
import pyperclip

def registraErro(contexto: str) -> str:
    detalhe = f'{contexto}\n{traceback.format_exc()}'
    print(detalhe)

    try:
        os.makedirs('log', exist_ok=True)
        caminho = os.path.join('log', f'erro_{datetime.now():%d%m%Y%H%M%S}.txt')

        with open(caminho, 'w', encoding='utf-8') as fi:
            fi.write(detalhe)

        return caminho
    except Exception:
        return ''

from api.caixa import caixa as apiCaixa
from base.reconfig import Reconfig
from base.server import zionAPI
from base.utils import utils

from views.comandaPrint import printComanda as comandaPrint

from Zeus.nfceZeus import NFCeZeus
from Zeus.filaContingenciaNFCe import filaContingenciaNFCe

from fila.filaGravacoes import filaGravacoes

from models.Cliente_Endereco_Transporte import Cliente_Endereco_Transporte
from models.comboCliente import comboCliente
from models.comboEndereco import comboEndereco
from models.comboProduto import comboProduto
from models.comboTransporte import comboTransporte
from models.conclusaoPagamento import conclusaoPagamento
from models.dadosAnotaAi import dadosAnotaAi
from models.dadosPedido import dadosPedido
from models.OrderZion import Order
from models.editPedido import editPedido, editItemPedido, editPedidoPagamento
from models.emissaoNFCe import emissaoNFCe
from models.filtroCliente import filtroCliente
from models.filtroEndereco import filtroEndereco
from models.filtroFormaPagto import filtroFormaPagto
from models.filtroIDPagamento import filtroIDPagamento
from models.filtroNumeroPedido import filtroNumeroPedido
from models.filtroPedido import filtroPedido
from models.filtroPedidoDelivery import filtroPedidoDelivery
from models.filtroTransporte import filtroTransporte
from models.fiscalCliente import fiscalCliente
from models.itemPedido import itemPedido
from models.itemTributo import itemTributo
from models.listaDeEmpresa import listaDeEmpresa
from models.listaDePedido import listaDePedido
from models.listaFormaPagto import listaFormaPagto
from models.impressaoPedido import IMPRESSAO_PEDIDO
from models.NFCe_Processada import NFCe_Processada
from models.numeroItemPedido import numeroItemPedido
from models.pagamentoPedido import pagamentoPedido
from models.pedido import pedido
from models.pedidoPagamento import pedidoPagamento
from models.pedidoCaixa import pedidoCaixa
from models.pedidoCliente import pedidoCliente
from models.pedidoTransporte import pedidoTransporte
from models.prefs import prefs
from models.senhaReset import senhaReset
from models.statusDePedido import statusDePedido
from models.TOTAL_PEDIDO import TOTAL_PEDIDO
from models.ultimosCaixas import ultimosCaixas

from style.zControls import (
    zLabel,  
    zTextCell, 
    zTextCellHide, 
    zValueCell, 
    zButton,
    zBanner, 
    zIconButton, 
    zValueInput,
    zButtonEditCliente,
    zTextPassword,
    zAlert, 
    zTextInputPagamento, 
    zLabelCard, 
    zLabelEditPedido, 
    zAlert_YesNo_Async, 
    zButtonDeletePagamentoPedido, 
    zAlert_YesNo_Pagamento, 
    zAlert_YesNo, 
    zLabelNFCe, 
    zButtonDeleteItemPedido, 
    zLabelDelivery,
    zTextInputCliente,
    zDarkButton,
    zNumberCell,
    zComboTributoCell,
    zValueInputCliente,
    setButtonsDisabled,
    toggleButtonsDisabled
)

from views.caixa import caixa, fechamentoCaixa, sangria, reforco
from views.gaveta import gavetaDeCaixa

class delivery:

    def __init__(self, pg: ft.Page):
        self.api = zionAPI()
        self.page = pg
        self.impressoraPedido = utils.getDefaultPrinter()

        # apiCaixa() antes era recriado em getCaixa() a cada abertura do
        # fechamento de caixa, relendo cfg/prefServer.json do disco à
        # toa. Uma instância só, reaproveitada pela tela inteira.
        self.cx = apiCaixa()

        # Fila de notas emitidas em contingência (SEFAZ fora do ar) --
        # thread em background que reprocessa Zeus/XMLs/contingencia/*.json
        # a cada 60s com backoff exponencial. Mesmo padrão do
        # Zion_PDV_Nativo (views/caixa.py, initControls).
        filaContingenciaNFCe.iniciarThreadDeEnvio()

        # Fila de notas JÁ autorizadas pela SEFAZ cujo POST pro backend
        # (finalizaNFCe_V2) falhou na hora -- reenvia sozinha quando o
        # backend voltar (ver Zeus/filaAtualizacaoNFCe.py).
        from Zeus.filaAtualizacaoNFCe import filaAtualizacaoNFCe
        filaAtualizacaoNFCe.iniciarThreadDeEnvio()

        # Fila de gravações de pedido (item, pagamento, conclusão,
        # cancelamento, status) que falharam por falta de conexão --
        # reenvia sozinha quando a rede voltar (fila/filaGravacoes.py).
        def _sincronizaFilaGravacoes():
            try:
                asyncio.run(self.atualizaListaDePedidos())
            except Exception as ex:
                print(f'[delivery] Falha ao atualizar lista após sincronizar fila: {ex}')

        filaGravacoes.aoSincronizar = _sincronizaFilaGravacoes
        filaGravacoes.iniciarThreadDeEnvio()

        self.initControls()

    def dismiss_Qtde(self):
        self.janelaAberta = False

    def autorizaFechamentoCaixa(self):

        if not self.prefs.SENHA_PARA_FECHAMENTO:
            self.abreJanelaFechamentoCaixa()
            return

        def onFocusItem(e):

            if e.control.name == self.txtSenhaFC.name:
                self.focusItem = self.txtSenhaFC.name
                return

        label1 = zLabel("Informe a senha")
        label1.bgcolor = ft.colors.TRANSPARENT
        label1.color = "#2E3349"
        label1.style = ft.TextStyle(weight=ft.FontWeight.BOLD, size=16)

        self.txtSenhaFC = zTextInputPagamento("")
        self.txtSenhaFC.name = "txtSenhaFC"
        self.txtSenhaFC.password = True
        self.txtSenhaFC.value = ''
        self.txtSenhaFC.width = 200
        self.txtSenhaFC.on_focus = onFocusItem

        btnSave = zIconButton()
        btnSave.bgcolor = "#2E3349"
        btnSave.icon = ft.icons.CHECK
        btnSave.icon_color = ft.colors.BLUE_200
        btnSave.tooltip = ft.Tooltip("Ok")

        btnSave.on_click = lambda e: self.checaSenhaFechamento()

        self.dlgCheckFechamento = ft.AlertDialog(
            bgcolor=ft.colors.WHITE70,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.PASSWORD, 
                color=ft.colors.BLUE_900
            ),
            content=ft.Container(
                width=300,
                content=ft.Column(
                    controls=[
                        ft.Row(
                            [label1]
                        ),
                        ft.Row(
                            [self.txtSenhaFC, btnSave],
                            spacing=15,
                            alignment=ft.MainAxisAlignment.START,
                        ),
                    ],
                    scroll=True
                ),
            ),
            on_dismiss=lambda e: self.dismiss_Qtde()
        )

        self.page.open(self.dlgCheckFechamento)
        self.txtSenhaFC.value = ''
        self.txtSenhaFC.update()
        self.txtSenhaFC.focus()

    def checaSenhaReset(self, senha : senhaReset) -> bool:

        result = self.api.makeRequest(
            "post", 
            f"{self.api.url}checaSenhaReset", 
            senha.__dict__
        )

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.api.url} está funcionando"
            )

        retorno = False

        if result.status_code == 200:
            retorno = True if result.text == 'true' else False

        return retorno

    def checaSenhaFechamento(self):
        result = self.checaSenhaReset(
            senhaReset(
                SENHA=self.txtSenhaFC.value
            )
        )

        self.focusItemPagamento = ''

        if not result:
            self.showAlert('Senha incorreta')
            return
        
        self.page.close(self.dlgCheckFechamento)
        self.abreJanelaFechamentoCaixa()

    def handleSenhaFechamento(self, e: ft.KeyboardEvent) -> bool:
        keyPressed = e.key
        if keyPressed == "Enter":
            try:
                if self.focusItemPagamento == self.txtSenhaFC.name:
                    self.checaSenhaFechamento()
                    return True
            except:
                return False
            
        try:
            if self.focusItemPagamento == self.txtSenhaFC.name:
                return True
        except:
            return False

    def on_keyboard(self, e: ft.KeyboardEvent):

        keyPressed = e.key

        if keyPressed == 'F3':
            try:
                gavetaDeCaixa().abreGaveta()
            except Exception:
                pass
            return

        if keyPressed == 'Tab':
            try:
                if self.focusItem == self.objHistorico.comboProdutoPedido.name:
                    self.objHistorico.txtQtdeItem.focus()

                elif self.focusItem == self.objHistorico.comboPagamento.name:
                    self.objHistorico.txtValorPagoPedido.focus()
            except:
                pass

        if keyPressed == 'Enter':

            if self.focusItem == self.txtFiltro.name:
                asyncio.run(
                    self.atualizaListaDePedidos()
                )

            try:
                if self.focusItem == self.txtSenhaFC.name:
                    self.checaSenhaFechamento()
                
                elif self.focusItem == self.objHistorico.txtFiltroProduto.name:
                    self.objHistorico.comboProdutoPedido.focus()

                elif self.focusItem == self.objHistorico.txtFiltroCliente.name:
                    self.objHistorico.txtFiltroCliente.focus()

                elif self.focusItem == self.objHistorico.txtFiltroEndereco.name:
                    self.objHistorico.txtFiltroEndereco.focus()

                elif self.focusItem == self.objHistorico.txtFiltroTransporte.name:
                    self.objHistorico.txtFiltroTransporte.focus()

                elif self.focusItem == self.objHistorico.txtDadosAdicionais.name:
                    self.objHistorico.txtDadosAdicionais.focus()

                elif self.focusItem == self.objHistorico.txtCPFNFCe.name:
                    self.objHistorico.txtCPFNFCe.focus()

                elif self.focusItem == self.objHistorico.txtQtdeItem.name:
                    self.objHistorico.addItemPedido()

                elif self.focusItem == self.objHistorico.txtValorPagoPedido.name:
                    self.objHistorico.addItemPagamento()

            except:
                pass

            try:
                if self.focusItem == self.objCaixa.txtValorAbertura.name:
                    asyncio.run(
                        self.objCaixa.gravaAberturaCaixa()
                    )
            except:
                pass

            try:
                if self.focusItem == self.objFechamento.txtValorFechamento.name:
                    asyncio.run(
                        self.objFechamento.gravaFechamentoCaixa()
                    )
            except: 
                pass

    def message(self, _text: str):
        print(
            f'{_text} {datetime.strftime(datetime.now(), "%d/%m/%Y %H:%M")}'
        )

    def dismissJanela(self):
        self.janelaAberta = False
        self.focusItem = ''

    def showWarning(self, text: str, secondsToHide: int):
        self.banner = zBanner(text, self.page)
        self.page.open(self.banner)

        self.banner.btnOk.focus()
        self.closeWarning(secondsToHide)

    def closeWarning(self, secondsToHide: int = 2):
        time.sleep(secondsToHide)
        if getattr(self, 'banner', None) is not None:
            self.page.close(self.banner)
            self.banner = None

    def showAlert(self, text: str):
        alert = zAlert(text, self.page)
        self.page.open(alert)
        alert.btnOk.focus()

    def showProcessing(self):
        self.imgProcess.controls[0].visible = not self.imgProcess.controls[0].visible
        self.imgProcess.controls[0].update()

    def setPrefs(self):
        nImpressora = 0

        # Antes fixo em True/False/0, ignorando os checkboxes/combo de
        # verdade -- toda vez que setPrefs() rodava (e ele roda a cada
        # on_change desses controles), IMPRESSAO_PEDIDO/IMPRESSAO_FISCAL/
        # NUMERO_IMPRESSORA voltavam pro valor fixo e isso ia pro
        # cfg/prefs.json -- então desmarcar "Impressão" nunca pegava,
        # e ao reabrir o app a preferência salva era sempre a fixa.
        # self.impressaoNaoFiscal/impressaoFiscal/comboNumeroImpressora
        # moram em historicoPedido (self.objHistorico), não em delivery
        # -- só existem depois que algum pedido foi aberto pelo menos
        # uma vez; se ainda não existir, mantém o que já estava
        # carregado em vez de sobrescrever com um valor arbitrário.
        if self.objHistorico is not None:
            self.prefs.IMPRESSAO_PEDIDO = self.objHistorico.impressaoNaoFiscal.value
            self.prefs.IMPRESSAO_FISCAL = self.objHistorico.impressaoFiscal.value

            try:
                nImpressora = int(self.objHistorico.comboNumeroImpressora.value)
            except:
                pass

        self.prefs.NUMERO_IMPRESSORA = nImpressora

        filePrefs = [
            'cfg/prefs.json',
            'IFoodService/cfg/prefs.json'
        ]

        def writeFilePrefs(file):
            with open(file, 'w', encoding='utf-8') as fi:
                fi.write(
                    json.dumps(self.prefs.__dict__)
                )

        for file in filePrefs:
            writeFilePrefs(file)

    def getOrigem(self) -> List[str]:
        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}getOrigem',
                None
            )
        except Exception:
            listResult = self.cx.getOrigensFromJson()

            if len(listResult) == 0:
                self.showWarning('Sem conexão e nenhuma origem salva localmente ainda', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            listResult = result.json() or []
            self.cx.updateJsonOrigens(listResult)

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    def getStatusPedido(self) -> List[statusDePedido]:
        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}getStatusPedido',
                None
            )
        except Exception:
            listResult = self.cx.getStatusPedidoFromJson()

            if len(listResult) == 0:
                self.showWarning('Sem conexão e nenhum status salvo localmente ainda', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            listResult = [statusDePedido(**item) for item in (result.json() or [])]
            self.cx.updateJsonStatusPedido(listResult)

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    async def listaPedidos(self) -> List[listaDePedido]:
        if self.txtPeriodoInicial.value > self.txtPeriodoFinal.value:
            self.showAlert('Data inicial não pode ser maior que a data final')
            return
        
        origem = self.comboOrigem.value

        if origem is None:
            origem = 'Todos'

        status = [int(self.comboStatus.value)]

        if self.comboStatus.value is None:
            status = [0]
        elif self.comboStatus.value in ['8']:
            status = [8]
        elif self.comboStatus.value in ['1', '9']:
            status = [1, 9]

        d1 = datetime.strftime(
            self.txtPeriodoInicial.value,
            '%d/%m/%Y'
        )

        d2 = datetime.strftime(
            self.txtPeriodoFinal.value + timedelta(days=1),
            '%d/%m/%Y'
        )

        filtro = filtroPedidoDelivery(
            FILTRO=self.txtFiltro.value,
            ORIGEM=origem,
            STATUS=status,
            PERIODO_INICIAL=d1,
            PERIODO_FINAL=d2
        )

        self.enableDisableBtns(True)

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listaPedidos',
            filtro.__dict__
        )

        self.enableDisableBtns(False)

        if result is None:
            self.showAlert(f'Erro interno. Verifique se o servidor {self.api.url} está funcionando')

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [utils.fromDict(listaDePedido, item) for item in (message or [])]

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    async def copiaDadosPedido(self, filtro: filtroPedido):

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}copiaDadosPedido',
            filtro.__dict__
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = []

        if result.status_code == 200:
            message = result.text
            message = message.replace('\\t', '\t')
            message = message.replace('\\n', '\n')
            message = message[1:-1]

            pyperclip.copy(message)
            self.showWarning('Dados copiados para área de transferência!', 2)
            
        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    async def finalizaPedido(self, record: pedidoCliente):

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}finalizaPedido',
                record.__dict__
            )
        except Exception:
            # Sem conexão -- fica na fila e reenvia sozinho quando a rede
            # voltar, em vez de perder a finalização.
            filaGravacoes.salvar(
                'post', 'finalizaPedido', record.__dict__,
                descricao=f'Finalizar pedido {record.NUMERO_PEDIDO}'
            )
            self.showWarning(
                'Sem conexão -- o pedido será finalizado automaticamente quando a rede voltar', 3
            )
            return

        if result.status_code == 200:
            await self.atualizaListaDePedidos()

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. \n{result.text}'
                )

    async def confirm_finalizaPedido(self, record: pedidoCliente):
        askCancel = zAlert_YesNo_Async(
            'Confirma finalizar esse pedido?',
            self.page,
            self.finalizaPedido,
            record
        )

        self.page.open(askCancel)

    async def imprimePedidoDireto(self, NUMERO_PEDIDO: int, btnPrint: ft.IconButton = None):

        if btnPrint is not None:
            self.enableButtons([btnPrint])

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getComandaPedido',
            {'NUMERO_PEDIDO': NUMERO_PEDIDO}
        )

        if result is None or result.status_code != 200:
            self.showAlert(f'Não foi possível obter os dados do pedido {NUMERO_PEDIDO} para impressão')
        elif result.json() is None:
            self.showAlert(f'Pedido {NUMERO_PEDIDO} não encontrado para impressão')
        else:
            try:
                comandaPrint(result.json(), impressora=self.impressoraPedido).imprime()
            except Exception as ex:
                print(f'[imprimePedidoDireto] Falha ao imprimir pedido {NUMERO_PEDIDO}: {ex}')
                self.showWarning('Não foi possível imprimir o pedido agora', 3)

        if btnPrint is not None:
            self.enableButtons([btnPrint])

    async def despachaPedido(self, record: filtroPedido):
        self.showProcessing()

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}despachaPedido',
                record.__dict__
            )
        except Exception:
            self.showProcessing()

            filaGravacoes.salvar(
                'post', 'despachaPedido', record.__dict__,
                descricao=f'Despachar pedido {record.FILTRO}'
            )
            self.showWarning(
                'Sem conexão -- o pedido será despachado automaticamente quando a rede voltar', 3
            )
            return

        self.showProcessing()

        if result.status_code == 200:
            await self.atualizaListaDePedidos()

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno.\n{result.text}'
                )

    async def confirm_despachaPedido(self, record: pedidoCliente):
        askCancel = zAlert_YesNo_Async(
            'Enviar para entrega, esse pedido?',
            self.page,
            self.despachaPedido,
            record
        )

        self.page.open(askCancel)

    async def cancelaPedido(self, record: filtroPedido):
        self.showProcessing()

        payload = record.__dict__.copy()

        if payload.get('REASON_ID_99') is None:
            payload.pop('REASON_ID_99', None)

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}cancelaPedido',
                payload
            )
        except Exception:
            self.showProcessing()

            filaGravacoes.salvar(
                'post', 'cancelaPedido', payload,
                descricao=f'Cancelar pedido {record.FILTRO}'
            )
            self.showWarning(
                'Sem conexão -- o pedido será cancelado automaticamente quando a rede voltar', 3
            )
            return

        self.showProcessing()

        if result.status_code == 200:
            await self.atualizaListaDePedidos()

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno.\n{result.text}'
                )

    def _is_99food_origem(self, origem: str) -> bool:
        origem_lower = (origem or '').strip().lower()
        return ('99food' in origem_lower) or ('99 food' in origem_lower)

    def _open_cancel_reason_dialog_99food(self, record: filtroPedido):
        reasons = [
            (1010, 'Item esgotado'),
            (1020, 'Loja fechada no momento'),
            (1030, 'Loja com alto volume de pedidos'),
            (1040, 'Acidente grave ou falta de energia/servico'),
            (1050, 'Cancelado por problema com o cliente'),
            (1070, 'Cardapio precisa ser atualizado'),
            (1073, 'Suspeita de fraude ou trote'),
            (1074, 'Duvidas sobre taxas ou promocoes'),
        ]

        lbl_reason = zLabelEditPedido('Selecione')

        cb_reason = ft.Dropdown(
            options=[
                ft.dropdown.Option(
                    key=str(reason_id),
                    text=f'{reason_id} - {description}'
                )
                for reason_id, description in reasons
            ],
            width=430,
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            focused_border_color=ft.colors.BLUE_600,
            focused_color=ft.colors.WHITE,
            border_width=2,
            value=1050
        )

        def on_confirm(_):
            if cb_reason.value is None:
                self.showAlert('Selecione o motivo de cancelamento')
                return

            self.page.close(dlg)

            asyncio.run(
                self.cancelaPedido(
                    filtroPedido(
                        FILTRO=record.FILTRO,
                        ORIGEM=record.ORIGEM,
                        STATUS=record.STATUS,
                        REASON_ID_99=int(cb_reason.value)
                    )
                )
            )

        btnStyle5 = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=18
            ),
            bgcolor='#000080',
            color=ft.colors.WHITE
        )

        btnCancel = zButton('Cancelar pedido')
        btnCancel.icon = ft.icons.SAVE
        btnCancel.icon_color = ft.colors.WHITE
        btnCancel.style = btnStyle5
        btnCancel.on_click = on_confirm

        dlg = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            title=ft.Text(
                'Motivo de cancelamento (99Food)',
                style=ft.TextStyle(size=18, weight=ft.FontWeight.BOLD),
                color='#2E3349'
            ),
            content=ft.Container(
                width=460,
                content=ft.Column(
                    controls=[
                        lbl_reason,
                        cb_reason
                    ],
                    tight=True,
                    spacing=12
                )
            ),
            actions=[
                btnCancel
            ],
            actions_alignment=ft.MainAxisAlignment.END
        )

        self.page.open(dlg)
        cb_reason.focus()

    async def confirm_cancelaPedido(self, record: filtroPedido):
        if self._is_99food_origem(record.ORIGEM):
            self._open_cancel_reason_dialog_99food(record)
            return

        askCancel = zAlert_YesNo_Async(
            'Confirma cancelar esse pedido?',
            self.page,
            self.cancelaPedido,
            record
        )

        self.page.open(askCancel)

    def destaquePedido(self, status: str) -> tuple:
        table = (
            ('Finalizado', ft.colors.GREEN_ACCENT, ft.colors.TRANSPARENT),
            ('Enviado', ft.colors.BLUE_ACCENT,ft.colors.TRANSPARENT),
            ('Cancelado', ft.colors.RED_ACCENT, ft.colors.TRANSPARENT),
            ('Em rota', ft.colors.ORANGE, ft.colors.TRANSPARENT),
            ('Motoboy retornando', ft.colors.BLUE_ACCENT, ft.colors.TRANSPARENT),
            ('Pronto', ft.colors.GREEN_400, ft.colors.TRANSPARENT)
        )

        rec = next((item for item in table if item[0] == status), None)

        if rec is None:
            return (ft.colors.ORANGE, ft.colors.WHITE70)
        
        return (rec[1], rec[2])

    async def listaUltimosCaixas(self) -> List[ultimosCaixas]:

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listaUltimosCaixas',
            None
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        retorno = []

        if result.status_code == 200:
            message = result.json()

            retorno = [ultimosCaixas(**item) for item in (message or [])]

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return retorno

    async def listaTodosTransportes(self) -> List[comboTransporte]:
        # Mesmo endpoint/filtro vazio que atualizaDadosLocais já usa pra
        # baixar tudo (buscaTransporte com filtro digitado não serve aqui,
        # ver comentário lá) -- só que chamado a cada refresh da lista de
        # pedidos, pra alimentar a combo de transporte direto no card.
        result = self.api.makeRequest(
            'get',
            f'{self.api.url}buscaTransporte',
            filtroTransporte(FILTRO='').__dict__
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )
            return []

        retorno = []

        if result.status_code == 200:
            retorno = [comboTransporte(**item) for item in (result.json() or [])]

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return retorno

    async def alteraTransporteDoPedido(self, dados: pedidoTransporte, cb: ft.Dropdown):
        dados.ID_TRANSPORTE = cb.value

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}alteraTransporteDoPedido',
                dados.__dict__
            )
        except Exception:
            filaGravacoes.salvar(
                'post', 'alteraTransporteDoPedido', dados.__dict__,
                descricao=f'Alterar transporte do pedido {dados.NUMERO_PEDIDO}'
            )
            self.showWarning(
                'Sem conexão -- alteração será enviada automaticamente quando a rede voltar', 3
            )
            return

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def abreJanelaAlteraTransporte(self, item: listaDePedido):
        larguraJanela = 300

        comboTransporteCard = ft.Dropdown(
            options=[
                ft.dropdown.Option(
                    key=transporte_item.ID_TRANSPORTE,
                    text=transporte_item.NOME_TRANSPORTE
                )
                for transporte_item in self.dadosTransportes
            ],
            label='Entregador',
            width=int(larguraJanela * 0.9),
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            border_width=2,
            focused_border_color=ft.colors.BLUE_600,
            focused_color=ft.colors.WHITE
        )

        comboTransporteCard.value = item.ID_TRANSPORTE if item.ID_TRANSPORTE > 0 else None

        btnSalvarTransporte = zButton('Salvar')
        btnSalvarTransporte.icon = ft.icons.SAVE
        btnSalvarTransporte.width = int(larguraJanela * 0.9)
        btnSalvarTransporte.on_click = lambda e: asyncio.run(
            self.confirmaAlteraTransporte(item.NUMERO_PEDIDO, comboTransporteCard)
        )

        self.dlgAlteraTransporte = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            title=ft.Text(
                f'Alterar entregador do pedido {item.NUMERO_PEDIDO}',
                font_family = "Roboto",
                color = '#2E3349',
                style = ft.TextStyle(
                    size=20,
                    weight=ft.FontWeight.BOLD
                    )
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            [comboTransporteCard],
                            alignment=ft.MainAxisAlignment.CENTER
                        ),
                        ft.Container(height=5),
                        ft.Row(
                            [btnSalvarTransporte],
                            alignment=ft.MainAxisAlignment.CENTER
                        )
                    ]
                ),
                width=larguraJanela,
                height=115
            ),
            on_dismiss=lambda e: self.dismissJanela()
        )

        self.page.open(self.dlgAlteraTransporte)
        self.janelaAberta = True

    async def confirmaAlteraTransporte(self, NUMERO_PEDIDO: int, combo: ft.Dropdown):
        await self.alteraTransporteDoPedido(
            pedidoTransporte(NUMERO_PEDIDO=NUMERO_PEDIDO, ID_TRANSPORTE=0),
            combo
        )

        self.page.close(self.dlgAlteraTransporte)
        self.dismissJanela()

        await self.atualizaListaDePedidos()

    async def alteraCaixaDoPedido(self, dados: pedidoCaixa, cb: ft.Dropdown):
        dados.ID_CAIXA = cb.value

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}alteraCaixaDoPedido',
                dados.__dict__
            )
        except Exception:
            filaGravacoes.salvar(
                'post', 'alteraCaixaDoPedido', dados.__dict__,
                descricao=f'Alterar caixa do pedido {dados.NUMERO_PEDIDO}'
            )
            self.showWarning(
                'Sem conexão -- alteração será enviada automaticamente quando a rede voltar', 3
            )
            return

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def getCard(self, item: listaDePedido, nTable: int) -> ft.DataCell:

        lbl1 = zLabelCard('Zion:')
        lbl2 = zLabelCard('- IFood:')
        lbl3 = zLabelCard('- Zé:')
        lbl11 = zLabelCard('- AnotaAi:')

        lblZion = zLabel(f'{item.NUMERO_PEDIDO}')
        lblIFood = zLabel(f'{item.NUMERO_PEDIDO_IFOOD}')
        lblZe = zLabel(f'{item.NUMERO_PEDIDO_ZE}')
        lblAnotaAi = zLabel(f'{item.NUMERO_PEDIDO_DELIVERY}')

        lbl4 = zLabelCard('Origem:')
        lbl5 = zLabelCard('- Status:')

        lblOrigem = zLabel(f'{item.ORIGEM}')

        tpl = self.destaquePedido(item.STATUS_PEDIDO)

        lblStatus = ft.Text(
            value=item.STATUS_PEDIDO,
            font_family = "Roboto",
            color=tpl[0],
            bgcolor=tpl[1],
            style = ft.TextStyle(size=16, italic=True, weight=ft.FontWeight.BOLD)
        )

        lbl6 = zLabelCard('Em:')
        lbl7 = zLabelCard('- Cliente:')

        lblData = zLabel(f'{item.DATA_HORA}')
        lblCliente = zLabel(f'{item.NOME_CLIENTE}')
        lblCliente.max_lines=1
        lblCliente.overflow=ft.TextOverflow.ELLIPSIS

        lbl8 = zLabelCard('Endereço:')
        lblEndereco = zLabel(f'{item.ENDERECO}')
        lblEndereco.max_lines = 2
        lblEndereco.overflow = ft.TextOverflow.CLIP
        lblEndereco.width = 320

        lbl9 = zLabelCard('Pagamento(s):')
        lblPagamento = zLabel(f'{item.PAGAMENTOS}')

        lbl10 = zLabelCard('Caixa:')

        lblNFCe = zLabelCard('NFC-e' if item.STATUS_NFE == 10 else '')
        lblNFCe.color = ft.colors.GREEN_300
        lblNFCe.style = ft.TextStyle(
            weight=ft.FontWeight.BOLD
        )

        cb_Caixa = ft.Dropdown(
            options=[
                ft.dropdown.Option(
                    key=caixa_item.ID_ABERTURA,
                    text=f'{caixa_item.DATA_ABERTURA}'
                )
                for caixa_item in self.dadosUltimosCaixas
            ],
            bgcolor=ft.colors.BLUE_50,
            color=ft.colors.BLACK,
            width=170,
            height=40,
            text_size=12,
            border_width=3,
            focused_border_color = ft.colors.BLACK,
            focused_color = ft.colors.BLACK,
            on_change=lambda e: asyncio.run(
                self.alteraCaixaDoPedido(
                    pedidoCaixa(
                        NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                        ID_CAIXA=0
                    ),
                    cb_Caixa)
                )
            )

        cb_Caixa.value = item.ID_CAIXA

        origem_lower = item.ORIGEM.lower()
        img_src = 'img/zionOrigin.png'

        if 'zé delivery' in origem_lower:
            img_src = 'img/Ze2.png'
        elif 'ifood' in origem_lower:
            img_src = 'img/ifood3.png'
        elif 'anotaai' in origem_lower:
            img_src = 'img/anotaai.png'
        elif '99food' in origem_lower:
            img_src = 'img/99food.png'
        elif 'goomer' in origem_lower:
            img_src = 'img/goomer.png'


        img1 = ft.Image(src=img_src)

        ibSelect = ft.IconButton(
            bgcolor=ft.colors.BLUE_400, 
            icon=ft.icons.EDIT,
            icon_color=ft.colors.BLACK87,
            tooltip='Editar / Consultar pedido',
            hover_color=ft.colors.BLUE_200,
            focus_color=ft.colors.BLUE_200
        )

        ibFiscal = ft.IconButton(
            bgcolor=ft.colors.GREEN_300, 
            icon=ft.icons.QR_CODE,
            icon_color=ft.colors.BLACK87,
            tooltip='Cupom fiscal / SAT / NF-e',
            hover_color=ft.colors.GREEN_200,
            focus_color=ft.colors.GREEN_200
        )

        ibPagamentos = ft.IconButton(
            bgcolor=ft.colors.YELLOW, 
            icon=ft.icons.CREDIT_CARD,
            icon_color=ft.colors.BLACK,
            tooltip='Pagamentos do pedido',
            hover_color=ft.colors.YELLOW_200,
            focus_color=ft.colors.YELLOW_200
        )

        btnsHistorico = (ibSelect, ibPagamentos, ibFiscal)

        ibSelect.on_click = lambda e, btns=btnsHistorico: self.abreJanelaHistorico(0, item, btns)
        ibPagamentos.on_click = lambda e, btns=btnsHistorico: self.abreJanelaHistorico(1, item, btns)
        ibFiscal.on_click = lambda e, btns=btnsHistorico: self.abreJanelaHistorico(3, item, btns)

        ibPrint = ft.IconButton(
            bgcolor=ft.colors.WHITE70, 
            icon=ft.icons.PRINT,
            icon_color=ft.colors.BLACK,
            tooltip='Imprimir pedido',
            hover_color=ft.colors.WHITE,
            focus_color=ft.colors.WHITE
        )

        ibPrint.on_click = lambda e, btn=ibPrint: asyncio.run(
            self.imprimePedidoDireto(item.NUMERO_PEDIDO, btn)
        )

        ibDispatch = ft.IconButton(
            bgcolor=ft.colors.ORANGE, 
            icon=ft.icons.SEND,
            icon_color=ft.colors.BLACK,
            tooltip='Despachar pedido',
            hover_color=ft.colors.WHITE,
            focus_color=ft.colors.WHITE,
            on_click=lambda e: asyncio.run(
                self.despachaPedido(
                    filtroPedido(
                        FILTRO=str(item.NUMERO_PEDIDO),
                        ORIGEM=item.ORIGEM,
                        STATUS=[]
                    )
                )
            )
        )

        ibCancel = ft.IconButton(
            bgcolor=ft.colors.WHITE70, 
            icon=ft.icons.CANCEL,
            icon_color=ft.colors.RED,
            tooltip='Cancelar pedido',
            hover_color=ft.colors.WHITE38,
            focus_color=ft.colors.WHITE38,
            on_click=lambda e: asyncio.run(
                self.confirm_cancelaPedido(
                    filtroPedido(
                        FILTRO=str(item.NUMERO_PEDIDO),
                        ORIGEM=item.ORIGEM,
                        STATUS=[]
                    )
                )
            )
        )

        ibFinalizar = ft.IconButton(
            bgcolor=ft.colors.GREEN_ACCENT, 
            icon=ft.icons.CHECK,
            icon_color=ft.colors.BLACK,
            tooltip='Finalizar pedido',
            hover_color=ft.colors.GREEN,
            focus_color=ft.colors.GREEN,
            on_click=lambda e: asyncio.run(
                self.finalizaPedido(
                    pedidoCliente(
                        NUMERO_PEDIDO=item.NUMERO_PEDIDO,
                        NOME_CLIENTE=item.NOME_CLIENTE
                    )
                )
            )
        )

        ibCopy = ft.IconButton(
            bgcolor=ft.colors.PURPLE,
            icon=ft.icons.COPY,
            icon_color=ft.colors.WHITE,
            tooltip='Copiar pedido',
            hover_color=ft.colors.PURPLE_500,
            focus_color=ft.colors.PURPLE_500,
            on_click=lambda e: asyncio.run(
                self.copiaDadosPedido(
                    filtroPedido(
                        FILTRO=str(item.NUMERO_PEDIDO),
                        ORIGEM=item.ORIGEM,
                        STATUS=[]
                    )
                )
            )
        )

        ibTransporte = ft.IconButton(
            bgcolor=ft.colors.WHITE70,
            icon=ft.icons.DELIVERY_DINING,
            icon_color=ft.colors.BLACK,
            tooltip='Alterar entregador',
            hover_color=ft.colors.WHITE,
            focus_color=ft.colors.WHITE,
            on_click=lambda e: self.abreJanelaAlteraTransporte(item)
        )

        rowHeight = 15

        rowBtn = ft.Row([
            ft.Column(
                controls=[ibCancel]
            ),
            ft.Column(
                controls=[ibSelect]
            ),
            ft.Column(
                controls=[ibPagamentos]
            ),
            ft.Column(
                controls=[ibPrint]
            ),
            ft.Column(
                controls=[ibFiscal]
            )],
            height=40
        )

        if item.STATUS_PEDIDO == 'Cancelado':
            rowBtn.controls.remove(
                rowBtn.controls[0]
            )

            rowBtn.controls.append(
                ft.Column(
                    controls=[ibFinalizar]
                )
            )

        if nTable == 0:
            rowBtn.controls.extend((
                ft.Column(
                    controls=[ibDispatch]
                ),
                ft.Column(
                    controls=[ibFinalizar]
                ))
            )

        elif nTable == 1:
            rowBtn.controls.append(
                ft.Column(
                    controls=[ibFinalizar]
                )
            )

        rowBtn.controls.extend([
            ft.Column(
                controls=[ibCopy]
            ),
            ft.Column(
                controls=[lblNFCe]
            )
        ])

        container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row([zLabel('')], height=5),
                    ft.Row([
                        ft.Column(
                            controls=[lbl10]
                        ),
                        ft.Column(
                            controls=[cb_Caixa]
                        ),
                        ft.Column(
                            controls=[ft.Text('')],
                            width=30
                        ),
                        ft.Column(
                            controls=[img1]
                        ),
                        ft.Column(
                            controls=[ft.Text('')],
                            expand=True
                        ),
                        ft.Column(
                            controls=[ibTransporte]
                        ),
                        ft.Column(
                            controls=[ft.Text('')],
                            width=10
                        )],
                        height=rowHeight + 20
                    ),
                    ft.Row([
                        ft.Column(
                            controls=[lbl1]
                        ),
                        ft.Column(
                            controls=[lblZion]
                        ),
                        ft.Column(
                            controls=[lbl2]
                        ),
                        ft.Column(
                            controls=[lblIFood]
                        ),
                        ft.Column(
                            controls=[lbl3]
                        ),
                        ft.Column(
                            controls=[lblZe]
                        ),
                        ft.Column(
                            controls=[lbl11]
                        ),
                        ft.Column(
                            controls=[lblAnotaAi]
                        )],
                        height=rowHeight
                    ),
                    ft.Row([
                        ft.Column(
                            controls=[lbl4]
                        ), 
                        ft.Column(
                            controls=[lblOrigem]
                        ),
                        ft.Column(
                            controls=[lbl5]
                        ),
                        ft.Column(
                            controls=[lblStatus]
                        )],
                        height=rowHeight),
                    ft.Row([
                        ft.Column(
                            controls=[lbl6]
                        ),
                        ft.Column(
                            controls=[lblData]
                        ),
                        ft.Column(
                            controls=[lbl7]
                        ),
                        ft.Column(
                            controls=[lblCliente]
                        )],
                        height=rowHeight),
                    ft.Row([
                        ft.Column(
                            controls=[lbl8]
                        ),
                        ft.Column(
                            controls=[lblEndereco]
                        )],
                        height=35),
                    ft.Row([
                        ft.Column(
                            controls=[lbl9]
                        ),
                        ft.Column(
                            controls=[lblPagamento]
                        )],
                        height=rowHeight
                    ),
                    ft.Row([zLabel('')], height=5),
                    rowBtn,
                    ft.Row([zLabel('')], height=5)
                ],
                width=self.widthCols,
                scroll=ft.ScrollMode.AUTO, 
                expand=1
            )
        )

        dCell = ft.DataCell('')
        dCell.content = container

        return dCell

    def enableDisableBtns(self, enable: bool):
        setButtonsDisabled(
            (
                self.btnRefresh,
                self.btnPeriodo,
                self.btnCaixa,
                self.btnSangria,
                self.btnReforco,
                self.btnNovo,
                self.btnFechamento
            ),
            enable
        )

    def _getPedidosCacheFile(self) -> str:
        rootDir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(rootDir, 'log', 'delivery_pedidos_cache.json')

    def _savePedidosCache(self, pedidos: List[listaDePedido]):
        try:
            cacheFile = self._getPedidosCacheFile()
            os.makedirs(os.path.dirname(cacheFile), exist_ok=True)

            payload = {
                'updated_at': datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M:%S'),
                'pedidos': [item.__dict__ for item in pedidos]
            }

            with open(cacheFile, 'w', encoding='utf-8') as fi:
                fi.write(json.dumps(payload, ensure_ascii=False))
        except:
            pass

    def _loadPedidosCache(self) -> List[listaDePedido]:
        cacheFile = self._getPedidosCacheFile()

        if not os.path.exists(cacheFile):
            return []

        try:
            with open(cacheFile, 'r', encoding='utf-8') as fi:
                payload = json.loads(fi.read())

            pedidos = payload.get('pedidos', []) if isinstance(payload, dict) else []

            return [utils.fromDict(listaDePedido, item) for item in pedidos]
        except:
            return []

    def _splitPedidosByStatus(self, lista: List[listaDePedido]):
        self.listaPedidosByTable = {
            'confirmado': [],
            'enviado': [],
            'finalizado': []
        }

        for item in lista:
            if item.STATUS_PEDIDO == 'Em rota':
                self.listaPedidosByTable['confirmado'].append(item)
            elif item.STATUS_PEDIDO in ('Motoboy retornando', 'Enviado', 'Pronto'):
                self.listaPedidosByTable['enviado'].append(item)
            elif item.STATUS_PEDIDO in ('Cancelado', 'Finalizado'):
                self.listaPedidosByTable['finalizado'].append(item)

    def _updatePagerVisual(self, tableKey: str):
        totalItems = len(self.listaPedidosByTable.get(tableKey, []))
        currentPage = self.currentPageByTable.get(tableKey, 0)
        totalPages = 1 if totalItems == 0 else ((totalItems - 1) // self.pageSizePedidos) + 1

        if currentPage < 0:
            currentPage = 0

        if currentPage > (totalPages - 1):
            currentPage = totalPages - 1

        self.currentPageByTable[tableKey] = currentPage

        if totalItems == 0:
            pageInfo = '0-0 de 0 | Pag. 1/1'
        else:
            begin = (currentPage * self.pageSizePedidos) + 1
            end = min((currentPage + 1) * self.pageSizePedidos, totalItems)
            pageInfo = f'{begin}-{end} de {totalItems} | Pag. {currentPage + 1}/{totalPages}'

        pager = self.pagerControls[tableKey]
        pager['row'].visible = totalItems > 0
        pager['label'].value = pageInfo
        pager['prev'].disabled = currentPage == 0
        pager['next'].disabled = currentPage >= (totalPages - 1)

        pager['row'].update()
        pager['label'].update()
        pager['prev'].update()
        pager['next'].update()

    async def _renderTablePage(self, tableKey: str):
        currentPage = self.currentPageByTable.get(tableKey, 0)
        pedidos = self.listaPedidosByTable.get(tableKey, [])

        start = currentPage * self.pageSizePedidos
        end = start + self.pageSizePedidos

        table = self.tablesByKey[tableKey]
        nTable = self.tableIndexByKey[tableKey]

        table.rows = [
            ft.DataRow(cells=[await self.getCard(item, nTable)])
            for item in pedidos[start:end]
        ]

        table.update()
        self._updatePagerVisual(tableKey)

    async def _changeTablePage(self, tableKey: str, step: int):
        totalItems = len(self.listaPedidosByTable.get(tableKey, []))

        if totalItems == 0:
            return

        totalPages = ((totalItems - 1) // self.pageSizePedidos) + 1
        nextPage = self.currentPageByTable[tableKey] + step

        if nextPage < 0 or nextPage >= totalPages:
            return

        self.currentPageByTable[tableKey] = nextPage
        await self._renderTablePage(tableKey)

    async def _renderPedidosPaginados(self):
        for key in ('confirmado', 'enviado', 'finalizado'):
            await self._renderTablePage(key)

    def atualizaDadosLocais(self):
        # Botão "Atualizar dados locais" -- mesmo espírito do "Atualizar
        # tabelas" do Zion_PDV_Nativo: busca produtos, formas de
        # pagamento, clientes, endereços, transportes, origens, status de
        # pedido e empresas do backend na hora e grava em json_temp/, pra
        # já deixar o fallback offline pronto antes de precisar dele.
        if self.objHistorico is None:
            self.objHistorico = historicoPedido(self)

        produtos = []
        formasPagto = []
        clientes = []
        enderecos = []
        transportes = []
        origens = []
        statusPedido = []
        empresas = []

        try:
            produtos = asyncio.run(self.objHistorico.get_Lista_de_Produtos())
            self.objHistorico._produtosCache = produtos if len(produtos) > 0 else self.objHistorico._produtosCache
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar produtos: {ex}')

        try:
            formasPagto = self.objHistorico.listaFormaPagto()
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar formas de pagamento: {ex}')

        try:
            clientes = self.cx.getTodosClientes()
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar clientes: {ex}')

        try:
            enderecos = self.cx.getTodosEnderecos()
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar endereços: {ex}')

        try:
            # buscaTransporte() (historicoPedido) lê o filtro digitado na
            # tela, não serve pra baixar tudo -- chama o endpoint direto
            # com filtro vazio, mesmo endpoint/limite (150) que a busca
            # ao vivo já usa.
            result = self.api.makeRequest(
                'get', f'{self.api.url}buscaTransporte', filtroTransporte(FILTRO='').__dict__
            )

            if result.status_code == 200:
                transportes = [comboTransporte(**item) for item in (result.json() or [])]
                self.cx.updateJsonTransportes(transportes)
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar transportes: {ex}')

        try:
            origens = self.getOrigem()
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar origens: {ex}')

        try:
            statusPedido = self.getStatusPedido()
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar status de pedido: {ex}')

        try:
            empresas = asyncio.run(self.listaEmpresa())
        except Exception as ex:
            print(f'[atualizaDadosLocais] Falha ao atualizar empresas: {ex}')

        total = (produtos, formasPagto, clientes, enderecos, transportes, origens, statusPedido, empresas)

        if all(len(item) > 0 for item in total):
            self.showWarning('Dados locais atualizados com sucesso', 2)
        elif all(len(item) == 0 for item in total):
            self.showAlert('Não foi possível atualizar os dados locais -- verifique a conexão com o backend')
        else:
            self.showWarning('Alguns dados locais foram atualizados, outros falharam -- confira o console', 3)

    async def atualizaListaDePedidos(self):

        try:
            self.page.close(
                self.dlgPeriodo
            )
        except:
            pass

        self.showProcessing()

        self.btnAviso.visible = False
        self.btnAviso.update()

        self.dadosUltimosCaixas = await self.listaUltimosCaixas()
        self.dadosTransportes = await self.listaTodosTransportes()

        lista_api = await self.listaPedidos()
        self._savePedidosCache(lista_api)

        # Antes lia o cache de volta do disco em TODA atualização, mesmo
        # a API tendo acabado de retornar (e o cache tendo acabado de ser
        # gravado com o mesmo conteúdo) -- round-trip de I/O à toa. Só lê
        # do disco quando a API realmente não devolveu nada, que é o caso
        # que esse cache existe pra cobrir.
        lista = lista_api if len(lista_api) > 0 else self._loadPedidosCache()

        self._splitPedidosByStatus(lista)

        for key in self.currentPageByTable.keys():
            self.currentPageByTable[key] = 0

        await self._renderPedidosPaginados()

        self.txtFiltro.focus()
        self.showProcessing()

    def startReading(self):
        self.txtFiltro.focus()

        asyncio.run(
            self.atualizaListaDePedidos()
        )

        self.objCaixa = caixa(self)

    def setDataPeriodo(self, btn: zButton, dt: ft.DatePicker):
        try:
            self.page.close(dt)
        except:
            pass

        value = ' '.join([
            datetime.strftime(dt.value, "%d/%m/%Y")
            ])

        btn.text = value
        btn.update()

    def abreJanelaPeriodo(self):

        content1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[zLabel('')],
                        width=10
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.btnSelecionarDataInicial
                        ]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[zLabel('')],
                        width=10
                    ),
                    ft.Column(
                        controls=[self.btnSelecionarDataFinal]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[zLabel('')],
                        width=45
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnClear]
                    ),
                    ft.Column(
                        controls=[zLabel('')],
                        width=30
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnApply]
                    )
                ])
            ]
        )

        self.dlgPeriodo = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            title=ft.Text(
                'Período de pedidos',
                font_family = "Roboto",
                color = '#2E3349',
                style = ft.TextStyle(
                    size=20, 
                    weight=ft.FontWeight.BOLD
                    )
            ),
            content=ft.Container(
                width=70,
                height=210,
                content=content1
            ),

            on_dismiss=lambda e: self.dismissJanela()
        )

        self.page.open(self.dlgPeriodo)

        self.janelaAberta = True

    async def atualizaMerchantID(self):
        if self.idEmpresaIFood == 0:
            return
        
        dados = listaDeEmpresa(
            ID_EMPRESA=self.idEmpresaIFood,
            NOME_FANTASIA='',
            CNPJ='',
            MERCHANT_ID_IFOOD=self.txtMerchantID.value
        ).__dict__

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}atualizaMerchantID',
            dados
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def listaEmpresa(self) -> List[listaDeEmpresa]:
        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}listaEmpresa',
                None
            )
        except Exception:
            listResult = self.cx.getEmpresasFromJson()

            if len(listResult) == 0:
                self.showWarning('Sem conexão e nenhuma empresa salva localmente ainda', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [listaDeEmpresa(**item) for item in (message or [])]
            self.cx.updateJsonEmpresas(listResult)

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    async def buscaDadosAnotaAi(self) -> dadosAnotaAi:
        result = self.api.makeRequest(
            'get',
            f'{self.api.url}buscaDadosAnotaAi',
            None
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        dados = None

        if result.status_code == 200:
            dados = dadosAnotaAi(**result.json())

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return dados

    async def salvaDadosAnotaAi(self):
        dados = dadosAnotaAi(
            URL='https://api-parceiros.anota.ai/',
            ID_LOJA=self.txtIdLojaAnotaai.value,
            TOKEN=self.txtTokenAnotaai.value
        )

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}salvaDadosAnotaAi',
            dados.__dict__
        )

        if result is None:
            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            self.page.close(
                self.dlgConfigAnotaAi
            )

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def abreJanelaConfigAnotaAi(self):
        style1 = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=16
            ),
            bgcolor='#000080',
            color=ft.colors.WHITE
        )

        btnSaveConfig = zButton('Concluir configurações')
        btnSaveConfig.icon=ft.icons.SAVE
        btnSaveConfig.width=400
        btnSaveConfig.height=35
        btnSaveConfig.style = style1
        btnSaveConfig.icon_color = ft.colors.WHITE

        btnSaveConfig.on_click=lambda e: asyncio.run(
            self.salvaDadosAnotaAi()
            )

        content1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[
                            self.lblIdLojaAnotaai,
                            self.txtIdLojaAnotaai,
                            self.lblTokenAnotaai,
                            self.txtTokenAnotaai,
                            zLabel('')
                        ]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[
                            zLabel('')
                        ],
                        width=140
                    ),
                    ft.Column(
                        controls=[btnSaveConfig] 
                    )
                ])
            ],
            height=250,
            scroll=ft.ScrollMode.AUTO
        )

        self.dlgConfigAnotaAi = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            title=ft.Text(
                'Configurações de integração com Anota aí',
                font_family = "Roboto",
                color = '#2E3349',
                style = ft.TextStyle(
                    size=20, 
                    weight=ft.FontWeight.BOLD
                    )
            ),
            content=ft.Container(
                content=content1,
                height=250,
                width=700
            ),

            on_dismiss=lambda e: self.dismissJanela()
        )

        self.page.open(self.dlgConfigAnotaAi)

        dados = asyncio.run(self.buscaDadosAnotaAi())

        self.txtIdLojaAnotaai.value = dados.ID_LOJA
        self.txtTokenAnotaai.value = dados.TOKEN

        for item in (self.txtTokenAnotaai, self.txtIdLojaAnotaai):
            item.update()

        self.txtIdLojaAnotaai.focus()

        self.janelaAberta = True

    def abreJanelaCaixa(self):
        if self.objCaixa is None:
            self.objCaixa = caixa(self)

        self.objCaixa.abreJanelaCaixa()

    def abreJanelaFechamentoCaixa(self):

        if self.objFechamento is None:
            self.objFechamento = fechamentoCaixa(self)

        if not isinstance(self.ID_CAIXA, int):
            self.showAlert('É necessário abrir o caixa para consultar / registrar Fechamento(s) de caixa')
            return

        if self.ID_CAIXA <= 0:
            self.showAlert('É necessário abrir o caixa para consultar / registrar Fechamento(s) de caixa')
            return

        caixaOk = False

        try:
            self.objFechamento.itemCaixa = self.cx.getCaixa(self.ID_CAIXA)
            caixaOk = True
        except:
            self.showAlert('Erro ao obter os dados do caixa aberto. Tente reiniciar o sistema')

        if not caixaOk:
            return

        self.page.open(
            self.objFechamento.dlgFechamento
        )

        self.objFechamento.idCaixaFechamento = self.ID_CAIXA
        self.objFechamento.carregaCaixasEmAberto()
        self.objFechamento.atualizaDadosCaixa()
        self.objFechamento.comboCaixas.update()

        self.janelaAberta = True
        self.objFechamento.txtValorFechamento.focus()

        self.objFechamento.busca_Formas_de_Pagto_no_Caixa()
        self.objFechamento.getTotalVenda()

    def abreJanelaSangria(self):
        if not isinstance(self.ID_CAIXA, int) or self.ID_CAIXA <= 0:
            self.showAlert('É necessário abrir o caixa para consultar / registrar Sangrias')
            return

        if self.objSangria is None:
            self.objSangria = sangria(self)

        asyncio.run(
            self.objSangria.abreJanelaSangria()
        )

    def abreJanelaReforco(self):
        if not isinstance(self.ID_CAIXA, int) or self.ID_CAIXA <= 0:
            self.showAlert('É necessário abrir o caixa para consultar / registrar Reforços de caixa')
            return

        if self.objReforco is None:
            self.objReforco = reforco(self)

        asyncio.run(
            self.objReforco.abreJanelaReforco()
        )

    async def getCupomFiscal(self, filtro: filtroPedido):
        self.objHistorico.showProcessingNFCe()

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getCupomFiscal',
            filtro.__dict__
        )

        if result is None:
            self.objHistorico.showProcessingNFCe()

            self.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

            return

        if result.status_code == 200:
            htmlDoc = result.text

            os.system(htmlDoc)

        elif result.status_code not in [200]:
            self.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        self.objHistorico.showProcessingNFCe()

    def resizeTables(self):
        h = int(self.page.height * .75)

        row = self.content1.controls[2]

        row.height = h

        row.controls[0].height = h
        row.controls[1].height = h
        row.controls[2].height = h

        self.content1.update()

    def enableButtons(self, btns: List[ft.IconButton]):
        toggleButtonsDisabled(btns)

    def abreJanelaHistorico(self, nTab: int, record: listaDePedido, btns: List[ft.IconButton] = None):
        btns = btns if btns is not None else []

        if len(btns) > 0:
            self.enableButtons(btns)

        if self.objHistorico is None:
            self.objHistorico = historicoPedido(self)

        # abreJanelaHistorico só é chamado pelos botões de um pedido JÁ
        # existente (detalhes/pagamento/NFC-e do card) -- nunca pro fluxo
        # de pedido novo (abreJanelaNovoPedido/preparaNovoPedido, caminho
        # separado). Sem isso, se o usuário tivesse acabado de inserir um
        # pedido novo, isNovoPedido ficava True grudado (só getPedido()
        # zera, e nTab==1/3 não passam por lá), e getListaDePagamentos()
        # mostrava os pagamentos do pedido novo (self.pagamentosNovoPedido)
        # em vez dos do pedido clicado.
        self.objHistorico.isNovoPedido = False
        self.objHistorico.pedidoSelecionado = record

        self.page.open(self.objHistorico.dlgPedidos)
        self.objHistorico.tabs.selected_index = nTab
        self.objHistorico.tabs.update()

        if nTab == 0:
            self.objHistorico.getPedido(record)

        elif nTab == 1:
            self.objHistorico.listaPagamentos()

        elif nTab == 3:
            self.objHistorico.preparaEmissaoNFce()

            try:
                self.objHistorico.enableDisableBtns(False)
            except:
                pass

        if len(btns) > 0:
            self.enableButtons(btns)

    def abreJanelaNovoPedido(self):
        if self.objHistorico is None:
            self.objHistorico = historicoPedido(self)

        self.page.open(self.objHistorico.dlgPedidos)
        self.objHistorico.tabs.selected_index = 0
        self.objHistorico.tabs.update()

        self.objHistorico.preparaNovoPedido()
        self.objHistorico.txtFiltroProduto.focus()

    async def reconfigAPI(self):
        re = Reconfig()
        await re.reconfigIP()
        self.api = zionAPI()

    def impactDatabase(self):

        result = self.api.makeRequest(
            "post", 
            f"{self.api.url}impactDatabase", 
            None
        )

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.api.url} está funcionando"
            )

        retorno = False

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            raise Exception(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        return retorno

    def initControls(self):
        self.ID_CAIXA = None
        self.dadosUltimosCaixas = []
        self.dadosTransportes = []
        self.pageSizePedidos = 15

        self.listaPedidosByTable = {
            'confirmado': [],
            'enviado': [],
            'finalizado': []
        }

        self.currentPageByTable = {
            'confirmado': 0,
            'enviado': 0,
            'finalizado': 0
        }

        self.widthCols = int(self.page.width / 3)

        self.page.on_keyboard_event = self.on_keyboard

        self.janelaAberta = False

        content = ''
        filePrefs = [
            'cfg/prefs.json',
            'IFoodService/cfg/prefs.json'
        ]

        def writeFilePrefs(file):
            with open(file, 'w', encoding='utf-8') as fi:
                fi.write(
                    json.dumps(
                        prefs(
                            IMPRESSAO_PEDIDO=False,
                            IMPRESSAO_FISCAL=False,
                            NUMERO_IMPRESSORA=0,
                            ACEITE_AUTOMATICO_IFOOD=True,
                            DESCPACHO_AUTOMATICO_IFOOD=True,
                            NUMERO_VIAS_IMPRESSAO_IFOOD=1,
                            IMPRIMIR_PEDIDO_INTEGRADO_IFOOD=True,
                            ACEITAR_IMPRIMIR_ZE=True,
                            NUMERO_VIAS_IMPRESSAO_ZE=2,
                            INTEGRACAO_ZE=True,
                            INICIO_SEPARACAO_IFOOD=True,
                            FIM_SEPARACAO_IFOOD=True,
                            MODO_INTEGRACAO="FOOD",
                            TAXA_ENTREGA_ISENTA=False,
                            SENHA_PARA_FECHAMENTO=False
                        ).__dict__
                    )
                )

        for file in filePrefs:
            if not os.path.exists(file):
                writeFilePrefs(file)

        with open(filePrefs[0], 'r', encoding='utf-8') as fi:
            content = fi.read()

        self.prefs = prefs(**json.loads(content))

        self.imgProcess = ft.Row(
            [ft.CupertinoActivityIndicator(
                radius=20,
                color=ft.colors.WHITE70,
                animating=True,
                visible=False
            )],
            alignment=ft.MainAxisAlignment.CENTER
        )

        self.logo = ft.Row(
            [
                ft.Image(
                    src="img/zion1.png",
                    width=71,
                    height=29
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER
        )

        def onFocusItem(e):           
            try:
                self.focusItem = e.control.name
            except:
                pass

        lblOrigem = zLabelDelivery('Origem')

        self.comboOrigem = ft.Dropdown(
            options=[],
            bgcolor=ft.colors.BLUE_50,
            color=ft.colors.BLACK87,
            width=170,
            border_width = 2,
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.BLACK
            )

        if not self.api.makeConnectionTest():
            
            asyncio.run(
                self.reconfigAPI()
            )

        origens = self.getOrigem()

        self.comboOrigem.options = [
            ft.dropdown.Option(
                key=f'{item}',
                text=f'{item}'
                )
            for item in origens
        ]

        self.comboOrigem.value = origens[0]

        lblStatus = zLabelDelivery('Status')

        self.comboStatus = ft.Dropdown(
            options=[],
            bgcolor=ft.colors.BLUE_50,
            color=ft.colors.BLACK87,
            width=170,
            border_width = 2,
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.BLACK
            )

        statuses = self.getStatusPedido()

        self.comboStatus.options.append(
            ft.dropdown.Option(
                key='0',
                text=f'Todos'
            )
        )

        self.comboStatus.options.extend([
            ft.dropdown.Option(
                key=f'{item.ID_STATUS}',
                text=f'{item.DESCRICAO}'
                )
            for item in statuses
        ])

        self.comboStatus.value = '0'

        lblFiltro = zLabelDelivery('Filtro')
        self.txtFiltro = zTextInputPagamento('')
        self.txtFiltro.width = 200
        self.txtFiltro.on_focus = onFocusItem
        self.txtFiltro.name = 'txtFiltroHistorico'

        self.btnRefresh = zIconButton()
        self.btnRefresh.icon = ft.icons.REFRESH

        self.btnRefresh.on_click = lambda e: asyncio.run(
            self.atualizaListaDePedidos()
            )
        self.btnRefresh.name='btnRefresh'
        self.btnRefresh.on_focus = onFocusItem

        self.btnAtualizarDadosLocais = zIconButton()
        self.btnAtualizarDadosLocais.icon = ft.icons.CLOUD_DOWNLOAD
        self.btnAtualizarDadosLocais.tooltip = 'Atualizar produtos, formas de pagamento, clientes e endereços salvos localmente (json_temp/), pra funcionar mesmo sem conexão'

        self.btnAtualizarDadosLocais.on_click = lambda e: self.atualizaDadosLocais()

        self.btnAtualizarDadosLocais.name = 'btnAtualizarDadosLocais'
        self.btnAtualizarDadosLocais.on_focus = onFocusItem

        self.btnPeriodo = zIconButton()
        self.btnPeriodo.icon = ft.icons.CALENDAR_TODAY
        self.btnPeriodo.bgcolor = ft.colors.ORANGE
        self.btnPeriodo.icon_color = ft.colors.WHITE

        self.btnPeriodo.on_click = lambda e: self.abreJanelaPeriodo()

        self.btnPeriodo.name='btnPeriodo'
        self.btnPeriodo.on_focus = onFocusItem

        self.btnSangria = ft.ElevatedButton(
            text='Sangria',
            bgcolor = ft.colors.RED,
            color = ft.colors.WHITE,
            icon= ft.icons.MOVE_DOWN_SHARP,
            icon_color=ft.colors.WHITE,
            height=45,
            on_click = lambda e: self.abreJanelaSangria()
        )

        self.btnReforco = ft.ElevatedButton(
            text='Reforço',
            bgcolor = ft.colors.GREEN,
            color = ft.colors.WHITE,
            icon= ft.icons.MOVE_UP_SHARP,
            icon_color=ft.colors.WHITE,
            height=45,
            on_click=lambda e: self.abreJanelaReforco()
        )

        self.btnNovo = ft.ElevatedButton(
            text='Novo',
            bgcolor = ft.colors.GREEN_300,
            color = ft.colors.BLACK87,
            icon= ft.icons.ADD,
            icon_color=ft.colors.BLACK87,
            height=45,
            on_click=lambda e: self.abreJanelaNovoPedido()
        )

        self.btnAviso = ft.IconButton(
            tooltip='Novos pedidos',
            bgcolor=ft.colors.BLUE_200,
            icon=ft.icons.NEW_RELEASES,
            icon_color = ft.colors.WHITE,
            visible=False,
            on_click=lambda e: asyncio.run(
                self.atualizaListaDePedidos()
            )
        )

        rec = 'ABRIR O CAIXA'
        self.btnCaixa = zButton(rec)
        self.btnCaixa.bgcolor = ft.colors.RED_400
        self.btnCaixa.height=45
        self.btnCaixa.on_click = lambda e: self.abreJanelaCaixa()

        self.btnFechamento = zButton('Fechamento')
        self.btnFechamento.bgcolor = ft.colors.BLUE_800
        self.btnFechamento.icon=ft.icons.MONEY_OFF_SHARP
        self.btnFechamento.icon_color = ft.colors.WHITE
        self.btnFechamento.height=45
        self.btnFechamento.on_click = lambda e: self.autorizaFechamentoCaixa()

        self.tableConfirmado = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),

            heading_row_color=ft.colors.BLUE_200,
            heading_text_style=ft.TextStyle(
                color=ft.colors.BLACK87, 
                font_family=ft.FontWeight.BOLD,
                size=16
                ),
            heading_row_height=40,

            data_row_color='#2E3349',
            data_text_style=ft.TextStyle(
                color=ft.colors.WHITE70,
                size=16
            ),

            data_row_max_height=275,

            columns=[
                ft.DataColumn(ft.Text("Integrado / confirmado", width=self.widthCols))
            ],
            rows=[],
            expand=True
        )

        self.tableEnviado = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),

            heading_row_color=ft.colors.BLUE_200,
            heading_text_style=ft.TextStyle(
                color=ft.colors.BLACK87, 
                font_family=ft.FontWeight.BOLD,
                size=16
                ),

            data_row_color='#2E3349',
            data_text_style=ft.TextStyle(
                color=ft.colors.WHITE70,
                size=16
            ),
            heading_row_height=40,
            data_row_max_height=275,

            columns=[
                ft.DataColumn(ft.Text("Enviado", width=self.widthCols))
            ],
            rows=[],
            expand=True
        )

        self.tableFinalizado = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),

            heading_row_color=ft.colors.BLUE_200,
            heading_text_style=ft.TextStyle(
                color=ft.colors.BLACK87, 
                font_family=ft.FontWeight.BOLD,
                size=16
                ),

            data_row_color='#2E3349',
            data_text_style=ft.TextStyle(
                color=ft.colors.WHITE70,
                size=16
            ),
            heading_row_height=40,
            data_row_max_height=275,

            columns=[
                ft.DataColumn(ft.Text("Finalizado / Entregue", width=self.widthCols))
            ],
            rows=[],
            expand=True
        )

        self.tablesByKey = {
            'confirmado': self.tableConfirmado,
            'enviado': self.tableEnviado,
            'finalizado': self.tableFinalizado
        }

        self.tableIndexByKey = {
            'confirmado': 0,
            'enviado': 1,
            'finalizado': 2
        }

        def buildPager(tableKey: str):
            btnPrev = ft.IconButton(
                icon=ft.icons.CHEVRON_LEFT,
                tooltip='Pagina anterior',
                bgcolor=ft.colors.BLUE_200,
                icon_color=ft.colors.BLACK,
                on_click=lambda e, key=tableKey: asyncio.run(self._changeTablePage(key, -1))
            )

            btnNext = ft.IconButton(
                icon=ft.icons.CHEVRON_RIGHT,
                tooltip='Proxima pagina',
                bgcolor=ft.colors.BLUE_200,
                icon_color=ft.colors.BLACK,
                on_click=lambda e, key=tableKey: asyncio.run(self._changeTablePage(key, 1))
            )

            lblInfo = ft.Text(
                value='0-0 de 0 | Pag. 1/1',
                color='whitesmoke',
                size=12,
                weight=ft.FontWeight.BOLD
            )

            rowPager = ft.Row(
                controls=[btnPrev, lblInfo, btnNext],
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
                visible=False
            )

            self.pagerControls[tableKey] = {
                'prev': btnPrev,
                'next': btnNext,
                'label': lblInfo,
                'row': rowPager
            }

        self.pagerControls = {}
        buildPager('confirmado')
        buildPager('enviado')
        buildPager('finalizado')

        h = int(self.page.height * .75)

        self.content1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[
                            lblFiltro,
                            self.txtFiltro
                        ],
                        width=200
                    ),
                    ft.Column(
                        controls=[
                            lblOrigem,
                            self.comboOrigem
                        ],
                        width=140
                    ),
                    ft.Column(
                        controls=[
                            lblStatus,
                            self.comboStatus
                        ],
                        width=170
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.btnRefresh
                        ]
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.btnAtualizarDadosLocais
                        ]
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.btnPeriodo
                        ]
                    ),
                    ft.Column(
                        controls=[self.imgProcess],
                        width=40
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnAviso]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnCaixa]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnSangria]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnReforco]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnNovo]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.btnFechamento]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.logo]
                    )
                ]),
                ft.Row([]),
                ft.Row([
                    ft.Column(
                        controls=[self.tableConfirmado],
                        scroll=ft.ScrollMode.AUTO,
                        expand=True,
                        height=h
                    ),
                    ft.Column(
                        controls=[self.tableEnviado],
                        scroll=ft.ScrollMode.AUTO,
                        expand=True,
                        height=h
                    ),
                    ft.Column(
                        controls=[self.tableFinalizado],
                        scroll=ft.ScrollMode.AUTO,
                        expand=True,
                        height=h
                    )
                ],
                expand=True,
                height=h
            ),
                ft.Row([
                    ft.Column(
                        controls=[self.pagerControls['confirmado']['row']],
                        expand=True
                    ),
                    ft.Column(
                        controls=[self.pagerControls['enviado']['row']],
                        expand=True
                    ),
                    ft.Column(
                        controls=[self.pagerControls['finalizado']['row']],
                        expand=True
                    )
                ], height=48)
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True
        )

        self.focusItem = None

        self.idEmpresaIFood = 0

        self.lblMerchantID = zLabelEditPedido('Merchant ID')
        self.txtMerchantID = zTextInputPagamento('')
        self.txtMerchantID.width = 400
        self.txtMerchantID.on_focus = onFocusItem
        self.txtMerchantID.name = 'txtMerchantID'
        self.txtMerchantID.on_change = lambda e: asyncio.run(self.atualizaMerchantID())

        self.objCaixa = None
        self.objHistorico = None
        self.objFechamento = None
        self.objSangria = None
        self.objReforco = None

        ## Anota aí

        self.lblIdLojaAnotaai = zLabelEditPedido('ID de loja')
        self.txtIdLojaAnotaai = zTextInputPagamento('')
        self.txtIdLojaAnotaai.width = 400
        self.txtIdLojaAnotaai.on_focus = onFocusItem
        self.txtIdLojaAnotaai.name = 'txtIdLojaAnotaai'
        self.txtIdLojaAnotaai.on_change = lambda e: asyncio.run(self.atualizaMerchantID())

        self.lblTokenAnotaai = zLabelEditPedido('Token')
        self.txtTokenAnotaai = zTextInputPagamento('')
        self.txtTokenAnotaai.width = 700
        self.txtTokenAnotaai.on_focus = onFocusItem
        self.txtTokenAnotaai.name = 'lblTokenAnotaai'
        self.txtTokenAnotaai.on_change = lambda e: asyncio.run(self.atualizaMerchantID())

        ## Periodo

        dt1Value = date.today() + timedelta(days=-1)
        dt2Value = date.today()

        self.btnSelecionarDataInicial = zButton(
            datetime.strftime(
                dt1Value,
                '%d/%m/%Y'
            )
        )
        self.btnSelecionarDataInicial.height = 46
        self.btnSelecionarDataInicial.width = 200

        self.txtPeriodoInicial = ft.DatePicker(
            value=dt1Value,
            first_date=date.today() + timedelta(days=-15),
            last_date=date.today(),
            on_change=lambda e: self.setDataPeriodo(
                self.btnSelecionarDataInicial,
                self.txtPeriodoInicial
            )
        )

        self.btnSelecionarDataInicial.on_click = lambda e: self.page.open(
            self.txtPeriodoInicial
        )

        #

        self.btnSelecionarDataFinal = zButton(datetime.strftime(
            dt2Value,
            '%d/%m/%Y'
        ))

        self.btnSelecionarDataFinal.height = 46
        self.btnSelecionarDataFinal.width = 200

        self.txtPeriodoFinal = ft.DatePicker(
            value=dt2Value,
            first_date=date.today() + timedelta(days=-30),
            last_date=date.today(),
            on_change=lambda e: self.setDataPeriodo(
                self.btnSelecionarDataFinal,
                self.txtPeriodoFinal
            )
        )

        self.btnSelecionarDataFinal.on_click = lambda e: self.page.open(
            self.txtPeriodoFinal
        )

        self.btnApply = zIconButton()
        self.btnApply.icon = ft.icons.CHECK
        self.btnApply.bgcolor = ft.colors.GREEN
        self.btnApply.tooltip = 'Aplicar filtro'

        self.btnApply.on_click = lambda e: asyncio.run(
            self.atualizaListaDePedidos()
            )
        self.btnApply.name='btnApply'

        self.btnClear = zIconButton()
        self.btnClear.icon = ft.icons.CLEAR
        self.btnClear.bgcolor = ft.colors.RED
        self.btnClear.tooltip = 'Limpar filtro'

        self.btnClear.on_click = lambda e: asyncio.run(
            self.atualizaListaDePedidos()
            )
        
        self.btnClear.name='btnClear'

        self.page.on_resized = lambda e: self.resizeTables()

        #self.impactDatabase()

class historicoPedido:
    def __init__(self, _delivery: delivery):
        self.dl = _delivery
        self.api = zionAPI()

        # apiCaixa() antes era recriado em cada método que precisava dela
        # (listaFormaPagto, saveOrder, listTributo, listItensParaNFe...),
        # cada instância relendo cfg/prefServer.json do disco à toa. Uma
        # instância só, reaproveitada pela tela inteira.
        self.cx = apiCaixa()

        # Guarda o último termo buscado em cada campo de filtro pra
        # buscaCliente/buscaEndereco/buscaTransporte não repetirem a
        # mesma chamada ao backend quando o on_change dispara sem o
        # valor ter de fato mudado (ex.: foco indo e voltando).
        self._lastFiltroCliente = None
        self._lastFiltroEndereco = None
        self._lastFiltroTransporte = None

        # Cache em memória do catálogo de tributos pra essa tela/sessão
        # -- antes era buscado do backend de novo a cada troca pra aba de
        # NFC-e (listItensParaNFe chamava listTributo() de novo, além do
        # listTributo() já carregado por preparaEmissaoNFce/listTributo).
        # Invalidado apenas se o processo reiniciar.
        self._tributosCache = None

        # Mesma ideia pro catálogo de produtos (combo de "novo pedido") --
        # antes era buscado do backend de novo toda vez que a tela de
        # pedido abria (preparaNovoPedido E exibePedido), mesmo esse
        # historicoPedido sendo reaproveitado pela sessão inteira
        # (delivery.abreJanelaHistorico só cria um novo se ainda não
        # existir). Invalidado só se o processo reiniciar.
        self._produtosCache = None

        self.initControls()

    def dismissJanela(self):
        self.janelaAberta = False
        self.focusItemPagamento = ''
        self.cancelWaitNFCe = True

    def preparaNovoPedido(self):
        self.isNovoPedido = True
        self.itensNovoPedido = []
        self.pagamentosNovoPedido = []

        # Reseta a dedupe de busca -- sem isso, buscar o mesmo cliente/
        # endereço/transporte num pedido novo posterior ao de uma busca
        # anterior (mesmo termo) seria ignorado por engano.
        self._lastFiltroCliente = None
        self._lastFiltroEndereco = None
        self._lastFiltroTransporte = None

        self.pedidoSelecionado = listaDePedido(
            NUMERO_PEDIDO=0,
            NUMERO_PEDIDO_IFOOD='',
            NUMERO_PEDIDO_ZE=0,
            DATA_HORA=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
            NOME_CLIENTE='',
            ORIGEM='NOVO',
            STATUS_PEDIDO='Novo',
            TRANSPORTE='',
            TOTAL_PEDIDO=0,
            TAXA_ENTREGA=0,
            PAGAMENTOS='',
            ENDERECO='',
            TELEFONE='',
            ITEMS='',
            ID_CAIXA=0,
            NUMERO_PEDIDO_DELIVERY=0,
            ORDEM='',
            STATUS_NFE=0,
        )

        self.tabs.tabs[3].disabled = True
        self.btnConcluirPedido.text = 'Salvar'
        self.btnConcluirPedido.update()
        self.tabs.update()

        self.tableItemPedido.rows = []
        self.tableItemPedido.update()

        self.tablePagamentos.rows = []
        self.tablePagamentos.update()

        self.comboClientePedido.options = []
        self.comboClientePedido.value = None
        self.comboClientePedido.update()

        self.comboEnderecoPedido.options = []
        self.comboEnderecoPedido.value = None
        self.comboEnderecoPedido.update()

        self.comboTransportePedido.options = []
        self.comboTransportePedido.value = None
        self.comboTransportePedido.update()

        self.txtFiltroCliente.value = 'CONSUMIDOR FINAL'
        self.txtFiltroEndereco.value = ''
        self.txtFiltroTransporte.value = ''
        self.txtFiltroProduto.value = ''

        self.txtQtdeItem.value = 1
        self.txtTaxaEntregaPedido.value = 0
        self.txtAdicionalPedido.value = 0
        self.txtDescontoPedido.value = 0
        self.txtDadosAdicionais.value = ''

        for item in (
            self.txtFiltroCliente,
            self.txtFiltroEndereco,
            self.txtFiltroTransporte,
            self.txtFiltroProduto,
            self.txtQtdeItem,
            self.txtTaxaEntregaPedido,
            self.txtAdicionalPedido,
            self.txtDescontoPedido,
            self.txtDadosAdicionais,
        ):
            item.update()

        self.buscaCliente()

        self.listaComboProduto = asyncio.run(self.getListaDeProdutosCache())
        self.somaItens()
        self.listaPagamentos()

    def renderItensNovoPedido(self):
        self.tableItemPedido.rows = [
            ft.DataRow(cells=[
                zTextCellHide(item['item'].ID_PRODUTO),
                zTextCell(item['descricao']),
                zTextCell(item['item'].QTDE),
                zTextCell(utils.currencyFormat(item['item'].PRECO_UNITARIO)),
                zTextCell(utils.currencyFormat(item['item'].VALOR_TOTAL)),
                ft.DataCell(
                    ft.IconButton(
                        icon=ft.icons.DELETE,
                        icon_color=ft.colors.RED_100,
                        on_click=lambda e, idx=idx: self.deleteItemNovoPedido(idx),
                    )
                ),
            ])
            for idx, item in enumerate(self.itensNovoPedido)
        ]

        self.tableItemPedido.update()
        self.somaItens()

    def deleteItemNovoPedido(self, idxRow: int):
        if idxRow < 0 or idxRow >= len(self.itensNovoPedido):
            return

        self.itensNovoPedido.pop(idxRow)
        self.renderItensNovoPedido()
        self.calculaRestanteAPagar(0)

    def getComboSelectedText(self, combo: ft.Dropdown) -> str:
        selected = next(
            (item.text for item in combo.options if item.key == combo.value),
            '',
        )

        return selected

    def _extractPriceValue(self, data) -> float:
        if isinstance(data, (int, float)):
            return float(data)

        if isinstance(data, str):
            txt = data.strip()

            try:
                payload = json.loads(txt)
                return self._extractPriceValue(payload)
            except:
                pass

            try:
                return utils.toNumber(txt)
            except:
                return None

        if isinstance(data, list):
            for item in data:
                found = self._extractPriceValue(item)

                if isinstance(found, (int, float)):
                    return float(found)

            return None

        if isinstance(data, dict):
            keyCandidates = (
                'PRECO',
                'PRECO_UNITARIO',
                'PRECO_BALCAO',
                'PRECO_VENDA',
                'VALOR',
            )

            for key in keyCandidates:
                if key in data:
                    found = self._extractPriceValue(data[key])

                    if isinstance(found, (int, float)):
                        return float(found)

            for item in data.values():
                found = self._extractPriceValue(item)

                if isinstance(found, (int, float)):
                    return float(found)

        return None

    def buscaPrecoGrade(self, idProduto: int) -> float:
        params = {
            'ID_PRODUTO': idProduto,
            'QTDE': self.txtQtdeItem.value
        }

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}buscaPrecoGrade',
            params,
        )

        if result.status_code != 200:
            return None

        try:
            payload = result.json()
        except:
            payload = result.text

        price = self._extractPriceValue(payload)

        if isinstance(price, (int, float)):
            return float(price)

        return None

    # getOrigem()/getStatusPedido() foram removidos daqui -- eram cópias
    # idênticas de delivery.getOrigem()/getStatusPedido() (mesma chamada,
    # mesmo parsing), e nenhum lugar deste arquivo chamava a versão
    # daqui (confirmado por busca) -- código morto duplicado. Quem
    # precisar dessas listas usa self.dl.getOrigem()/self.dl.getStatusPedido().

    def showProcessing(self):
        self.imgProcess.controls[0].visible = not self.imgProcess.controls[0].visible
        self.imgProcess.controls[0].update()

    def getPedido(self, record: listaDePedido) -> editPedido:

        self.isNovoPedido = False
        self.tabs.tabs[3].disabled = False
        self.btnConcluirPedido.text = 'Concluir pagamento(s)'
        self.btnConcluirPedido.update()
        self.tabs.update()

        filtro = filtroPedido(
            FILTRO=str(record.NUMERO_PEDIDO),
            ORIGEM='',
            STATUS=[]
        )

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getPedido',
            filtro.__dict__
        )

        if result is None:
            self.dl.showAlert(f'Erro interno. Verifique se o servidor {self.api.url} está funcionando')

        pedido_edit = None

        if result.status_code == 200:
            dados = result.json()

            pedido_edit = editPedido(**dados)

            pedido_edit.ITEMS = [editItemPedido(**item) for item in pedido_edit.ITEMS]
            pedido_edit.PAGAMENTOS = [editPedidoPagamento(**item) for item in pedido_edit.PAGAMENTOS]

            self.exibePedido(pedido_edit)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return pedido_edit

    def deletaItemPedido(self, item: editItemPedido, idxRow: int):

        if item.NUMERO_ITEM == 0:
            # Item ainda não confirmado pelo backend (ficou na fila
            # offline em addItemPedido) -- não dá pra deletar algo que
            # nem tem ID real ainda.
            self.dl.showAlert('Esse item ainda está sincronizando com o servidor. Tente novamente em alguns instantes.')
            return

        def fnYes(item1: editItemPedido):

            self.dl.page.close(confirm)

            try:
                result = self.api.makeRequest(
                    'post',
                    f'{self.api.url}deletaItemPedido',
                    numeroItemPedido(
                        NUMERO_ITEM=item.NUMERO_ITEM
                    ).__dict__
                )
            except Exception:
                filaGravacoes.salvar(
                    'post', 'deletaItemPedido', numeroItemPedido(NUMERO_ITEM=item.NUMERO_ITEM).__dict__,
                    descricao=f'Deletar item {item.NUMERO_ITEM} do pedido'
                )
                self.dl.showWarning(
                    'Sem conexão -- o item será removido automaticamente quando a rede voltar', 3
                )
                return

            if result.status_code == 200:
                self.getPedido(self.pedidoSelecionado)

            elif result.status_code not in [200]:
                self.dl.showAlert(
                    f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                    )

        descricao = f'{item.DESCRICAO_PRODUTO[0:30]}...' if len(item.DESCRICAO_PRODUTO) > 30 else item.DESCRICAO_PRODUTO

        confirm = zAlert_YesNo(
            f'Confirma deletar o item\n[{descricao}]?',
            self.dl.page,
            fnYes,
            item
        )

        self.dl.page.open(confirm)

    def addItemPedido(self):
        idProduto = 0

        try:
            idProduto = int(self.comboProdutoPedido.value)
        except:
            self.dl.showAlert('Erro ao obter o produto a inserir')
            return
        
        qtde = 0

        try:
            qtde = int(self.txtQtdeItem.value)
        except:
            self.dl.showAlert('Qtde inválida')
            return
        
        if qtde <=0:
            self.dl.showAlert('Qtde inválida')
            return

        if self.isNovoPedido:
            itemFound = next(
                (item for item in self.listaComboProduto if item.ID_PRODUTO == idProduto),
                None,
            )

            if itemFound is None:
                self.dl.showAlert('Erro ao obter os dados do produto selecionado')
                return

            precoUnitario = self.buscaPrecoGrade(idProduto)

            if not isinstance(precoUnitario, (int, float)):
                self.dl.showAlert('Nao foi possivel obter o preco do produto via buscaPrecoGrade')
                return

            valorTotal = float(precoUnitario) * qtde

            self.itensNovoPedido.append(
                {
                    'descricao': itemFound.DESCRICAO_PRODUTO,
                    'item': itemPedido(
                        NUMERO_ITEM=0,
                        NUMERO_PEDIDO=0,
                        ID_PRODUTO=idProduto,
                        CODIGO_PRODUTO='',
                        QTDE=qtde,
                        PRECO_UNITARIO=float(precoUnitario),
                        VALOR_TOTAL=float(valorTotal),
                        ID_TRIBUTO=0,
                        OBS_ITEM='',
                        ID_ITEM_LOCAL=0,
                        ID_TERMINAL=0,
                    ),
                }
            )

            self.renderItensNovoPedido()
            self.txtQtdeItem.value = 1
            self.txtQtdeItem.update()
            self.calculaRestanteAPagar(0)
            self.txtFiltroProduto.focus()
            return

        record = itemPedido(
            NUMERO_ITEM=0,
            NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO,
            ID_PRODUTO=idProduto,
            CODIGO_PRODUTO= '',
            QTDE=qtde,
            PRECO_UNITARIO=0,
            VALOR_TOTAL=0,
            ID_TRIBUTO=0,
            OBS_ITEM='',
            ID_ITEM_LOCAL=0,
            ID_TERMINAL=0
        )

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}addItem',
                record.__dict__
            )
        except Exception:
            filaGravacoes.salvar(
                'post', 'addItem', record.__dict__,
                descricao=f'Adicionar item ao pedido {record.NUMERO_PEDIDO}'
            )
            self.dl.showWarning(
                'Sem conexão -- o item será adicionado automaticamente quando a rede voltar', 3
            )
            self.txtQtdeItem.value = 1
            self.txtQtdeItem.update()
            self.txtFiltroProduto.focus()
            return

        if result.status_code == 200:
            self.getPedido(self.pedidoSelecionado)
            self.txtQtdeItem.value = 1
            self.txtQtdeItem.update()
            self.txtFiltroProduto.focus()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def listaItens(self):
        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listaItens',
            filtroNumeroPedido(
                NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            message = result.json()

            self.pedidoSelecionado.ITEMS = [editItemPedido(**item) for item in (message or [])]
            self.exibePedido(self.pedidoSelecionado)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def get_Dados_Cliente_Endereco_Transporte(self, pedido: editPedido) -> Cliente_Endereco_Transporte:
        dados = Cliente_Endereco_Transporte(
            ID_CLIENTE=pedido.ID_CLIENTE,
            NOME_CLIENTE='',
            ID_ENDERECO=pedido.ID_ENDERECO,
            ENDERECO='',
            ID_TRANSPORTE=pedido.ID_TRANSPORTE,
            NOME_TRANSPORTE=''
        )

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}get_Dados_Cliente_Endereco_Transporte',
            dados.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = None

        if result.status_code == 200:
            message = result.json()

            listResult = Cliente_Endereco_Transporte(**message)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    def exibePedido(self, pedido: editPedido):

        self.tableItemPedido.rows.clear()
        self.tableItemPedido.update()

        self.tableItemPedido.rows = [
            ft.DataRow(cells=[
                zTextCellHide(record.ID_PRODUTO),
                zTextCell(record.DESCRICAO_PRODUTO),
                zTextCell(record.QTDE),
                zTextCell(utils.currencyFormat(record.PRECO)),
                zTextCell(utils.currencyFormat(record.TOTAL)),
                zButtonDeleteItemPedido(
                    record,
                    self.deletaItemPedido,
                    idx
                    )
            ])

            for idx, record in enumerate(pedido.ITEMS)
        ]

        self.tableItemPedido.update()

        self.txtTaxaEntregaPedido.value = pedido.TAXA_ENTREGA
        self.txtAdicionalPedido.value = pedido.VALOR_ADICIONAL
        self.txtDescontoPedido.value = pedido.VALOR_DESCONTO

        dados = asyncio.run(
            self.get_Dados_Cliente_Endereco_Transporte(pedido)
            )

        self.populateCombo(
            self.comboClientePedido,
            ft.dropdown.Option(
                key=dados.ID_CLIENTE,
                text=dados.NOME_CLIENTE
            )
        )

        self.populateCombo(
            self.comboEnderecoPedido,
            ft.dropdown.Option(
                key=dados.ID_ENDERECO,
                text=dados.ENDERECO
            )
        )

        self.populateCombo(
            self.comboTransportePedido,
            ft.dropdown.Option(
                key=dados.ID_TRANSPORTE,
                text=dados.NOME_TRANSPORTE
            )
        )

        self.txtDadosAdicionais.value = pedido.INFO_ADICIONAL
        self.txtDadosAdicionais.update()

        def cleanFilters(item):
            item.value = ''
            item.update()

        for item in (
            self.txtFiltroCliente,
            self.txtFiltroEndereco,
            self.txtFiltroTransporte,
            self.txtFiltroProduto,
        ):
            cleanFilters(item)

        self.somaItens()

        self.listaComboProduto = asyncio.run(
            self.getListaDeProdutosCache()
        )

    def populateCombo(self, combo: ft.Dropdown, option: ft.dropdown.Option):
        combo.options.clear()
        combo.options.append(option)

        combo.value = option.key
        combo.update()

    def cancelaPedido(self, pedido: listaDePedido):
        self.showProcessing()

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}cancelaPedido',
            pedido.__dict__
        )

        if result is None:
            self.dl.showAlert(f'Erro interno. Verifique se o servidor {self.api.url} está funcionando')
            return

        if result.status_code == 200:

            def getDtRow(row: ft.DataRow):
                retorno = row.cells[1].content.content.value == pedido.NUMERO_PEDIDO

                return row if retorno == True else None
            
            row = next(
                (
                    row_item
                    for row_item in (getDtRow(item) for item in self.tablePedido.rows)
                    if isinstance(row_item, ft.DataRow)
                ),
                None,
            )

            if row is None:
                self.showProcessing()
                return

            colStatus = row.cells[3]

            oldText = colStatus.content.content.value.split('\n')
            colStatus.content.content.bgcolor = ft.colors.WHITE
            colStatus.content.content.color = ft.colors.RED

            colStatus.content.content.value = '\n'.join((
                oldText[0],
                'Cancelado'
            ))

            row.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )
            
        self.showProcessing()

    def getFiscalCliente(self, NUMERO_PEDIDO: int) -> fiscalCliente:

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getFiscalCliente',
            filtroNumeroPedido(
                NUMERO_PEDIDO=NUMERO_PEDIDO
            ).__dict__
        )

        retorno = None

        if result is None:
            self.dl.showAlert(f'Erro interno. Verifique se o servidor {self.api.url} está funcionando')
            return

        if result.status_code == 200:
            message = result.json()

            retorno = fiscalCliente(**message)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )
            
        return retorno

    def abaFiscal(self, record: listaDePedido):
        self.getPedido(record)

        self.tabs.selected_index = 3
        self.tabs.update()

        fiscal = self.getFiscalCliente(record.NUMERO_PEDIDO)

        self.txtCPFNFCe.value = self.onlyDigits(
            fiscal.CPF
        )

        self.txtCPFNFCe.update()

        self.pedidoSelecionado = record

        self.preparaEmissaoNFce()

    def abaPagamentos(self, record: listaDePedido):
        self.getPedido(record)

        self.tabs.selected_index = 1
        self.tabs.update()
        self.pedidoSelecionado = record

        self.listaPagamentos()

    async def get_Lista_de_Produtos(self) -> List[comboProduto]:
        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}get_Lista_de_Produtos',
                None
            )
        except Exception:
            # Sem conexão -- usa o último catálogo salvo localmente (json_
            # temp/produtos_combo.json, gravado da última vez que essa
            # busca deu certo), pra ao menos tentar montar um pedido novo.
            listResult = self.cx.getComboProdutosFromJson()

            if len(listResult) > 0:
                self.dl.showWarning(
                    'Sem conexão -- usando catálogo de produtos salvo localmente (pode estar desatualizado)', 3
                )
            else:
                self.dl.showAlert('Sem conexão e nenhum catálogo de produtos salvo localmente ainda.')

            return listResult

        listResult = []

        if result.status_code == 200:
            listResult = [comboProduto(**item) for item in (result.json() or [])]
            self.cx.updateJsonComboProdutos(listResult)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    async def getListaDeProdutosCache(self) -> List[comboProduto]:
        # Catálogo de produtos pra sessão -- antes preparaNovoPedido e
        # exibePedido buscavam ele de novo do backend toda vez que a
        # tela de pedido abria (novo ou existente), mesmo esse
        # historicoPedido sendo reaproveitado a sessão inteira. Busca só
        # na primeira vez e reaproveita depois.
        if self._produtosCache is None:
            self._produtosCache = await self.get_Lista_de_Produtos()

        return self._produtosCache

    async def filtra_Produto_Combo(self):
        filtro = self.txtFiltroProduto.value.strip()
        self.comboProdutoPedido.options.clear()

        if len(filtro) > 0:
            filtrados = utils.applyManyFilters_itemProduct(
                filtro.upper(),
                self.listaComboProduto
            )

            self.comboProdutoPedido.options = [
                ft.dropdown.Option(
                    key=f'{item.ID_PRODUTO}',
                    text=f'{item.DESCRICAO_PRODUTO.upper()}'
                    )
                for item in filtrados
            ]

            if len(filtrados) > 0:
                self.comboProdutoPedido.value = filtrados[0].ID_PRODUTO

        self.comboProdutoPedido.update()

    def tabChanged(self, e):
        self.cancelWaitNFCe = True 
        self.imgProcessNFCe.controls[0].visible = False
        self.imgProcessNFCe.controls[0].update()

        if e.data == '0':
            if not self.isNovoPedido:
                self.getPedido(self.pedidoSelecionado)

        elif e.data == '1':
            self.listaPagamentos()
            self.comboPagamento.focus()

        elif e.data == '2':
            self.getListaCliente()
            self.txtFiltroCliente1.focus()

        elif e.data == '3':
            if self.isNovoPedido:
                self.dl.showAlert('Pedido novo ainda não foi salvo')
                self.tabs.selected_index = 1
                self.tabs.update()
                return

            self.preparaEmissaoNFce()

    def buscaCliente(self) -> List[comboCliente]:

        filtro = filtroCliente(
            FILTRO=self.txtFiltroCliente.value
        )

        termo = filtro.FILTRO.strip()

        # Antes disparava uma chamada ao backend a cada tecla digitada,
        # sem checar se o termo mudou de fato desde a última busca.
        if len(termo) < 2 or termo == self._lastFiltroCliente:
            return

        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}buscaCliente',
                filtro.__dict__
            )
        except Exception:
            # Sem conexão -- cai pro cache local (json_temp/clientes.json,
            # semeado pelo botão "Atualizar dados locais") em vez de só
            # avisar e deixar o combo vazio.
            listResult = self.cx.getClientesFromJson(termo)

            if len(listResult) > 0:
                self.comboClientePedido.options = [
                    ft.dropdown.Option(
                        key=item.ID_CLIENTE,
                        text=', '.join((
                            item.NOME_CLIENTE,
                            f'Tel.: {item.TELEFONE_CLIENTE}'
                        ))
                    )
                    for item in listResult
                ]
                self.comboClientePedido.value = listResult[0].ID_CLIENTE
                self.comboClientePedido.update()

                self.buscaEndereco()

                self.dl.showWarning('Sem conexão -- usando clientes salvos localmente (pode estar desatualizado)', 3)
            else:
                self.dl.showWarning('Sem conexão -- não foi possível buscar clientes agora', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [comboCliente(**item) for item in (message or [])]

            self.comboClientePedido.options = [
                ft.dropdown.Option(
                    key=item.ID_CLIENTE,
                    text=', '.join((
                        item.NOME_CLIENTE,
                        f'Tel.: {item.TELEFONE_CLIENTE}'
                    ))
                )
                for item in listResult
            ]

            if len(listResult) > 0:
                self.comboClientePedido.value = listResult[0].ID_CLIENTE
                self.buscaEndereco()

                # Só marca o termo como "já buscado" quando de fato veio
                # resultado -- antes isso era marcado ANTES da chamada,
                # então se o backend respondesse vazio uma vez (erro
                # transitório, timeout etc.), o mesmo termo ficava preso
                # retornando vazio pra sempre, mesmo tentando de novo.
                self._lastFiltroCliente = termo

            self.comboClientePedido.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult
    
    def buscaEndereco(self) -> List[comboEndereco]:
        idCliente = 0

        try:
            idCliente = int(self.comboClientePedido.value)
        except:
            return []
        
        filtro = filtroEndereco(
            ID_CLIENTE=idCliente,
            FILTRO=self.txtFiltroEndereco.value
        )

        # Sem gate de tamanho mínimo aqui de propósito -- filtro vazio é
        # "lista todos os endereços desse cliente", um uso válido. Só
        # evita repetir a MESMA busca (cliente + termo) que já trouxe
        # resultado antes.
        chave = (idCliente, filtro.FILTRO.strip())

        if chave == self._lastFiltroEndereco:
            return []

        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}buscaEndereco',
                filtro.__dict__
            )
        except Exception:
            # Sem conexão -- cai pro cache local (json_temp/enderecos.json,
            # semeado pelo botão "Atualizar dados locais") em vez de só
            # avisar e deixar o combo vazio.
            listResult = self.cx.getEnderecosFromJson(idCliente, filtro.FILTRO)

            if len(listResult) > 0:
                self.comboEnderecoPedido.options = [
                    ft.dropdown.Option(
                        key=item.ID_ENDERECO,
                        text=' '.join((
                            item.ENDERECO,
                            item.NUMERO_ENDERECO,
                            item.COMPLEMENTO_ENDERECO
                        ))
                    )
                    for item in listResult
                ]
                self.comboEnderecoPedido.value = listResult[0].ID_ENDERECO
                self.comboEnderecoPedido.update()

                self.dl.showWarning('Sem conexão -- usando endereços salvos localmente (pode estar desatualizado)', 3)
            else:
                self.dl.showWarning('Sem conexão -- não foi possível buscar endereços agora', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [comboEndereco(**item) for item in (message or [])]

            self.comboEnderecoPedido.options = [
                ft.dropdown.Option(
                    key=item.ID_ENDERECO,
                    text=' '.join((
                        item.ENDERECO,
                        item.NUMERO_ENDERECO,
                        item.COMPLEMENTO_ENDERECO
                    ))
                )
                for item in listResult
            ]

            if len(listResult) > 0:
                self.comboEnderecoPedido.value = listResult[0].ID_ENDERECO

                # Só marca a chave como "já buscada" quando de fato veio
                # resultado -- antes isso era marcado ANTES da chamada,
                # então se o backend respondesse vazio uma vez (erro
                # transitório, timeout etc.), a mesma busca ficava presa
                # retornando vazio pra sempre, mesmo tentando de novo.
                self._lastFiltroEndereco = chave

            self.comboEnderecoPedido.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    def buscaTransporte(self) -> List[comboTransporte]:

        filtro = filtroTransporte(
            FILTRO=self.txtFiltroTransporte.value
        )

        termo = filtro.FILTRO.strip()

        # Antes disparava uma chamada ao backend a cada tecla digitada,
        # sem checar se o termo mudou de fato desde a última busca.
        if len(termo) == 0 or termo == self._lastFiltroTransporte:
            return

        try:
            result = self.api.makeRequest(
                'get',
                f'{self.api.url}buscaTransporte',
                filtro.__dict__
            )
        except Exception:
            # Sem conexão -- cai pro cache local (json_temp/transportes.json,
            # semeado pelo botão "Atualizar dados locais") em vez de só
            # avisar e deixar o combo vazio.
            listResult = self.cx.getTransportesFromJson(termo)

            if len(listResult) > 0:
                self.comboTransportePedido.options = [
                    ft.dropdown.Option(
                        key=item.ID_TRANSPORTE,
                        text=item.NOME_TRANSPORTE
                    )
                    for item in listResult
                ]
                self.comboTransportePedido.value = listResult[0].ID_TRANSPORTE
                self.comboTransportePedido.update()

                self.dl.showWarning('Sem conexão -- usando transportes salvos localmente (pode estar desatualizado)', 3)
            else:
                self.dl.showWarning('Sem conexão -- não foi possível buscar transportes agora', 3)

            return listResult

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [comboTransporte(**item) for item in (message or [])]

            self.comboTransportePedido.options = [
                ft.dropdown.Option(
                    key=item.ID_TRANSPORTE,
                    text=item.NOME_TRANSPORTE
                )
                for item in listResult
            ]

            if len(listResult) > 0:
                self.comboTransportePedido.value = listResult[0].ID_TRANSPORTE

                # Só marca o termo como "já buscado" quando de fato veio
                # resultado -- antes isso era marcado ANTES da chamada,
                # então se o backend respondesse vazio uma vez (erro
                # transitório, timeout etc.), o mesmo termo ficava preso
                # retornando vazio pra sempre, mesmo tentando de novo.
                self._lastFiltroTransporte = termo

            self.comboTransportePedido.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult
    
    def somaItens(self) -> float:
        soma = 0.00

        try:
            soma = sum(
                utils.toNumber(item.cells[4].content.content.value)
                    for item in self.tableItemPedido.rows
            )
        except:
            pass

        self.lblSoma.value = f'Produtos: {utils.currencyFormat(soma)}'
        self.lblSoma.update()

        return soma

    def savePedido(self):

        dados = self.validaPedido()

        if dados is None:
            return

        if self.isNovoPedido:
            self.dadosPedidoNovoCache = dados
            self.tabs.selected_index = 1
            self.listaPagamentos()
            self.tabs.update()
            return

        # Grava na fila JÁ e tenta enviar em paralelo, mesmo padrão de
        # saveNovoPedido -- transparente com ou sem conexão, o usuário
        # não espera a rede pra seguir editando o pedido.
        filaGravacoes.salvarEEnviar(
            'post', 'savePedido', dados.__dict__,
            descricao=f'Salvar edição do pedido {self.pedidoSelecionado.NUMERO_PEDIDO}'
        )

        self.tabs.selected_index = 1
        self.listaPagamentos()
        self.tabs.update()

    def validaPedido(self):
        idCliente = 0

        try:
            idCliente = int(self.comboClientePedido.value)
        except:
            self.dl.showAlert('Selecione o cliente antes de salvar')
            return
        
        idEndereco = 0

        try:
            idEndereco = int(self.comboEnderecoPedido.value)
        except:
            self.dl.showAlert('Selecione o endereço do cliente antes de salvar')
            return
        
        idTransporte = 0

        try:
            idTransporte = int(self.comboTransportePedido.value)
        except:
            pass

        vTaxaEntrega = 0
        
        try:
            vTaxaEntrega = utils.toFloat(self.txtTaxaEntregaPedido.value)
        except:
            self.dl.showAlert('Erro ao obter o valor da taxa de entrega')
            return
        
        vAdicional = 0

        try:    
            vAdicional = utils.toFloat(self.txtAdicionalPedido.value)
        except:
            self.dl.showAlert('Erro ao obter o valor do adicional')
            return

        vDesconto = 0

        try:    
            vDesconto = utils.toFloat(self.txtDescontoPedido.value)
        except:
            self.dl.showAlert('Erro ao obter o valor do desconto')
            return

        soma = self.somaItens()

        return dadosPedido(
            NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO,
            ID_CLIENTE=idCliente,
            ID_ENDERECO=idEndereco,
            ID_TRANSPORTE=idTransporte,
            TAXA_ENTREGA=vTaxaEntrega,
            ADICIONAL=vAdicional,
            DESCONTO=vDesconto,
            INFO_ADICIONAL=self.txtDadosAdicionais.value,
            TOTAL_PRODUTOS=soma
        )

    def getTotalPedido(self, NUMERO_PEDIDO: int):

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getTotalPedido',
            filtroNumeroPedido(
                NUMERO_PEDIDO=NUMERO_PEDIDO
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )
            
        retorno = 0.00

        if result.status_code == 200:
            message = result.json()

            retorno = TOTAL_PEDIDO(**message)

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return retorno

    def calculaRestanteAPagar(self, NUMERO_PEDIDO: int) -> float:
        if self.isNovoPedido:
            totalProdutos = sum(item['item'].VALOR_TOTAL for item in self.itensNovoPedido)

            try:
                taxaEntrega = utils.toFloat(self.txtTaxaEntregaPedido.value)
            except:
                taxaEntrega = 0

            try:
                adicional = utils.toFloat(self.txtAdicionalPedido.value)
            except:
                adicional = 0

            try:
                desconto = utils.toFloat(self.txtDescontoPedido.value)
            except:
                desconto = 0

            APagar = (totalProdutos + adicional + taxaEntrega) - desconto

            class _Total:
                TOTAL_PRODUTOS = totalProdutos
                VALOR_ADICIONAL = adicional
                TAXA_ENTREGA = taxaEntrega
                VALOR_DESCONTO = desconto

            totalAPagar = _Total
        else:
            totalAPagar = self.getTotalPedido(NUMERO_PEDIDO)

        self.btnConcluirPedido.style.bgcolor ='#D3D3D3'
        self.btnConcluirPedido.disabled = True
        self.btnConcluirPedido.update()

        totalPago = 0.00

        if len(self.tablePagamentos.rows) > 0:
            totalPago = sum(
                utils.toNumber(item.cells[2].content.content.value)
                  for item in self.tablePagamentos.rows
            )

        if not self.isNovoPedido:
            APagar = (totalAPagar.TOTAL_PRODUTOS + totalAPagar.VALOR_ADICIONAL + totalAPagar.TAXA_ENTREGA) - totalAPagar.VALOR_DESCONTO

        self.lblTotalAPagar.value = f'Total a pagar: {utils.currencyFormat(APagar)}'
        self.lblTotalProdutos.value = f'Produtos: {utils.currencyFormat(totalAPagar.TOTAL_PRODUTOS)}'
        self.lblTaxaEntrega.value = f'Taxa de entrega: {utils.currencyFormat(totalAPagar.TAXA_ENTREGA)}'
        self.lblAdicional.value = f'Valor adicional: {utils.currencyFormat(totalAPagar.VALOR_ADICIONAL)}'
        self.lblDesconto.value = f'Desconto: {utils.currencyFormat(totalAPagar.VALOR_DESCONTO)}'

        for item in (
            self.lblTotalProdutos,
            self.lblTaxaEntrega,
            self.lblAdicional,
            self.lblDesconto,
            self.lblTotalAPagar,
        ):
            item.update()

        # Arredonda logo aqui -- soma de floats (ex.: vários pagamentos)
        # pode dar um resíduo tipo 1.1368683772161603e-13 em vez de 0.0
        # exato, e o botão de concluir (linha abaixo, restante == 0.00)
        # ficava desabilitado mesmo com a tela mostrando R$ 0,00 (que já
        # exibe arredondado via currencyFormat).
        restante = round(APagar - totalPago, 2)

        self.lblTroco.color='#2E3349'
        self.lblTroco.value = f'Troco: {utils.currencyFormat(0)}'
        self.VALOR_TROCO = 0.00

        if restante < 0.00:
            troco = restante * (-1)
            self.VALOR_TROCO = troco
            self.lblTroco.color=ft.colors.RED
            self.lblTroco.value = f'Troco: {utils.currencyFormat(troco)}'
            restante = 0

        self.lblTroco.update()

        self.lblRestante.color='#2E3349'

        if restante > 0.00:
            self.lblRestante.color=ft.colors.RED

        self.lblRestante.value = f'Total restante: {utils.currencyFormat(restante)}'
        self.lblRestante.update()

        if restante == 0.00:
            self.btnConcluirPedido.disabled = False
            self.btnConcluirPedido.style.bgcolor='#000080'
            self.btnConcluirPedido.update()
            self.btnConcluirPedido.focus()

        if self.focusItemPagamento != 'txtValorPagoPedido':
            self.txtValorPagoPedido.value = round(restante, 2)
            self.txtValorPagoPedido.update()

        self.sugestaoPagamento = self.comboPagamento.value

        self.txtValorPagoPedido.focus()

        return restante

    def okPagamento(self) -> bool:
        selectedPayment = next(
            (item for item in self.comboPagamento.options if item.key == self.comboPagamento.value),
            None,
        )

        if selectedPayment is None:
            self.dl.showAlert('Selecione uma forma de pagamento antes de registrar')
            self.comboPagamento.focus()
            return False

        return True

    def addItemPagamento(self):
        if not self.okPagamento():
            return

        selectedPayment = next(
            (item for item in self.comboPagamento.options if item.key == self.comboPagamento.value),
            None,
        )

        if selectedPayment is None:
            self.dl.showAlert('Selecione uma forma de pagamento antes de registrar')
            self.comboPagamento.focus()
            return

        descricaoForma = selectedPayment.text

        rec = pagamentoPedido(
            NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO,
            ID_PAGAMENTO=0,
            ID_FORMA=int(self.comboPagamento.value),
            DESCRICAO_FORMA=descricaoForma,
            VALOR_PAGO=utils.toFloat(self.txtValorPagoPedido.value),
            CODIGO_AUTORIZACAO=''
        )

        if self.isNovoPedido:
            rec.ID_PAGAMENTO = len(self.pagamentosNovoPedido) + 1
            rec.NUMERO_PEDIDO = 0
            self.pagamentosNovoPedido.append(rec)
            self.listaPagamentos()
            self.comboPagamento.focus()
            return

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}addItemPagamento',
                rec.__dict__
            )
        except Exception:
            filaGravacoes.salvar(
                'post', 'addItemPagamento', rec.__dict__,
                descricao=f'Adicionar pagamento ao pedido {rec.NUMERO_PEDIDO}'
            )
            self.dl.showWarning(
                'Sem conexão -- o pagamento será registrado automaticamente quando a rede voltar', 3
            )
            self.comboPagamento.focus()
            return

        if result.status_code == 200:
            self.listaPagamentos()
            self.comboPagamento.focus()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def deleteItemPagamento(self, ID_PAGAMENTO: int):

        if self.isNovoPedido:
            self.pagamentosNovoPedido = [
                item for item in self.pagamentosNovoPedido if item.ID_PAGAMENTO != ID_PAGAMENTO
            ]

            self.listaPagamentos()
            return

        if ID_PAGAMENTO == 0:
            # Pagamento ainda não confirmado pelo backend (ficou na fila
            # offline em addItemPagamento) -- não dá pra deletar algo que
            # nem tem ID real ainda.
            self.dl.showAlert('Esse pagamento ainda está sincronizando com o servidor. Tente novamente em alguns instantes.')
            return

        def confirmDelete(ID_PAGAMENTO: int):
            try:
                result = self.api.makeRequest(
                    'post',
                    f'{self.api.url}deleteItemPagamento',
                    filtroIDPagamento(
                        ID_PAGAMENTO=ID_PAGAMENTO
                    ).__dict__
                )
            except Exception:
                filaGravacoes.salvar(
                    'post', 'deleteItemPagamento', filtroIDPagamento(ID_PAGAMENTO=ID_PAGAMENTO).__dict__,
                    descricao=f'Deletar pagamento {ID_PAGAMENTO}'
                )
                self.dl.showWarning(
                    'Sem conexão -- o pagamento será removido automaticamente quando a rede voltar', 3
                )
                return

            if result.status_code == 200:
                self.listaPagamentos()

            elif result.status_code not in [200]:
                self.dl.showAlert(
                    f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                    )

        d1 = zAlert_YesNo_Pagamento(
            'Confirma deletar esse pagamento?',
            self.dl.page,
            confirmDelete,
            ID_PAGAMENTO
        )

        self.dl.page.open(d1)

    def getListaDePagamentos(self) -> List[pagamentoPedido]:

        if self.isNovoPedido:
            return self.pagamentosNovoPedido

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listaPagamentos',
            filtroNumeroPedido(
                NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )
            
        retorno = []

        if result.status_code == 200:
            message = result.json()

            retorno = [pagamentoPedido(**item) for item in (message or [])]

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return retorno

    def listaPagamentos(self):

        lista = self.getListaDePagamentos()

        self.tablePagamentos.rows = [
            ft.DataRow(cells=[
                zTextCell(rec.ID_FORMA, 20),
                zTextCell(rec.DESCRICAO_FORMA, 150),
                zValueCell(utils.currencyFormat(rec.VALOR_PAGO)),
                zTextCell(rec.CODIGO_AUTORIZACAO, 30),
                zButtonDeletePagamentoPedido(
                    self.deleteItemPagamento,
                    rec.ID_PAGAMENTO
                )
            ])
            for rec in lista
        ]
        self.tablePagamentos.update()

        restante = self.calculaRestanteAPagar(self.pedidoSelecionado.NUMERO_PEDIDO)

        self.txtValorPagoPedido.value = round(restante, 2)
        self.txtValorPagoPedido.update()

    def listaFormaPagto(self) -> List[listaFormaPagto]:
        lista = []

        try:
            cx = self.cx
            lista = cx.listFormaPagto(
                filtroFormaPagto(
                    NOME=""
                )
            )

            cx.updateJsonFormaPagto(lista)

        except Exception as ex:
            mensagem = ex.args[0] if len(ex.args) > 0 else str(ex)

            if 'Verifique se o servidor' in mensagem:
                # Sem conexão -- usa as últimas formas de pagamento
                # salvas localmente (json_temp/formaPagto.json), pra ao
                # menos tentar montar um pedido novo.
                lista = self.cx.getFormaPagtoFromJson()

                if len(lista) > 0:
                    self.dl.showWarning(
                        'Sem conexão -- usando formas de pagamento salvas localmente (pode estar desatualizado)', 3
                    )
                else:
                    self.dl.showAlert('Sem conexão e nenhuma forma de pagamento salva localmente ainda.')
            else:
                self.dl.showAlert(mensagem)

        return lista

    def saveNovoPedido(self):

        idCaixa = 0

        try:
            idCaixa = int(self.dl.ID_CAIXA)
        except:
            pass

        if idCaixa <= 0:
            self.dl.showAlert('É necessário abrir o caixa antes de salvar um pedido novo')
            return

        dados = self.validaPedido()

        if dados is None:
            return

        if len(self.itensNovoPedido) == 0:
            self.dl.showAlert('Adicione ao menos um item ao pedido novo antes de salvar')
            return

        if len(self.pagamentosNovoPedido) == 0:
            self.dl.showAlert('Adicione ao menos um pagamento ao pedido novo antes de salvar')
            return

        restante = self.calculaRestanteAPagar(0)

        if restante > 0.00:
            self.dl.showAlert('Total de pagamento(s) insuficiente para concluir')
            return

        now = datetime.now()
        dh = datetime.strftime(now, '%d/%m/%Y %H:%M')

        totalPagamentos = sum(item.VALOR_PAGO for item in self.pagamentosNovoPedido)
        totalProdutos = dados.TOTAL_PRODUTOS if dados.TOTAL_PRODUTOS > 0 else totalPagamentos
        totalPedido = (totalProdutos + dados.ADICIONAL + dados.TAXA_ENTREGA) - dados.DESCONTO

        nomeCliente = self.getComboSelectedText(self.comboClientePedido)
        enderecoCliente = self.getComboSelectedText(self.comboEnderecoPedido)
        nomeTransporte = self.getComboSelectedText(self.comboTransportePedido)

        telefoneCliente = ''

        if 'Tel.:' in nomeCliente:
            parts = nomeCliente.split('Tel.:')
            nomeCliente = parts[0].replace(',', '').strip()
            telefoneCliente = parts[1].strip() if len(parts) > 1 else ''

        pedidoJson = pedido(
            NUMERO_PEDIDO=0,
            DATA_HORA=dh,
            DATA_ENTREGA=dh,
            DATA_HORA_AGENDA=dh,
            TEMPO_ENTREGA='',
            TEMPO_RETIRADA_LOJA=dh,
            TEMPO_MOTOBOY_CAMINHO=dh,
            ID_CLIENTE=int(self.comboClientePedido.value),
            ID_ENDERECO=int(self.comboEnderecoPedido.value),
            CPF='',
            IE='',
            NOME_CLIENTE=nomeCliente,
            ENDERECO_CLIENTE=enderecoCliente,
            BAIRRO_CLIENTE='',
            TELEFONE_CLIENTE=telefoneCliente,
            LATITUDE=0,
            LONGITUDE=0,
            ORIGEM='Delivery próprio',
            ID_CAIXA=idCaixa,
            STATUS_PEDIDO=8,
            NUMERO_PESSOAS=1,
            NUMERO_VENDA=0,
            TIPO_ADICIONAL='% geral',
            TOTAL_PRODUTOS=totalProdutos,
            TROCO=self.VALOR_TROCO,
            DESCONTO=dados.DESCONTO,
            ADICIONAL=dados.ADICIONAL,
            TAXA_ENTREGA=dados.TAXA_ENTREGA,
            TOTAL_PEDIDO=totalPedido,
            MOTIVO_DEVOLUCAO='',
            ID_TRANSPORTE=-1,
            INFO_ADICIONAL=dados.INFO_ADICIONAL,
            NUMERO_PEDIDO_ZE_DELIVERY=0,
            NUMERO_PEDIDO_DELIVERY=0,
            NUMERO_PEDIDO_LALAMOVE='',
            NUMERO_PEDIDO_IFOOD='',
            ID_PEDIDO_IFOOD='',
            TIPO_PEDIDO_IFOOD=0,
            CODIGO_IDENTIFICACAO_IFOOD='',
            ORDER_NUMBER_GOOMER=0,
            ID_PEDIDO_GOOMER=0,
            ORDER_NUMBER_WABIZ=0,
            INTERNAL_KEY_WABIZ='',
            ORDER_NUMBER_RAPPI=0,
            REQUEST_ID_FATTORINO='',
            INTERNAL_KEY_ZION='',
            MOTIVO_CANCELAMENTO='',
            COMENTARIOS_AVALIACAO='',
            NOTA_AVALIACAO=0,
            ORDEM_ROTEIRO=0,
            TEMPO_ATENDIMENTO_ROBO=dh,
            TEMPO_ENTREGA_PEDIDO=dh,
            ID_PEDIDO_LOCAL=0,
            ID_TERMINAL=0
        )

        pagamentosJson = [
            pedidoPagamento(
                ID_PAGAMENTO=0,
                NUMERO_PEDIDO=0,
                DATA_HORA=dh,
                FORMA_PAGTO=item.DESCRICAO_FORMA,
                VALOR_PAGO=item.VALOR_PAGO,
                ID_CAIXA=idCaixa,
                ORIGEM='Delivery próprio',
                ID_PAGAMENTO_LOCAL=0,
                ID_TERMINAL=0,
                CODIGO_NSU='',
                VALOR_PAGO_STONE=0,
                DATA_AUTORIZACAO='',
                BANDEIRA='',
            )
            for item in self.pagamentosNovoPedido
        ]

        orderJson = Order(
            pedido=pedidoJson,
            itemsPedido=[item['item'] for item in self.itensNovoPedido],
            pagamento=pagamentosJson,
            impressaoPedido=IMPRESSAO_PEDIDO(
                IMPRESSAO_NAO_FISCAL=0,
                IMPRESSAO_FISCAL=1 if self.impressaoFiscal.value else 0,
                NUMERO_IMPRESSORA=int(self.comboNumeroImpressora.value),
                NUMERO_VIAS=1
            )
        )

        # Grava na fila JÁ (garantia de durabilidade -- o pedido
        # sobrevive mesmo se o app fechar ou a rede cair no instante
        # seguinte) e, em paralelo, tenta enviar pro backend na hora,
        # sem fazer o usuário esperar a rede. Transparente com ou sem
        # conexão: o pedido só aparece na lista com NUMERO_PEDIDO real
        # quando a fila confirmar (na hora, se der certo de primeira, ou
        # depois, quando a rede voltar -- filaGravacoes.aoSincronizar
        # atualiza a lista sozinho quando isso acontecer).
        filaGravacoes.salvarEEnviar(
            'post', 'saveOrder', asdict(orderJson),
            descricao=f'Salvar pedido novo (cliente {nomeCliente})',
            aoConfirmar=self._imprimeAposSalvar if self.impressaoNaoFiscal.value else None
        )

        self.dl.page.close(self.dlgPedidos)

        self.dl.showWarning('Pedido salvo -- enviando ao servidor...', 2)

    def _imprimeAposSalvar(self, resposta):
        if isinstance(resposta, dict) and resposta.get('NUMERO_PEDIDO'):
            asyncio.run(self.dl.imprimePedidoDireto(resposta['NUMERO_PEDIDO']))

    def concluiPagamentos(self):

        if self.isNovoPedido:
            self.saveNovoPedido()
            return

        # if restante > 0.00:
        #     self.dl.showAlert('Total de pagamento(s) insuficiente para concluir')
        #     return

        dados = conclusaoPagamento(
            NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO,
            IMPRESSAO=False,
            FISCAL=self.impressaoFiscal.value,
            NUMERO_IMPRESSORA=int(self.comboNumeroImpressora.value)
        )

        try:
            result = self.api.makeRequest(
                'post',
                f'{self.api.url}concluiPagamento',
                dados.__dict__
            )
        except Exception:
            filaGravacoes.salvar(
                'post', 'concluiPagamento', dados.__dict__,
                descricao=f'Concluir pagamento(s) do pedido {dados.NUMERO_PEDIDO}'
            )

            self.dl.page.close(self.dlgPedidos)

            self.dl.showWarning(
                'Sem conexão -- o pedido será concluído automaticamente quando a rede voltar', 3
            )
            return

        if result.status_code == 200:
            self.dl.page.close(self.dlgPedidos)

            if self.impressaoNaoFiscal.value:
                asyncio.run(self.dl.imprimePedidoDireto(dados.NUMERO_PEDIDO))

            asyncio.run(
                self.dl.atualizaListaDePedidos()
            )

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def showProcessingNFCe(self):
        self.imgProcessNFCe.controls[0].visible = not self.imgProcessNFCe.controls[0].visible
        self.imgProcessNFCe.controls[0].update()

        if not self.imgProcessNFCe.controls[0].visible:
            self.lbl_Status_NFCe.value = ''
            self.lbl_Status_NFCe.update()

    def preparaEmissaoNFce(self):
        totalPedido = self.getTotalPedido(
            self.pedidoSelecionado.NUMERO_PEDIDO
        ).TOTAL_PEDIDO

        self.lblTotalPedidoNFCe.value = f'Total do pedido: {utils.currencyFormat(totalPedido)}'
        self.lblTotalPedidoNFCe.update()

        fiscalCliente = self.getFiscalCliente(
            self.pedidoSelecionado.NUMERO_PEDIDO
        )

        self.txtCPFNFCe.value = fiscalCliente.CPF
        self.txtCPFNFCe.update()

        if self.imgProcessNFCe.controls[0].visible:
            self.showProcessingNFCe()
            self.cancelWaitNFCe = True

        asyncio.run(
            self.listItensParaNFe()
        )

        self.lbl_Status_NFCe.value = ""
        self.lbl_Status_NFCe.update()
        self.NFCeIcon.visible = False
        self.NFCeIcon.update()

    def onlyDigits(self, value: str) -> str:
        return ''.join(ch for ch in value if ch.isdigit())

    def enableDisableBtns(self, enable: bool):
        setButtonsDisabled(
            (self.btnEmitirNFCe,),
            enable
        )

    def emiteNFCe(self):
        self.timeoutNFCe = 0

        digits = self.onlyDigits(
            self.txtCPFNFCe.value
        )

        if len(digits) > 0:
            if len(digits) not in [11, 14]:
                self.dl.showAlert('CPF / CNPJ inválido')
                return

        self.showProcessingNFCe()

        dados = emissaoNFCe(
            NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO,
            CPF=digits
        )

        self.enableDisableBtns(True)

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}emiteNFCe',
            dados.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            self.cancelWaitNFCe = False

            asyncio.run(
                self.checaEmissaoNFCe(dados.NUMERO_PEDIDO)
            )

        elif result.status_code not in [200]:
            self.showProcessingNFCe()

            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    def abrePdfNFCe(self):
        numeroPedido = self.pedidoSelecionado.NUMERO_PEDIDO

        try:
            caminho = NFCeZeus(None, numeroPedido).gerarPdfHistorico(numeroPedido)
        except Exception:
            arquivoLog = registraErro('Erro ao gerar o PDF da NFC-e')
            self.dl.showAlert(f'Não foi possível gerar o PDF da NFC-e. Detalhes em {arquivoLog}')
            return

        if not caminho:
            self.dl.showAlert('Não foi possível gerar o PDF: nota não encontrada ou não autorizada (veja o console)')
            return

        os.startfile(caminho)

    def emiteNFCe_Zeus(self, numeroPedido: int):
        # Substitui o POST emiteNFCe + polling em checaEmissaoNFCe: aquele
        # fluxo só inseria uma linha PROCESSADO=1 pendente e ficava
        # esperando um worker que nunca existiu no backend. A emissão
        # agora acontece localmente aqui via Zeus (fala direto com a
        # SEFAZ), e só o resultado já autorizado é persistido
        # (finalizaNFCe_V2). self.api.makeRequest já roda dentro do
        # executor de threads do Flet (mesmo padrão do botão antigo), então
        # essa chamada bloqueante não trava a UI.
        digits = self.onlyDigits(self.txtCPFNFCe.value)

        if len(digits) > 0 and len(digits) not in [11, 14]:
            self.dl.showAlert('CPF / CNPJ inválido')
            return

        self.showProcessingNFCe()
        self.lbl_Status_NFCe.value = 'Aguarde a emissão da NFC-e...'
        self.lbl_Status_NFCe.update()
        self.enableDisableBtns(True)

        try:
            pedidoCarregado = self.getPedido(self.pedidoSelecionado)

            if pedidoCarregado is None:
                raise Exception('Não foi possível carregar os dados do pedido pra emissão')

            # editPedido (V2) não tem CPF/VALOR_TROCO -- Zeus.
            # montaDadosLocaisAutomatico lê pedido.CPF/pedido.VALOR_TROCO
            # direto do objeto. dataclass sem slots aceita atributo novo.
            pedidoCarregado.CPF = digits
            pedidoCarregado.VALOR_TROCO = 0.0

            # Esse frontend não trabalha com cache local em json_temp
            # (diferente do Zion_PDV_Nativo) -- busca os tributos
            # completos do backend na hora, em vez de deixar o Zeus ler
            # json_temp/tributos.json.
            tributos = {
                item.ID_TRIBUTO: item.__dict__
                for item in self.cx.getTributosCompletos()
            }

            engine = NFCeZeus(None, numeroPedido)

            # NFCeZeus.message() tenta self.cx.objHistorico.lbl_Status_NFCe
            # (padrão do PDV), mas aqui cx é None -- plugado direto via
            # aoAtualizarStatus, que existe exatamente pra isso, pra a label
            # ao lado da rodinha acompanhar cada etapa (assinando, enviando
            # à SEFAZ, etc.), igual já funciona no PDV.
            def _atualizaStatusNFCe(texto: str):
                self.lbl_Status_NFCe.value = texto
                self.lbl_Status_NFCe.update()

            engine.aoAtualizarStatus = _atualizaStatusNFCe

            resultado = engine.emitirAutomatico(
                pedidoCarregado, cpf=digits, tributos=tributos, imprimir=True
            )

        except Exception as ex:
            self.showProcessingNFCe()

            arquivoLog = registraErro('Erro ao emitir NFC-e (emiteNFCe_Zeus)')

            self.lbl_Status_NFCe.value = f'Erro: {ex.args[0] if ex.args else ex}'
            if arquivoLog:
                self.lbl_Status_NFCe.value += f' | detalhes em {arquivoLog}'
            self.lbl_Status_NFCe.update()

            self.NFCeIcon.name = ft.icons.ERROR
            self.NFCeIcon.visible = True
            self.NFCeIcon.update()

            self.enableDisableBtns(False)
            return

        if resultado is None:
            self.showProcessingNFCe()

            self.lbl_Status_NFCe.value = 'Nota recusada pela SEFAZ -- veja o console pro motivo'
            self.lbl_Status_NFCe.update()

            self.NFCeIcon.name = ft.icons.ERROR
            self.NFCeIcon.visible = True
            self.NFCeIcon.update()

            self.enableDisableBtns(False)
            return

        if resultado.get('contingencia'):
            # SEFAZ fora do ar -- a nota já foi assinada e gravada na fila
            # de contingência (Zeus/XMLs/contingencia/), com retry
            # automático (filaContingenciaNFCe.iniciarThreadDeEnvio, ligada
            # no início do app). Como aqui o NUMERO_PEDIDO já é conhecido
            # (diferente do balcão do PDV, que só sabe depois), vincula na
            # hora -- assim que a rede voltar, o retry já sabe pra qual
            # pedido finalizar (POST finalizaNFCe_V2).
            filaContingenciaNFCe.vinculaPedido(
                resultado['numeroNF'], resultado['serieNF'], numeroPedido
            )

            self.showProcessingNFCe()

            self.lbl_Status_NFCe.value = 'SEFAZ indisponível -- nota em contingência, será confirmada automaticamente'
            self.lbl_Status_NFCe.update()

            self.NFCeIcon.name = ft.icons.WARNING
            self.NFCeIcon.visible = True
            self.NFCeIcon.update()

            self.enableDisableBtns(False)
            return

        # Zeus já persiste sozinho (NFCeZeus._persisteAutorizacao, chamada
        # de dentro de emitirAutomatico sempre que NUMERO_COMANDA está
        # preenchido -- que aqui é sempre o caso, é o NUMERO_PEDIDO real):
        # POSTa finalizaNFCe_V2 internamente. Chamar de novo aqui seria
        # redundante (o endpoint já ignora duplicata, mas não tem porquê
        # bater duas vezes).
        self.showProcessingNFCe()

        self.lbl_Status_NFCe.value = f"Autorizada: {resultado['dataAutorizacao']}"
        self.lbl_Status_NFCe.update()

        self.NFCeIcon.name = ft.icons.DONE
        self.NFCeIcon.visible = True
        self.NFCeIcon.update()

        asyncio.run(self.dl.atualizaListaDePedidos())

        self.enableDisableBtns(False)

    async def checaEmissaoNFCe(self, NUMERO_PEDIDO: int):

        if self.cancelWaitNFCe == True:
            self.lbl_Status_NFCe.value = ''
            self.lbl_Status_NFCe.update()
            self.NFCeIcon.visible = False
            self.NFCeIcon.update()

            return

        dados = filtroNumeroPedido(
            NUMERO_PEDIDO=NUMERO_PEDIDO
        )

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}checaEmissaoNFCe',
            dados.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            message = result.json()

            data = NFCe_Processada(**message)

            if 'NF-e emitida' in data.MENSAGEM:
                self.showProcessingNFCe()
                self.lbl_Status_NFCe.value = f"Autorizada: {data.DATA_AUTORIZACAO}"
                self.lbl_Status_NFCe.update()

                self.NFCeIcon.name = ft.icons.DONE
                self.NFCeIcon.visible = True
                self.NFCeIcon.update()

                await self.dl.atualizaListaDePedidos()

                self.enableDisableBtns(False)

            elif len(data.PROTOCOLO_AUTORIZACAO) == 0 and 'Aguardando resposta' not in data.MENSAGEM:
                self.showProcessingNFCe()

                self.lbl_Status_NFCe.value = f'Erro: {data.MENSAGEM}'
                self.lbl_Status_NFCe.update()

                self.NFCeIcon.name = ft.icons.ERROR
                self.NFCeIcon.visible = True
                self.NFCeIcon.update()

                self.enableDisableBtns(False)

            elif data.MENSAGEM == 'Aguardando resposta':

                self.timeoutNFCe += 0.5

                self.lbl_Status_NFCe.value = f'Aguardando resposta...{int(self.timeoutNFCe)}'
                self.lbl_Status_NFCe.update()

                self.NFCeIcon.visible = False
                self.NFCeIcon.update()

                time.sleep(.5)

                await self.checaEmissaoNFCe(NUMERO_PEDIDO)

        elif result.status_code not in [200]:
            self.showProcessingNFCe()
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

    async def hImprimePedido(self, NUMERO_PEDIDO: int):

        await self.dl.imprimePedidoDireto(NUMERO_PEDIDO)

    async def listTributo(self):

        self.Tributos = await self.cx.listTributo()

    async def listItensParaNFe(self):

        cx = self.cx

        lista = await cx.listItensParaNFe(
            filtroNumeroPedido(
                NUMERO_PEDIDO=self.pedidoSelecionado.NUMERO_PEDIDO
            )
        )

        # Antes buscava o catálogo de tributos do backend de novo a cada
        # troca pra aba de NFC-e -- é dado de referência estático pra
        # sessão, então busca só na primeira vez e reaproveita depois.
        if self._tributosCache is None:
            self._tributosCache = await cx.listTributo()

        tributos = self._tributosCache

        self.tableItemsNFCe.rows = [
            ft.DataRow(
                cells=[
                    zTextCell(item.DESCRICAO_PRODUTO),
                    zNumberCell(int(item.QTDE)),
                    zValueCell(utils.currencyFormat(item.PRECO)),
                    zValueCell(utils.currencyFormat(item.TOTAL)),
                    zComboTributoCell(
                        tributos, 
                        itemTributo(
                            NUMERO_ITEM=item.NUMERO_ITEM,
                            ID_TRIBUTO=item.ID_TRIBUTO
                        ),
                        cx.setTributoItemPedido
                    )
                ]
            )
            for item in lista
        ]

        self.tableItemsNFCe.update()

    def initControls(self):
        self.cancelWaitNFCe = True
        self.sugestaoPagamento = None
        self.lbl_Status_NFCe = None
        self.focusItemPagamento = ''
        self.Tributos = []
        self.isNovoPedido = False
        self.itensNovoPedido = []
        self.pagamentosNovoPedido = []
        self.dadosPedidoNovoCache = None

        self.imgProcess = ft.Row(
            [ft.CupertinoActivityIndicator(
                radius=25,
                color=ft.colors.BLACK,
                animating=True,
                visible=False
            )],
            alignment=ft.MainAxisAlignment.CENTER
        )

        self.imgProcessNFCe = ft.Row(
            [ft.CupertinoActivityIndicator(
                radius=25,
                color=ft.colors.BLACK,
                animating=True,
                visible=False
            )],
            alignment=ft.MainAxisAlignment.CENTER
        )

        self.imgProcessCliente = ft.Row(
            [ft.CupertinoActivityIndicator(
                radius=25,
                color=ft.colors.BLACK,
                animating=True,
                visible=False
            )],
            alignment=ft.MainAxisAlignment.CENTER
        )

        def onFocusItem(e):

            if isinstance(e.control, ft.Dropdown):
                self.focusItemPagamento = 'comboOrigem'
                try:
                    self.dl.focusItem = e.control.name
                except:
                    pass
            
            try:
                self.dl.focusItem = e.control.name
            except:
                pass

        self.pedidoSelecionado = None

        contentDetalhe = self.tabEdicaoPedido(onFocusItem)
        contentPagamentos = self.tabPagamentos(onFocusItem)
        contentCliente = self.tabCliente(onFocusItem)
        contentNFCe = self.tabEmissaoNFCe(onFocusItem)

        _heightTabs = int(self.dl.page.height * .95)

        self.tabs = ft.Tabs(
            selected_index=0,
            animation_duration=200,
            width=1300,
            height=_heightTabs,
            indicator_border_radius=ft.border_radius.all(20),
            indicator_color=ft.colors.BLUE_200,
            indicator_thickness=5,
            label_text_style=ft.TextStyle(
                size=18
            ),
            label_color='#2E3349',
            unselected_label_color=ft.colors.BLUE_900,
            on_change=self.tabChanged,
            tabs=[
                ft.Tab(
                    text="Edição de pedido",
                    content=contentDetalhe
                ),
                ft.Tab(
                    text="Pagamentos",
                    content=contentPagamentos
                ),
                ft.Tab(
                    text="Cliente",
                    content=contentCliente
                ),
                ft.Tab(
                    text="NFC-e /  NF-e",
                    content=contentNFCe
                )
            ],
            expand=1
        )

        self.dlgPedidos = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.VIEW_LIST, 
                color=ft.colors.BLACK87
            ),
            content=ft.Column(
                controls=[self.tabs],
                scroll=False,
                height=540
            ),
            on_dismiss=lambda e: self.dismissJanela()
        )

    def showProcessingCliente(self):
        self.imgProcessCliente.controls[0].visible = not self.imgProcessCliente.controls[
            0
        ].visible
        self.imgProcessCliente.controls[0].update()

    def listaCliente(self) -> List[dict]:
        self.showProcessingCliente()

        dados = filtroCliente(FILTRO=self.txtFiltroCliente1.value)

        result = self.api.makeRequest(
            "get", f"{self.api.url}listaCliente", dados.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f"Erro interno. Verifique se o servidor {self.api.url} está funcionando"
            )

        listResult = []

        if result.status_code == 200:
            listResult = result.json() or []

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        return listResult

    def editCliente(self, ID_CLIENTE):
        self.showProcessingCliente()

        dados = filtroCliente(FILTRO=str(ID_CLIENTE))

        result = self.api.makeRequest(
            "get", f"{self.api.url}editCliente1", dados.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f"Erro interno. Verifique se o servidor {self.api.url} está funcionando"
            )

        retorno = None

        if result.status_code == 200:
            retorno = result.json()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        self.showProcessingCliente()

        return retorno

    def updateFieldsCliente(self):
        [
            item.update()
            for item in (
                self.txtNomeCliente,
                self.txtCPFCliente,
                self.txtIECliente,
                self.txtNomeFantasia,
                self.txtTelefoneCliente,
                self.txtTaxaEntrega,
                self.txtObsCliente,
                self.txtCEPCliente,
                self.txtCEPNovo,
                self.txtEnderecoCliente,
                self.txtNumeroEndereco,
                self.txtComplementoEndereco,
                self.txtBairroCliente,
                self.txtCidadeCliente,
                self.txtUFCliente,
            )
        ]

    def preencheCliente(self, ID_CLIENTE: int):
        self.dadosEditCliente = self.editCliente(ID_CLIENTE)

        cliente = self.dadosEditCliente.get("cliente", {})
        endereco = self.dadosEditCliente.get("endereco", [])

        self.txtNomeCliente.value = str(cliente.get("NOME_CLIENTE", ""))
        self.txtCPFCliente.value = str(cliente.get("CPF", ""))
        self.txtIECliente.value = str(cliente.get("IE", ""))
        self.txtNomeFantasia.value = str(cliente.get("NOME_FANTASIA_CLIENTE", ""))
        self.txtTelefoneCliente.value = str(cliente.get("TELEFONE_CLIENTE", ""))
        self.txtTaxaEntrega.value = str(cliente.get("TAXA_ENTREGA", 0))
        self.txtObsCliente.value = str(cliente.get("OBS_CLIENTE", ""))

        if len(endereco) == 0:
            return

        itemEndereco = endereco[0]

        self.txtCEPCliente.options = [
            ft.dropdown.Option(key=item.get("CEP", ""), text=item.get("CEP", ""))
            for item in endereco
        ]

        self.txtCEPNovo.value = str(itemEndereco.get("CEP", ""))
        self.txtCEPCliente.value = str(itemEndereco.get("CEP", ""))
        self.txtEnderecoCliente.value = str(itemEndereco.get("ENDERECO", ""))
        self.txtNumeroEndereco.value = str(itemEndereco.get("NUMERO_ENDERECO", ""))
        self.txtComplementoEndereco.value = str(itemEndereco.get("COMPLEMENTO_ENDERECO", ""))
        self.txtBairroCliente.value = str(itemEndereco.get("BAIRRO", ""))
        self.txtCidadeCliente.value = str(itemEndereco.get("MUNICIPIO", ""))
        self.txtUFCliente.value = str(itemEndereco.get("UF", ""))

        self.updateFieldsCliente()

        self.txtNomeCliente.focus()

    def resetCliente(self):
        self.dadosEditCliente = None

        self.txtNomeCliente.value = ""
        self.txtCPFCliente.value = ""
        self.txtIECliente.value = ""
        self.txtNomeFantasia.value = ""
        self.txtTelefoneCliente.value = ""
        self.txtTaxaEntrega.value = ""
        self.txtObsCliente.value = ""

        self.txtCEPCliente.options = []
        self.txtCEPNovo.value = ""
        self.txtEnderecoCliente.value = ""
        self.txtNumeroEndereco.value = ""
        self.txtComplementoEndereco.value = ""
        self.txtBairroCliente.value = ""
        self.txtCidadeCliente.value = ""
        self.txtUFCliente.value = ""

        self.updateFieldsCliente()

        self.txtNomeCliente.focus()

    def getListaCliente(self):
        lista = self.listaCliente()

        rows = [
            ft.DataRow(
                cells=[
                    zTextCell(
                        "\n".join(
                            (
                                str(rec.get("NOME_CLIENTE", "")),
                                str(rec.get("NOME_FANTASIA_CLIENTE", "")),
                            )
                        ),
                        210,
                    ),
                    zTextCell(str(rec.get("TELEFONE_CLIENTE", "")), 100),
                    zButtonEditCliente(self.preencheCliente, int(rec.get("ID_CLIENTE", 0))),
                ]
            )
            for rec in lista
        ]

        self.tableCliente.rows = rows
        self.tableCliente.update()

        self.showProcessingCliente()

        self.txtFiltroCliente1.focus()

    def changeEndereco(self):
        cep = self.txtCEPCliente.value

        if cep is None:
            return

        if len(cep) == 0:
            return

        if self.dadosEditCliente is None:
            return

        enderecos = self.dadosEditCliente.get("endereco", [])
        endereco = [e for e in enderecos if str(e.get("CEP", "")) == str(cep)]

        if len(endereco) == 0:
            return

        itemEndereco = endereco[0]

        self.txtEnderecoCliente.value = str(itemEndereco.get("ENDERECO", ""))
        self.txtNumeroEndereco.value = str(itemEndereco.get("NUMERO_ENDERECO", ""))
        self.txtComplementoEndereco.value = str(itemEndereco.get("COMPLEMENTO_ENDERECO", ""))
        self.txtBairroCliente.value = str(itemEndereco.get("BAIRRO", ""))
        self.txtCidadeCliente.value = str(itemEndereco.get("MUNICIPIO", ""))
        self.txtUFCliente.value = str(itemEndereco.get("UF", ""))
        self.txtCEPNovo.value = str(itemEndereco.get("CEP", ""))

        self.updateFieldsCliente()

    def consisteDadosCliente(self) -> List:
        retorno = []

        if len(self.txtNomeCliente.value.strip()) == 0:
            retorno.append("Preencha o nome do cliente")

        if len(self.txtEnderecoCliente.value.strip()) == 0:
            retorno.append("Preencha o endereço")

        if len(self.txtNumeroEndereco.value.strip()) == 0:
            retorno.append("Preencha o nunmero do endereço")

        if len(self.txtCEPNovo.value.strip()) == 0:
            retorno.append("Preencha o CEP")

        if len(self.txtBairroCliente.value.strip()) == 0:
            retorno.append("Preencha o Bairro")

        if len(self.txtCidadeCliente.value.strip()) == 0:
            retorno.append("Preencha o Município")

        if len(self.txtUFCliente.value.strip()) == 0:
            retorno.append("Preencha a UF")

        return retorno

    def gravaDadosCliente(self):
        consistencia = self.consisteDadosCliente()

        if len(consistencia) > 0:
            self.dl.showAlert("\n".join(consistencia))
            return

        if len(self.txtCPFCliente.value.strip()) == 0:
            self.txtCPFCliente.value = "ISENTO"

        if len(self.txtIECliente.value.strip()) == 0:
            self.txtIECliente.value = "ISENTO"

        try:
            if float(self.txtTaxaEntrega.value) < 0.00:
                self.txtTaxaEntrega.value = 0
        except:
            self.txtTaxaEntrega.value = 0

        if len(self.txtTelefoneCliente.value.strip()) == 0:
            self.txtTelefoneCliente.value = "9999999999"

        idCliente = 0
        if self.dadosEditCliente is not None:
            cliente_edicao = self.dadosEditCliente.get("cliente", {})
            idCliente = int(cliente_edicao.get("ID_CLIENTE", 0))

        txEntrega = utils.toFloat(self.txtTaxaEntrega.value)

        cliente = {
            "ID_CLIENTE": idCliente,
            "NOME_CLIENTE": self.txtNomeCliente.value,
            "CPF": self.txtCPFCliente.value,
            "ENDERECO_CLIENTE": self.txtEnderecoCliente.value,
            "NUMERO_ENDERECO": self.txtNumeroEndereco.value,
            "COMPLEMENTO_ENDERECO": self.txtComplementoEndereco.value,
            "BAIRRO_CLIENTE": self.txtBairroCliente.value,
            "CEP_CLIENTE": self.txtCEPNovo.value,
            "MUNICIPIO_CLIENTE": self.txtCidadeCliente.value,
            "UF_CLIENTE": self.txtUFCliente.value,
            "TELEFONE_CLIENTE": self.txtTelefoneCliente.value,
            "EMAIL_CLIENTE": "",
            "ID_EMPRESA": 1,
            "IE": self.txtIECliente.value,
            "BLACK_LIST": 0,
            "NOME_FANTASIA_CLIENTE": self.txtNomeFantasia.value,
            "OBS_CLIENTE": self.txtObsCliente.value,
            "TAXA_ENTREGA": txEntrega,
        }

        options = self.txtCEPCliente.options
        idEndereco = 0

        try:
            idx = options.index(
                next(item for item in options if item.key == self.txtCEPNovo.value)
            )
            idEndereco = int(self.dadosEditCliente.get("endereco", [])[idx].get("ID_ENDERECO", 0))
        except:
            pass

        endereco = {
            "ID_ENDERECO": idEndereco,
            "ID_CLIENTE": idCliente,
            "ENDERECO": self.txtEnderecoCliente.value,
            "NUMERO_ENDERECO": self.txtNumeroEndereco.value,
            "COMPLEMENTO_ENDERECO": self.txtComplementoEndereco.value,
            "BAIRRO": self.txtBairroCliente.value,
            "CEP": self.txtCEPNovo.value,
            "MUNICIPIO": self.txtCidadeCliente.value,
            "UF": self.txtUFCliente.value,
            "ID_EMPRESA": 1,
            "LATITUDE": 0,
            "LONGITUDE": 0,
        }

        self.showProcessingCliente()

        dados = {"cliente": cliente, "endereco": [endereco]}

        result = self.api.makeRequest("post", f"{self.api.url}gravaDadosCliente", dados)

        if result is None:
            self.dl.showAlert(
                f"Erro interno. Verifique se o servidor {self.api.url} está funcionando"
            )

        if result.status_code == 200:
            self.resetCliente()
            self.getListaCliente()

            self.txtNomeCliente.focus()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        self.showProcessingCliente()

    def tabCliente(self, onFocusItem: any) -> ft.Row:
        lblFiltro = zLabelEditPedido("Filtro por nome do cliente / telefone")

        self.dadosEditCliente = None

        self.txtFiltroCliente1 = zTextInputPagamento("")
        self.txtFiltroCliente1.width = 300
        self.txtFiltroCliente1.on_focus = onFocusItem
        self.txtFiltroCliente1.name = "txtFiltroCliente1"
        self.txtFiltroCliente1.on_submit = lambda e: self.getListaCliente()

        btnRefresh = zIconButton()
        btnRefresh.icon = ft.icons.REFRESH
        btnRefresh.on_click = lambda e: self.getListaCliente()

        btnNovo = zButton("Novo")
        btnNovo.icon = ft.icons.ADD
        btnNovo.icon_color = ft.colors.WHITE
        btnNovo.width = 110
        btnNovo.height = 40
        btnNovo.style = ft.ButtonStyle(
            text_style=ft.TextStyle(size=16), bgcolor="#000080", color=ft.colors.WHITE
        )
        btnNovo.on_click = lambda e: self.resetCliente()

        self.tableCliente = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            column_spacing=5,
            heading_row_color=ft.colors.BLUE_600,
            heading_row_height=50,
            heading_text_style=ft.TextStyle(
                color=ft.colors.WHITE, font_family=ft.FontWeight.BOLD, size=16
            ),
            data_row_color="#2E3349",
            data_row_max_height=100,
            data_text_style=ft.TextStyle(color=ft.colors.WHITE70, size=16),
            width=470,
            columns=[
                ft.DataColumn(ft.Text("Nome / Razão Social")),
                ft.DataColumn(ft.Text("Telefone")),
                ft.DataColumn(ft.Text("")),
            ],
            rows=[],
        )

        _height = int(self.dl.page.height * 0.55)

        contentA = [
            ft.Row(
                [
                    ft.Column(controls=[lblFiltro, self.txtFiltroCliente1]),
                    ft.Column(controls=[zLabel(""), btnRefresh]),
                    ft.Column(controls=[zLabel(""), btnNovo]),
                ]
            ),
            ft.Row(
                [
                    ft.Column(
                        controls=[self.tableCliente],
                        scroll=ft.ScrollMode.AUTO,
                        height=_height,
                    )
                ]
            )
        ]

        lblCEP = zLabelEditPedido("Escolha o CEP para editar:")

        self.txtCPFCliente = zTextInputCliente("CNPJ / CPF")
        self.txtCPFCliente.name = "txtCPFCliente"
        self.txtCPFCliente.on_focus = onFocusItem
        self.txtCPFCliente.max_length = 15

        self.txtIECliente = zTextInputCliente("I.E")
        self.txtIECliente.name = "txtIECliente"
        self.txtIECliente.on_focus = onFocusItem
        self.txtIECliente.max_length = 15

        self.txtNomeCliente = zTextInputCliente("Nome / Razão social")
        self.txtNomeCliente.name = "txtNomeCliente"
        self.txtNomeCliente.on_focus = onFocusItem
        self.txtNomeCliente.max_length = 200

        self.txtNomeFantasia = zTextInputCliente("Nome fantasia / apelido")
        self.txtNomeFantasia.name = "txtNomeFantasia"
        self.txtNomeFantasia.on_focus = onFocusItem
        self.txtNomeFantasia.max_length = 35

        self.txtCEPCliente = ft.Dropdown(
            options=[],
            bgcolor=ft.colors.BLUE_50,
            color=ft.colors.BLACK,
            border_color=ft.colors.BLACK26,
            border_width=1,
            on_change=lambda e: self.changeEndereco(),
            on_focus=onFocusItem,
            focused_bgcolor=ft.colors.WHITE,
            focused_color=ft.colors.BLACK,
            focused_border_color=ft.colors.BLUE_600,
        )

        self.txtCEPCliente.name = "txtCEPCliente"
        self.txtCEPCliente.on_focus = onFocusItem

        self.txtCEPNovo = zTextInputCliente("CEP")
        self.txtCEPNovo.name = "txtCEPNovo"
        self.txtCEPNovo.on_focus = onFocusItem
        self.txtCEPNovo.max_length = 9

        self.txtEnderecoCliente = zTextInputCliente("Endereço")
        self.txtEnderecoCliente.name = "txtEnderecoCliente"
        self.txtEnderecoCliente.on_focus = onFocusItem
        self.txtEnderecoCliente.max_length = 200

        self.txtNumeroEndereco = zTextInputCliente("Numero")
        self.txtNumeroEndereco.name = "txtNumeroEndereco"
        self.txtNumeroEndereco.on_focus = onFocusItem
        self.txtNumeroEndereco.max_length = 12

        self.txtComplementoEndereco = zTextInputCliente("Complemento")
        self.txtComplementoEndereco.name = "txtComplementoEndereco"
        self.txtComplementoEndereco.on_focus = onFocusItem
        self.txtComplementoEndereco.max_length = 50

        self.txtBairroCliente = zTextInputCliente("Bairro")
        self.txtBairroCliente.name = "txtBairroCliente"
        self.txtBairroCliente.on_focus = onFocusItem
        self.txtBairroCliente.max_length = 150

        self.txtCidadeCliente = zTextInputCliente("Município")
        self.txtCidadeCliente.name = "txtCidadeCliente"
        self.txtCidadeCliente.on_focus = onFocusItem
        self.txtCidadeCliente.max_length = 80

        self.txtUFCliente = zTextInputCliente("UF")
        self.txtUFCliente.name = "txtUFCliente"
        self.txtUFCliente.on_focus = onFocusItem
        self.txtUFCliente.max_length = 2

        self.txtTelefoneCliente = zTextInputCliente("Telefone")
        self.txtTelefoneCliente.name = "txtTelefoneCliente"
        self.txtTelefoneCliente.on_focus = onFocusItem
        self.txtTelefoneCliente.max_length = 20

        self.txtTaxaEntrega = zValueInputCliente("Tx entrega")
        self.txtTaxaEntrega.name = "txtTaxaEntregaCliente"
        self.txtTaxaEntrega.on_focus = onFocusItem
        self.txtTaxaEntrega.max_length = 7

        self.txtObsCliente = zTextInputCliente("Observações")
        self.txtObsCliente.name = "txtObsCliente"
        self.txtObsCliente.on_focus = onFocusItem
        self.txtObsCliente.max_length = 400

        self.btnSalvarCliente = zButton("Salvar")
        self.btnSalvarCliente.icon = ft.icons.SAVE
        self.btnSalvarCliente.width = 180
        self.btnSalvarCliente.height = 40
        self.btnSalvarCliente.style = ft.ButtonStyle(
            text_style=ft.TextStyle(size=16), bgcolor="#000080", color=ft.colors.WHITE
        )
        self.btnSalvarCliente.icon_color = ft.colors.WHITE

        self.btnSalvarCliente.on_click = lambda e: self.gravaDadosCliente()

        line1 = ft.Row(
            [
                ft.Column(
                    controls=[self.txtCPFCliente],
                ),
                ft.Column(controls=[self.txtIECliente]),
            ]
        )

        line2 = ft.Row(
            [
                ft.Column(controls=[self.txtNomeCliente], width=400),
                ft.Column(controls=[self.txtNomeFantasia], width=280),
            ]
        )

        lineCEP = ft.Row(
            [
                ft.Column(controls=[lblCEP], width=235),
                ft.Column(controls=[self.txtCEPCliente], width=150),
            ]
        )

        line3 = ft.Row(
            [
                ft.Column(controls=[self.txtCEPNovo], width=110),
                ft.Column(controls=[self.txtEnderecoCliente], width=340),
                ft.Column(controls=[self.txtNumeroEndereco], width=90),
                ft.Column(controls=[self.txtComplementoEndereco], width=120),
            ]
        )

        line4 = ft.Row(
            [
                ft.Column(controls=[self.txtBairroCliente], width=300),
                ft.Column(controls=[self.txtCidadeCliente], width=308),
                ft.Column(controls=[self.txtUFCliente], width=60),
            ]
        )

        line5 = ft.Row(
            [
                ft.Column(controls=[self.txtTelefoneCliente], width=150),
                ft.Column(controls=[self.txtTaxaEntrega], width=120),
                ft.Column(controls=[self.txtObsCliente], width=397),
            ]
        )

        line6 = ft.Row(
            [
                ft.Column(controls=[zLabel(""),], width=250),
                ft.Column([self.imgProcessCliente]),
                ft.Column(controls=[zLabel(""),], width=225),
                ft.Column(controls=[self.btnSalvarCliente]),
            ]
        )

        topLine = ft.Row([

        ],height=20)

        retorno = ft.Row(
            [
                ft.Column(controls=contentA, width=480),
                ft.Column(controls=[topLine, line2, line1, lineCEP, line3, line4, line5, line6]),
            ]
        )

        return retorno

    def tabEdicaoPedido(self, onFocusItem: any) -> ft.Row:

        self.listaComboProduto = []

        lblFiltroProduto = zLabelEditPedido('Filtro de produto')
        self.txtFiltroProduto = zTextInputPagamento('')
        self.txtFiltroProduto.width = 275
        self.txtFiltroProduto.on_focus = onFocusItem
        self.txtFiltroProduto.name = 'txtFiltroProduto'
        self.txtFiltroProduto.on_change = lambda e: asyncio.run(
            self.filtra_Produto_Combo()
        )
        self.txtFiltroProduto.on_submit = lambda e: self.comboProdutoPedido.focus()

        widthItems = 650

        self.comboProdutoPedido = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=widthItems - 150,
            border_width = 2,
            on_focus=onFocusItem,
            on_change=lambda e: self.txtQtdeItem.focus(),
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE
            )
        self.comboProdutoPedido.name = 'comboProdutoPedido'

        lblQtdeItem = zLabelEditPedido('Qtde.')
        self.txtQtdeItem = zValueInput('')
        self.txtQtdeItem.width = 100
        self.txtQtdeItem.name='txtQtdeItem'
        self.txtQtdeItem.value = 1
        self.txtQtdeItem.on_focus = onFocusItem
        self.txtQtdeItem.on_submit = lambda e: self.addItemPedido()

        btnAddItem = zIconButton()
        btnAddItem.icon = ft.icons.ADD
        btnAddItem.on_click = lambda e: self.addItemPedido()

        self.tableItemPedido  = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            heading_row_color=ft.colors.BLUE_600,
            heading_row_height=50,
            heading_text_style=ft.TextStyle(
                color=ft.colors.WHITE, 
                font_family=ft.FontWeight.BOLD,
                size=16
                ),

            data_row_color='#2E3349',
            data_text_style=ft.TextStyle(
                color=ft.colors.WHITE70,
                size=16
            ),
            width=widthItems,

            columns=[
                ft.DataColumn(ft.Text(''), visible=False),
                ft.DataColumn(ft.Text("Produto")),
                ft.DataColumn(ft.Text("Qtde")),
                ft.DataColumn(ft.Text("Preço")),
                ft.DataColumn(ft.Text("Total")),
                ft.DataColumn(ft.Text(''))
            ],
            rows=[]
        )

        self.lblSoma = zLabelEditPedido(f'Soma: {utils.currencyFormat(0)}')
        self.lblSoma.style = ft.TextStyle(
            size=26,
            weight=ft.FontWeight.BOLD,
            color=ft.colors.BLACK
        )

        _height1 = int(self.dl.page.height * .35)

        colItensPedido = ft.Column(
            controls=[self.tableItemPedido],
            scroll=ft.ScrollMode.ALWAYS,
            height=_height1
        )

        detalhe1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[
                            lblFiltroProduto,
                            ft.Row([
                                ft.Column(
                                    controls=[self.txtFiltroProduto]
                                ),
                                ft.Column(
                                    controls=[zLabel('')],
                                    width=225
                                ),
                                ft.Column(
                                    controls=[lblQtdeItem],
                                    alignment=ft.CrossAxisAlignment.END
                                )
                            ]),
                            ft.Row([
                                ft.Column(
                                    controls=[self.comboProdutoPedido]
                                ),
                                ft.Column(
                                    controls=[self.txtQtdeItem]
                                ),
                                ft.Column(
                                    controls=[btnAddItem]
                                )
                            ])
                        ],
                        width=widthItems
                    ), ft.Column(
                        controls=[]
                    )]
                ),
                ft.Row([
                    ft.Column(
                        controls=[colItensPedido]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[zLabel('')],
                        width=300
                    ),
                    ft.Column(
                        controls=[self.lblSoma]
                    )
                ])
            ])

        lblFiltroCliente = zLabelEditPedido('Filtro de cliente')
        self.txtFiltroCliente = zTextInputPagamento('')
        self.txtFiltroCliente.width = 150
        self.txtFiltroCliente.on_focus = onFocusItem
        self.txtFiltroCliente.name = 'txtFiltroCliente'
        self.txtFiltroCliente.on_change = lambda e: self.buscaCliente()

        widthCombo = widthItems - 248

        self.comboClientePedido = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=widthCombo,
            border_width = 2,
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE,
            on_change=lambda e: self.buscaEndereco()
            )

        lblFiltroEndereco = zLabelEditPedido('Filtro de endereço')
        self.txtFiltroEndereco = zTextInputPagamento('')
        self.txtFiltroEndereco.width = 150
        self.txtFiltroEndereco.on_focus = onFocusItem
        self.txtFiltroEndereco.name = 'txtFiltroEndereco'
        self.txtFiltroEndereco.on_change = lambda e: self.buscaEndereco()

        self.comboEnderecoPedido = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=widthCombo,
            border_width = 2,
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE
            )
        
        lblFiltroTransporte = zLabelEditPedido('Filtro de transporte')
        self.txtFiltroTransporte = zTextInputPagamento('')
        self.txtFiltroTransporte.width = 150
        self.txtFiltroTransporte.on_focus = onFocusItem
        self.txtFiltroTransporte.name = 'txtFiltroTransporte'
        self.txtFiltroTransporte.on_change = lambda e: self.buscaTransporte()

        self.comboTransportePedido = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=widthCombo,
            border_width = 2,
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE
            )

        # valores

        lblAdicional = zLabelEditPedido('Adicional')
        lblDesconto = zLabelEditPedido('Desconto')
        lblTxEntrega = zLabelEditPedido('Taxa de entrega')
        lblDadosAdicionais = zLabelEditPedido('Dados adicionais')

        self.txtDescontoPedido = zValueInput('')
        self.txtDescontoPedido.name='txtDescontoPedido'
        self.txtDescontoPedido.value = 0
        self.txtDescontoPedido.width = 180
        self.txtDescontoPedido.on_focus = onFocusItem

        self.txtAdicionalPedido = zValueInput('')
        self.txtAdicionalPedido.name='txtAdicionalPedido'
        self.txtAdicionalPedido.value = 0
        self.txtAdicionalPedido.width = 180
        self.txtAdicionalPedido.on_focus = onFocusItem
        
        self.txtTaxaEntregaPedido = zValueInput('')
        self.txtTaxaEntregaPedido.name='txtTaxaEntregaPedido'
        self.txtTaxaEntregaPedido.value = 0
        self.txtTaxaEntregaPedido.width = 180
        self.txtTaxaEntregaPedido.on_focus = onFocusItem

        self.txtDadosAdicionais = zTextInputPagamento('')
        self.txtDadosAdicionais.width = 560
        self.txtDadosAdicionais.on_focus = onFocusItem
        self.txtDadosAdicionais.name = 'txtDadosAdicionais'

        btnStyle5 = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=18
            ),
            bgcolor='#000080',
            color=ft.colors.WHITE
        )

        btnSave = zButton('Salvar')
        btnSave.icon = ft.icons.SAVE
        btnSave.icon_color = ft.colors.WHITE
        btnSave.style = btnStyle5
        btnSave.width = 155
        btnSave.on_click = lambda e: self.savePedido()

        _heightItemtab = int(self.dl.page.height * .55)

        detalhe2 = ft.Column(
            spacing=3,
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[lblFiltroCliente, self.txtFiltroCliente]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.comboClientePedido]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[lblFiltroEndereco, self.txtFiltroEndereco]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.comboEnderecoPedido]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[lblFiltroTransporte, self.txtFiltroTransporte]
                    ),
                    ft.Column(
                        controls=[zLabel(''), self.comboTransportePedido]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[lblTxEntrega, self.txtTaxaEntregaPedido]
                    ),
                    ft.Column(
                        controls=[lblAdicional, self.txtAdicionalPedido]
                    ),
                    ft.Column(
                        controls=[lblDesconto, self.txtDescontoPedido]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[lblDadosAdicionais, self.txtDadosAdicionais],
                        height=60
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[zLabel('')],
                        width=390
                    ),
                    ft.Column(
                        controls=[zLabel(''), btnSave]
                    )
                ])
            ]
        )

        detail = ft.Row([
            ft.Column(
                controls=[detalhe1]
            ),
            ft.Column(
                controls=[detalhe2]
            )],
            height=_heightItemtab
        )

        return detail

    def tabPagamentos(self, onFocusItem: any) -> ft.Row:

        lblFormaPagto = zLabelEditPedido('Forma de pagmento')
        lblValorPago = zLabelEditPedido('Valor a ser pago')
        lblSave = zLabelEditPedido('Fé')
        lblSave.color = ft.colors.TRANSPARENT

        self.txtValorPagoPedido = zValueInput('')
        self.txtValorPagoPedido.name='txtValorPagoPedido'
        self.txtValorPagoPedido.on_focus = onFocusItem
        self.txtValorPagoPedido.on_submit = lambda e: self.addItemPagamento()
        
        btnSalvarPagamento = zIconButton()
        btnSalvarPagamento.icon = ft.icons.SAVE
        btnSalvarPagamento.bgcolor = ft.colors.BLUE
        btnSalvarPagamento.on_click=lambda e: self.addItemPagamento()

        listaPagamento = self.listaFormaPagto()

        self.comboPagamento = ft.Dropdown(
            options=[
                ft.dropdown.Option(
                    key=f'{item.ID_FORMA}',
                    text=f'{item.DESCRICAO_FORMA}'
                    )
                for item in listaPagamento
                ],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=300,
            border_width = 2,
            on_change=lambda e: (
                self.calculaRestanteAPagar(
                    self.pedidoSelecionado.NUMERO_PEDIDO
                ),
                self.txtValorPagoPedido.focus()
            ),
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE
            )
        self.comboPagamento.name = 'comboPagamento'

        if len(listaPagamento) > 0:
            rec = listaPagamento[0]
            self.comboPagamento.value = f'{rec.ID_FORMA}'

        self.tablePagamentos = ft.DataTable(
            border=ft.border.all(2, '#2E3349'),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            heading_row_color='#2E3349',
            heading_row_height=35,
            heading_text_style=ft.TextStyle(
                color=ft.colors.WHITE, 
                font_family=ft.FontWeight.BOLD,
                size=16
                ),

            data_row_color=ft.colors.WHITE70,
            data_text_style=ft.TextStyle(
                color=ft.colors.BLUE_900,
                size=16,
                weight=ft.FontWeight.BOLD
            ),

            columns=[
                ft.DataColumn(ft.Text("ID", width=20)),
                ft.DataColumn(ft.Text("Forma de Pagto.", width=150)),
                ft.DataColumn(ft.Text("Valor pago", width=90)),
                ft.DataColumn(ft.Text("Aut.", width=30)),
                ft.DataColumn(ft.Text('', width=5))
            ],
            rows=[]
        )

        colPagamentos = ft.Column(
            controls=[self.tablePagamentos],
            scroll=ft.ScrollMode.ALWAYS,
            height=int(self.dl.page.height * .30)
        )

        style1 = ft.TextStyle(
            size=26,
            weight=ft.FontWeight.BOLD,
            color=ft.colors.BLACK
        )

        self.lblTotalProdutos = zLabelEditPedido(f'Produtos: {utils.currencyFormat(0)}')
        self.lblTotalProdutos.style = style1

        self.lblAdicional = zLabelEditPedido(f'Valor adicional: {utils.currencyFormat(0)}')
        self.lblAdicional.style = style1

        self.lblDesconto = zLabelEditPedido(f'Desconto: {utils.currencyFormat(0)}')
        self.lblDesconto.style = style1

        self.lblTaxaEntrega = zLabelEditPedido(f'Taxa de entrega: {utils.currencyFormat(0)}')
        self.lblTaxaEntrega.style = style1

        self.lblTotalAPagar = zLabelEditPedido(f'Total a pagar: {utils.currencyFormat(0)}')
        self.lblTotalAPagar.style = style1

        self.lblRestante = zLabelEditPedido(f'Total restante: {utils.currencyFormat(0)}')
        self.lblRestante.style = style1

        self.lblTroco = zLabelEditPedido(f'Troco: {utils.currencyFormat(0)}')
        self.lblTroco.style = style1

        self.impressaoNaoFiscal = ft.Checkbox(
            label="Impressão", 
            value=self.dl.prefs.IMPRESSAO_PEDIDO,
            label_style=ft.TextStyle(size=20, weight=ft.FontWeight.BOLD, color='#2E3349'),
            on_change=lambda e: self.dl.setPrefs()
        )

        self.impressaoFiscal = ft.Checkbox(
            label="Fiscal", 
            value=self.dl.prefs.IMPRESSAO_FISCAL,
            label_style=ft.TextStyle(size=20, weight=ft.FontWeight.BOLD, color='#2E3349'),
            on_change=lambda e: self.dl.setPrefs()
        )

        self.comboNumeroImpressora = ft.Dropdown(
            options=[
                ft.dropdown.Option(key='0', text='Impressora 1'),
                ft.dropdown.Option(key='2', text='Impressora 2'),
                ft.dropdown.Option(key='3', text='Impressora 3')
                ],
            value=str(self.dl.prefs.NUMERO_IMPRESSORA),
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=130,
            border_width = 2,
            on_change=lambda e: self.dl.setPrefs(),
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_bgcolor = ft.colors.WHITE,
            focused_color = ft.colors.WHITE
            )

        self.comboImpressoraPedido = ft.Dropdown(
            options=[
                ft.dropdown.Option(key=item, text=item)
                for item in utils.getPrinters()
            ],
            value=self.dl.impressoraPedido,
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=220,
            border_width=2,
            on_change=lambda e: setattr(self.dl, 'impressoraPedido', e.control.value),
            focused_border_color=ft.colors.BLUE_600,
        )

        printIcon = ft.Icon(
            name=ft.icons.PRINT,
            color=ft.colors.BLACK
            )

        style1 = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=18
            ),
            bgcolor='#000080',
            color=ft.colors.WHITE
        )

        self.btnConcluirPedido = zButton('Concluir pagamento(s)')
        self.btnConcluirPedido.icon=ft.icons.SAVE
        self.btnConcluirPedido.icon_color = ft.colors.WHITE
        self.btnConcluirPedido.width=380
        self.btnConcluirPedido.height=40
        self.btnConcluirPedido.style = style1
        self.btnConcluirPedido.on_focus=onFocusItem

        self.btnConcluirPedido.on_click=lambda e: self.concluiPagamentos()

        col1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[
                            lblFormaPagto,
                            self.comboPagamento
                            ]
                    ),
                    ft.Column(
                        controls=[
                            lblValorPago,
                            self.txtValorPagoPedido
                            ]
                    ),
                    ft.Column(
                        controls=[
                            lblSave,
                            btnSalvarPagamento
                            ],
                        alignment=ft.VerticalAlignment.END
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[colPagamentos]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[self.impressaoNaoFiscal]
                    ),
                    ft.Column(
                        controls=[self.impressaoFiscal]
                    ),
                    ft.Column(
                        controls=[zLabel('')],
                        width=100
                    ),
                    ft.Column(
                        controls=[printIcon]
                    ),
                    ft.Column(
                        controls=[self.comboNumeroImpressora]
                    ),
                    ft.Column(
                        controls=[self.comboImpressoraPedido]
                    )
                ])
            ]
        )

        blankLines = (zLabel(''), zLabel(''))

        col2 = ft.Column(
                controls=[
                    ft.Row([
                        ft.Column(
                            controls=blankLines
                        )]
                    ),
                    ft.Row([
                        ft.Column(
                            controls=[zLabel('')],
                            width=150
                        ),
                        ft.Column(
                            controls=[
                                self.lblTotalProdutos,
                                self.lblTaxaEntrega,
                                self.lblAdicional,
                                self.lblDesconto,
                                self.lblTotalAPagar,
                                self.lblRestante,
                                self.lblTroco
                                ],
                            horizontal_alignment=ft.CrossAxisAlignment.END
                        )
                    ]),
                ft.Row([
                    ft.Column(
                        controls=[
                            zLabel('')
                        ]
                    )
                ]),
                ft.Row([
                    ft.Column(
                        controls=[
                            zLabel('')
                        ],
                        width=50
                    ),
                    ft.Column(
                        controls=[
                            self.btnConcluirPedido
                        ]
                    )]
                )
            ])
        
        detail = ft.Row([
            ft.Column(
                controls=[col1]
            ),
            ft.Column(
                controls=[col2]
            )
        ])

        return detail

    def tabEmissaoNFCe(self, onFocusItem: any) -> ft.Row:

        style1 = ft.TextStyle(
            size=22,
            weight=ft.FontWeight.BOLD,
            color=ft.colors.BLACK
        )

        totalPedido = 0.00

        self.lblTotalPedidoNFCe = zLabelEditPedido(f'Total do pedido: {utils.currencyFormat(totalPedido)}')
        self.lblTotalPedidoNFCe.style = style1

        lblCPF = zLabelEditPedido('Incluir CPF na nota?')

        self.txtCPFNFCe = zTextInputCliente('CPF / CNPJ')
        self.txtCPFNFCe.name='txtCPFNFCe'
        self.txtCPFNFCe.on_focus = onFocusItem
        self.txtCPFNFCe.max_length = 15
        self.txtCPFNFCe.width = 325

        style1 = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=18
            ),
            bgcolor='#2E3349',
            color=ft.colors.WHITE
        )

        self.btnEmitirNFCe = zDarkButton('Emitir NFC-e')
        self.btnEmitirNFCe.icon = ft.icons.CHECK
        self.btnEmitirNFCe.icon_color = ft.colors.WHITE
        self.btnEmitirNFCe.style = style1
        self.btnEmitirNFCe.height = 50
        self.btnEmitirNFCe.on_click=lambda e: self.emiteNFCe_Zeus(self.pedidoSelecionado.NUMERO_PEDIDO)

        self.btnPdfNFCe = zDarkButton('PDF NFC-e')
        self.btnPdfNFCe.icon = ft.icons.PICTURE_AS_PDF
        self.btnPdfNFCe.icon_color = ft.colors.WHITE
        self.btnPdfNFCe.style = style1
        self.btnPdfNFCe.height = 50
        self.btnPdfNFCe.on_click = lambda e: self.abrePdfNFCe()

        self.timeoutNFCe = 0

        self.lbl_Status_NFCe = zLabelNFCe('')

        self.NFCeIcon = ft.Icon(
            name=ft.icons.DONE, 
            color='#023020',
            visible=False
            )

        self.tableItemsNFCe = ft.DataTable(
            border=ft.border.all(2, ft.colors.BLUE_600),
            border_radius=10,
            vertical_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            horizontal_lines=ft.BorderSide(1, ft.colors.BLUE_600),
            column_spacing=5,
            heading_row_color=ft.colors.BLUE_600,
            heading_row_height=50,
            heading_text_style=ft.TextStyle(
                color=ft.colors.WHITE, font_family=ft.FontWeight.BOLD, size=16
            ),
            data_row_color="#2E3349",
            data_row_max_height=50,
            data_text_style=ft.TextStyle(color=ft.colors.WHITE70, size=16),
            width=int(self.dl.page.width * .65),
            columns=[
                ft.DataColumn(ft.Text("Produto")),
                ft.DataColumn(ft.Text("Qtde")),
                ft.DataColumn(ft.Text("Preço")),
                ft.DataColumn(ft.Text("Total")),
                ft.DataColumn(ft.Text("Tributo", width=200))
            ],
            rows=[]
        )

        col1 = ft.Column(
            controls=[
                zLabel(""),
                ft.Column(
                    controls=[self.tableItemsNFCe],
                    height=int(self.dl.page.height * .25),
                    scroll=True
                ),
                ft.Column(
                    controls=[
                        self.lblTotalPedidoNFCe,
                        ft.Row([
                            ft.Column(
                                controls=[lblCPF, self.txtCPFNFCe]
                            ),
                            ft.Column(
                                controls=[zLabel(""), self.btnEmitirNFCe]
                            ),
                            ft.Column(
                                controls=[zLabel(""), self.btnPdfNFCe]
                            )
                        ]),
                        ft.Row([
                            ft.Column(
                                controls=[self.imgProcessNFCe],
                            ),
                            ft.Column(
                                controls=[self.lbl_Status_NFCe]
                            ),
                            ft.Column(
                                controls=[self.NFCeIcon]
                            )
                        ])
                    ],
                    alignment=ft.MainAxisAlignment.CENTER
                )
            ],
            alignment=ft.alignment.center
        )

        return ft.Row(
            [col1],
            alignment=ft.MainAxisAlignment.CENTER,
            expand=True
        )
