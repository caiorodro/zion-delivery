"""Garante que só uma instância do Zion Delivery rode por vez na mesma
máquina -- mesmo helper do Zion PDV (C:\\Projetos\\Zion_PDV_Nativo\\
frontend\\utils\\instanciaUnica.py). Duas instâncias abertas disputam os
mesmos arquivos locais das filas de NFC-e (Zeus/filaContingenciaNFCe.py,
Zeus/filaAtualizacaoNFCe.py) e duplicam o refresh/impressão de pedidos.

Usa um mutex nomeado do Windows, não um arquivo de lock: o Windows libera
o mutex sozinho quando o processo morre, sem ação nenhuma -- um arquivo
de lock ficaria "travado" pra sempre se o app fechasse errado (crash,
queda de luz, Encerrar Tarefa), bloqueando a próxima abertura legítima.

Mutex local (sem o prefixo "Global\\"): o namespace da sessão do usuário
logado já basta, e evita exigir o privilégio de criar objetos globais
numa conta de usuário restrita.
"""
import sys

import win32api
import win32event
import winerror

# Guarda o handle vivo pelo tempo de vida do processo -- se ele fosse só
# uma variável local e o GC coletasse, o Windows liberaria o mutex e uma
# segunda instância conseguiria abrir normalmente.
_mutex = None


def garanteInstanciaUnica(nome: str, mensagem: str, titulo: str = 'Zion Delivery') -> None:
    """Se já existe outra instância viva com esse mesmo `nome` de mutex,
    mostra `mensagem` numa messagebox nativa do Windows e encerra o
    processo (sys.exit) antes de abrir qualquer janela do Flet."""
    global _mutex

    _mutex = win32event.CreateMutex(None, False, nome)

    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32api.MessageBox(0, mensagem, titulo, 0x30)
        sys.exit(1)
