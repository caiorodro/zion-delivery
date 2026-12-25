import json
import os
import time
from typing import List

from NNFood.log.logger import getLogger

log = getLogger('outbox')

# Fila durável em disco dos pedidos já recebidos do 99Food mas ainda
# não gravados no banco (backend/DB podem estar fora do ar). O aceite já
# disse "recebi" ao 99Food, então isto NÃO pode viver só em memória.
# Também é o dedup do polling: a 99 repete o evento até o ACK e manda vários
# eventos por pedido. Mesmo desenho do CardapioWebService.
_DIR = os.path.join('NNFood', 'outbox')
_DONE = os.path.join(_DIR, 'done')


class outbox:

    def __init__(self):
        self._ensure()

    def _ensure(self):
        os.makedirs(_DONE, exist_ok=True)

    def _path(self, order_id, done: bool = False) -> str:
        return os.path.join(_DONE if done else _DIR, f'{order_id}.json')

    def is_known(self, order_id) -> bool:
        return os.path.exists(self._path(order_id)) or \
            os.path.exists(self._path(order_id, done=True))

    def enqueue(self, order: dict) -> bool:
        order_id = order.get('order_id')

        if order_id is None:
            log.error('enqueue: pedido sem "order_id", ignorado')
            return False

        if self.is_known(order_id):
            return False

        self._ensure()

        destino = self._path(order_id)
        tmp = f'{destino}.tmp'

        with open(tmp, 'w', encoding='utf-8') as fi:
            json.dump(order, fi, ensure_ascii=False)

        os.replace(tmp, destino)  # atômico
        log.info(f'pedido {order_id} enfileirado no outbox')
        return True

    def pending(self) -> List[dict]:
        self._ensure()

        itens = []

        for nome in sorted(os.listdir(_DIR)):
            if not nome.endswith('.json'):
                continue

            try:
                with open(os.path.join(_DIR, nome), 'r', encoding='utf-8') as fi:
                    itens.append(json.load(fi))
            except Exception as ex:
                log.error(f'outbox: falha lendo {nome} ({ex})')

        return itens

    # -- cancelamentos ----------------------------------------------------
    # Pedido já integrado que o 99Food cancelou: fica em a_cancelar/
    # até o backend confirmar (backend fora do ar não perde o cancelamento),
    # depois vai para cancelados/ (não reenvia nos ciclos seguintes).

    _A_CANCELAR = os.path.join(_DIR, 'a_cancelar')
    _CANCELADOS = os.path.join(_DIR, 'cancelados')

    def _ensure_cancel(self):
        os.makedirs(self._A_CANCELAR, exist_ok=True)
        os.makedirs(self._CANCELADOS, exist_ok=True)

    def cancel_known(self, order_id) -> bool:
        self._ensure_cancel()
        nome = f'{order_id}.json'
        return os.path.exists(os.path.join(self._A_CANCELAR, nome)) or \
            os.path.exists(os.path.join(self._CANCELADOS, nome))

    def enqueue_cancel(self, order_id, motivo: str = '') -> bool:
        if self.cancel_known(order_id):
            return False

        destino = os.path.join(self._A_CANCELAR, f'{order_id}.json')
        tmp = f'{destino}.tmp'

        with open(tmp, 'w', encoding='utf-8') as fi:
            json.dump({'id': order_id, 'motivo': motivo or '', 'criado_em': time.time()}, fi, ensure_ascii=False)

        os.replace(tmp, destino)
        log.info(f'cancelamento do pedido {order_id} enfileirado')
        return True

    def pending_cancels(self) -> List[dict]:
        self._ensure_cancel()
        itens = []

        for nome in sorted(os.listdir(self._A_CANCELAR)):
            if not nome.endswith('.json'):
                continue

            try:
                with open(os.path.join(self._A_CANCELAR, nome), 'r', encoding='utf-8') as fi:
                    itens.append(json.load(fi))
            except Exception as ex:
                log.error(f'outbox: falha lendo cancelamento {nome} ({ex})')

        return itens

    def discard_cancel(self, order_id):
        # Desistiu (pedido nunca chegou ao Zion): tira da fila sem marcar
        # como cancelado no Zion.
        destino = os.path.join(self._A_CANCELAR, f'{order_id}.json')

        if os.path.exists(destino):
            os.remove(destino)

    def mark_cancel_done(self, order_id):
        self._ensure_cancel()
        nome = f'{order_id}.json'
        origem = os.path.join(self._A_CANCELAR, nome)

        if os.path.exists(origem):
            os.replace(origem, os.path.join(self._CANCELADOS, nome))

    def mark_done(self, order_id):
        self._ensure()

        origem = self._path(order_id)

        if os.path.exists(origem):
            os.replace(origem, self._path(order_id, done=True))
            log.info(f'pedido {order_id} gravado; movido para outbox/done')

    # -- aceite -----------------------------------------------------------
    # Pedido já no outbox cujo confirm na 99 ainda não deu certo: o evento
    # não leva ACK e volta no próximo polling até confirmar.

    _CONFIRMADOS = os.path.join(_DIR, 'confirmados')

    def is_confirmed(self, order_id) -> bool:
        return os.path.exists(os.path.join(self._CONFIRMADOS, f'{order_id}'))

    def mark_confirmed(self, order_id):
        os.makedirs(self._CONFIRMADOS, exist_ok=True)

        with open(os.path.join(self._CONFIRMADOS, f'{order_id}'), 'w', encoding='utf-8') as fi:
            fi.write(str(time.time()))
