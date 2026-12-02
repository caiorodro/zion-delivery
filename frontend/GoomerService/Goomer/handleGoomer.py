import json
import time
from typing import Optional

from Goomer.eventos import eventos
from Goomer.goomerAPI import goomerAPI
from Goomer.outbox import outbox
from Goomer.log.logger import getLogger

from Goomer.models.base import from_dict
from Goomer.models.prefs import prefs
from Goomer.models.credenciaisGoomer import credenciaisGoomer
from Goomer.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('handleGoomer')

# Intervalo entre o polling de cada empresa (mesmo valor do IFoodService/
# KeetaService).
INTERVALO_POLLING_SEG = 30


class handleGoomer:
    """Robô da integração Goomer. Single-thread, polling sequencial por
    empresa, HTTP bloqueante (requests) -- mesmo desenho do
    IFoodService/handleIFood.py e do KeetaService/handleKeeta.py.

    Porta OperacaoGoomer.cs (sistema antigo, C:\\Projetos\\ZionPDVLocal),
    que era acionado por uma tela (zion.html) com um humano clicando
    aceitar/recusar em cada pedido novo. Esse robô é headless -- sem UI,
    então o aceite é automático (prefs.ACEITE_AUTOMATICO_GOOMER)."""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.goomer = goomerAPI()    # API da Goomer (auth/list/detail/accept/deny)
        self.backend = eventos()     # backend :2002 (credenciais + gravação)
        self.outbox = outbox()       # fila durável de pedidos p/ gravar

        # service.py checa len(self._robo.empresasGoomer) -- manter o nome.
        self.empresasGoomer: list[credenciaisGoomer] = []

        # ID_EMPRESA -> OauthTokenResponse (a Goomer não devolve TTL --
        # só descarta e reautentica quando uma chamada volta 401).
        self.tokens: dict[int, OauthTokenResponse] = {}

    def message(self, _text: str):
        log.info(_text)

    # -- bootstrap ---------------------------------------------------

    def bootstrap(self):
        self.empresasGoomer = self.backend.get_credenciais_goomer()

        if not self.empresasGoomer:
            self.message('Nenhuma empresa com credenciais Goomer configuradas')
            return

        for cred in self.empresasGoomer:
            self._garante_token(cred)

    # -- ciclo (chamado a cada tick pelo service.py) ---------------

    def keepEventsGoomer(self):
        """Uma passada de polling sobre todas as empresas. Faz o bootstrap
        sozinho no 1º ciclo. Falha de uma empresa é logada e não
        interrompe as demais."""
        if not self.empresasGoomer:
            self.bootstrap()

            if not self.empresasGoomer:
                return

        for cred in self.empresasGoomer:
            try:
                self._ciclo_empresa(cred)
            except Exception as ex:
                log.error(f'[{cred.NOME_FANTASIA}] falha no ciclo: {ex}')

            time.sleep(INTERVALO_POLLING_SEG)

    def _ciclo_empresa(self, cred: credenciaisGoomer):
        token = self._garante_token(cred)

        if token is None:
            self.message(f'[{cred.NOME_FANTASIA}] sem token válido, pulando')
            return

        novosIds = self.goomer.list_new_orders(token)

        if novosIds is None:
            # Token rejeitado (401) -- descarta o cache e reautentica no
            # próximo ciclo dessa empresa.
            self.tokens.pop(cred.ID_EMPRESA, None)
            return

        if not novosIds:
            self.message(f'[{cred.NOME_FANTASIA}] polling: sem eventos novos')
        else:
            self.message(f'[{cred.NOME_FANTASIA}] polling: {len(novosIds)} pedido(s) novo(s)')

        for orderId in novosIds:
            if self.outbox.is_known(orderId):
                continue

            order = self.goomer.get_order_detail(orderId, token)

            if order is None:
                continue

            if not self.outbox.enqueue(order):
                continue

            # Imprime na hora, antes de gravar no banco (mesmo fluxo do
            # IFoodService) -- enqueue só devolve True na 1ª vez que o
            # pedido aparece, então não reimprime em ciclos seguintes.
            if self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_GOOMER:
                self._imprime_pedido(order, cred.NOME_FANTASIA)

            if self.prefs.ACEITE_AUTOMATICO_GOOMER:
                if self.goomer.accept_order(orderId, token):
                    self.message(f'[{cred.NOME_FANTASIA}] pedido {orderId} aceito')
                else:
                    log.error(f'[{cred.NOME_FANTASIA}] falha ao aceitar pedido {orderId}')

        # Drena o outbox (grava no banco pelo backend).
        self._drena_outbox()

    def _imprime_pedido(self, order: dict, loja: str):
        """Dispara a impressão do cupom do pedido novo. Import tardio pra
        não exigir win32/impressora em quem só roda o robô sem imprimir;
        falha de impressão nunca derruba o processamento do pedido."""
        numero = order.get('orderNumber') or order.get('id')

        try:
            from Goomer.printGoomer import printGoomer

            printGoomer(order, loja=loja)
            self.message(f'[{loja}] impressão do pedido {numero} enviada')
        except Exception as ex:
            log.error(f'[{loja}] falha ao imprimir pedido {numero}: {ex}')

    def _drena_outbox(self):
        for order in self.outbox.pending():
            order_id = order.get('id')

            numero = self.backend.integrar_pedido(order, self.prefs)

            if numero is not None:
                self.message(f'pedido {order_id} gravado como NUMERO_PEDIDO {numero}')
                self.outbox.mark_done(order_id)
            # numero None: backend fora do ar / já existia -> fica no outbox

    # -- token ---------------------------------------------------

    def _garante_token(self, cred: credenciaisGoomer) -> Optional[OauthTokenResponse]:
        token = self.tokens.get(cred.ID_EMPRESA)

        if token is not None:
            return token

        token = self.goomer.oauth_token(cred)

        if token is None:
            return None

        self.tokens[cred.ID_EMPRESA] = token
        self.message(f'[{cred.NOME_FANTASIA}] token Goomer emitido')
        return token
