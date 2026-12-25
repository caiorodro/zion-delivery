"""Ponto de entrada do Zion Delivery (interface lite) -- substitui o
appLite.py. Fluxo do dia a dia (pedidos, caixa, pagamento, NFC-e)
reconstruído em Flet com visual próprio, chamando os MESMOS endpoints/
motores que app.py/views/delivery.py já usam. Tema escuro por padrão,
claro opcional via botão no cabeçalho (ver lite/theme.py e lite/shell.py::
DeliveryLite.alternarTema) -- mesmo mecanismo do Zion PDV lite.

Diferença para o appLite.py: só abre UMA instância por máquina (mesmo
controle do Zion PDV, C:\\Projetos\\Zion_PDV_Nativo\\frontend\\appPDV.py).

Simplificações conscientes em relação ao app.py atual:
- Sem fila de gravação offline (fila/filaGravacoes.py) pra
  pedido/pagamento/caixa -- uma falha de rede nessas ações mostra erro
  na hora, não fica tentando de novo sozinha. A fila de NFC-e em
  contingência (Zeus/filaContingenciaNFCe.py) está ligada, porque a
  nota já foi assinada quando isso acontece -- não dá pra simplesmente
  avisar e descartar.
- Fechamento de caixa não cobre conferência de NSU/cartão
  (gravaNSU/conferePagamento) -- só o fechamento por forma de
  pagamento.
"""

from datetime import datetime
import os
import ssl


def message(s: str):
    try:
        print(f'[{datetime.strftime(datetime.now(), "%d/%m/%Y %H:%M")}] {s}')
    except UnicodeEncodeError:
        pass


# Bloqueia ANTES de qualquer outra coisa (até antes do flet) -- duas
# instâncias na mesma máquina disputam os arquivos locais das filas de
# NFC-e e duplicam o refresh/impressão de pedidos (ver
# base/instanciaUnica.py).
from base.instanciaUnica import garanteInstanciaUnica

garanteInstanciaUnica(
    'ZionDelivery_appDelivery_InstanciaUnica',
    'O Zion Delivery já está aberto nesta máquina.\n\n'
    'Abrir mais de uma vez ao mesmo tempo pode corromper a sincronização '
    'dos dados locais com o servidor. Feche a janela já aberta antes de '
    'tentar de novo.'
)

message('Aguarde! Iniciando o Zion Delivery...')

ssl._create_default_https_context = ssl._create_unverified_context

import flet as ft

from lite import theme, temaLocal
from lite.shell import DeliveryLite


def main(page: ft.Page):
    page.title = 'Zion Delivery'

    icon_path = os.path.join(os.getcwd(), 'img\\deliveryManager.ico')

    if os.path.exists(icon_path):
        page.window.icon = icon_path

    page.window.maximized = True
    theme.aplicaTema(page, modo=temaLocal.ler())

    from base.utils import utils
    utils.instalaLimpezaDeDialogos(page)

    # Fila de notas assinadas em contingência (SEFAZ fora do ar) e fila de
    # notas autorizadas cujo POST de persistência falhou -- mesmo padrão
    # de views/delivery.py::delivery.__init__.
    from Zeus.filaContingenciaNFCe import filaContingenciaNFCe
    filaContingenciaNFCe.iniciarThreadDeEnvio()

    from Zeus.filaAtualizacaoNFCe import filaAtualizacaoNFCe
    filaAtualizacaoNFCe.iniciarThreadDeEnvio()

    app = DeliveryLite(page)

    page.add(app.content)
    page.update()

    app.iniciar()


ft.app(target=main)
