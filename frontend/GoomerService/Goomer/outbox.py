import json
import os
from typing import List

from Goomer.log.logger import getLogger

log = getLogger('outbox')

# Fila durável em disco dos pedidos que já foram aceitos na Goomer mas
# ainda não gravados no banco (backend/DB podem estar fora do ar). O
# aceite já disse "recebi" à Goomer, então isto NÃO pode viver só em
# memória. Buffer de confiabilidade, não cache de dado derivável.
_DIR = os.path.join('Goomer', 'outbox')
_DONE = os.path.join(_DIR, 'done')


class outbox:

    def __init__(self):
        self._ensure()

    def _ensure(self):
        # Chamado em toda operação (não só no __init__): se a pasta sumir em
        # runtime, o ciclo se recompõe sozinho em vez de quebrar pra sempre.
        os.makedirs(_DONE, exist_ok=True)

    def _path(self, order_id, done: bool = False) -> str:
        return os.path.join(_DONE if done else _DIR, f'{order_id}.json')

    def is_known(self, order_id) -> bool:
        """Já enfileirado (pendente) ou já gravado (done). A Goomer não
        reoferece um pedido já aceito, então este registro local é o dedup."""
        return os.path.exists(self._path(order_id)) or \
            os.path.exists(self._path(order_id, done=True))

    def enqueue(self, order: dict) -> bool:
        order_id = order.get('id')

        if order_id is None:
            log.error('enqueue: pedido sem "id", ignorado')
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

    def mark_done(self, order_id):
        self._ensure()

        origem = self._path(order_id)

        if os.path.exists(origem):
            os.replace(origem, self._path(order_id, done=True))
            log.info(f'pedido {order_id} gravado; movido para outbox/done')
