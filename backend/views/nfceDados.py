import xml.etree.ElementTree as ET
from dataclasses import fields
from datetime import datetime
from typing import List

import infra.db as db
from base.mapTable import mapEmpresa

from models.dadosNFCe import dadosNFCe
from models.FORMAS_PAGTO_IMPRESSAO import FORMAS_PAGTO_IMPRESSAO
from models.filtroNFCe import filtroNFCe


def _txt(el, caminho: str, padrao: str = '') -> str:
    alvo = el.find(caminho) if el is not None else None

    return alvo.text.strip() if alvo is not None and alvo.text else padrao


def _moeda(valor: float) -> str:
    formatado = f'{valor:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')

    return f'R$ {formatado}'


def _valoresPadrao() -> dict:
    retorno = {}

    for campo in fields(dadosNFCe):
        if campo.name == 'FORMA_PAGTO':
            retorno[campo.name] = []
        elif campo.type in (int, float):
            retorno[campo.name] = 0
        else:
            retorno[campo.name] = ''

    return retorno


class nfceDados:

    async def getNFCe(self, filtro: filtroNFCe) -> List[dadosNFCe]:
        nota = db.query_one(
            '''
            SELECT * FROM tb_pedido_nfe
            WHERE NUMERO_PEDIDO = %s AND PROCESSADO = %s
            ORDER BY ID_PEDIDO_NFE DESC
            LIMIT 1
            ''',
            (filtro.NUMERO_PEDIDO, 10)
        )

        if nota is None or not nota['XML_NOTA']:
            return []

        raiz = ET.fromstring(nota['XML_NOTA'])
        infNFe = raiz.find('.//{*}infNFe')
        emit = infNFe.find('{*}emit')
        ender = emit.find('{*}enderEmit')
        ide = infNFe.find('{*}ide')
        icmsTot = infNFe.find('{*}total/{*}ICMSTot')
        prot = raiz.find('.//{*}protNFe/{*}infProt')
        dets = infNFe.findall('{*}det')

        if not dets:
            return []

        pedido = db.query_one(
            'SELECT NOME_CLIENTE, CPF, TROCO, INFO_ADICIONAL, DATA_HORA FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (filtro.NUMERO_PEDIDO,)
        )

        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        pagamentos = db.query_all(
            'SELECT FORMA_PAGTO, VALOR_PAGO FROM tb_pedido_pagamento WHERE NUMERO_PEDIDO = %s ORDER BY ID_PAGAMENTO',
            (filtro.NUMERO_PEDIDO,)
        )

        dhEmi = datetime.fromisoformat(_txt(ide, '{*}dhEmi'))

        cabecalho = _valoresPadrao()
        cabecalho.update({
            'NUMERO_COMANDA': filtro.NUMERO_PEDIDO,
            'IE': _txt(emit, '{*}IE'),
            # DATA_HORA = emissão/autorização da NFC-e (vem do XML, dhEmi) --
            # é o que foi de fato enviado à SEFAZ. DATA_HORA_PEDIDO = data do
            # PEDIDO (tb_pedido.DATA_HORA), só pro cupom impresso.
            'DATA_HORA': dhEmi.strftime('%d/%m/%Y %H:%M'),
            'DATA_HORA_PEDIDO': (
                datetime.strftime(pedido['DATA_HORA'], '%d/%m/%Y %H:%M')
                if pedido and pedido['DATA_HORA'] else dhEmi.strftime('%d/%m/%Y %H:%M')
            ),
            'NOME_CLIENTE': (pedido['NOME_CLIENTE'] or '') if pedido else '',
            'CPF': (pedido['CPF'] or '') if pedido else '',
            'FORMA_PAGTO': [
                FORMAS_PAGTO_IMPRESSAO(
                    DESCRICAO=pagamentos[0]['FORMA_PAGTO'] or '',
                    VALOR=_moeda(sum(float(item['VALOR_PAGO'] or 0) for item in pagamentos))
                )
            ] if pagamentos else [],
            'NATUREZA_OPERACAO': _txt(ide, '{*}natOp'),
            'DESCONTO': float(_txt(icmsTot, '{*}vDesc', '0')),
            'TOTAL_VALOR': float(_txt(icmsTot, '{*}vNF', '0')),
            'TROCO': float(pedido['TROCO'] or 0) if pedido else 0,
            'COMENTARIOS': (pedido['INFO_ADICIONAL'] or '') if pedido else '',
            'ID_EMPRESA': empresa.ID_EMPRESA if empresa else 0,
            'NUMERO_NF': int(_txt(ide, '{*}nNF', '0')),
            'SERIE_NF': _txt(ide, '{*}serie'),
            'CNPJ_EMITENTE': _txt(emit, '{*}CNPJ'),
            'NOME_EMITENTE': _txt(emit, '{*}xNome'),
            'NOME_FANTASIA_EMITENTE': _txt(emit, '{*}xFant'),
            'IE_EMITENTE': _txt(emit, '{*}IE'),
            'ENDERECO_EMITENTE': _txt(ender, '{*}xLgr'),
            'NUMERO_ENDERECO': _txt(ender, '{*}nro'),
            'BAIRRO_EMITENTE': _txt(ender, '{*}xBairro'),
            'CEP_EMITENTE': _txt(ender, '{*}CEP'),
            'CIDADE_EMITENTE': _txt(ender, '{*}xMun'),
            'UF_EMITENTE': _txt(ender, '{*}UF'),
            'CRT_EMITENTE': _txt(emit, '{*}CRT'),
            'TELEFONE_EMITENTE': _txt(ender, '{*}fone'),
            'CODIGO_IBGE_EMITENTE': _txt(ender, '{*}cMun'),
            'XML': nota['XML_NOTA'],
            'CHAVE': infNFe.get('Id', '')[3:],
            'DATA_AUTORIZACAO_NFCE': nota['DATA_AUTORIZACAO_NFCE'] or '',
            'ASSINATURA_NFCE': nota['ASSINATURA_NFCE'] or '',
            'PROTOCOLO': _txt(prot, '{*}nProt'),
            'TOTAL_QTDE': sum(float(_txt(det.find('{*}prod'), '{*}qCom', '0')) for det in dets),
        })

        retorno = []

        for det in dets:
            prod = det.find('{*}prod')

            linha = dict(cabecalho)
            linha.update({
                'CODIGO_PRODUTO': _txt(prod, '{*}cProd'),
                'PRODUTO': _txt(prod, '{*}xProd'),
                'NCM': _txt(prod, '{*}NCM'),
                'CFOP': _txt(prod, '{*}CFOP'),
                'QTDE': float(_txt(prod, '{*}qCom', '0')),
                'PRECO': float(_txt(prod, '{*}vUnCom', '0')),
                'TOTAL': float(_txt(prod, '{*}vProd', '0')),
            })

            retorno.append(dadosNFCe(**linha))

        return retorno
