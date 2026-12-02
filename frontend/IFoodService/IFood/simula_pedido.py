"""Simula a chegada de um pedido do iFood, ponta a ponta:

    1. carrega um Order de exemplo (JSON cru do iFood);
    2. dispara a impressão do cupom (mesmo caminho do robô ao detectar
       pedido novo no polling);
    3. enfileira no outbox e grava na base Zion pelo backend :2002
       (parseIFood -> tb_pedido / tb_item_pedido / tb_pedido_pagamento).

Uso (a partir de frontend/IFoodService/):

    python -m IFood.simula_pedido
    python -m IFood.simula_pedido --novo               # id/displayId novos, dá pra repetir
    python -m IFood.simula_pedido caminho/pedido.json
    python -m IFood.simula_pedido --sem-impressao      # só grava, não imprime
"""

import json
import os
import sys
import uuid
from datetime import datetime

# permite rodar tanto `python -m IFood.simula_pedido` quanto
# `python IFood/simula_pedido.py` a partir da pasta do robô
sys.path.insert(0, os.getcwd())

from IFood.handleIFood import handleIFood
from IFood.log.logger import getLogger

log = getLogger('simula')

EXEMPLO_PADRAO = os.path.join('IFood', 'exemplos', 'pedido_ifood.json')


def _parse_args(argv):
    opts = {'novo': False, 'imprimir': True, 'caminho': EXEMPLO_PADRAO}

    for arg in argv:
        if arg == '--novo':
            opts['novo'] = True
        elif arg == '--sem-impressao':
            opts['imprimir'] = False
        elif not arg.startswith('--'):
            opts['caminho'] = arg

    return opts


def main(argv=None):
    opts = _parse_args(argv if argv is not None else sys.argv[1:])

    if not os.path.exists(opts['caminho']):
        log.error(f'exemplo não encontrado: {opts["caminho"]}')
        return 1

    with open(opts['caminho'], 'r', encoding='utf-8') as fi:
        order = json.load(fi)

    if opts['novo']:
        order['id'] = str(uuid.uuid4())
        order['displayId'] = datetime.now().strftime('%H%M%S')
        log.info(f'pedido novo: id={order["id"]} displayId={order["displayId"]}')

    log.info(f'simulando pedido {order.get("displayId")} ({order.get("id")})')

    robo = handleIFood()

    # 1) impressão -- exatamente o que o robô faz ao ver pedido novo
    if opts['imprimir']:
        robo._imprime_pedido(order, order.get('merchant', {}).get('name', 'SIMULACAO'))

    # 2) fila + gravação na base pelo backend
    robo.outbox.enqueue(order)
    robo._drena_outbox()

    ainda_pendente = any(
        o.get('id') == order['id'] for o in robo.outbox.pending()
    )

    if ainda_pendente:
        log.error('pedido continua no outbox -- backend não gravou (ver logs acima)')
        return 1

    log.info('simulação concluída: pedido gravado na base Zion')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
