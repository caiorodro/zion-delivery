import asyncio
from datetime import date, datetime, timedelta
from typing import List
import flet as ft

from base.utils import utils
from base.server import zionAPI

from api.caixa import caixa as apiCaixa

from models.aberturaCaixa import aberturaCaixa
from models.dadosFechamento import dadosFechamento
from models.itemCaixa import itemCaixa
from models.fechamentoCaixa import fechamentoCaixa as fCX
from models.filtroCAIXA import filtroCAIXA
from models.filtroFormasPagtoCaixa import filtroFormasPagtoCaixa
from models.filtroReforco import filtroReforco
from models.filtroSangria import filtroSangria
from models.formaPagtoCaixa import formaPagtoCaixa
from models.listaDePagamentos import listaDePagamentos
from models.nsu import nsu
from models.reforco import reforco as rf
from models.sangria import sangria as sg
from models.totaisPorFormaPagto import totaisPorFormaPagto
from views.fechamentoPrint import imprimeFechamentoCaixa

from style.zControls import (
    zLabel, 
    zTextCell, 
    zValueCell, 
    zButton, 
    zIconButton, 
    zValueInput, 
    zLabelEditPedido, 
    zButtonSelectCaixa,
    zLabelPagamento, 
    zValueDiffCell, 
    zInputTextNSUCell, 
    zTextInputPagamento, 
    zLabelTotaisCaixa,
    zButtonConferePagamento
)

class caixa:
    def __init__(self, telaDelivery: any):
        self.dl = telaDelivery

        # apiCaixa()/zionAPI() antes eram recriados em cada método
        # (verificaCaixa, getCaixa, gravaAberturaCaixa, abreJanelaCaixa),
        # cada instância relendo cfg/prefServer.json do disco à toa. Uma
        # instância só, reaproveitada pela tela inteira.
        self.cx = apiCaixa()

        asyncio.run(
            self.verificaCaixa()
        )

    async def verificaCaixa(self) -> tuple:

        if isinstance(self.dl.ID_CAIXA, int):
            return

        rec = 'PRECISA ABRIR O CAIXA'
        result = await self.cx.listCaixa()

        if len(result) > 0:
            item1 = result[-1]
            self.dl.ID_CAIXA = item1.ID_ABERTURA
            rec = f'{item1.DATA_ABERTURA}\n{item1.USUARIO}'

            self.dl.btnCaixa.text = rec
            self.dl.btnCaixa.height = 50
            self.dl.btnCaixa.style = ft.ButtonStyle(
                alignment=ft.alignment.center
            )

            self.dl.btnCaixa.update()

        self.dl.btnCaixa.on_click = lambda e: asyncio.run(
            self.abreJanelaCaixa()
        )
        
        return (
            zLabel('Caixa'),
            self.dl.btnCaixa
            )

    def selectItemCaixa(self, record: itemCaixa):
        self.dl.page.close(self.dlgCaixa)
        self.dl.janelaAberta = False

        self.ID_CAIXA = record.ID_ABERTURA
        self.dl.ID_CAIXA = self.ID_CAIXA
        str1 = f'{record.DATA_ABERTURA}\n{record.USUARIO}'

        self.dl.btnCaixa.text = str1
        self.dl.btnCaixa.update()

    def setDataAbertura(self):
        try:
            self.dl.page.close(self.txtDataAbertura)
        except:
            pass

        value = ' '.join([
            datetime.strftime(self.txtDataAbertura.value, "%d/%m/%Y"),
            datetime.strftime(datetime.today(), "%H:%M"),
            ])

        self.btnSelecionarData.text = value
        self.btnSelecionarData.update()

    def okAbertura(self) -> bool:
        try:
            vAbertura = utils.toFloat(self.txtValorAbertura.value)
            return vAbertura > 0.00
        except:
            self.dl.showAlert('Erro ao obter o valor da abertura do caixa')
            return -1

    def getCaixa(self) -> str:

        try:
            item1 = self.cx.getCaixa(self.ID_CAIXA)

            rec = f'{item1.DATA_ABERTURA}\n{item1.USUARIO}'

            return rec
        except:
            self.dl.showAlert('Não foi possível obter os dados do caixa aberto. Tente reiniciar o sistema, por favor')
            return ''

    async def gravaAberturaCaixa(self):
        # Trava o botão enquanto a gravação está em andamento -- sem isso,
        # um duplo clique (ou um clique de impaciência numa resposta
        # lenta) disparava duas chamadas a gravaAberturaCaixa() quase
        # juntas. O backend agora também é idempotente (não duplica), mas
        # travar aqui já evita a segunda chamada de sair do cliente.
        if self.btnGravarAbertura.disabled:
            return

        self.btnGravarAbertura.disabled = True
        self.btnGravarAbertura.update()

        try:
            valorAbertura = self.txtValorAbertura.value

            if isinstance(valorAbertura, str):
                try:
                    valorAbertura = float(self.txtValorAbertura.value.replace(',', '.'))
                except:
                    pass

            if valorAbertura < 0.00:
                self.dl.showAlert('Valor de abertura de caixa inválido')
                return

            dados = aberturaCaixa(
                ID_ABERTURA=0,
                DATA_ABERTURA=self.btnSelecionarData.text,
                ID_USUARIO=int(self.comboUsuario.value),
                VALOR_ABERTURA=valorAbertura
            )

            self.ID_CAIXA = await self.cx.gravaAberturaCaixa(
                dados
            )

            self.dl.ID_CAIXA = self.ID_CAIXA

            self.focusItemPagamento = ''

            rec = self.getCaixa()
            self.dl.page.close(self.dlgCaixa)
            self.dl.janelaAberta = False

            self.dl.btnCaixa.text = rec
            self.dl.btnCaixa.update()
        finally:
            self.btnGravarAbertura.disabled = False
            self.btnGravarAbertura.update()

    async def abreJanelaCaixa(self):

        def onFocusItem(e):
            self.dl.focusItem = e.control.name

        cx = self.cx
        lista = await cx.listCaixa()

        lblDataAbertura = zLabelEditPedido('Data de abertura')
        lblUsuario = zLabelEditPedido('Usuário')
        lblValor = zLabelEditPedido('Valor de abertura')
        lblSave = zLabelEditPedido('Fé')
        lblSave.color = ft.colors.TRANSPARENT

        self.tableCaixa = ft.DataTable(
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

            columns=[
                ft.DataColumn(ft.Text("Abertura em", width=130)),
                ft.DataColumn(ft.Text("Usuário", width=130)),
                ft.DataColumn(ft.Text('Valor', width=100)),
                ft.DataColumn(ft.Text('Fechamento em', width=130)),
                ft.DataColumn(ft.Text(''))
            ],
            rows=[]
        )

        self.btnSelecionarData = zButton('Data de abertura')
        self.btnSelecionarData.height = 46

        self.txtDataAbertura = ft.DatePicker(
            value=date.today(),
            first_date=date.today() + timedelta(days=-1),
            last_date=date.today(),
            on_change=lambda e: self.setDataAbertura()
        )

        self.btnSelecionarData.on_click = lambda e: self.dl.page.open(
            self.txtDataAbertura
        )

        self.comboUsuario = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE70,
            label_style=ft.TextStyle(color=ft.colors.WHITE54),
            label='',
            width=280,
            focused_border_color = ft.colors.BLUE_600,
            border_width = 2
        )

        listUsuario = cx.listUsuario()

        [self.comboUsuario.options.append(
            ft.dropdown.Option(key=item.ID_USUARIO, text=item.NOME_USUARIO)
            ) for item in listUsuario]

        if len(listUsuario) > 0:
            self.comboUsuario.value = listUsuario[0].ID_USUARIO

        self.txtValorAbertura = zValueInput('')
        self.txtValorAbertura.name='txtValorAbertura'
        self.txtValorAbertura.value = 0
        self.txtValorAbertura.width = 180
        self.txtValorAbertura.on_focus = onFocusItem
        
        self.btnGravarAbertura = zIconButton()
        self.btnGravarAbertura.icon = ft.icons.SAVE
        self.btnGravarAbertura.bgcolor = ft.colors.BLUE_600
        self.btnGravarAbertura.height = 46
        self.btnGravarAbertura.on_click = lambda e: asyncio.run(
            self.gravaAberturaCaixa()
        )

        self.dlgCaixa = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.MONEY_ROUNDED, 
                color=ft.colors.BLACK87
                ),
            content=ft.Column(
                controls=[
                    ft.Row(
                        [
                            ft.Column([lblDataAbertura, self.btnSelecionarData]),
                            ft.Column([lblUsuario, self.comboUsuario]),
                            ft.Column([lblValor, self.txtValorAbertura]),
                            ft.Column([lblSave, self.btnGravarAbertura])
                        ]
                    ),
                    ft.Row(
                        [ft.Column([self.tableCaixa])]
                    )
                ],
                scroll=True
            ),
            on_dismiss=lambda e: self.dl.dismissJanela()
        )

        self.dl.page.open(self.dlgCaixa)
        self.dl.janelaAberta = True

        self.setDataAbertura()

        self.tableCaixa.rows = [
            ft.DataRow(cells=[
                zTextCell(record.DATA_ABERTURA, 120),
                zTextCell(record.USUARIO, 120),
                zValueCell(utils.currencyFormat(record.VALOR_ABERTURA)),
                zTextCell(record.DATA_FECHAMENTO),
                zButtonSelectCaixa(
                    itemCaixa(
                        ID_ABERTURA=record.ID_ABERTURA, 
                        DATA_ABERTURA=record.DATA_ABERTURA, 
                        USUARIO=record.USUARIO, 
                        VALOR_ABERTURA=record.VALOR_ABERTURA,
                        DATA_FECHAMENTO=record.DATA_FECHAMENTO
                        ), 
                        self.selectItemCaixa
                    )
            ])
            
            for record in lista]

        self.tableCaixa.update()

class fechamentoCaixa:

    def __init__(self, telaDelivery: any):
        self.dl = telaDelivery

        self.itemCaixa = None
        self.idCaixaFechamento = None
        self.api = zionAPI()
        # Reaproveitada em vez de recriar apiCaixa() em cada método que
        # precisa dela (gravaFechamentoCaixa, initControls).
        self.cx = apiCaixa()
        self.initControls()

    def carregaCaixasEmAberto(self):
        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listCaixasEmAberto',
            None
        )

        caixas = []

        if result is not None and result.status_code == 200:
            caixas = result.json() or []

        self.comboCaixas.options = [
            ft.dropdown.Option(
                key=str(item['ID_ABERTURA']),
                text=f"{item['DATA_ABERTURA']} - {item['USUARIO']}"
            )
            for item in caixas
        ]

        if not any(opt.key == str(self.dl.ID_CAIXA) for opt in self.comboCaixas.options):
            self.comboCaixas.options.append(
                ft.dropdown.Option(
                    key=str(self.dl.ID_CAIXA),
                    text=f'{self.itemCaixa.DATA_ABERTURA} - {self.itemCaixa.USUARIO} (este terminal)'
                )
            )

        self.comboCaixas.value = str(self.idCaixaFechamento)

    def atualizaDadosCaixa(self):
        self.lblCaixaAtual.value = '\n'.join((
            'Dados de abertura:',
            f'{self.itemCaixa.DATA_ABERTURA}',
            f'{self.itemCaixa.USUARIO}',
            ''
        ))
        self.lblCaixaAtual.update()

    def trocaCaixaFechamento(self):
        self.idCaixaFechamento = int(self.comboCaixas.value)
        self.itemCaixa = self.cx.getCaixa(self.idCaixaFechamento)

        self.atualizaDadosCaixa()

        self.txtValorFechamento.value = ''
        self.txtValorFechamento.update()

        self.busca_Formas_de_Pagto_no_Caixa()
        self.getTotalVenda()

    def busca_Formas_de_Pagto_no_Caixa(self) -> List[formaPagtoCaixa]:

        if not isinstance( self.idCaixaFechamento, int):
            return []

        fp = self.comboPagamento_Fechamento.value

        if fp is None:
            fp = 'DINHEIRO'

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}busca_Formas_de_Pagto_no_Caixa',
            filtroFormasPagtoCaixa(
                ID_CAIXA=self.idCaixaFechamento,
                FORMA_PAGTO=fp,
                NUMERO_IMPRESSORA=self.dl.prefs.NUMERO_IMPRESSORA
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = []

        if result.status_code == 200:
            list1 = result.json()

            listResult = [formaPagtoCaixa(**item) for item in list1]

            self.comboPagamento_Fechamento.options = [
                ft.dropdown.Option(
                        key=f'{item.DESCRICAO_FORMA}',
                        text=f'{item.DESCRICAO_FORMA}'
                        )
                for item in listResult
            ]

            recDinheiro = list(
                filter(lambda e: 'dinheiro' in e.DESCRICAO_FORMA.lower(), listResult)
            )

            if len(recDinheiro) > 0:
                self.comboPagamento_Fechamento.value = f'{recDinheiro[0].DESCRICAO_FORMA}'

            elif len(recDinheiro) == 0 and len(listResult) > 0:
                self.comboPagamento_Fechamento.value = f'{listResult[0].DESCRICAO_FORMA}'

            self.comboPagamento_Fechamento.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    def get_Totais_Por_Forma_Pagto(self) -> totaisPorFormaPagto:
        if not isinstance( self.idCaixaFechamento, int):
            return []

        fp = self.comboPagamento_Fechamento.value

        if fp is None:
            fp = 'DINHEIRO'

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}get_Totais_Por_Forma_Pagto',
            filtroFormasPagtoCaixa(
                ID_CAIXA=self.idCaixaFechamento,
                FORMA_PAGTO=fp,
                NUMERO_IMPRESSORA=self.dl.prefs.NUMERO_IMPRESSORA
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = []

        if result.status_code == 200:
            body = result.json()

            message = None

            if isinstance(body, list) and len(body) > 0 and isinstance(body[0], dict):
                message = body[0].get('message')

            if message:
                listResult = totaisPorFormaPagto(**message)
            else:
                # Backend responde vazio/null quando esse caixa ainda não
                # teve nenhuma venda com essa forma de pagamento -- antes
                # isso quebrava com TypeError ('NoneType' object is not
                # subscriptable) em result.json()[0]['message']. Monta um
                # totais zerado pra essa forma em vez de estourar.
                listResult = totaisPorFormaPagto(
                    FORMA_PAGTO=fp,
                    TROCO=0.00,
                    TOTAL_PAGTO=0.00,
                    DESCONTO=0.00,
                    SANGRIA=0.00,
                    REFORCO=0.00,
                    TOTAL_FINAL=0.00,
                    VALOR_FECHAMENTO=0.00,
                    DIFERENCA=0.00,
                    TOTAL_GERAL=0.00
                )

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult
    
    def setTotais(self, totais: totaisPorFormaPagto, fechamento: List[dadosFechamento]):

        if isinstance(totais, list):
            return
        
        subTotal = totais.TOTAL_PAGTO

        self.dlAbertura.value = utils.currencyFormat(0.00)

        self.dlTotalVendas.value = utils.currencyFormat(subTotal)
        self.dlDesconto.value = utils.currencyFormat(totais.DESCONTO)
        self.dlSangrias.value = utils.currencyFormat(totais.SANGRIA)
        self.dlReforcos.value = utils.currencyFormat(totais.REFORCO)

        if totais.FORMA_PAGTO.upper() == 'DINHEIRO':
            self.dlAbertura.value = utils.currencyFormat(self.itemCaixa.VALOR_ABERTURA)
            totais.TOTAL_FINAL += self.itemCaixa.VALOR_ABERTURA

        self.dlTotalFinal.value = utils.currencyFormat(totais.TOTAL_FINAL)

        self.calculaDiferenca()

        self.lblDadosFechamento.value = ''
        self.lblDadosFechamento.update()

        for record in fechamento:
            self.setFechamento(record)
            break

        [item.update() for item in 
            (self.dlAbertura,
            self.dlTotalVendas,
            self.dlDesconto,
            self.dlSangrias,
            self.dlReforcos,
            self.dlTotalFinal)]

    def calculaDiferenca(self):
        value = 0.00

        try:
            value = utils.toNumber(self.txtValorFechamento.value)
        except:
            pass

        self.diferenca = round(
            value - utils.toNumber(self.dlTotalFinal.value),
            2
        )

    def dismissJanela(self):
        self.dl.janelaAberta = False
        self.dl.focusItemPagamento = ''

    def getTotalVenda(self):

        self.btnConcluir_Fechamento.visible = False
        self.btnConcluir_Fechamento.update()

        pagamentos = self.listaPagamentosPorForma()

        totais = self.get_Totais_Por_Forma_Pagto()
        fechamento = self.get_Totais_Fechamento()

        self.lblTotalGeral.value = f'Total geral: {utils.currencyFormat(totais.TOTAL_GERAL)}'
        self.lblTotalGeral.update()

        self.setTotais(totais, fechamento)

        self.tablePagamentos.rows = []
        self.tablePagamentos.update()

        self.tablePagamentos.rows = [
            ft.DataRow(
                cells=[
                    zTextCell(record.NUMERO_PEDIDO),
                    zTextCell(record.DATA_HORA),
                    zTextCell(record.STATUS_PEDIDO),
                    zTextCell(record.CLIENTE),
                    zValueCell(utils.currencyFormat(record.TOTAL_PEDIDO)),
                    self.diferencaTotalPedido(record.TOTAL_PEDIDO, record.TOTAL_PAGO),
                    zInputTextNSUCell(
                        nsu(ID_PAGAMENTO=record.ID_PAGAMENTO, NSU=record.CODIGO_NSU),
                        self.gravaNSU,
                    ),
                    zButtonConferePagamento(
                        record,
                        self.conferePagamento
                    )
                ]
            )
            for record in pagamentos
        ]

        self.tablePagamentos.update()
        self.somaPagamentos()
        self.txtValorFechamento.focus()


    def get_Totais_Fechamento(self) -> List[dadosFechamento]:
        fp = self.comboPagamento_Fechamento.value

        if fp is None:
            fp = 'DINHEIRO'

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}get_Totais_Fechamento',
            filtroFormasPagtoCaixa(
                ID_CAIXA=self.idCaixaFechamento,
                FORMA_PAGTO=fp,
                NUMERO_IMPRESSORA=self.dl.prefs.NUMERO_IMPRESSORA
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [dadosFechamento(**item) for item in message]

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult

    def somaPagamentos(self):
        soma = 0.00

        if len(self.tablePagamentos.rows) > 0:
            soma = sum([
                utils.toNumber(item.cells[5].content.content.value)
                  for item in self.tablePagamentos.rows
            ])

        self.lblSoma.value = f'Soma: {utils.currencyFormat(soma)}'
        self.lblSoma.update()

    def gravaNSU(self, pgNsu: nsu):
        result = self.api.makeRequest(
            'post',
            f'{self.api.url}gravaNSU',
            pgNsu.__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        if result.status_code == 200:
            self.txtValorFechamento.focus()

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )    

    async def gravaFechamentoCaixa(self):

        fp = self.comboPagamento_Fechamento.value

        if fp is None:
            self.dl.showAlert('Forma de pagamento inválida')
            return
        
        filtro = filtroFormasPagtoCaixa(
            ID_CAIXA=self.idCaixaFechamento,
            FORMA_PAGTO=fp,
            NUMERO_IMPRESSORA=self.dl.prefs.NUMERO_IMPRESSORA
        )

        if not await self.cx.verificaCaixaAberto(filtro):
            self.dl.showAlert(f'A forma de pagamento {fp} já consta como fechada para esse caixa')
            return False

        d = datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M')
        value = 0.00

        try:
            value = utils.toNumber(self.txtValorFechamento.value)
        except:
            self.dl.showAlert('Erro ao obter o valor do fechamento')
            return

        if value <= 0.00:
            self.dl.showAlert('Informe um valor maior que zero para registrar o fechamento')
            return
        
        self.calculaDiferenca()

        dados = fCX(
            ID_ABERTURA=self.idCaixaFechamento,
            FORMA_PAGTO=fp,
            VALOR_FECHAMENTO=value,
            DATA_FECHAMENTO=d,
            DIFERENCA=self.diferenca,
            ID_FECHAMENTO_LOCAL=0,
            ID_TERMINAL=0
        )

        result = self.api.makeRequest(
            'post',
            f'{self.api.url}gravaFechamentoCaixa',
            dados.__dict__
        )

        if result is None:
            self.dl.showAlert(f'Erro interno. Verifique se o servidor {self.api.url} está funcionando')

        if result.status_code == 200:
            message = result.json()

            self.lblDadosFechamento.value = ''
            self.lblDadosFechamento.update()

            self.setFechamento(
                dadosFechamento(**message)
            )

            self.txtValorFechamento.value = ''
            self.txtValorFechamento.update()

        elif result.status_code not in [200]:
            self.dl.showAlert(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

    def setFechamento(self, record: dadosFechamento):
        self.lblDadosFechamento.value = '\n'.join((
            'Dados de fechamento',
            f'{record.DATA_FECHAMENTO}',
            f'Valor: {utils.currencyFormat(record.VALOR_FECHAMENTO)}',
            f'Diferença: {utils.currencyFormat(record.DIFERENCA)}'
        ))

        self.btnConcluir_Fechamento.visible = True

        [item.update() for item in (self.lblDadosFechamento, self.btnConcluir_Fechamento)]

    def concluiFechamentoImpresso(self):
        impressora = self.comboImpressora.value

        if not impressora:
            self.dl.showAlert('Selecione a impressora do fechamento')
            return

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}getResumoImpressaoFechamento',
            filtroCAIXA(ID_CAIXA=self.idCaixaFechamento).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )
            return

        if result.status_code != 200:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )
            return

        self.dl.page.close(self.dlgFechamento)

        try:
            imprimeFechamentoCaixa(result.json(), impressora)
        except Exception as ex:
            print(f'[concluiFechamentoImpresso] Falha ao imprimir (fechamento já foi registrado): {ex}')
            self.dl.showWarning(
                'Fechamento registrado, mas não foi possível imprimir o resumo agora.',
                3
            )

        if self.idCaixaFechamento == self.dl.ID_CAIXA:
            self.dl.ID_CAIXA = None
            self.dl.btnCaixa.text = 'PRECISA ABRIR O CAIXA'
            self.dl.btnCaixa.update()

    # verificaCaixa() foi removido daqui -- era uma cópia idêntica de
    # caixa.verificaCaixa() (mesma chamada, mesma lógica), nunca era
    # chamado (só havia uma referência comentada acima) e, se fosse
    # chamado, quebraria: ele liga self.dl.btnCaixa.on_click a
    # self.abreJanelaCaixa(), método que só existe na classe `caixa`,
    # não em `fechamentoCaixa`.

    def listaPagamentosPorForma(self) -> List[listaDePagamentos]:
        if not isinstance( self.idCaixaFechamento, int):
            return []

        fp = self.comboPagamento_Fechamento.value

        if fp is None:
            fp = 'DINHEIRO'

        result = self.api.makeRequest(
            'get',
            f'{self.api.url}listaPagamentosPorForma',
            filtroFormasPagtoCaixa(
                ID_CAIXA=self.idCaixaFechamento,
                FORMA_PAGTO=fp,
                NUMERO_IMPRESSORA=self.dl.prefs.NUMERO_IMPRESSORA
            ).__dict__
        )

        if result is None:
            self.dl.showAlert(
                f'Erro interno. Verifique se o servidor {self.api.url} está funcionando'
                )

        listResult = []

        if result.status_code == 200:
            message = result.json()

            listResult = [listaDePagamentos(**item) for item in message]

        elif result.status_code not in [200]:
            self.dl.showAlert(
                f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}'
                )

        return listResult
    
    def diferencaTotalPedido(self, total: float, pago: float):
        retorno = zValueCell(utils.currencyFormat(pago))

        if pago < total:
            retorno = zValueDiffCell(utils.currencyFormat(pago))

        return retorno

    def atualizaGridPagamentos(self):
        pagamentos = self.listaPagamentosPorForma()

        self.tablePagamentos.rows = [
            ft.DataRow(
                cells=[
                    zTextCell(record.NUMERO_PEDIDO),
                    zTextCell(record.DATA_HORA),
                    zTextCell(record.STATUS_PEDIDO),
                    zTextCell(record.CLIENTE),
                    zValueCell(utils.currencyFormat(record.TOTAL_PEDIDO)),
                    self.diferencaTotalPedido(record.TOTAL_PEDIDO, record.TOTAL_PAGO),
                    zInputTextNSUCell(
                        nsu(ID_PAGAMENTO=record.ID_PAGAMENTO, NSU=record.CODIGO_NSU),
                        self.gravaNSU,
                    ),
                    zButtonConferePagamento(
                        record,
                        self.conferePagamento
                    )
                ]
            )
            for record in pagamentos
        ]

        self.tablePagamentos.update()

    async def conferePagamento(self, item: listaDePagamentos):

        result = self.api.makeRequest(
            "post", 
            f"{self.api.url}conferePagamento", 
            item.__dict__
        )

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.url} está funcionando"
            )

        if result.status_code == 200:
            self.atualizaGridPagamentos()

        elif result.status_code not in [200]:
            raise Exception(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

    def initControls(self):

        def onFocusItem(e):

            if isinstance(e.control, ft.Dropdown):
                self.focusItemPagamento = 'comboPagamento_Fechamento'
                return

            self.dl.focusItemPagamento = e.control.name

        caixaOk = False

        try:
            self.itemCaixa = self.cx.getCaixa(self.dl.ID_CAIXA)

            caixaOk = True
        except:
            self.dl.showAlert(
                "Erro ao obter os dados do caixa aberto. Tente reiniciar o sistema"
            )

        if not caixaOk:
            return
        
        x = ''

        if self.itemCaixa is not None:
            x = '<br>'.join((
                f'Caixa atual: {self.itemCaixa.DATA_ABERTURA}',
                f'Usuário: {self.itemCaixa.USUARIO}'
            ))

        self.lblCaixaAtual = zLabelPagamento(x)
        self.lblCaixaAtual.size = 18

        self.comboCaixas = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=220,
            border_width=1,
            on_change=lambda e: self.trocaCaixaFechamento(),
        )

        lblFormaPagto = zLabelPagamento('Forma de pagamento')

        self.comboPagamento_Fechamento = ft.Dropdown(
            options=[],
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            width=220,
            border_width = 2,
            on_change=lambda e: self.getTotalVenda(),
            on_focus=onFocusItem,
            focused_border_color = ft.colors.BLUE_600,
            focused_color = ft.colors.WHITE
        )

        lblValorFechamento = zLabelPagamento('Valor de fechamento')
        self.txtValorFechamento = zTextInputPagamento('')
        self.txtValorFechamento.width = 180
        self.txtValorFechamento.on_focus = onFocusItem
        self.txtValorFechamento.name = 'txtValorFechamento'

        lblAbertura = zLabelTotaisCaixa('Abertura')
        lblTotalVendas = zLabelTotaisCaixa('+Vendas')
        lblDesconto = zLabelTotaisCaixa('Desconto')
        lblSangrias = zLabelTotaisCaixa('-Sangrias')
        lblReforcos = zLabelTotaisCaixa('+Reforços')
        lblTotalFinal = zLabelTotaisCaixa('=Total final')

        self.dlAbertura = zLabelTotaisCaixa('R$0,00')
        self.dlTotalVendas = zLabelTotaisCaixa('R$0,00')
        self.dlDesconto = zLabelTotaisCaixa('R$0,00')
        self.dlSangrias = zLabelTotaisCaixa('R$0,00')
        self.dlSangrias.color = ft.colors.RED
        self.dlReforcos = zLabelTotaisCaixa('R$0,00')
        self.dlTotalFinal = zLabelTotaisCaixa('R$0,00')

        self.btnSalvar_Fechamento = zIconButton()
        self.btnSalvar_Fechamento.icon = ft.icons.SAVE
        self.btnSalvar_Fechamento.on_click = lambda e: asyncio.run(
            self.gravaFechamentoCaixa()
        )

        self.btnSalvar_Fechamento.name='btnSalvar_Fechamento'
        self.btnSalvar_Fechamento.on_focus = onFocusItem

        self.lblDadosFechamento = zLabelPagamento('')
        self.lblDadosFechamento.size = 18

        self.tablePagamentos  = ft.DataTable(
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
            width=1200,

            columns=[
                ft.DataColumn(ft.Text("Nr.Pedido")),
                ft.DataColumn(ft.Text("Data e hora")),
                ft.DataColumn(ft.Text("Status")),
                ft.DataColumn(ft.Text("Cliente")),
                ft.DataColumn(ft.Text("Total pedido")),
                ft.DataColumn(ft.Text("Total pago")),
                ft.DataColumn(ft.Text("NSU")),
                ft.DataColumn(ft.Text(""))
            ],
            rows=[]
        )

        _height = int(self.dl.page.height * .38)

        colLista2 = ft.Column(
            controls=[self.tablePagamentos],
            scroll=ft.ScrollMode.ALWAYS,
            height=_height
        )

        self.btnConcluir_Fechamento = zButton('Concluir')
        self.btnConcluir_Fechamento.style = ft.ButtonStyle(
            text_style=ft.TextStyle(
                size=18
            )
        )

        self.btnConcluir_Fechamento.height = 40

        self.btnConcluir_Fechamento.on_click = lambda e: self.concluiFechamentoImpresso()
        self.btnConcluir_Fechamento.name='btnConcluir_Fechamento'
        self.btnConcluir_Fechamento.on_focus = onFocusItem
        self.btnConcluir_Fechamento.visible = False

        self.comboImpressora = ft.Dropdown(
            width=220,
            bgcolor='#2E3349',
            color=ft.colors.WHITE,
            border_width=1,
            focused_border_color=ft.colors.BLUE_600,
            value=utils.getDefaultPrinter(),
            options=[
                ft.dropdown.Option(key=item, text=item)
                for item in utils.getPrinters()
            ]
        )

        self.lblSoma = zLabelPagamento('')
        self.lblSoma.style = ft.TextStyle(
            size=26,
            weight=ft.FontWeight.BOLD,
            color=ft.colors.BLACK
        )

        self.lblTotalGeral = zLabelPagamento("")
        self.lblTotalGeral.style = ft.TextStyle(
            size=26, weight=ft.FontWeight.BOLD, color=ft.colors.BLACK
        )

        contentSoma = ft.Column(
            controls=[
                ft.Row(
                    [
                        ft.Column(controls=[self.comboImpressora], width=220),
                        ft.Column(controls=[zLabel("")], width=100, height=40),
                        ft.Column(controls=[self.lblTotalGeral]),
                        ft.Column(controls=[zLabel("")], width=100, height=40),
                        ft.Column(controls=[self.lblSoma]),
                        ft.Column(controls=[self.btnConcluir_Fechamento]),
                    ]
                )
            ]
        )

        content1 = ft.Column(
            controls=[
                ft.Row([
                    ft.Column(
                        controls=[
                            self.lblCaixaAtual
                        ],
                        width=250
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.comboCaixas
                        ],
                        width=220
                    ),
                    ft.Column(
                        controls=[
                            lblFormaPagto,
                            self.comboPagamento_Fechamento
                        ],
                        width=250
                    ),
                    ft.Column(
                        controls=[
                            lblValorFechamento,
                            self.txtValorFechamento
                        ]
                    ),
                    ft.Column(
                        controls=[
                            zLabel(''),
                            self.btnSalvar_Fechamento
                        ]
                    ),
                    ft.Column(
                        controls=[
                            self.lblDadosFechamento
                        ],
                        width=250
                    )
                ]),
                ft.Row([]),
                ft.Row([
                    ft.Column(
                        controls=[lblAbertura, self.dlAbertura],
                        width=150
                    ),
                    ft.Column(
                        controls=[lblTotalVendas, self.dlTotalVendas],
                        width=150
                    ),
                    ft.Column(
                        controls=[lblDesconto, self.dlDesconto],
                        width=150
                    ),
                    ft.Column(
                        controls=[lblSangrias, self.dlSangrias],
                        width=150
                    ),
                    ft.Column(
                        controls=[lblReforcos, self.dlReforcos],
                        width=150
                    ),
                    ft.Column(
                        controls=[lblTotalFinal, self.dlTotalFinal],
                        width=150
                    )
                ]),
                ft.Row([]),
                ft.Row([
                    ft.Column(
                        controls=[colLista2]
                    )
                ]),
                contentSoma
            ]
        )

        self.dlgFechamento = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.MONEY_OFF_CSRED_ROUNDED, 
                color=ft.colors.BLACK87
            ),
            content=ft.Column(
                controls=[
                    content1
                ],
                scroll=True
            ),
            on_dismiss=lambda e: self.dismissJanela()
        )

        self.diferenca = 0.00


class sangria:
    def __init__(self, telaDelivery: any):
        self.dl = telaDelivery
        self.cx = apiCaixa()

    async def listaSangria(self):
        filtro = filtroSangria(
            DATA_SANGRIA=self.dataFiltroSangria,
            ID_CAIXA=self.dl.ID_CAIXA
        )

        try:
            dados = await self.cx.listaSangria(filtro)
        except Exception:
            self.dl.showAlert('Não foi possível obter as sangrias já registradas nesse caixa')
            dados = []

        self.tableSangria.rows = [
            ft.DataRow(cells=[
                zTextCell(item.DATA_SANGRIA, 120),
                zTextCell(item.DESCRICAO_SANGRIA, 200),
                zTextCell(item.USUARIO, 120),
                zValueCell(utils.currencyFormat(item.VALOR_SANGRIA))
            ])
            for item in dados
        ]

        self.tableSangria.update()

    async def gravaSangria(self):
        if self.btnSalvarSangria.disabled:
            return

        self.btnSalvarSangria.disabled = True
        self.btnSalvarSangria.update()

        try:
            descricao = (self.txtDescricaoSangria.value or '').upper().strip()

            if len(descricao) == 0:
                self.dl.showAlert('Informe a descrição da sangria')
                return

            try:
                valor = utils.toFloat(self.txtValorSangria.value)
            except:
                self.dl.showAlert('Erro ao obter o valor da sangria')
                return

            if valor <= 0.00:
                self.dl.showAlert('Informe um valor maior que zero para registrar a sangria')
                return

            dados = sg(
                ID_SANGRIA=0,
                DATA_SANGRIA=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
                DESCRICAO_SANGRIA=descricao,
                ID_USUARIO=0,
                VALOR_SANGRIA=valor,
                ID_SANGRIA_LOCAL=0,
                ID_TERMINAL=0,
                ID_ABERTURA=self.dl.ID_CAIXA
            )

            try:
                self.cx.gravaSangria(dados)
            except Exception as ex:
                self.dl.showAlert(
                    'Não foi possível registrar a sangria -- confira se há dinheiro '
                    'suficiente em caixa ou o console para mais detalhes'
                )
                print(f'[gravaSangria] {ex}')
                return

            self.txtDescricaoSangria.value = ''
            self.txtValorSangria.value = ''
            self.txtValorSangria.update()
            self.txtDescricaoSangria.update()
            self.txtDescricaoSangria.focus()

            await self.listaSangria()

            self.dl.showWarning('Sangria registrada', 1.5)
        finally:
            self.btnSalvarSangria.disabled = False
            self.btnSalvarSangria.update()

    async def abreJanelaSangria(self):
        def onFocusItem(e):
            self.dl.focusItem = e.control.name

        itemCx = self.cx.getCaixa(self.dl.ID_CAIXA)
        self.dataFiltroSangria = itemCx.DATA_ABERTURA[0:10]

        lblDescricao = zLabelEditPedido('Descrição')
        lblValor = zLabelEditPedido('Valor da sangria')
        lblSave = zLabelEditPedido('Fé')
        lblSave.color = ft.colors.TRANSPARENT

        self.txtDescricaoSangria = zTextInputPagamento('')
        self.txtDescricaoSangria.width = 300
        self.txtDescricaoSangria.name = 'txtDescricaoSangria'
        self.txtDescricaoSangria.on_focus = onFocusItem

        self.txtValorSangria = zValueInput('')
        self.txtValorSangria.name = 'txtValorSangria'
        self.txtValorSangria.width = 180
        self.txtValorSangria.on_focus = onFocusItem

        self.btnSalvarSangria = zIconButton()
        self.btnSalvarSangria.icon = ft.icons.SAVE
        self.btnSalvarSangria.bgcolor = ft.colors.RED
        self.btnSalvarSangria.height = 46
        self.btnSalvarSangria.on_click = lambda e: asyncio.run(self.gravaSangria())

        self.tableSangria = ft.DataTable(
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

            columns=[
                ft.DataColumn(ft.Text('Data', width=120)),
                ft.DataColumn(ft.Text('Descrição', width=200)),
                ft.DataColumn(ft.Text('Usuário', width=120)),
                ft.DataColumn(ft.Text('Valor', width=100))
            ],
            rows=[]
        )

        self.dlgSangria = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.MOVE_DOWN_SHARP,
                color=ft.colors.BLACK87
                ),
            content=ft.Column(
                controls=[
                    ft.Row([
                        ft.Column([lblDescricao, self.txtDescricaoSangria]),
                        ft.Column([lblValor, self.txtValorSangria]),
                        ft.Column([lblSave, self.btnSalvarSangria])
                    ]),
                    ft.Row(
                        [ft.Column([self.tableSangria])]
                    )
                ],
                scroll=True
            ),
            on_dismiss=lambda e: self.dl.dismissJanela()
        )

        self.dl.page.open(self.dlgSangria)
        self.dl.janelaAberta = True

        await self.listaSangria()

        self.txtDescricaoSangria.focus()


class reforco:
    def __init__(self, telaDelivery: any):
        self.dl = telaDelivery
        self.cx = apiCaixa()

    async def listaReforco(self):
        filtro = filtroReforco(
            DATA_REFORCO=self.dataFiltroReforco,
            ID_CAIXA=self.dl.ID_CAIXA
        )

        try:
            dados = await self.cx.listaReforco(filtro)
        except Exception:
            self.dl.showAlert('Não foi possível obter os reforços já registrados nesse caixa')
            dados = []

        self.tableReforco.rows = [
            ft.DataRow(cells=[
                zTextCell(item.DATA_REFORCO, 120),
                zTextCell(item.DESCRICAO_REFORCO, 200),
                zTextCell(item.USUARIO, 120),
                zValueCell(utils.currencyFormat(item.VALOR_REFORCO))
            ])
            for item in dados
        ]

        self.tableReforco.update()

    async def gravaReforco(self):
        if self.btnSalvarReforco.disabled:
            return

        self.btnSalvarReforco.disabled = True
        self.btnSalvarReforco.update()

        try:
            descricao = (self.txtDescricaoReforco.value or '').upper().strip()

            if len(descricao) == 0:
                self.dl.showAlert('Informe a descrição do reforço')
                return

            try:
                valor = utils.toFloat(self.txtValorReforco.value)
            except:
                self.dl.showAlert('Erro ao obter o valor do reforço')
                return

            if valor <= 0.00:
                self.dl.showAlert('Informe um valor maior que zero para registrar o reforço')
                return

            dados = rf(
                ID_REFORCO=0,
                DATA_REFORCO=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
                DESCRICAO_REFORCO=descricao,
                ID_USUARIO=0,
                VALOR_REFORCO=valor,
                ID_REFORCO_LOCAL=0,
                ID_TERMINAL=0,
                ID_ABERTURA=self.dl.ID_CAIXA
            )

            try:
                self.cx.gravaReforco(dados)
            except Exception as ex:
                self.dl.showAlert('Não foi possível registrar o reforço -- confira o console para mais detalhes')
                print(f'[gravaReforco] {ex}')
                return

            self.txtDescricaoReforco.value = ''
            self.txtValorReforco.value = ''
            self.txtValorReforco.update()
            self.txtDescricaoReforco.update()
            self.txtDescricaoReforco.focus()

            await self.listaReforco()

            self.dl.showWarning('Reforço registrado', 1.5)
        finally:
            self.btnSalvarReforco.disabled = False
            self.btnSalvarReforco.update()

    async def abreJanelaReforco(self):
        def onFocusItem(e):
            self.dl.focusItem = e.control.name

        itemCx = self.cx.getCaixa(self.dl.ID_CAIXA)
        self.dataFiltroReforco = itemCx.DATA_ABERTURA[0:10]

        lblDescricao = zLabelEditPedido('Descrição')
        lblValor = zLabelEditPedido('Valor do reforço')
        lblSave = zLabelEditPedido('Fé')
        lblSave.color = ft.colors.TRANSPARENT

        self.txtDescricaoReforco = zTextInputPagamento('')
        self.txtDescricaoReforco.width = 300
        self.txtDescricaoReforco.name = 'txtDescricaoReforco'
        self.txtDescricaoReforco.on_focus = onFocusItem

        self.txtValorReforco = zValueInput('')
        self.txtValorReforco.name = 'txtValorReforco'
        self.txtValorReforco.width = 180
        self.txtValorReforco.on_focus = onFocusItem

        self.btnSalvarReforco = zIconButton()
        self.btnSalvarReforco.icon = ft.icons.SAVE
        self.btnSalvarReforco.bgcolor = ft.colors.GREEN
        self.btnSalvarReforco.height = 46
        self.btnSalvarReforco.on_click = lambda e: asyncio.run(self.gravaReforco())

        self.tableReforco = ft.DataTable(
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

            columns=[
                ft.DataColumn(ft.Text('Data', width=120)),
                ft.DataColumn(ft.Text('Descrição', width=200)),
                ft.DataColumn(ft.Text('Usuário', width=120)),
                ft.DataColumn(ft.Text('Valor', width=100))
            ],
            rows=[]
        )

        self.dlgReforco = ft.AlertDialog(
            bgcolor=ft.colors.BLUE_100,
            adaptive=True,
            icon=ft.Icon(
                name=ft.icons.MOVE_UP_SHARP,
                color=ft.colors.BLACK87
                ),
            content=ft.Column(
                controls=[
                    ft.Row([
                        ft.Column([lblDescricao, self.txtDescricaoReforco]),
                        ft.Column([lblValor, self.txtValorReforco]),
                        ft.Column([lblSave, self.btnSalvarReforco])
                    ]),
                    ft.Row(
                        [ft.Column([self.tableReforco])]
                    )
                ],
                scroll=True
            ),
            on_dismiss=lambda e: self.dl.dismissJanela()
        )

        self.dl.page.open(self.dlgReforco)
        self.dl.janelaAberta = True

        await self.listaReforco()

        self.txtDescricaoReforco.focus()
