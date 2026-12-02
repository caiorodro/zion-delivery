import json
import time
from datetime import datetime, timedelta
from typing import Dict

from CardapioWeb.cardapioWebAPI import cardapioWebAPI
from CardapioWeb.eventos import eventos
from CardapioWeb.outbox import outbox
from CardapioWeb.log.logger import getLogger

from CardapioWeb.models.base import from_dict
from CardapioWeb.models.prefs import prefs
from CardapioWeb.models.credenciaisCardapioWeb import credenciaisCardapioWeb

log = getLogger('handleCardapioWeb')

# Intervalo recomendado pela doc do Cardápio Web para o polling.
INTERVALO_POLLING_SEG = 30

# Na primeira consulta (robô acabou de abrir) olha só as últimas 2h -- não
# reimporta o dia inteiro. Depois, desde a última consulta bem-sucedida
# menos uma margem (a doc pede "pequena margem de segurança").
JANELA_INICIAL = timedelta(hours=2)
MARGEM_SEGURANCA = timedelta(seconds=60)

# Status de pedido que ainda não foi tratado pela loja = pedido novo para o
# Zion. pending_payment/pending_online_payment ficam de fora até o pagamento
# confirmar (voltam no polling, com updated_at novo, já como
# waiting_confirmation/confirmed).
STATUS_NOVO = ('waiting_confirmation', 'confirmed', 'scheduled_confirmed')

# Mesa/comanda (closed_table) só chega quando a mesa fecha -- não é delivery.
TIPOS_IGNORADOS = ('closed_table',)


class handleCardapioWeb:
    """Robô da integração Cardápio Web. Single-thread, polling sequencial
    por empresa, HTTP bloqueante -- mesmo desenho do GoomerService/
    IFoodService. Aceite automático (prefs.ACEITE_AUTOMATICO_CARDAPIOWEB)
    e impressão local (printCardapioWeb.py) assim que o pedido chega."""

    def __init__(self):
        with open('cfg/prefs.json', 'r', encoding='utf-8') as fi:
            self.prefs = from_dict(prefs, json.loads(fi.read()))

        self.cw = cardapioWebAPI(self.prefs.AMBIENTE_CARDAPIOWEB)
        self.backend = eventos()
        self.outbox = outbox()

        self.empresas: list[credenciaisCardapioWeb] = []

        # ID_EMPRESA -> datetime (com fuso) da última consulta bem-sucedida.
        self.ultimaConsulta: Dict[int, datetime] = {}

        log.info(f'Ambiente Cardápio Web: {self.cw.base}')

    def message(self, _text: str):
        log.info(_text)

    def bootstrap(self):
        self.empresas = self.backend.get_credenciais()

        if not self.empresas:
            self.message('Nenhuma empresa com API_KEY_CARDAPIOWEB configurada (tb_empresa)')

    # -- ciclo (chamado a cada tick pelo service.py) -------------------

    def keepEventsCardapioWeb(self):
        if not self.empresas:
            self.bootstrap()

            if not self.empresas:
                time.sleep(INTERVALO_POLLING_SEG)
                return

        for cred in self.empresas:
            try:
                self._ciclo_empresa(cred)
            except Exception as ex:
                log.error(f'[{cred.NOME_FANTASIA}] falha no ciclo: {ex}')

            time.sleep(INTERVALO_POLLING_SEG)

    def _ciclo_empresa(self, cred: credenciaisCardapioWeb):
        agora = datetime.now().astimezone()
        desde = self.ultimaConsulta.get(cred.ID_EMPRESA, agora - JANELA_INICIAL) - MARGEM_SEGURANCA

        pedidos = self.cw.list_orders(cred.API_KEY_CARDAPIOWEB, desde.isoformat(timespec='seconds'))

        if pedidos is None:
            log.error(f'[{cred.NOME_FANTASIA}] API_KEY_CARDAPIOWEB recusada (401) -- confira a chave em tb_empresa')
            # Relê as credenciais no próximo ciclo (a chave pode ter sido corrigida).
            self.empresas = []
            return

        self.ultimaConsulta[cred.ID_EMPRESA] = agora

        novos = [
            p for p in pedidos
            if p.get('status') in STATUS_NOVO
            and p.get('order_type') not in TIPOS_IGNORADOS
            and not self.outbox.is_known(p.get('id'))
        ]

        cancelados = [
            p for p in pedidos
            if p.get('status') == 'canceled' and self.outbox.is_known(p.get('id'))
        ]

        for p in cancelados:
            # Cancelado no Cardápio Web depois de integrado: só avisa no log
            # (o cancelamento no Zion continua manual).
            log.warning(f'[{cred.NOME_FANTASIA}] pedido {p.get("id")} foi CANCELADO no Cardápio Web '
                        f'-- cancele também no Zion')

        if novos:
            self.message(f'[{cred.NOME_FANTASIA}] polling: {len(novos)} pedido(s) novo(s)')

        for resumo in novos:
            orderId = resumo.get('id')
            order = self.cw.get_order(cred.API_KEY_CARDAPIOWEB, orderId)

            if order is None:
                continue

            if not self.outbox.enqueue(order):
                continue

            # Imprime na hora, antes de gravar no banco (mesmo fluxo do
            # IFoodService/GoomerService) -- enqueue só devolve True na 1ª
            # vez, então não reimprime nos ciclos seguintes.
            if self.prefs.IMPRIMIR_PEDIDO_INTEGRADO_CARDAPIOWEB:
                self._imprime_pedido(order, cred.NOME_FANTASIA)

            if self.prefs.ACEITE_AUTOMATICO_CARDAPIOWEB and order.get('status') == 'waiting_confirmation':
                if self.cw.confirm_order(cred.API_KEY_CARDAPIOWEB, orderId):
                    self.message(f'[{cred.NOME_FANTASIA}] pedido {orderId} aceito')
                else:
                    log.error(f'[{cred.NOME_FANTASIA}] falha ao aceitar pedido {orderId}')

        self._drena_outbox()

    def _imprime_pedido(self, order: dict, loja: str):
        """Import tardio pra não exigir win32/impressora em quem só roda o
        robô sem imprimir; falha de impressão nunca derruba o pedido."""
        numero = order.get('display_id') or order.get('id')

        try:
            from CardapioWeb.printCardapioWeb import printCardapioWeb

            printCardapioWeb(order, loja=loja)
            self.message(f'[{loja}] impressão do pedido {numero} enviada')
        except Exception as ex:
            log.error(f'[{loja}] falha ao imprimir pedido {numero}: {ex}')

    def _drena_outbox(self):
        for order in self.outbox.pending():
            orderId = order.get('id')

            numero = self.backend.integrar_pedido(order, self.prefs)

            if numero is not None:
                self.message(f'pedido {orderId} gravado como NUMERO_PEDIDO {numero}')
                self.outbox.mark_done(orderId)
            # None: backend fora do ar / erro -> fica no outbox
