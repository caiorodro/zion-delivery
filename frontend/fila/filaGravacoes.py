"""
Fila offline genérica pras escritas de pedido (item, pagamento, conclusão,
cancelamento, status) -- mesmo espírito de Zeus/filaAtualizacaoNFCe.py e
Zeus/filaContingenciaNFCe.py (grava localmente, uma thread de fundo reenvia
quando a conexão voltar), só que genérica em vez de uma classe por operação:
guarda {metodo, endpoint, payload}, não um formato fixo -- evita repetir a
mesma engine (arquivo/lock/thread/backoff) uma vez pra cada uma das ~9
operações que precisam disso.

Só entra na fila uma falha de CONEXÃO (self.api.makeRequest levantou
exceção depois de esgotar o retry interno dele) -- um erro de negócio real
do backend (status != 200, ex. validação) não é reenfileirado aqui, porque
tentar de novo nunca vai resolver isso.
"""
import glob
import json
import os
import threading
import time
import uuid
from typing import Callable, Optional

PASTA = os.path.join('fila', 'pendentes')


class filaGravacoes:
    _thread_iniciada = False
    _lock = threading.Lock()

    # Chamado (sem argumento) depois de qualquer rodada que de fato enviou
    # algo com sucesso -- pra tela atualizar a lista de pedidos. Setado por
    # quem liga a thread (delivery.__init__). Erros aqui só são logados,
    # nunca derrubam a thread de fundo nem travam o processamento da fila.
    aoSincronizar: Optional[Callable[[], None]] = None

    @staticmethod
    def salvar(metodo: str, endpoint: str, payload: dict, descricao: str = '') -> str:
        os.makedirs(PASTA, exist_ok=True)

        with filaGravacoes._lock:
            nome = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}.json"
            caminho = os.path.join(PASTA, nome)

            envelope = {
                'metodo': metodo,
                'endpoint': endpoint,
                'payload': payload,
                'descricao': descricao
            }

            with open(caminho, 'w', encoding='utf-8') as fi:
                json.dump(envelope, fi, ensure_ascii=False)

        return caminho

    @staticmethod
    def _listarArquivos() -> list:
        if not os.path.exists(PASTA):
            return []

        return sorted(glob.glob(os.path.join(PASTA, '*.json')))

    @staticmethod
    def pendentes() -> int:
        return len(filaGravacoes._listarArquivos())

    @staticmethod
    def _tentarEnviarArquivo(caminho: str, api, aoConfirmar=None) -> bool:
        # Usado tanto pelo ciclo periódico (processar) quanto pela
        # tentativa imediata em paralelo (salvarEEnviar) -- por isso
        # confere se o arquivo ainda existe antes de mexer: se as duas
        # tentarem o mesmo arquivo quase ao mesmo tempo, a que chegar
        # depois só encontra o arquivo já removido e não faz nada.
        if not os.path.exists(caminho):
            return False

        try:
            with open(caminho, 'r', encoding='utf-8') as fi:
                envelope = json.load(fi)
        except Exception as ex:
            print(f'[filaGravacoes] Falha ao ler {caminho}: {ex}')
            return False

        try:
            result = api.makeRequest(
                envelope['metodo'],
                f"{api.url}{envelope['endpoint']}",
                envelope['payload']
            )

            if result is not None and result.status_code == 200:
                try:
                    os.remove(caminho)
                except FileNotFoundError:
                    pass

                if aoConfirmar is not None:
                    aoConfirmar(result.json())

                return True
            # Não confirmou (status != 200): fica na fila, tenta de novo
            # depois -- sem contador de tentativas nem backoff, mesma
            # escolha de filaAtualizacaoNFCe.
        except Exception as ex:
            print(f"[filaGravacoes] Falha ao reenviar {envelope.get('descricao') or caminho}: {ex}")

        return False

    @staticmethod
    def processar() -> None:
        from base.server import zionAPI

        if not zionAPI().makeConnectionTest():
            return

        api = zionAPI()
        enviouAlgo = False

        for caminho in filaGravacoes._listarArquivos():
            if filaGravacoes._tentarEnviarArquivo(caminho, api):
                enviouAlgo = True

        if enviouAlgo and filaGravacoes.aoSincronizar is not None:
            try:
                filaGravacoes.aoSincronizar()
            except Exception as ex:
                print(f'[filaGravacoes] Falha ao atualizar a tela após sincronizar: {ex}')

    @staticmethod
    def salvarEEnviar(metodo: str, endpoint: str, payload: dict, descricao: str = '', aoConfirmar=None) -> str:
        """Grava o envelope na fila JÁ (garante que a gravação sobrevive
        mesmo se o app fechar ou a rede cair no instante seguinte) e, em
        paralelo, dispara uma tentativa de envio imediata -- sem fazer
        quem chamou esperar a rede. Transparente pro usuário com ou sem
        conexão: se der certo, o arquivo já some da fila na hora; se não
        (ou se cair no meio), fica pra thread de fundo (processar(), a
        cada `intervalo`) tentar de novo sozinha."""
        caminho = filaGravacoes.salvar(metodo, endpoint, payload, descricao)

        def tentarAgora():
            from base.server import zionAPI

            try:
                if filaGravacoes._tentarEnviarArquivo(caminho, zionAPI(), aoConfirmar):
                    if filaGravacoes.aoSincronizar is not None:
                        filaGravacoes.aoSincronizar()
            except Exception as ex:
                print(f'[filaGravacoes] Falha na tentativa imediata de {descricao or caminho}: {ex}')

        threading.Thread(target=tentarAgora, daemon=True).start()

        return caminho

    @staticmethod
    def iniciarThreadDeEnvio(intervalo: int = 15) -> None:
        with filaGravacoes._lock:
            if filaGravacoes._thread_iniciada:
                return

            filaGravacoes._thread_iniciada = True

        def loop():
            while True:
                try:
                    filaGravacoes.processar()
                except Exception as ex:
                    print(f'[filaGravacoes] Erro no ciclo: {ex}')

                time.sleep(intervalo)

        threading.Thread(target=loop, daemon=True).start()
