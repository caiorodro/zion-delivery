import json
import time

from Impressao.eventos import eventos
from Impressao.log.logger import getLogger

log = getLogger('handleImpressao')

# Intervalo entre cada verificação da fila.
INTERVALO_POLLING_SEG = 15


class handleImpressao:
    """Robô de impressão do Zé Delivery. Só fala com o backend Zion (sem
    API externa nenhuma envolvida) -- busca a fila de comanda pendente
    (GET listFilaComandaZe), imprime cada pedido e confirma (POST
    confirmaImpressaoFilaComanda) pra tirar da fila."""

    def __init__(self):
        self.loja = ''

        try:
            with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
                self.loja = json.loads(fi.read()).get('NOME_LOJA', '')
        except FileNotFoundError:
            pass

        self.backend = eventos()

    def message(self, _text: str):
        log.info(_text)

    # -- ciclo (chamado a cada tick pelo service.py) ---------------

    def keepPrintingZe(self):
        # roboThread (service.py) tickka a cada 1s -- sem esse sleep aqui,
        # martelaria o backend nesse ritmo. Não tem "por empresa" nesse
        # bot (a fila já é global), então o intervalo fica aqui no fim do
        # ciclo, igual o INTERVALO_POLLING_SEG do IFoodService/KeetaService.
        try:
            pendentes = self.backend.listar_pendentes()

            if not pendentes:
                self.message('fila: sem pedidos pendentes')
                return

            self.message(f'fila: {len(pendentes)} pedido(s) pendente(s)')

            for comanda in pendentes:
                numeroPedido = comanda.get('NUMERO_PEDIDO')

                try:
                    self._imprime_pedido(comanda)
                except Exception as ex:
                    log.error(f'falha ao imprimir pedido {numeroPedido}: {ex}')
                    continue

                if self.backend.confirmar_impressao(numeroPedido):
                    self.message(f'pedido {numeroPedido} impresso e confirmado')
                else:
                    # Impresso mas não confirmou no backend -- fica na fila e
                    # imprime de novo no próximo ciclo (mesma cautela do
                    # IFoodService: melhor reimprimir do que perder o pedido).
                    log.error(f'pedido {numeroPedido} impresso, mas confirmaImpressaoFilaComanda falhou')
        finally:
            time.sleep(INTERVALO_POLLING_SEG)

    def _imprime_pedido(self, comanda: dict):
        """Import tardio pra não exigir win32/impressora em quem só roda o
        robô sem imprimir; falha de impressão nunca derruba o ciclo."""
        from Impressao.printComanda import printComanda

        printComanda(comanda, loja=self.loja)
