"""
Testa a fila de contingência (Zeus/filaContingenciaNFCe.py) isolada — sem
tocar a pasta real (Zeus/XMLs/contingencia/), sem rede, sem SEFAZ.
"""
import json
import os
from types import SimpleNamespace

import pytest

import Zeus.filaContingenciaNFCe as filaContingenciaNFCe_mod
from Zeus.filaContingenciaNFCe import filaContingenciaNFCe


@pytest.fixture
def pastaIsolada(tmp_path, monkeypatch):
    # Aponta a fila pra uma pasta temporária só desse teste, nunca pra
    # Zeus/XMLs/contingencia/ de verdade (que o app/bot podem estar usando
    # ao vivo).
    pasta = str(tmp_path / 'contingencia')
    monkeypatch.setattr(filaContingenciaNFCe_mod, 'PASTA', pasta)
    monkeypatch.setattr(
        filaContingenciaNFCe_mod, '_CAMINHO_LOCK', os.path.join(pasta, '.trava.lock')
    )
    return pasta


def test_calcula_backoff_cresce_e_tem_teto():
    valores = [filaContingenciaNFCe._calculaBackoff(t) for t in range(8)]

    assert valores == [60, 120, 240, 480, 960, 1920, 3600, 3600]
    assert valores == sorted(valores)  # nunca diminui
    assert max(valores) == filaContingenciaNFCe_mod._BACKOFF_MAXIMO_SEGUNDOS


def test_salvar_grava_registro_com_campos_de_retry_zerados(pastaIsolada):
    caminho = filaContingenciaNFCe.salvar(
        numeroNF=1, serieNF='5', chave='0' * 44,
        dados=[{'a': 1}], dhContIso='2026-01-01T00:00:00-03:00',
        justificativa='teste'
    )

    assert os.path.exists(caminho)

    with open(caminho, encoding='utf-8') as fi:
        registro = json.load(fi)

    assert registro['numeroPedido'] is None
    assert registro['protocolo'] is None
    assert registro['tentativas'] == 0
    assert registro['proximaTentativa'] is None


def test_vincula_pedido_antes_da_autorizacao_so_marca_numero_pedido(pastaIsolada):
    filaContingenciaNFCe.salvar(
        numeroNF=2, serieNF='5', chave='1' * 44,
        dados=[{'a': 1}], dhContIso='2026-01-01T00:00:00-03:00',
        justificativa='teste'
    )

    filaContingenciaNFCe.vinculaPedido(2, '5', numeroPedido=999)

    caminho = filaContingenciaNFCe._caminho(2, '5')

    assert os.path.exists(caminho), 'sem protocolo ainda, o registro deve continuar na fila'

    with open(caminho, encoding='utf-8') as fi:
        registro = json.load(fi)

    assert registro['numeroPedido'] == 999
    assert registro['protocolo'] is None


def test_vincula_pedido_depois_da_autorizacao_finaliza_e_remove(pastaIsolada, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        filaContingenciaNFCe, '_finaliza', staticmethod(lambda registro: chamadas.append(registro))
    )

    caminho = filaContingenciaNFCe.salvar(
        numeroNF=3, serieNF='5', chave='2' * 44,
        dados=[{'a': 1}], dhContIso='2026-01-01T00:00:00-03:00',
        justificativa='teste'
    )

    # Simula que a retransmissão já autorizou antes do pedido ser salvo.
    with open(caminho, encoding='utf-8') as fi:
        registro = json.load(fi)
    registro['protocolo'] = '135200000000001'
    with open(caminho, 'w', encoding='utf-8') as fi:
        json.dump(registro, fi)

    filaContingenciaNFCe.vinculaPedido(3, '5', numeroPedido=777)

    assert not os.path.exists(caminho), 'já autorizada + pedido vinculado deve sair da fila'
    assert len(chamadas) == 1
    assert chamadas[0]['numeroPedido'] == 777


def test_registra_falha_comunicacao_incrementa_tentativas_e_agenda_proxima(pastaIsolada):
    caminho = filaContingenciaNFCe.salvar(
        numeroNF=4, serieNF='5', chave='3' * 44,
        dados=[{'a': 1}], dhContIso='2026-01-01T00:00:00-03:00',
        justificativa='teste'
    )

    with open(caminho, encoding='utf-8') as fi:
        registro = json.load(fi)

    filaContingenciaNFCe._registraFalhaComunicacao(caminho, registro)

    with open(caminho, encoding='utf-8') as fi:
        registroAtualizado = json.load(fi)

    assert registroAtualizado['tentativas'] == 1
    assert registroAtualizado['proximaTentativa'] is not None


# ---------------------------------------------------------------------
# Nota de contingência já autorizada não pode se perder
# ---------------------------------------------------------------------

@pytest.fixture
def cenario(pastaIsolada, tmp_path, monkeypatch):
    import Zeus.filaAtualizacaoNFCe as atualizacao_mod
    import Zeus.nfceZeus as nfceZeus_mod
    import base.server as server_mod

    monkeypatch.setattr(atualizacao_mod, 'PASTA', str(tmp_path / 'atualizacoes_pendentes'))

    estado = SimpleNamespace(status=200, chamadas=[], aoReenviar=lambda: None,
                             fila=atualizacao_mod.filaAtualizacaoNFCe,
                             ErroComunicacao=nfceZeus_mod.ErroComunicacaoSefaz)

    def makeRequest(self, metodo, url, nota):
        estado.chamadas.append(nota)
        return SimpleNamespace(status_code=estado.status)

    class FakeZeus:
        def __init__(self, *a):
            pass

        def reenviaContingencia(self, registro):
            estado.aoReenviar()
            return {'protocolo': '135', 'dataAutorizacao': '', 'xmlAutorizado': '<nfeProc/>'}

    monkeypatch.setattr(server_mod.zionAPI, 'makeRequest', makeRequest)
    monkeypatch.setattr(server_mod.zionAPI, 'makeConnectionTest', lambda self: True)
    monkeypatch.setattr(nfceZeus_mod, 'NFCeZeus', FakeZeus)

    estado.caminho = filaContingenciaNFCe.salvar(
        numeroNF=7, serieNF='5', chave='4' * 44, dados=[{'a': 1}],
        dhContIso='2026-01-01T00:00:00-03:00', justificativa='teste')
    return estado


def _le(caminho):
    with open(caminho, encoding='utf-8') as fi:
        return json.load(fi)


@pytest.mark.parametrize('vinculaAntes', [True, False])
def test_backend_falhou_nota_e_reenviada_depois(cenario, vinculaAntes):
    cenario.status = 500

    if vinculaAntes:
        filaContingenciaNFCe.vinculaPedido(7, '5', 888)
        filaContingenciaNFCe.processar()
    else:
        filaContingenciaNFCe.processar()
        filaContingenciaNFCe.vinculaPedido(7, '5', 888)

    assert not os.path.exists(cenario.caminho)
    assert len(cenario.fila._listarArquivos()) == 1

    cenario.status = 200
    cenario.fila.processar()

    assert cenario.chamadas[-1]['NUMERO_PEDIDO'] == 888
    assert cenario.chamadas[-1]['PROTOCOLO_AUTORIZACAO'] == '135'
    assert cenario.fila._listarArquivos() == []


def test_vinculo_feito_durante_a_retransmissao_nao_se_perde(cenario):
    cenario.aoReenviar = lambda: filaContingenciaNFCe.vinculaPedido(7, '5', 888)

    filaContingenciaNFCe.processar()

    assert [c['NUMERO_PEDIDO'] for c in cenario.chamadas] == [888]
    assert not os.path.exists(cenario.caminho)


def test_vinculo_feito_durante_falha_de_comunicacao_nao_se_perde(cenario):
    def cai():
        filaContingenciaNFCe.vinculaPedido(7, '5', 888)
        raise cenario.ErroComunicacao('SEFAZ fora')

    cenario.aoReenviar = cai

    filaContingenciaNFCe.processar()

    assert _le(cenario.caminho)['numeroPedido'] == 888
    assert _le(cenario.caminho)['tentativas'] == 1


def test_finalizacao_interrompida_e_retomada_sem_voltar_na_sefaz(cenario, monkeypatch):
    original = cenario.fila.salvar

    def discoCheio(nota):
        raise OSError('disco cheio')

    monkeypatch.setattr(cenario.fila, 'salvar', staticmethod(discoCheio))
    filaContingenciaNFCe.vinculaPedido(7, '5', 888)

    with pytest.raises(OSError):
        filaContingenciaNFCe.processar()

    assert _le(cenario.caminho)['protocolo'] == '135', 'registro não pode ser apagado'

    monkeypatch.setattr(cenario.fila, 'salvar', staticmethod(original))
    cenario.aoReenviar = lambda: pytest.fail('já autorizada, não reenviar à SEFAZ')
    filaContingenciaNFCe.processar()

    assert not os.path.exists(cenario.caminho)
    assert cenario.chamadas[-1]['NUMERO_PEDIDO'] == 888
