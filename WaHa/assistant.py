import asyncio
from typing import List

from waha.events.on_message import OnMessageEvent
from waha.pipeline.manager import StateManager
from waha.pipeline.state import State

from api.server import zionAPI
from base import base
from models.filtroDescricaoProduto import filtroDescricaoProduto

from models.enumItemWhatsApp import enumItemWhatsApp
from models.itemWhatsApp import itemWhatsApp

on_message = OnMessageEvent()

class pesquisaProdutosState(State):
    message = """
Escolha uma opção:
1 - Coca
2 - Pepsi
3 - Voltar
"""

    def __init__(self, chat_id: str):
        self.chat_id = chat_id

    async def handle_message(self, message: str, chat_id: str) -> State | None:
        match message:
            case "1":
                await self.send_message("Coca Adicionada")
                return self

            case "2":
                await self.send_message("Pepsi Adicionada")
                return self

            case "3":
                return MenuState(chat_id)

            case _:
                await self.send_message("Opção inválida")

class MenuState(State):
    message = '''
Olá!

Vou tentar iniciar o seu atendimento, tudo bem?

Digite os itens que deseja entre virgulas (,). *Por Exemplo*: 

Pepsi 2L, Bohemia 300, Red bull Tropical 250

ou escreva:

*falar com alguem*

'''

    def __init__(self, chat_id: str | None = None):
        self.api = zionAPI()

        if chat_id:
            self.chat_id = chat_id

    async def handle_message(self, message: str, chat_id: str) -> State | None:

        if '\n' in message or ',' in message:
            await self.send_message("Pesquisando nosso estoque...")
            
            dados = await self.pesquisaProdutos(message)

            if len(dados) == 0:
                return f'Não encontramos nenhum item com a descrição informada [{message}]. Reveja a sua digitação'

            return await self.prepara_Resposta_de_Produtos(dados)
            
        if 'falar' in message.lower():
            await self.send_message("Só um min. Vamos chamar alguém pra te atender!")

    async def pesquisaProdutos(self, message: str) -> List[itemWhatsApp]:
        result = self.api.makeRequest(
            'get',
            f'{self.url}search_items_for_whatsapp',
            filtroDescricaoProduto(
                DESCRICAO=message
            ).__dict__
        )

        if result is None:
            return None

        listResult = []

        if result.status_code == 200:
            list1 = result.json()

            listResult = [itemWhatsApp(**item) for item in list1]

        elif result.status_code not in [200]:
            return None

        return listResult

    async def prepara_Resposta_de_Produtos(self, dados: List[itemWhatsApp]) -> str:
        texto = '''Encontramos esses itens de acordo com a sua pesquisa.

Digite o ID de cada item
'''

        items = [
            f'{str(i+1)} | {item.DESCRICAO_PRODUTO} | {base.currency(item.PRECO_BALCAO)}' 
                 for i, item in enumerate(dados)
        ]

        enumItems = [
            enumItemWhatsApp(
                ID=i+1,
                ID_PRODUTO=item.ID_PRODUTO,
                DESCRICAO_PRODUTO=item.DESCRICAO_PRODUTO,
                PRECO_BALCAO=item.PRECO_BALCAO
            )
            for i, item in enumerate(dados)
            ]

        texto += '\n'.join(items)

        texto += '''

Para escolher um ou mais itens de nossa sugestão, siga esse *exemplo*:
'''

        item1 = enumItems[0]

        texto += f'{item1.ID}, 10 <Enter>'

        texto += f'Ou seja, o ID *{item1.ID}* representa o item *{item1.DESCRICAO_PRODUTO}*\n'

        texto += f'e após a vírgula *, 10* representa a quantidade que você quer pedir pra esse item, blz?\n'


state_manager = StateManager(
    initial_state=MenuState(chat_id="123"),
    wait_response=120
)

on_message.add_listeners(state_manager)

async def start_websocket_listener():
    await on_message.start()

    while True:
        await asyncio.sleep(1)

asyncio.run(start_websocket_listener())
