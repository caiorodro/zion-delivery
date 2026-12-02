from datetime import datetime
import json
import time
from typing import Optional

from IFood.eventos import eventos
from IFood.ifoodAPI import ifoodAPI
from IFood.outbox import outbox
from IFood.log.logger import getLogger

from IFood.models.base import from_dict
from IFood.models.prefs import prefs
from IFood.models.credenciaisIFood import credenciaisIFood
from IFood.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('handleIFood')

# Intervalo entre o polling de cada empresa (mantido do fluxo anterior).
INTERVALO_POLLING_SEG = 30

# O iFood devolve expiresIn (segundos) no token; renova ao passar dessa
# fração da validade, com folga.
FATOR_RENOVACAO_TOKEN = 0.8
VALIDADE_TOKEN_PADRAO_SEG = 10800


class handleIFood:
    """Robô da integração iFood. Single-thread, polling sequencial por
    empresa, HTTP bloqueante (requests) -- sem async: não há nada rodando
    em paralelo pra justificar event loop."""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.ifood = ifoodAPI()      # merchant-api do iFood (token/polling/ACK/order/ações)
        self.backend = eventos()     # backend :2002 (credenciais + gravação)
        self.outbox = outbox()       # fila durável de pedidos p/ gravar

        # service.py checa len(self._robo.empresasIFood) -- manter o nome.
        self.empresasIFood: list[credenciaisIFood] = []

        # ID_EMPRESA -> (OauthTokenResponse, datetime da emissão)
        self.tokens: dict[int, tuple[OauthTokenResponse, datetime]] = {}

    def message(self, _text: str):
        log.info(_text)

    # -- bootstrap ---------------------------------------------------

    def bootstrap(self):
        self.empresasIFood = self.backend.get_credenciais_ifood()

        if not self.empresasIFood:
            self.message('Nenhuma empresa com credenciais iFood configuradas')
            return

        for cred in self.empresasIFood:
            self._garante_token(cred)

    # -- ciclo (chamado a cada tick pelo service.py) ---------------

    def keepEventsIFood(self):
        """Uma passada de polling sobre todas as empresas. Faz o bootstrap
        sozinho no 1º ciclo. Falha de uma empresa é logada e não
        interrompe as demais."""
        if not self.empresasIFood:
            self.bootstrap()

            if not self.empresasIFood:
                return

        for cred in self.empresasIFood:
            try:
                self._ciclo_empresa(cred)
            except Exception as ex:
                log.error(f'[{cred.NOME_FANTASIA}] falha no ciclo: {ex}')

            time.sleep(INTERVALO_POLLING_SEG)

    def _ciclo_empresa(self, cred: credenciaisIFood):
        token = self._garante_token(cred)

        if token is None:
            self.message(f'[{cred.NOME_FANTASIA}] sem token válido, pulando')
            return

        eventos_ifood = self.ifood.polling_events(cred.MERCHANT_ID_IFOOD, token)

        # Heartbeat: mostra que o polling rodou mesmo quando não veio nada
        # (o iFood responde 204 quando não há evento novo).
        if not eventos_ifood:
            self.message(f'[{cred.NOME_FANTASIA}] polling: sem eventos novos')
        else:
            self.message(f'[{cred.NOME_FANTASIA}] polling: {len(eventos_ifood)} evento(s)')

        # 1) ACK imediato de TODOS os eventos -- independente de backend/DB.
        ids = [e['id'] for e in eventos_ifood if e.get('id')]
        if ids:
            self.ifood.acknowledge(ids, token)
            self.message(f'[{cred.NOME_FANTASIA}] ACK de {len(ids)} evento(s) enviado')

        # 2) Pedido novo = evento PLACED ou CONFIRMED de um pedido que ainda
        #    não passou por aqui. Busca o detalhe, imprime na hora e põe na
        #    fila (a gravação no banco vem depois, no passo 4).
        novos = {
            e['orderId'] for e in eventos_ifood
            if e.get('orderId')
            and self._full_code(e) in ('PLACED', 'CONFIRMED')
            and not self.outbox.is_known(e['orderId'])
        }

        for order_id in novos:
            order = self.ifood.get_order(order_id, token)
            if order is None:
                continue

            if self.outbox.enqueue(order) and self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_IFOOD:
                self._imprime_pedido(order, cred.NOME_FANTASIA)

        # 3) Ações automáticas por evento (espelha DC_IFood.GetEvents).
        for evt in eventos_ifood:
            order_id = evt.get('orderId')
            full_code = self._full_code(evt)

            if not order_id:
                continue

            if full_code == 'PLACED' and self.prefs.ACEITE_AUTOMATICO_IFOOD:
                self.ifood.confirm(order_id, token)

            elif full_code == 'CONFIRMED' and self.prefs.DESCPACHO_AUTOMATICO_IFOOD:
                self.ifood.ready_to_pickup(order_id, token)

            elif full_code == 'CONCLUDED':
                self.backend.concluir_pedido(order_id, cred.ID_EMPRESA)

        # 4) Drena o outbox (grava no banco pelo backend).
        self._drena_outbox()

        # 5) Status da loja.
        status = self.ifood.merchant_status(cred.MERCHANT_ID_IFOOD, token)
        if status:
            aberta = str(status[0].get('state', '')).lower() == 'ok'
            self.message(
                f'[{cred.NOME_FANTASIA}] '
                + ('Loja aberta' if aberta else 'Aguardando abrir a loja')
            )

    @staticmethod
    def _full_code(evt: dict) -> str:
        return (evt.get('fullCode') or evt.get('code') or '').upper()

    def _imprime_pedido(self, order: dict, loja: str):
        """Dispara a impressão do cupom do pedido novo. Import tardio pra
        não exigir win32/impressora em quem só roda o robô sem imprimir;
        falha de impressão nunca derruba o processamento do pedido."""
        numero = order.get('displayId') or order.get('id')

        try:
            from IFood.printIFood import printIFood

            printIFood(order, loja=loja)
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

    def _garante_token(self, cred: credenciaisIFood) -> Optional[OauthTokenResponse]:
        rec = self.tokens.get(cred.ID_EMPRESA)

        if rec is not None and not self._token_expirado(cred.ID_EMPRESA):
            return rec[0]

        token = self.ifood.oauth_token(cred)

        if token is None:
            return rec[0] if rec is not None else None

        self.tokens[cred.ID_EMPRESA] = (token, datetime.now())
        self.message(
            f'[{cred.NOME_FANTASIA}] token iFood emitido (validade {token.expiresIn}s)'
        )
        return token

    def _token_expirado(self, id_empresa: int) -> bool:
        rec = self.tokens.get(id_empresa)

        if rec is None:
            return True

        token, emitido_em = rec
        validade = token.expiresIn or VALIDADE_TOKEN_PADRAO_SEG
        decorrido = (datetime.now() - emitido_em).total_seconds()

        return decorrido >= validade * FATOR_RENOVACAO_TOKEN
