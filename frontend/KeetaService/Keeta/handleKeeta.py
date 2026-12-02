from datetime import datetime
import json
import time
from typing import Optional

from Keeta.eventos import eventos
from Keeta.keetaAPI import keetaAPI
from Keeta.outbox import outbox
from Keeta.log.logger import getLogger

from Keeta.models.base import from_dict
from Keeta.models.prefs import prefs
from Keeta.models.credenciaisKeeta import credenciaisKeeta
from Keeta.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('handleKeeta')

# Intervalo entre o polling de cada empresa.
INTERVALO_POLLING_SEG = 30

# A Keeta devolve expires_in (segundos) no token; renova ao passar dessa
# fração da validade, com folga.
FATOR_RENOVACAO_TOKEN = 0.8
VALIDADE_TOKEN_PADRAO_SEG = 10800


class handleKeeta:
    """Robô da integração Keeta. Single-thread, polling sequencial por
    empresa, HTTP bloqueante (requests) -- mesmo desenho do
    IFoodService/IFood/handleIFood.py. Só cuida de pedido NOVO (evento
    CREATED): detecta, busca, imprime e manda pro backend gravar."""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.keeta = keetaAPI()      # opendelivery da Keeta (token/polling/ACK/order)
        self.backend = eventos()     # backend :2002 (credenciais + gravação)
        self.outbox = outbox()       # fila durável de pedidos p/ gravar

        # service.py checa len(self._robo.empresasKeeta) -- manter o nome.
        self.empresasKeeta: list[credenciaisKeeta] = []

        # ID_EMPRESA -> (OauthTokenResponse, datetime da emissão)
        self.tokens: dict[int, tuple[OauthTokenResponse, datetime]] = {}

    def message(self, _text: str):
        log.info(_text)

    # -- bootstrap ---------------------------------------------------

    def bootstrap(self):
        self.empresasKeeta = self.backend.get_credenciais_keeta()

        if not self.empresasKeeta:
            self.message('Nenhuma empresa com credenciais Keeta configuradas')
            return

        for cred in self.empresasKeeta:
            self._garante_token(cred)

    # -- ciclo (chamado a cada tick pelo service.py) ---------------

    def keepEventsKeeta(self):
        """Uma passada de polling sobre todas as empresas. Faz o bootstrap
        sozinho no 1º ciclo. Falha de uma empresa é logada e não
        interrompe as demais."""
        if not self.empresasKeeta:
            self.bootstrap()

            if not self.empresasKeeta:
                return

        for cred in self.empresasKeeta:
            try:
                self._ciclo_empresa(cred)
            except Exception as ex:
                log.error(f'[{cred.NOME_FANTASIA}] falha no ciclo: {ex}')

            time.sleep(INTERVALO_POLLING_SEG)

    def _ciclo_empresa(self, cred: credenciaisKeeta):
        token = self._garante_token(cred)

        if token is None:
            self.message(f'[{cred.NOME_FANTASIA}] sem token válido, pulando')
            return

        eventos_keeta = self.keeta.polling_events(cred, token)

        # Heartbeat: mostra que o polling rodou mesmo quando não veio nada.
        if not eventos_keeta:
            self.message(f'[{cred.NOME_FANTASIA}] polling: sem eventos novos')
        else:
            self.message(f'[{cred.NOME_FANTASIA}] polling: {len(eventos_keeta)} evento(s)')

        # Pedido novo = todo evento retornado (só pedimos eventType=CREATED
        # em polling_events) de um pedido que ainda não passou por aqui.
        novos = {
            e['orderId'] for e in eventos_keeta
            if e.get('orderId') and not self.outbox.is_known(e['orderId'])
        }

        for order_id in novos:
            order = self.keeta.get_order(order_id, cred, token)
            if order is None:
                continue

            if self.outbox.enqueue(order) and self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_KEETA:
                self._imprime_pedido(order, cred.NOME_FANTASIA)

        # ACK de todos os eventos retornados -- a Keeta só reenvia eventos
        # não ackeados, então isso precisa acontecer mesmo se algum
        # order_id específico falhou ao buscar (mesmo comportamento do
        # IFoodService: perda rara nesse caso, aceito pela mesma razão).
        if eventos_keeta:
            self.keeta.acknowledge(eventos_keeta, cred, token)
            self.message(f'[{cred.NOME_FANTASIA}] ACK de {len(eventos_keeta)} evento(s) enviado')

        # Drena o outbox (grava no banco pelo backend).
        self._drena_outbox()

    def _imprime_pedido(self, order: dict, loja: str):
        """Dispara a impressão do cupom do pedido novo. Import tardio pra
        não exigir win32/impressora em quem só roda o robô sem imprimir;
        falha de impressão nunca derruba o processamento do pedido."""
        numero = order.get('displayId') or order.get('id')

        try:
            from Keeta.printKeeta import printKeeta

            printKeeta(order, loja=loja)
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
            # numero None: backend fora do ar / endpoint ainda não existe /
            # já existia -> fica no outbox

    # -- token ---------------------------------------------------

    def _garante_token(self, cred: credenciaisKeeta) -> Optional[OauthTokenResponse]:
        rec = self.tokens.get(cred.ID_EMPRESA)

        if rec is not None and not self._token_expirado(cred.ID_EMPRESA):
            return rec[0]

        token = self.keeta.oauth_token(cred)

        if token is None:
            return rec[0] if rec is not None else None

        self.tokens[cred.ID_EMPRESA] = (token, datetime.now())
        self.message(
            f'[{cred.NOME_FANTASIA}] token Keeta emitido (validade {token.expires_in}s)'
        )
        return token

    def _token_expirado(self, id_empresa: int) -> bool:
        rec = self.tokens.get(id_empresa)

        if rec is None:
            return True

        token, emitido_em = rec
        validade = token.expires_in or VALIDADE_TOKEN_PADRAO_SEG
        decorrido = (datetime.now() - emitido_em).total_seconds()

        return decorrido >= validade * FATOR_RENOVACAO_TOKEN
