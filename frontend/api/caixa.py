import json
import os
from typing import List

from base.server import zionAPI

from models.aberturaCaixa import aberturaCaixa
from models.comboCliente import comboCliente
from models.comboEndereco import comboEndereco
from models.comboProduto import comboProduto
from models.comboTransporte import comboTransporte
from models.itemPedido import itemPedidoCaixa
from models.filtroCAIXA import filtroCAIXA
from models.filtroFormasPagtoCaixa import filtroFormasPagtoCaixa
from models.filtroCodigoProduto import filtroCodigoProduto
from models.filtroDescricaoProduto import filtroDescricaoProduto
from models.filtroListaProduto import filtroListaProduto
from models.filtroNumeroPedido import filtroNumeroPedido
from models.filtroReforco import filtroReforco
from models.filtroSangria import filtroSangria

from models.itemsNFe import itemsNFe
from models.itemTributo import itemTributo

from models.listaDeCaixa import listaDeCaixa
from models.listaDeEmpresa import listaDeEmpresa
from models.listaDeUsuario import listaDeUsuario
from models.listaFormaPagto import listaFormaPagto
from models.listaProduto import listaProduto
from models.listaDeTributo import listaDeTributo
from models.listaReforco import listaReforco
from models.listaSangria import listaSangria
from models.reforco import reforco
from models.sangria import sangria
from models.statusDePedido import statusDePedido
from models.tributoCompleto import tributoCompleto

class caixa:
    def __init__(self):
        self.util = zionAPI()
        self.url = self.util.url

    def listaAtendimento(self, NUMERO_PEDIDO: int) -> List[itemPedidoCaixa]:
       
        result = self.util.makeRequest(
            'get',
            f'{self.url}listaAtendimento',
            { "NUMERO_PEDIDO": NUMERO_PEDIDO }
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            list1 = (result.json() or [{}])[0].get('message') or []

            list2 = [json.loads(item) for item in list1]

            listResult = [itemPedidoCaixa(**item) for item in list2]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    def buscaProdutoPorCodigo(self, filtro: filtroCodigoProduto) -> List[itemPedidoCaixa]:
        result = self.util.makeRequest(
            'get',
            f'{self.url}buscaProdutoPorCodigo',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            list1 = (result.json() or [{}])[0].get('message') or []

            list2 = [json.loads(item) for item in list1]

            listResult = [itemPedidoCaixa(**item) for item in list2]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    def buscaProdutosSimilares(self, filtro: filtroDescricaoProduto) -> List[listaProduto]:
        result = self.util.makeRequest(
            'get',
            f'{self.url}buscaProdutosSimilares',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            list1 = (result.json() or [{}])[0].get('message')

            list2 = json.loads(list1) if list1 else []

            listResult = [listaProduto(**json.loads(item)) for item in list2]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    def listFormaPagto(self, filtro: filtroListaProduto) -> List[listaFormaPagto]:
        result = self.util.makeRequest(
            'get',
            f'{self.url}listFormaPagto',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            # listFormaPagto tinha (e continua tendo) um consumidor real
            # -- historicoPedido.listaFormaPagto() em views/delivery.py,
            # que alimenta a combo da aba Pagamentos. Na varredura
            # anterior eu troquei esse parsing pra "flat" achando que
            # esse método era código morto (mesmo raciocínio usado pra
            # listCaixa/listUsuario/verificaCaixaAberto/gravaAberturaCaixa,
            # que ESSES sim eram mortos) -- só que esse não era, e isso
            # quebrou a combo de pagamentos. Volta ao formato real:
            # result.json()[0]['message'].
            list1 = (result.json() or [{}])[0].get('message') or []

            listResult = [listaFormaPagto(**item) for item in list1]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    # -------------------------------------------------------------------
    # Cache local (json_temp/) de arquivos de apoio -- produtos e formas
    # de pagamento. Não substitui a chamada ao vivo (o app continua
    # buscando do backend normalmente); é só um retrato do último
    # resultado bem-sucedido, gravado de passagem, pra dar pra montar um
    # pedido novo mesmo se o backend estiver fora do ar no momento
    # (views/delivery.py.get_Lista_de_Produtos/listaFormaPagto caem aqui
    # só quando a chamada ao vivo falha por conexão).
    # -------------------------------------------------------------------

    def updateJsonComboProdutos(self, produtos: List[comboProduto]):
        directory = 'json_temp'
        file = f'{directory}/produtos_combo.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in produtos]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getComboProdutosFromJson(self) -> List[comboProduto]:
        file = 'json_temp/produtos_combo.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        return [comboProduto(**item) for item in json.loads(data)]

    def updateJsonFormaPagto(self, formas: List[listaFormaPagto]):
        directory = 'json_temp'
        file = f'{directory}/formaPagto.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in formas]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getFormaPagtoFromJson(self) -> List[listaFormaPagto]:
        file = 'json_temp/formaPagto.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        return [listaFormaPagto(**item) for item in json.loads(data)]

    def getTodosClientes(self) -> List[comboCliente]:
        # Base inteira (sem LIMIT, diferente de buscaCliente) -- usada só
        # pelo botão "Atualizar dados locais" pra semear o cache offline.
        result = self.util.makeRequest("get", f"{self.url}getTodosClientes", None)

        if result is None:
            raise Exception(f"Erro interno. Verifique se o servidor {self.url} está funcionando")

        if result.status_code != 200:
            raise Exception(f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}")

        listResult = [comboCliente(**item) for item in (result.json() or [])]

        self.updateJsonClientes(listResult)

        return listResult

    def updateJsonClientes(self, clientes: List[comboCliente]):
        directory = 'json_temp'
        file = f'{directory}/clientes.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in clientes]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getClientesFromJson(self, filtro: str) -> List[comboCliente]:
        file = 'json_temp/clientes.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        lista = [comboCliente(**item) for item in json.loads(data)]

        termo = filtro.strip().lower()

        if len(termo) == 0:
            return lista

        return [
            item for item in lista
            if termo in item.NOME_CLIENTE.lower()
            or termo in (item.CPF or '').lower()
            or termo in (item.TELEFONE_CLIENTE or '').lower()
        ]

    def getTodosEnderecos(self) -> List[comboEndereco]:
        # Base inteira (sem LIMIT, diferente de buscaEndereco) -- usada só
        # pelo botão "Atualizar dados locais" pra semear o cache offline.
        result = self.util.makeRequest("get", f"{self.url}getTodosEnderecos", None)

        if result is None:
            raise Exception(f"Erro interno. Verifique se o servidor {self.url} está funcionando")

        if result.status_code != 200:
            raise Exception(f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}")

        listResult = [comboEndereco(**item) for item in (result.json() or [])]

        self.updateJsonEnderecos(listResult)

        return listResult

    def updateJsonEnderecos(self, enderecos: List[comboEndereco]):
        directory = 'json_temp'
        file = f'{directory}/enderecos.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in enderecos]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getEnderecosFromJson(self, idCliente: int, filtro: str) -> List[comboEndereco]:
        file = 'json_temp/enderecos.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        lista = [comboEndereco(**item) for item in json.loads(data)]

        termo = filtro.strip().lower()

        return [
            item for item in lista
            if item.ID_CLIENTE == idCliente
            and (
                len(termo) == 0
                or termo in item.ENDERECO.lower()
                or termo in (item.NUMERO_ENDERECO or '').lower()
            )
        ]

    def updateJsonOrigens(self, origens: List[str]):
        directory = 'json_temp'
        file = f'{directory}/origens.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(origens))

    def getOrigensFromJson(self) -> List[str]:
        file = 'json_temp/origens.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            return json.loads(f.read())

    def updateJsonStatusPedido(self, statuses: List[statusDePedido]):
        directory = 'json_temp'
        file = f'{directory}/statusPedido.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in statuses]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getStatusPedidoFromJson(self) -> List[statusDePedido]:
        file = 'json_temp/statusPedido.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        return [statusDePedido(**item) for item in json.loads(data)]

    def updateJsonEmpresas(self, empresas: List[listaDeEmpresa]):
        directory = 'json_temp'
        file = f'{directory}/empresas.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in empresas]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getEmpresasFromJson(self) -> List[listaDeEmpresa]:
        file = 'json_temp/empresas.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        return [listaDeEmpresa(**item) for item in json.loads(data)]

    def updateJsonTransportes(self, transportes: List[comboTransporte]):
        directory = 'json_temp'
        file = f'{directory}/transportes.json'

        if not os.path.exists(directory):
            os.makedirs(directory)

        lista = [item.__dict__ for item in transportes]

        with open(file, 'w', encoding='utf-8') as f:
            f.write(json.dumps(lista))

    def getTransportesFromJson(self, filtro: str) -> List[comboTransporte]:
        file = 'json_temp/transportes.json'

        if not os.path.exists(file):
            return []

        with open(file, 'r', encoding='utf-8') as f:
            data = f.read()

        lista = [comboTransporte(**item) for item in json.loads(data)]

        termo = filtro.strip().lower()

        if len(termo) == 0:
            return lista

        return [item for item in lista if termo in item.NOME_TRANSPORTE.lower()]

    async def listCaixa(self) -> List[listaDeCaixa]:
        # Antes chamava o endpoint "listCaixa" com parsing
        # result.json()[0]['message'] -- mas esse método nunca era
        # chamado por ninguém (views/caixa.py tinha sua própria cópia
        # duplicada, chamando "listCaixaAbertos" com parsing flat, que é
        # a versão de fato usada em produção). Alinhado a ela.
        result = self.util.makeRequest(
            'get',
            f'{self.url}listCaixaAbertos',
            None
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            list1 = result.json()

            listResult = [listaDeCaixa(**item) for item in (list1 or [])]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    async def gravaAberturaCaixa(self, dados: aberturaCaixa) -> int:
        result = self.util.makeRequest(
            'post',
            f'{self.url}gravaAberturaCaixa',
            dados.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        retorno = -1

        if result.status_code == 200:
            retorno = int(result.text)

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return retorno
    
    def getCaixa(self, ID_CAIXA: int) -> listaDeCaixa:
        result = self.util.makeRequest(
            'get',
            f'{self.url}getCaixa',
            filtroCAIXA(
                ID_CAIXA = ID_CAIXA
            ).__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        retorno = -1

        if result.status_code == 200:
            rec = result.text

            retorno = listaDeCaixa(**json.loads(rec))

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return retorno
    
    def listUsuario(self) -> List[listaDeUsuario]:
        # Antes desempacotava result.json()[0]['message'] + json.loads
        # por item -- mas esse método nunca era chamado por ninguém
        # (views/caixa.py tinha sua própria cópia duplicada, com parsing
        # flat, que é a versão de fato usada em produção). Alinhado a ela.
        result = self.util.makeRequest(
            'get',
            f'{self.url}listUsuario',
            None
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:

            list1 = result.json()

            listResult = [listaDeUsuario(**item) for item in (list1 or [])]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult
    
    def saveOrder(self, order: dict) -> bool:
        result = self.util.makeRequest(
            'post',
            f'{self.url}saveOrder',
            order
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        if result.status_code == 200:
           return True 

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

    async def verificaCaixaAberto(self, filtro: filtroFormasPagtoCaixa) -> bool:
        result = self.util.makeRequest(
            'get',
            f'{self.url}verificaCaixaAberto',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        retorno = False

        if result.status_code == 200:
            rec = result.text

            retorno = rec == 'true'

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return retorno

    async def listTributo(self) -> List[listaDeTributo]:
        result = self.util.makeRequest("get", f"{self.url}listTributo", None)

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.url} está funcionando"
            )

        listResult = []

        if result.status_code == 200:
            list1 = result.json()

            listResult = [listaDeTributo(**item) for item in (list1 or [])]

        elif result.status_code not in [200]:
            raise Exception(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        return listResult

    def getTributosCompletos(self) -> List[tributoCompleto]:
        # NCM/CFOP/CST/alíquotas completos, sem filtro por pedido -- usado
        # pelo Zeus/nfceZeus.py pra montar a NFC-e. Esse frontend não
        # trabalha com cache local em json_temp (diferente do
        # Zion_PDV_Nativo) -- sempre busca do backend na hora, sem
        # gravar/ler arquivo em disco.
        result = self.util.makeRequest(
            "get",
            f"{self.url}listTributoCompleto",
            None
        )

        if result is None:
            raise Exception(f"Erro interno. Verifique se o servidor {self.url} está funcionando")

        if result.status_code != 200:
            raise Exception(f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}")

        return [tributoCompleto(**item) for item in (result.json() or [])]

    async def listItensParaNFe(self, filtro: filtroNumeroPedido) -> List[itemsNFe]:
        result = self.util.makeRequest(
            "get", 
            f"{self.url}listItensParaNFe", 
            filtro.__dict__
        )

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.url} está funcionando"
            )

        listResult = []

        if result.status_code == 200:
            list1 = result.json()

            listResult = [itemsNFe(**item) for item in (list1 or [])]

        elif result.status_code not in [200]:
            raise Exception(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )

        return listResult
    
    async def listaSangria(self, filtro: filtroSangria) -> List[listaSangria]:
        result = self.util.makeRequest(
            'get',
            f'{self.url}listaSangria',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:
            listResult = [listaSangria(**item) for item in (result.json() or [])]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    def gravaSangria(self, dados: sangria):
        result = self.util.makeRequest(
            'post',
            f'{self.url}gravaSangria',
            dados.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        if result.status_code not in [200]:
            raise Exception(result.text)

    async def listaReforco(self, filtro: filtroReforco) -> List[listaReforco]:
        result = self.util.makeRequest(
            'get',
            f'{self.url}listaReforco',
            filtro.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        listResult = []

        if result.status_code == 200:
            listResult = [listaReforco(**item) for item in (result.json() or [])]

        elif result.status_code not in [200]:
            raise Exception(f'Erro interno. Entre em contato com o suporte da Zion\n{result.text}')

        return listResult

    def gravaReforco(self, dados: reforco):
        result = self.util.makeRequest(
            'post',
            f'{self.url}gravaReforco',
            dados.__dict__
        )

        if result is None:
            raise Exception(f'Erro interno. Verifique se o servidor {self.url} está funcionando')

        if result.status_code not in [200]:
            raise Exception(result.text)

    async def setTributoItemPedido(self, item: itemTributo):
        result = self.util.makeRequest(
            "post", 
            f"{self.url}setTributoItemPedido", 
            item.__dict__
        )

        if result is None:
            raise Exception(
                f"Erro interno. Verifique se o servidor {self.url} está funcionando"
            )

        if result.status_code == 200:
            pass

        elif result.status_code not in [200]:
            raise Exception(
                f"Erro interno. Entre em contato com o suporte da Zion\n{result.text}"
            )
