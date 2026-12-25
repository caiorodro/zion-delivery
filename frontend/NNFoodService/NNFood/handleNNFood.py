import json
import time

from NNFood.eventos import eventos
from NNFood.outbox import outbox
from NNFood.log.logger import getLogger

from NNFood.models.base import from_dict
from NNFood.models.prefs import prefs

log = getLogger('handleNNFood')

# Eventos do polling da 99 (v1/order/events/list -- mesmos da Grocery).
# Qualquer evento de pedido que o Zion ainda não tem traz o pedido (pedido
# confirmado pelo app 99Store, ou robô fora do ar no CREATED).
EVENTOS_PEDIDO = ('CREATED', 'CONFIRMED', 'READY', 'DELIVERED', 'CONCLUDED', 'FINISHED')
EVENTOS_CANCELAMENTO = ('CANCELED', 'CANCELLED', 'CANCEL')

# Só o CREATED pede aceite (os outros já passaram dele).
EVENTO_NOVO = 'CREATED'

# Cancelamento de pedido que não aparece no Zion: tenta por até 24h (o pedido
# pode estar no outbox esperando o backend voltar) e depois desiste.
VALIDADE_CANCELAMENTO_SEG = 24 * 3600


class handleNNFood:
    """Robô da integração 99Food modalidade Food. Single-thread, polling
    sequencial, HTTP bloqueante -- mesmo desenho do CardapioWebService.

    Ciclo:
        1. eventos pendentes (o backend consulta a 99)
        2. pedido novo -> detalhe -> outbox em disco -> impressão -> aceite
        3. cancelamento -> fila de cancelamento em disco
        4. ACK só dos eventos já guardados (o resto volta no próximo ciclo)
        5. grava os pedidos do outbox e replica os cancelamentos no Zion"""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.backend = eventos()
        self.outbox = outbox()

    def message(self, _text: str):
        log.info(_text)

    # -- ciclo (chamado a cada tick pelo service.py) -------------------

    def keepEvents99Food(self):
        try:
            self._ciclo()
        except Exception as ex:
            log.error(f'falha no ciclo: {ex}')

        time.sleep(max(int(self.prefs.INTERVALO_POLLING_SEG or 15), 5))

    def _ciclo(self):
        lista = self.backend.lista_eventos()

        if lista is None:
            return      # backend ou 99 fora do ar: tenta no próximo ciclo

        processados = []

        for evento in lista:
            if self._trata_evento(evento):
                processados.append(evento)

        if processados and not self.backend.ack(processados):
            log.warning(f'ACK de {len(processados)} evento(s) falhou -- voltam no próximo polling (sem duplicar)')

        self._drena_outbox()

        # Depois de gravar os pendentes: um pedido cancelado logo após chegar
        # já existe no banco quando o cancelamento é enviado.
        self._drena_cancelamentos()

    def _trata_evento(self, evento: dict) -> bool:
        """True = evento resolvido (pode levar ACK)."""
        tipo = str(evento.get('event_type') or '').upper()
        orderId = evento.get('order_id')

        if orderId is None:
            return True

        if tipo in EVENTOS_CANCELAMENTO:
            if self.outbox.is_known(orderId):
                motivo = evento.get('cancel_reason') or evento.get('reason') or ''

                if self.outbox.enqueue_cancel(orderId, motivo):
                    log.warning(f'pedido {orderId} foi CANCELADO na 99Food -- cancelando no Zion')

            return True

        if tipo not in EVENTOS_PEDIDO:
            return True     # deliveryStatus etc.: só informativo

        if not self.outbox.is_known(orderId):
            order = self.backend.detalhe(orderId)

            if order is None:
                return False    # sem detalhe: sem ACK, volta no próximo ciclo

            if not self.outbox.enqueue(order):
                return False

            self.message(f'pedido {orderId} (#{order.get("order_index")}) recebido -- evento {tipo}')

            # Imprime na hora, antes de gravar no banco (mesmo fluxo do
            # CardapioWebService) -- enqueue só devolve True na 1ª vez.
            if self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_99FOOD:
                self._imprime_pedido(order)

        if tipo == EVENTO_NOVO and self.prefs.ACEITE_AUTOMATICO_99FOOD and not self.outbox.is_confirmed(orderId):
            if not self.backend.confirmar(orderId):
                log.error(f'falha ao aceitar pedido {orderId} na 99Food -- tenta de novo no próximo ciclo')
                return False

            self.outbox.mark_confirmed(orderId)
            self.message(f'pedido {orderId} aceito na 99Food')

        return True

    def _imprime_pedido(self, order: dict):
        """Import tardio pra não exigir win32/impressora em quem só roda o
        robô sem imprimir; falha de impressão nunca derruba o pedido."""
        numero = order.get('order_index') or order.get('order_id')

        try:
            from NNFood.print99Food import print99Food

            # Vias: cfg/impressaoRobo.json (VIAS), igual aos outros robôs.
            print99Food(order)

            self.message(f'impressão do pedido #{numero} enviada')
        except Exception as ex:
            log.error(f'falha ao imprimir pedido #{numero}: {ex}')

    def _drena_outbox(self):
        for order in self.outbox.pending():
            orderId = order.get('order_id')

            numero = self.backend.integrar_pedido(order, self.prefs)

            if numero is not None:
                self.message(f'pedido {orderId} gravado como NUMERO_PEDIDO {numero}')
                self.outbox.mark_done(orderId)
            # None: backend fora do ar / erro -> fica no outbox

    def _drena_cancelamentos(self):
        for canc in self.outbox.pending_cancels():
            orderId = canc.get('id')

            resp = self.backend.cancelar_pedido(orderId, canc.get('motivo') or '')

            if resp is None:
                continue        # backend fora do ar -> tenta no próximo ciclo

            if not resp.get('ENCONTRADO'):
                if time.time() - float(canc.get('criado_em') or time.time()) > VALIDADE_CANCELAMENTO_SEG:
                    log.error(f'cancelamento do pedido {orderId}: pedido não encontrado no Zion após 24h, '
                              f'cancelamento descartado')
                    self.outbox.discard_cancel(orderId)
                else:
                    log.warning(f'cancelamento do pedido {orderId}: pedido ainda não está no Zion, tentando depois')
                continue

            if resp.get('JA_CANCELADO'):
                self.message(f'pedido {orderId} (NUMERO_PEDIDO {resp.get("NUMERO_PEDIDO")}) já estava cancelado no Zion')
            else:
                self.message(f'pedido {orderId} cancelado no Zion (NUMERO_PEDIDO {resp.get("NUMERO_PEDIDO")})')

            self.outbox.mark_cancel_done(orderId)
