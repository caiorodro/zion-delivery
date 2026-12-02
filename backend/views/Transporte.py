from typing import List

import infra.db as db
from base.qBase import qBase

from models.comboTransporte import comboTransporte
from models.dadosTransporte import dadosTransporte
from models.filtroTransporte import filtroTransporte
from models.listaDeTransporte import listaDeTransporte

class Transporte:

    def __init__(self, keep=None, idUser=None):
        self.qBase = qBase(keep)

    async def buscaTransporte(self, filtro: filtroTransporte) -> List[comboTransporte]:
        sql = '''
            SELECT ID_TRANSPORTE, NOME_TRANSPORTE
            FROM tb_transporte
            WHERE NOME_TRANSPORTE LIKE %s
            LIMIT 150
        '''

        rows = db.query_all(sql, (f'%{filtro.FILTRO}%',))

        retorno = [comboTransporte(
            ID_TRANSPORTE=item['ID_TRANSPORTE'],
            NOME_TRANSPORTE=item['NOME_TRANSPORTE']
        ).__dict__ for item in rows]

        return retorno

    async def gravaDadosTransporte(self, dados: dadosTransporte):
        idTransporte = dados.ID_TRANSPORTE

        if idTransporte == 0:
            sql = '''
                INSERT INTO tb_transporte
                    (NOME_TRANSPORTE, CNPJ, IE, ENDERECO, CIDADE, UF, PLACA, EMAIL)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            '''
            params = (
                dados.NOME_TRANSPORTE,
                dados.CNPJ,
                dados.IE,
                dados.ENDERECO,
                dados.CIDADE,
                dados.UF,
                dados.PLACA,
                dados.EMAIL,
            )

        else:
            sql = '''
                UPDATE tb_transporte
                SET NOME_TRANSPORTE = %s, CNPJ = %s, IE = %s, ENDERECO = %s,
                    CIDADE = %s, UF = %s, PLACA = %s, EMAIL = %s
                WHERE ID_TRANSPORTE = %s
            '''
            params = (
                dados.NOME_TRANSPORTE,
                dados.CNPJ,
                dados.IE,
                dados.ENDERECO,
                dados.CIDADE,
                dados.UF,
                dados.PLACA,
                dados.EMAIL,
                idTransporte,
            )

        db.execute(sql, params)

    async def listaTransporte(self, filtro: filtroTransporte) -> List[listaDeTransporte]:
        sql = 'SELECT ID_TRANSPORTE, NOME_TRANSPORTE FROM tb_transporte'
        params = []

        if len(filtro.FILTRO) > 0:
            sql += ' WHERE NOME_TRANSPORTE LIKE %s'
            params.append(f'%{filtro.FILTRO}%')

        sql += ' LIMIT 200'

        rows = db.query_all(sql, tuple(params))

        retorno = [
            listaDeTransporte(
                ID_TRANSPORTE=item['ID_TRANSPORTE'],
                NOME_TRANSPORTE=item['NOME_TRANSPORTE']
            )
            for item in rows
        ]

        return retorno

    async def editTransporte(self, filtro: filtroTransporte) -> dadosTransporte:
        sql = '''
            SELECT ID_TRANSPORTE, NOME_TRANSPORTE, CNPJ, IE, ENDERECO, CIDADE, UF, PLACA, EMAIL
            FROM tb_transporte
            WHERE ID_TRANSPORTE = %s
        '''

        rec = db.query_one(sql, (int(filtro.FILTRO),))

        if rec is None:
            raise Exception('Transporte não encontrado na base')

        cliente = dadosTransporte(
            ID_TRANSPORTE=rec['ID_TRANSPORTE'],
            NOME_TRANSPORTE='' if rec['NOME_TRANSPORTE'] is None else rec['NOME_TRANSPORTE'],
            CNPJ='' if rec['CNPJ'] is None else rec['CNPJ'],
            IE='' if rec['IE'] is None else rec['IE'],
            ENDERECO='' if rec['ENDERECO'] is None else rec['ENDERECO'],
            CIDADE='' if rec['CIDADE'] is None else rec['CIDADE'],
            UF='' if rec['UF'] is None else rec['UF'],
            PLACA='' if rec['PLACA'] is None else rec['PLACA'],
            EMAIL='' if rec['EMAIL'] is None else rec['EMAIL']
        )

        return cliente
