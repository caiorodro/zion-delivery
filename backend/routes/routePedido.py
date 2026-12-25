import traceback
from typing import List
from fastapi import APIRouter, HTTPException
from fastapi.security import HTTPBearer
from fastapi import Security

from AnotaAi.models.dadosAnotaAi import dadosAnotaAi
from AnotaAi.views.integracao import OperacaoAnotaAi

from DeliveryDireto.models.order import CustomerOrdersDTO
from DeliveryDireto.models.order import OrderDTO
from DeliveryDireto.views.integracao import integracao as integracaoDeliveryDireto

from IFood.models.dataOrder import dataOrder
from IFood.models.empresaIFood import empresaIFood
from IFood.models.Impressao_Pedido import IMPRESSAO_PEDIDO
from IFood.models.Order import Order as OrderIFood
from IFood.models.orderIdIFood import orderIdIFood
from IFood.models.registroPedidoIFood import registroPedidoIFood

from IFood.views.integracao import integracao

from base.dataclass_utils import from_dict

from Keeta.models.accessToken import accessToken
from Keeta.models.registroPedidoKeeta import registroPedidoKeeta
from Keeta.views.integracao import integracao as integracaoKeeta
from Goomer.models.registroPedidoGoomer import registroPedidoGoomer
from Goomer.views.integracao import integracao as integracaoGoomer
from CardapioWeb.models.registroPedidoCardapioWeb import registroPedidoCardapioWeb
from CardapioWeb.views.integracao import integracao as integracaoCardapioWeb
from CardapioWeb.models.cancelamentoCardapioWeb import cancelamentoCardapioWeb
from Keeta.models.endPoint import EndPoint

from log.logger import Logger

from models.aberturaCaixa import aberturaCaixa
from models.Cliente_Endereco_Transporte import Cliente_Endereco_Transporte
from models.conclusaoPagamento import conclusaoPagamento
from models.dadosPedido import dadosPedido
from models.dadosZe import dadosZe
from models.editCliente import editCliente
from models.emissaoNFCe import emissaoNFCe
from models.notaAutorizada import notaAutorizada

from models.fechamentoCaixa import fechamentoCaixa
from models.filtroCAIXA import filtroCAIXA
from models.filtroCliente import filtroCliente
from models.filtroDataHora import filtroDataHora
from models.filtroDescricaoProduto import filtroDescricaoProduto
from models.filtroEndereco import filtroEndereco
from models.filtroFormasPagtoCaixa import filtroFormasPagtoCaixa
from models.filtroIDPagamento import filtroIDPagamento
from models.filtroNumeroPedido import filtroNumeroPedido
from models.filtroPedido import filtroPedido
from models.filtroPedidoDelivery import filtroPedidoDelivery
from models.filtroReforco import filtroReforco
from models.filtroSangria import filtroSangria
from models.filtroTransporte import filtroTransporte
from models.pedidoTransporte import pedidoTransporte
from models.reforco import reforco
from models.sangria import sangria
from models.getProduto import getProduto
from models.itemPedidoCaixa import itemPedido
from models.itemTributo import itemTributo
from models.listaDeEmpresa import listaDeEmpresa
from models.listaDePagamentos import listaDePagamentos
from models.numeroItemPedido import numeroItemPedido
from models.OrderZion import Order as OrderZion
from models.pagamentoPedido import pagamentoPedido
from models.pedidoCaixa import pedidoCaixa
from models.pedidoCliente import pedidoCliente
from models.pedidoZe import pedidoZe as orderZe
from models.senhaReset import senhaReset
from models.TOTAL_PEDIDO import TOTAL_PEDIDO
from models.viasImpressao import viasImpressao

from models.nsu import nsu

from NNFoods.views.integracao import integracao as integracao99Foods
from NNFoods.views.integracaoFood import integracaoFood as integracaoFood99
from NNFoods.views import api99Food
from NNFoods.models.registroPedido99Food import registroPedido99Food
from NNFoods.models.cancelamento99Food import cancelamento99Food
from NNFoods.models.eventos99Food import eventos99Food, pedidoId99Food

from views.agrupamentoFormaPagto import agrupamentoFormaPagto
from models.dadosAgrupamentoFormaPagto import dadosAgrupamentoFormaPagto
from models.filtroAgrupamentoFormaPagto import filtroAgrupamentoFormaPagto
from views.caixa import Caixa
from views.checkDatabase import checkTables
from views.cliente import Cliente
from views.CupomFiscal import cupomFiscal
from views.empresa import empresa
from views.filaComanda import filaComanda
from views.nfceDados import nfceDados
from models.filtroNFCe import filtroNFCe
from models.comandaParaImprimir import comandaParaImprimir
from models.confirmaImpressaoComanda import confirmaImpressaoComanda
from views.pedido import pedidoDelivery
from views.produto import produto
from views.reforco import Reforco
from views.sangria import Sangria
from views.Transporte import Transporte

from cfg.config import Config

from ZeDelivery.models.pedidoZe import pedidoZe
from ZeDelivery.models.orderZeRef import orderZeRef
from ZeDelivery.models.orderZeTelefone import orderZeTelefone
from Zion.models.Order import Order

from Zion.views.integracao import integracaoZion

router = APIRouter()

security = HTTPBearer()

@router.get("/getMerchantStatusIFood")
async def getMerchantStatusIFood(empresa: empresaIFood):

    _status = integracao(empresa)

    result = None

    try:
        result = await _status.getMerchantStatusIFood()
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.get('/getEmpresasIFood')
async def getEmpresasIFood():
    _status = empresa()

    result = None

    try:
        result = await _status.getEmpresasIFood()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.get('/getCredenciaisIFood')
async def getCredenciaisIFood():
    # Consumido pelo robô IFoodService, que passou a falar direto com a
    # merchant-api do iFood (token, polling, ACK, order, confirm,
    # readyToPickup). O backend só entrega credenciais e grava pedido.
    _status = empresa()

    result = None

    try:
        result = await _status.getCredenciaisIFood()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.get('/getCredenciaisKeeta')
async def getCredenciaisKeeta():
    # Consumido pelo robô KeetaService, que fala direto com a opendelivery
    # da Keeta (oauth, polling, ack, order). O backend só entrega
    # credenciais e grava pedido (ver integrarPedidoKeeta).
    _status = empresa()

    result = None

    try:
        result = await _status.getCredenciaisKeeta()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.get('/getCredenciaisGoomer')
async def getCredenciaisGoomer():
    # Consumido pelo robô GoomerService, que fala direto com a API da
    # Goomer (auth, list new/cancelled, order detail, accept/deny,
    # update status). O backend só entrega credenciais e grava pedido
    # (ver integrarPedidoGoomer).
    _status = empresa()

    result = None

    try:
        result = await _status.getCredenciaisGoomer()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.get('/getCredenciaisZe')
async def getCredenciaisZe():
    # Consumido pelo robô zeService, que fala direto com a Seller Public
    # API do Zé Delivery (oauth, polling, ack, confirm). O backend só
    # entrega credenciais e grava pedido (ver /parseZe).
    _status = empresa()

    result = None

    try:
        result = await _status.getCredenciaisZe()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.post('/integrarPedidoIFood')
async def integrarPedidoIFood(dados: registroPedidoIFood):
    # Recebe o Order cru do iFood (o robô já buscou) + prefs do robô, e
    # grava em tb_pedido/tb_item_pedido/tb_pedido_pagamento reusando o
    # parseIFood existente. Devolve {"NUMERO_PEDIDO": n} ou n=None se o
    # pedido já estava gravado.
    _status = integracao()

    result = None

    try:
        _status.prefsIFood = dados.pref
        order = from_dict(OrderIFood, dados.order)

        numero = await _status.integrarPedido(order)

        result = {"NUMERO_PEDIDO": numero}
    except Exception as ex:
        idPedidoIFood = (dados.order or {}).get('id') or (dados.order or {}).get('displayId')
        Logger(f"integrarPedidoIFood error (pedido iFood {idPedidoIFood})", ex).write()
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

    return result

@router.post('/concluirPedidoIFood')
async def concluirPedidoIFood(dados: orderIdIFood):
    # Evento CONCLUDED do iFood -> conclui o pedido no banco (baixa
    # estoque, grava financeiro). Se o pedido ainda não existir (robô
    # ligado depois de já entregue), busca na merchant-api com
    # idEmpresa e insere direto como concluído (ver insereConcluidoRetroativo).
    _status = integracao()

    result = False

    try:
        await _status.ConcluiPedido(dados.orderId, dados.idEmpresa)
        result = True
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/startSeparation_Groceries')
async def startSeparation_Groceries(data: dataOrder):
    _status = None
    result = False

    try:
        _status = integracao(data.empresa)

        result = await _status.startSeparation_Groceries(data.orderId)

    except Exception as ex:
        print(ex.args, traceback.format_exc())

    finally:
        del _status

    return result

@router.post('/endSeparation_Groceries')
async def endSeparation_Groceries(data: dataOrder):
    _status = None
    result = False

    try:
        _status = integracao(data.empresa)

        result = await _status.endSeparation_Groceries(data.orderId)

    except Exception as ex:
        print(ex.args, traceback.format_exc())

    finally:
        del _status

    return result

@router.get('/getOrigem')
async def getOrigem():
    return Config.ORIGEM

@router.get('/getStatusPedido')
async def getStatusPedido():
    return Config.STATUS

@router.get('/listaPedidos')
def listaPedidos(filtro: filtroPedidoDelivery):
    _status = integracao()

    result = None

    try:
        result = _status.listaPedidos(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.post('/cancelaPedido')
async def cancelaPedido(filtro: filtroPedido):
    _status = pedidoDelivery()

    try:
        await _status.cancelaPedido(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/finalizaPedido')
async def finalizaPedido(record: pedidoCliente):
    _status = pedidoDelivery()

    try:
        await _status.finalizaPedido(record)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/imprimePedido')
async def imprimePedido(record: pedidoCliente, impressao: IMPRESSAO_PEDIDO):
    _status = pedidoDelivery()

    try:
        await _status.imprimePedido(record, impressao)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/despachaPedido')
async def despachaPedido(filtro: filtroPedido):
    _status = pedidoDelivery()

    try:
        await _status.despachaPedido(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.get('/copiaDadosPedido')
async def copiaDadosPedido(filtro: filtroPedido):
    _status = pedidoDelivery()
    result = ''

    try:
        result = await _status.copiaDadosPedido(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _status

    return result

@router.get("/listFormaPagto")
async def listFormaPagto():
    _pedido = pedidoDelivery()
    result = None

    try:
        result = await _pedido.listaFormaPagto()
    except Exception as ex:
        raise ex
    finally:
        del _pedido

    return result

@router.get('/getPedido')
async def getPedido(filtro: filtroPedido):
    _pedido = pedidoDelivery()
    result = None

    try:
        result = await _pedido.getPedido(filtro)
    except Exception as ex:
        raise ex
    
    finally:
        del _pedido

    return result

@router.get('/getPedidosZe')
async def getPedidosZe(filtro: filtroDataHora) -> List[orderZe]:
    _pedido = pedidoDelivery()
    result = None

    try:
        result = await _pedido.getPedidosZe(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _pedido

    return result

@router.get('/get_Dados_Cliente_Endereco_Transporte')
async def get_Dados_Cliente_Endereco_Transporte(dados: Cliente_Endereco_Transporte):
    _cliente = Cliente()

    retorno = None

    try:
        retorno = await _cliente.get_Dados_Cliente_Endereco_Transporte(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return retorno

@router.get('/get_Lista_de_Produtos')
async def get_Lista_de_Produtos():
    _produto = produto()
    result = None

    try:
        result = await _produto.get_Lista_de_Produtos()
    except Exception as ex:
        raise ex
    
    finally:
        del _produto

    return result

@router.get('/listaPagamentos')
async def listaPagamentos(filtro: filtroNumeroPedido):
    _cliente = pedidoDelivery()
    retorno = None

    try:
        retorno = await _cliente.listaPagamentos(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return retorno

@router.get('/getTotalPedido')
async def getTotalPedido(filtro: filtroNumeroPedido) -> TOTAL_PEDIDO:
    _cliente = pedidoDelivery()
    retorno = None

    try:
        retorno = await _cliente.getTotalPedido(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return retorno

@router.post('/concluiPagamento')
async def concluiPagamento(dados: conclusaoPagamento):
    _cliente = pedidoDelivery()

    try:
        await _cliente.concluiPagamento(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/addItem')
def addItem(record: itemPedido):
    _cliente = pedidoDelivery()

    try:
        _cliente.addItem(record)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/savePedido')
async def savePedido(record: dadosPedido):
    _cliente = pedidoDelivery()

    try:
        await _cliente.savePedido(record)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/deletaItemPedido')
async def deletaItemPedido(item: numeroItemPedido):
    _pedido = pedidoDelivery()
    result = None

    try:
        result = await _pedido.deletaItemPedido(item)
    except Exception as ex:
        raise ex
    
    finally:
        del _pedido

    return result

@router.get('/buscaCliente')
async def buscaCliente(filtro: filtroCliente):
    _cliente = Cliente()
    result = None

    try:
        result = await _cliente.buscaCliente(filtro)
    except Exception as ex:
        raise ex
    
    finally:
        del _cliente

    return result

@router.get('/getTodosClientes')
async def getTodosClientes():
    _cliente = Cliente()
    result = None

    try:
        result = await _cliente.getTodosClientes()
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.get('/getTodosEnderecos')
async def getTodosEnderecos():
    _cliente = Cliente()
    result = None

    try:
        result = await _cliente.getTodosEnderecos()
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.get('/buscaTransporte')
async def buscaTransporte(filtro: filtroTransporte):
    _cliente = Transporte()
    result = None

    try:
        result = await _cliente.buscaTransporte(filtro)
    except Exception as ex:
        raise ex
    
    finally:
        del _cliente

    return result

@router.get('/buscaEndereco')
async def buscaEndereco(filtro: filtroEndereco):
    _cliente = Cliente()
    result = None

    try:
        result = await _cliente.buscaEndereco(filtro)
    except Exception as ex:
        raise ex
    
    finally:
        del _cliente

    return result

@router.post('/deleteItemPagamento')
def deleteItemPagamento(filtro: filtroIDPagamento):
    _cliente = pedidoDelivery()

    try:
        _cliente.deleteItemPagamento(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/addItemPagamento')
def addItemPagamento(dados: pagamentoPedido):
    _cliente = pedidoDelivery()

    try:
        _cliente.addItemPagamento(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/concluiPagamento')
async def concluiPagamento(dados: conclusaoPagamento):
    _cliente = pedidoDelivery()

    try:
        await _cliente.concluiPagamento(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/emiteNFCe')
async def emiteNFCe(dados: emissaoNFCe):
    _cliente = pedidoDelivery()

    try:
        await _cliente.emiteNFCe(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/finalizaNFCe_V2')
async def finalizaNFCe_V2(nota: notaAutorizada):
    _cliente = pedidoDelivery()

    try:
        await _cliente.finalizaNFCe_V2(nota)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.get('/checaEmissaoNFCe')
async def checaEmissaoNFCe(filtro: filtroNumeroPedido):
    _cliente = pedidoDelivery()

    result = None

    try:
        result = await _cliente.checaEmissaoNFCe(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.post('/checaSenhaReset')
async def checaSenhaReset(dados: senhaReset):
    ped = Caixa()

    retorno = 0

    try:
        retorno = await ped.checaSenhaReset(dados)
    except Exception as ex:
        raise ex

    finally:
        del ped

    return retorno

@router.get('/getFiscalCliente')
async def getFiscalCliente(filtro: filtroNumeroPedido):
    _cliente = Cliente()

    result = None

    try:
        result = await _cliente.getFiscalCliente(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.get('/listaEmpresa')
async def listaEmpresa():
    _cliente = pedidoDelivery()

    result = None

    try:
        result = await _cliente.listaEmpresa()
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.post('/atualizaMerchantID')
async def atualizaMerchantID(record: listaDeEmpresa):
    _cliente = pedidoDelivery()

    try:
        await _cliente.atualizaMerchantID(record)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.get('/getLoginZe')
async def getLoginZe():
    _cliente = pedidoDelivery()

    result = None

    try:
        result = await _cliente.getLoginZe()
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.post('/atualizaDadosZe')
async def atualizaDadosZe(dados: dadosZe):
    _cliente = pedidoDelivery()

    try:
        await _cliente.atualizaDadosZe(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/parseZe')
async def parseZe(dados: pedidoZe):
    _status = integracao()

    try:
        await _status.parseZeDelivery(dados)
    except Exception as ex:
        Logger(f"parseZe error (pedido Ze {dados.pedido.NUMERO_PEDIDO_ZE})", ex).write()
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

@router.post('/checkOrderZe')
async def checkOrderZe(dados: orderZeRef):
    """Usado pelo robo (botLe.py/botZe.py) para saber se um pedido do Ze
    Delivery ja foi importado - equivalente ao checkOrderZe.aspx do backend
    antigo."""
    _status = integracao()

    try:
        existe = await _status.checkOrderExistsZe(dados.NUMERO_PEDIDO_ZE)
        return {"MESSAGE": 1 if existe else 0}
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/checkTelefonePedidoZe')
async def checkTelefonePedidoZe(dados: orderZeRef):
    """Usado pelo robo (botTelefone.py) para saber se o telefone de um
    pedido do Ze Delivery ja foi extraido e gravado - evita abrir de novo
    um pedido cujo telefone ja temos."""
    _status = integracao()

    try:
        jaExtraido = await _status.telefonePedidoZeJaExtraido(dados.NUMERO_PEDIDO_ZE)
        return {"MESSAGE": 1 if jaExtraido else 0}
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/atualizaTelefonePedidoZe')
async def atualizaTelefonePedidoZe(dados: orderZeTelefone):
    """Grava o telefone extraido pelo robo (botTelefone.py) no pedido e,
    se ainda estiver vazio, no cadastro do cliente associado ao pedido do
    Ze Delivery identificado por NUMERO_PEDIDO_ZE."""
    _status = integracao()

    try:
        await _status.atualizaTelefonePedidoZe(dados.NUMERO_PEDIDO_ZE, dados.TELEFONE)
    except Exception as ex:
        Logger(f"atualizaTelefonePedidoZe error (pedido Ze {dados.NUMERO_PEDIDO_ZE})", ex).write()
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

@router.post('/finalizaPedidoZe')
async def finalizaPedidoZe(dados: orderZeRef):
    """Marca como entregue o pedido do Ze Delivery - equivalente ao
    checaTempoEntrega.aspx/atualizaTempoEntrega.aspx do backend antigo."""
    _status = integracao()

    try:
        await _status.finalizaPedidoZe(dados.NUMERO_PEDIDO_ZE)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.post('/cancelaPedidoZe')
async def cancelaPedidoZe(dados: orderZeRef):
    """Cancela o pedido do Ze Delivery - equivalente ao cancelOrder.aspx do
    backend antigo."""
    _status = integracao()

    try:
        await _status.cancelaPedidoZe(dados.NUMERO_PEDIDO_ZE)
    except Exception as ex:
        raise ex
    finally:
        del _status

@router.get('/getDadosZe')
async def getDadosZe():
    _status = integracao()

    retorno = None

    try:
        retorno = await _status.getDadosZe()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return retorno

@router.post('/testIFood')
async def testIFood():
    try:
        _status = integracao()
        await _status.testIFood()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return "It's Ok bitch"

@router.post('/testZe')
async def testZe():
    try:
        _status = integracao()
        await _status.testZe()
    except Exception as ex:
        raise ex
    finally:
        del _status

    return "It's Ok lady"

@router.get('/busca_Formas_de_Pagto_no_Caixa')
async def busca_Formas_de_Pagto_no_Caixa(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    retorno = None

    try:
        retorno = await _caixa.busca_Formas_de_Pagto_no_Caixa(
            filtro
            )
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return retorno 

@router.get('/get_Totais_Por_Forma_Pagto')
def get_Totais_Por_Forma_Pagto(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    retorno = None
    try:
        retorno = _caixa.get_Totais_Por_Forma_Pagto(
            filtro
            )
    except Exception as ex:
        print(ex.args)
    finally:
        del _caixa

    return retorno 

@router.get('/verificaCaixaAberto')
async def verificaCaixaAberto(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    retorno = None

    try:
        retorno = await _caixa.verificaCaixaAberto(
            filtro
            )
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return retorno

@router.get('/listaPagamentosPorForma')
async def listaPagamentosPorForma(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    retorno = []

    try:
        retorno = await _caixa.listaPagamentosPorForma(
            filtro
            )
    except Exception as ex:
        print(ex.args)
    finally:
        del _caixa

    return retorno

@router.post('/gravaNSU')
async def gravaNSU(dados: nsu):
    _caixa = Caixa()

    try:
        await _caixa.gravaNSU(dados)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

@router.post('/gravaFechamentoCaixa')
async def gravaFechamentoCaixa(dados: fechamentoCaixa):
    _caixa = Caixa()
    result = None
    
    try:
        result = await _caixa.gravaFechamentoCaixa(dados)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get('/get_Totais_Fechamento')
async def get_Totais_Fechamento(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.get_Totais_Fechamento(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get('/getResumoImpressaoFechamento')
async def getResumoImpressaoFechamento(filtro: filtroCAIXA):
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.getResumoImpressaoFechamento(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.post('/setImpressaoCaixa')
async def setImpressaoCaixa(filtro: filtroFormasPagtoCaixa):
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.setImpressaoCaixa(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get("/listUsuario")
async def listUsuario():
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.listUsuario()
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get("/getCaixa")
async def getCaixa(filtro: filtroCAIXA):
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.getCaixa(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get("/listCaixa")
async def listCaixa():
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.listCaixa()
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get("/listCaixasEmAberto")
async def listCaixasEmAberto():
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.listCaixasEmAberto()
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.get("/listCaixaAbertos")
async def listCaixa():
    _caixa = Caixa()
    result = None

    try:
        result = await _caixa.listCaixaAbertos()
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return result

@router.post('/gravaAberturaCaixa')
async def gravaAberturaCaixa(dados: aberturaCaixa):
    _caixa = Caixa()
    retorno = None

    try:
        retorno = await _caixa.gravaAberturaCaixa(dados)
    except Exception as ex:
        raise ex
    finally:
        del _caixa

    return retorno

@router.get('/listaSangria')
async def listaSangria(filtro: filtroSangria):
    _sangria = Sangria()
    result = None

    try:
        result = await _sangria.listSangria(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _sangria

    return result

@router.post('/gravaSangria')
async def gravaSangria(dados: sangria):
    _sangria = Sangria()
    retorno = None

    try:
        retorno = await _sangria.gravaSangria(dados)
    except Exception as ex:
        raise ex
    finally:
        del _sangria

    return retorno

@router.get('/listaReforco')
async def listaReforco(filtro: filtroReforco):
    _reforco = Reforco()
    result = None

    try:
        result = await _reforco.listReforco(filtro)
    except Exception as ex:
        raise ex
    finally:
        del _reforco

    return result

@router.post('/gravaReforco')
async def gravaReforco(dados: reforco):
    _reforco = Reforco()
    retorno = None

    try:
        retorno = await _reforco.gravaReforco(dados)
    except Exception as ex:
        raise ex
    finally:
        del _reforco

    return retorno

@router.get('/listaUltimosCaixas')
async def listaUltimosCaixas():
    _cliente = Caixa()

    retorno = []

    try:
        retorno = await _cliente.listaUltimosCaixas()
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return retorno

@router.post('/alteraTransporteDoPedido')
async def alteraTransporteDoPedido(dados: pedidoTransporte):
    _status = pedidoDelivery()

    try:
        await _status.alteraTransporteDoPedido(dados)
    except Exception as ex:
        raise ex

    finally:
        del _status

@router.post('/alteraCaixaDoPedido')
async def alteraCaixaDoPedido(dados: pedidoCaixa):
    _cliente = Caixa()

    try:
        await _cliente.alteraCaixaDoPedido(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.post('/atualizaViasImpressao')
async def atualizaViasImpressao(vias: viasImpressao):
    _cliente = Caixa()

    try:
        await _cliente.atualizaViasImpressao(vias)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.get('/getCupomFiscal')
async def getCupomFiscal(filtro: filtroPedido):
    _cliente = cupomFiscal()

    pdf = ''

    try:
        pdf = await _cliente.getPDF(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return pdf

@router.get('/search_items_for_whatsapp')
async def search_items_for_whatsapp(filtro: filtroDescricaoProduto):
    pr = produto()

    retorno = []

    try:
        retorno = await pr.search_items_for_whatsapp(filtro)
    except Exception as ex:
        raise ex

    finally:
        del pr

    return retorno

@router.get('/checkNewOrderssAnotaAi')
async def checkNewOrderssAnotaAi():
    operacao = OperacaoAnotaAi()

    retorno = False

    try:
        retorno = await operacao.checkNewOrders()
    except Exception as ex:
        Logger("Anota Ai error in checkNewOrderssAnotaAi", ex).write()

    finally:
        del operacao

    return retorno

@router.get('/buscaDadosAnotaAi')
async def buscaDadosAnotaAi():
    operacao = OperacaoAnotaAi()

    retorno = None

    try:
        retorno = await operacao.buscaDadosAnotaAi()
    except Exception as ex:
        raise ex

    finally:
        del operacao

    return retorno

@router.post('/salvaDadosAnotaAi')
async def  salvaDadosAnotaAi(dados: dadosAnotaAi):
    operacao = OperacaoAnotaAi()

    try:
        await operacao.salvaDadosAnotaAi(dados)
    except Exception as ex:
        raise ex

    finally:
        del operacao

@router.get('/listTributo')
async def listTributo():
    ped = pedidoDelivery()

    retorno = []

    try:
        retorno = await ped.listTributo()
    except Exception as ex:
        raise ex

    finally:
        del ped

    return retorno

@router.get('/listTributoCompleto')
async def listTributoCompleto():
    ped = pedidoDelivery()

    retorno = []

    try:
        retorno = await ped.listTributoCompleto()
    except Exception as ex:
        raise ex

    finally:
        del ped

    return retorno

@router.get('/listItensParaNFe')
async def listItensParaNFe(filtro: filtroNumeroPedido):
    ped = pedidoDelivery()

    retorno = []

    try:
        retorno = await ped.listItensParaNFe(filtro)
    except Exception as ex:
        raise ex

    finally:
        del ped

    return retorno

@router.post('/setTributoItemPedido')
async def setTributoItemPedido(item: itemTributo):
    ped = pedidoDelivery()

    try:
        await ped.setTributoItemPedido(item)
    except Exception as ex:
        raise ex

    finally:
        del ped

@router.post('/conferePagamento')
async def conferePagamento(record: listaDePagamentos):
    ped = pedidoDelivery()

    try:
        await ped.conferePagamento(record)
    except Exception as ex:
        raise ex

    finally:
        del ped

@router.post('/saveOrderZion')
async def saveOrderZion(dados: List[Order]):
    _status = integracaoZion()

    try:
        await _status.integraPedidos(dados)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

@router.post('/impactDatabase')
async def impactDatabase():
    ct = checkTables()
    await ct.impactDatabase()
    del ct

@router.get('/listaAgrupamentoFormaPagto')
async def listaAgrupamentoFormaPagto():
    _agrupamento = agrupamentoFormaPagto()
    result = None

    try:
        result = await _agrupamento.listaAgrupamentoFormaPagto()
    except Exception as ex:
        raise ex

    finally:
        del _agrupamento

    return result

@router.post('/gravaAgrupamentoFormaPagto')
async def gravaAgrupamentoFormaPagto(dados: dadosAgrupamentoFormaPagto):
    _agrupamento = agrupamentoFormaPagto()
    result = None

    try:
        result = await _agrupamento.gravaAgrupamentoFormaPagto(dados)
    except Exception as ex:
        raise ex

    finally:
        del _agrupamento

    return result

@router.post('/excluiAgrupamentoFormaPagto')
async def excluiAgrupamentoFormaPagto(filtro: filtroAgrupamentoFormaPagto):
    _agrupamento = agrupamentoFormaPagto()

    try:
        await _agrupamento.excluiAgrupamentoFormaPagto(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _agrupamento

@router.post('/getAuthenticationKeeta')
def getAuthenticationKeeta():
    _status = integracaoKeeta()
    result = None

    try:
        _status.getAuthentication()
        result = _status.token
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/getPollingKeeta')
def getPollingKeeta(token: accessToken):
    _status = integracaoKeeta()
    result = None

    try:
        _status.getPolling(token)
        result = {}
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.get('/getMerchantIDKeeta')
def getMerchantIDKeeta() -> dict:
    _status = integracaoKeeta()
    result = None

    try:
        result = _status.getMerchantID()
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/registerEndpoint')
async def registerEndpoint(endPoint: EndPoint) -> bool: 
    _status = integracaoKeeta()
    result = False

    try:
        result = await _status.registerEndpoint(endPoint)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/integrarPedidoKeeta')
async def integrarPedidoKeeta(dados: registroPedidoKeeta):
    # Recebe o Order cru da Keeta (o robô já buscou) + prefs do robô, e
    # grava em tb_pedido/tb_item_pedido/tb_pedido_pagamento reusando o
    # parseKeeta existente. Devolve {"NUMERO_PEDIDO": n} ou n=None se o
    # backend não gravou (já existia, ou erro).
    _status = integracaoKeeta()

    result = None

    try:
        numero = await _status.integrarPedido(dados.order, dados.pref)

        result = {"NUMERO_PEDIDO": numero}
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

    return result

@router.post('/integrarPedidoGoomer')
async def integrarPedidoGoomer(dados: registroPedidoGoomer):
    # Recebe o Order cru da Goomer (o robô já buscou) + prefs do robô, e
    # grava em tb_pedido/tb_item_pedido/tb_pedido_pagamento reusando o
    # parseGoomer existente. Devolve {"NUMERO_PEDIDO": n} ou n=None se o
    # backend não gravou (já existia, ou erro).
    _status = integracaoGoomer()

    result = None

    try:
        numero = await _status.integrarPedido(dados.order, dados.pref)

        result = {"NUMERO_PEDIDO": numero}
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

    return result

@router.get('/getCredenciaisCardapioWeb')
async def getCredenciaisCardapioWeb():
    # Consumido pelo robô CardapioWebService, que fala direto com a API do
    # Cardápio Web (polling, detalhe, aceite). O backend só entrega a chave
    # e grava pedido (ver integrarPedidoCardapioWeb); despachar/finalizar/
    # cancelar saem daqui mesmo (CardapioWeb/views/statusCardapioWeb.py).
    _status = empresa()

    try:
        return await _status.getCredenciaisCardapioWeb()
    finally:
        del _status

@router.post('/integrarPedidoCardapioWeb')
async def integrarPedidoCardapioWeb(dados: registroPedidoCardapioWeb):
    # Order cru do Cardápio Web (o robô já buscou) + prefs do robô.
    # Devolve {"NUMERO_PEDIDO": n}; pedido já gravado devolve o número
    # existente.
    _status = integracaoCardapioWeb()

    result = None

    try:
        numero = await _status.integrarPedido(dados.order, dados.pref)

        result = {"NUMERO_PEDIDO": numero}
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

    return result

@router.post('/cancelaPedidoCardapioWeb')
async def cancelaPedidoCardapioWeb(dados: cancelamentoCardapioWeb):
    # Pedido cancelado no Cardápio Web depois de integrado (o robô detecta
    # status `canceled` no polling). Cancela no Zion sem avisar o Cardápio
    # Web de volta. Devolve {ENCONTRADO, NUMERO_PEDIDO, JA_CANCELADO}.
    _status = integracaoCardapioWeb()

    try:
        return await _status.cancelaPedido(dados.ID_PEDIDO_CARDAPIOWEB, dados.MOTIVO)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

# -- 99Food modalidade Food (robô NNFoodService) -------------------------

@router.get('/eventos99Food')
async def listaEventos99Food():
    # Polling da 99 feito pelo backend em nome do robô NNFoodService: o
    # app_secret e o auth_token nunca saem do servidor (as rotas daqui não
    # têm JWT). Devolve [{event_id, event_type, order_id, ...}] cru; o robô
    # grava no outbox e só depois chama /ackEventos99Food.
    try:
        return api99Food.listaEventos()
    except api99Food.erro99Food as ex:
        print(f'99Food: {ex}')
        raise HTTPException(status_code=503, detail=str(ex))
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise HTTPException(status_code=503, detail=str(ex))

@router.post('/ackEventos99Food')
async def ackEventos99Food(dados: eventos99Food):
    try:
        api99Food.ackEventos(dados.EVENTOS)
        return True
    except api99Food.erro99Food as ex:
        print(f'99Food: {ex}')
        raise HTTPException(status_code=503, detail=str(ex))
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise HTTPException(status_code=503, detail=str(ex))

@router.get('/pedido99Food')
async def pedido99Food(ORDER_ID: str):
    # order_info do pedido (detalhe na 99).
    try:
        return api99Food.detalhePedido(ORDER_ID)
    except api99Food.erro99Food as ex:
        print(f'99Food: {ex}')
        raise HTTPException(status_code=503, detail=str(ex))
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise HTTPException(status_code=503, detail=str(ex))

@router.post('/confirmaPedido99Food')
async def confirmaPedido99Food(dados: pedidoId99Food):
    try:
        api99Food.confirmaPedido(dados.ORDER_ID)
        return True
    except api99Food.erro99Food as ex:
        print(f'99Food: {ex}')
        raise HTTPException(status_code=503, detail=str(ex))
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise HTTPException(status_code=503, detail=str(ex))

@router.post('/integrarPedido99Food')
async def integrarPedido99Food(dados: registroPedido99Food):
    # order_info cru da 99 (o robô já buscou e confirmou) + prefs do robô.
    # Devolve {"NUMERO_PEDIDO": n}; pedido já gravado devolve o existente.
    _status = integracaoFood99()

    try:
        numero = await _status.integrarPedido(dados.order, dados.pref)
        return {"NUMERO_PEDIDO": numero}
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

@router.post('/cancelaPedido99Food')
async def cancelaPedido99Food(dados: cancelamento99Food):
    # Pedido cancelado na 99 depois de integrado (evento de cancelamento no
    # polling). Cancela no Zion sem avisar a 99 de volta.
    # Devolve {ENCONTRADO, NUMERO_PEDIDO, JA_CANCELADO}.
    _status = integracaoFood99()

    try:
        return await _status.cancelaPedido(dados.ORDER_ID, dados.MOTIVO)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
        raise ex
    finally:
        del _status

@router.post('/orderNew') # webhook 99 Foods
async def receiveNewOrders99Foods(data: dict):
    _status = integracao99Foods()
    result = None

    try:
        result = await _status.receiveNewOrders99Foods(data)

    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.get('/getNFCe')
async def getNFCe(filtro: filtroNFCe):
    _nfce = nfceDados()

    try:
        return await _nfce.getNFCe(filtro)
    finally:
        del _nfce

@router.get('/getComandaPedido')
async def getComandaPedido(filtro: filtroNumeroPedido):
    _status = filaComanda()

    try:
        return await _status.montaComanda(filtro.NUMERO_PEDIDO)
    finally:
        del _status

@router.get('/listFilaComandaZe')
async def listFilaComandaZe() -> List[comandaParaImprimir]:
    # Consumido pelo botImpressao: pedidos de Zé Delivery, IFood, AnotaAi e
    # 99Food (views/filaComanda.ORIGENS_FILA_BOT) pendentes em tb_fila_comanda, já com pedido/itens/pagamentos completos pra
    # imprimir (o bot não precisa de nenhuma outra chamada por pedido).
    _status = filaComanda()

    result = []

    try:
        result = await _status.listFilaComandaZe()
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/confirmaImpressaoFilaComanda')
async def confirmaImpressaoFilaComanda(dados: confirmaImpressaoComanda) -> bool:
    _status = filaComanda()

    result = False

    try:
        result = await _status.confirmaImpressao(dados.NUMERO_COMANDA)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.post('/saveOrder')
async def saveOrder(record: OrderZion):
    _cliente = pedidoDelivery()

    try:
        return _cliente.saveOrderDelivery(record)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.get('/buscaPrecoGrade')
async def buscaPrecoGrade(filtro: getProduto):
    ped = produto()

    retorno = 0

    try:
        retorno = await ped.getPrecoAtacado(filtro)

        if not isinstance(retorno, float):
            retorno = 0.00

    except Exception as ex:
        raise ex

    finally:
        del ped

    return retorno

@router.get("/listaCliente")
async def listaCliente(filtro: filtroCliente):
    _cliente = Cliente()

    result = None

    try:
        result = await _cliente.listaCliente(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.post("/gravaDadosCliente")
async def gravaDadosCliente(dados: editCliente):
    _cliente = Cliente()

    try:
        await _cliente.gravaDadosCliente(dados)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

@router.get("/editCliente1")
async def editCliente1(filtro: filtroCliente):
    _cliente = Cliente()

    result = None

    try:
        result = await _cliente.editCliente(filtro)
    except Exception as ex:
        raise ex

    finally:
        del _cliente

    return result

@router.get('/getAuthenticationDeliveryDireto')
async def getAuthenticationDeliveryDireto():
    _status = integracaoDeliveryDireto()

    result = None

    try:
        result = await _status.getAuthentication()
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.get('/listaUltimosPedidosDeliveryDireto')
async def listaUltimosPedidosDeliveryDireto(offset: int = 0, limit: int = 5) -> CustomerOrdersDTO:
    _status = integracaoDeliveryDireto()

    result = None

    try:
        await _status.getAuthentication()
        result = await _status.listaUltimosPedidos(offset, limit)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result

@router.get('/buscaDetalhePedidoDeliveryDireto')
async def buscaDetalhePedidoDeliveryDireto(order_id: int) -> OrderDTO:
    _status = integracaoDeliveryDireto()

    result = None

    try:
        await _status.getAuthentication()
        result = await _status.buscaDetalhePedido(order_id)
    except Exception as ex:
        print(ex.args, traceback.format_exc())
    finally:
        del _status

    return result
