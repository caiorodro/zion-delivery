import asyncio
from datetime import datetime, timedelta

from DeliveryDireto.models.authResponse import OAuthClientCredentialsGrant
from DeliveryDireto.models.order import OrderDTO
from DeliveryDireto.views.integracao import integracao

from log.logger import Logger

POLLING_INTERVAL_SECONDS = 20

def log(message: str):
    print(f"[{datetime.now().strftime('%d/%m/%Y %H:%M:%S')}] {message}", flush=True)

class BotDeliveryDireto:

    def __init__(self):
        self.api = integracao()
        self.tokenExpiraEm = datetime.min

    async def garanteAutenticacao(self):
        if datetime.now() < self.tokenExpiraEm:
            return

        result = await self.api.getAuthentication()

        if not isinstance(result, OAuthClientCredentialsGrant):
            raise RuntimeError(f'Falha ao autenticar na Delivery Direto: {result}')

        # Renova um pouco antes do vencimento real, evitando usar um token expirado por instantes.
        self.tokenExpiraEm = datetime.now() + timedelta(seconds=result.expires_in - 30)

        log('Autenticado na Delivery Direto com sucesso.')

    async def processaCiclo(self):
        await self.garanteAutenticacao()

        pedidos = await self.api.listaUltimosPedidos()

        if len(pedidos.orders) == 0:
            log('Nenhum pedido encontrado.')
            return

        log(f'{len(pedidos.orders)} pedido(s) encontrado(s).')

        for resumo in pedidos.orders:
            try:
                detalhe = await self.api.buscaDetalhePedido(resumo.id)

                await self.processaPedido(detalhe)
            except Exception as ex:
                log(f'Erro ao processar o pedido #{resumo.id}: {ex}')
                Logger(f'Erro ao processar o pedido #{resumo.id} da Delivery Direto', ex).write()

    async def processaPedido(self, pedido: OrderDTO):
        numeroPedido = await self.api.parseOrderDeliveryDireto(pedido)

        log(
            f'Pedido #{pedido.id} gravado como NUMERO_PEDIDO={numeroPedido} | status={pedido.status} | '
            f'total={pedido.values.total.value / 100:.2f} {pedido.values.total.currency} | '
            f'itens={len(pedido.items)}'
        )

    async def executar(self):
        log('Bot Delivery Direto iniciado.')

        while True:
            try:
                await self.processaCiclo()
            except Exception as ex:
                log(f'Erro no ciclo de consulta: {ex}')
                Logger('Erro no bot Delivery Direto', ex).write()

            await asyncio.sleep(POLLING_INTERVAL_SECONDS)

if __name__ == '__main__':
    asyncio.run(BotDeliveryDireto().executar())
