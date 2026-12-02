from datetime import datetime
import json
import time
from typing import Optional

from Ze.eventos import eventos
from Ze.mapeamento import pedido_from_ze
from Ze.zeAPI import zeAPI
from Ze.outbox import outbox
from Ze.log.logger import getLogger

from Ze.models.base import from_dict
from Ze.models.prefs import prefs
from Ze.models.credenciaisZe import credenciaisZe
from Ze.models.OauthTokenResponse import OauthTokenResponse

log = getLogger('handleZe')

# Intervalo entre o polling de cada empresa (mesmo valor do IFoodService/
# KeetaService).
INTERVALO_POLLING_SEG = 30

# O Zé devolve expire_in (segundos) no token; renova ao passar dessa fração
# da validade, com folga.
FATOR_RENOVACAO_TOKEN = 0.8
VALIDADE_TOKEN_PADRAO_SEG = 86400


class handleZe:
    """Robô da integração Zé Delivery (Seller Public API). Single-thread,
    polling sequencial por empresa, HTTP bloqueante (requests) -- mesmo
    desenho do IFoodService/handleIFood.py e do KeetaService/handleKeeta.py.

    Escopo desta primeira versão: pedido novo (CREATED) -- detecta, busca,
    mapeia pro formato de /parseZe e grava; aceite automático opcional; e
    acompanhamento de CANCELLED/CONCLUDED (repassa pro backend via
    /cancelaPedidoZe e /finalizaPedidoZe, os mesmos endpoints que o robô
    antigo baseado em scraping já usava). Edição de itens, logística
    (coleta/rota do entregador) e catálogo ficam fora por enquanto."""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.ze = zeAPI()          # Seller Public API do Zé (token/polling/ACK/order/confirm)
        self.backend = eventos()   # backend :2002 (credenciais + gravação)
        self.outbox = outbox()     # fila durável de pedidos p/ gravar

        # service.py checa len(self._robo.empresasZe) -- manter o nome.
        self.empresasZe: list[credenciaisZe] = []

        # ID_EMPRESA -> (OauthTokenResponse, datetime da emissão)
        self.tokens: dict[int, tuple[OauthTokenResponse, datetime]] = {}

    def message(self, _text: str):
        log.info(_text)

    # -- bootstrap ---------------------------------------------------

    def bootstrap(self):
        self.empresasZe = self.backend.get_credenciais_ze()

        if not self.empresasZe:
            self.message('Nenhuma empresa com credenciais Zé Delivery configuradas')
            return

        for cred in self.empresasZe:
            self._garante_token(cred)

    # -- ciclo (chamado a cada tick pelo service.py) ---------------

    def keepEventsZe(self):
        """Uma passada de polling sobre todas as empresas. Faz o bootstrap
        sozinho no 1º ciclo. Falha de uma empresa é logada e não
        interrompe as demais."""
        if not self.empresasZe:
            self.bootstrap()

            if not self.empresasZe:
                return

        for cred in self.empresasZe:
            try:
                self._ciclo_empresa(cred)
            except Exception as ex:
                log.error(f'[{cred.NOME_FANTASIA}] falha no ciclo: {ex}')

            time.sleep(INTERVALO_POLLING_SEG)

    def _ciclo_empresa(self, cred: credenciaisZe):
        token = self._garante_token(cred)

        if token is None:
            self.message(f'[{cred.NOME_FANTASIA}] sem token válido, pulando')
            return

        eventos_ze = self.ze.polling_events(cred, token)

        # Heartbeat: mostra que o polling rodou mesmo quando não veio nada.
        if not eventos_ze:
            self.message(f'[{cred.NOME_FANTASIA}] polling: sem eventos novos')
        else:
            self.message(f'[{cred.NOME_FANTASIA}] polling: {len(eventos_ze)} evento(s)')

        # ACK imediato de TODOS os eventos -- independente de backend/DB,
        # mesma ordem do IFoodService (confirma recebimento primeiro, grava
        # depois; o outbox garante que o pedido não se perde se a gravação
        # falhar).
        if eventos_ze:
            self.ze.acknowledge(eventos_ze, token)
            self.message(f'[{cred.NOME_FANTASIA}] ACK de {len(eventos_ze)} evento(s) enviado')

        novos = {
            e['orderId'] for e in eventos_ze
            if e.get('orderId')
            and e.get('eventType') == 'CREATED'
            and not self.outbox.is_known(str(e['orderId']))
        }

        for order_id in novos:
            order = self.ze.get_order(order_id, token)
            if order is None:
                continue

            payload = pedido_from_ze(order, order_id)
            self.outbox.enqueue(str(order_id), payload)

            if self.prefs.ACEITE_AUTOMATICO_ZE:
                self.ze.confirm(order_id, token)

        for e in eventos_ze:
            order_id = e.get('orderId')
            tipo = e.get('eventType')

            if not order_id:
                continue

            if tipo == 'CANCELLED':
                self.backend.cancelar_pedido(str(order_id))
            elif tipo == 'CONCLUDED':
                self.backend.concluir_pedido(str(order_id))

        # Drena o outbox (grava no banco pelo backend).
        self._drena_outbox()

    def _drena_outbox(self):
        for payload in self.outbox.pending():
            order_id = (payload.get('pedido') or {}).get('NUMERO_PEDIDO_ZE')

            ok = self.backend.integrar_pedido(payload)

            if ok:
                self.message(f'pedido {order_id} gravado via /parseZe')
                self.outbox.mark_done(order_id)
            # ok None/False: backend fora do ar / erro -> fica no outbox

    # -- token ---------------------------------------------------

    def _garante_token(self, cred: credenciaisZe) -> Optional[OauthTokenResponse]:
        rec = self.tokens.get(cred.ID_EMPRESA)

        if rec is not None and not self._token_expirado(cred.ID_EMPRESA):
            return rec[0]

        token = self.ze.oauth_token(cred)

        if token is None:
            return rec[0] if rec is not None else None

        self.tokens[cred.ID_EMPRESA] = (token, datetime.now())
        self.message(
            f'[{cred.NOME_FANTASIA}] token Zé emitido (validade {token.expire_in}s)'
        )
        return token

    def _token_expirado(self, id_empresa: int) -> bool:
        rec = self.tokens.get(id_empresa)

        if rec is None:
            return True

        token, emitido_em = rec
        validade = token.expire_in or VALIDADE_TOKEN_PADRAO_SEG
        decorrido = (datetime.now() - emitido_em).total_seconds()

        return decorrido >= validade * FATOR_RENOVACAO_TOKEN
