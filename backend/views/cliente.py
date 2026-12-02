from typing import List

import infra.db as db
from base.qBase import qBase

from models.Cliente_Endereco_Transporte import Cliente_Endereco_Transporte
from models.comboCliente import comboCliente
from models.comboEndereco import comboEndereco

from models.dadosCliente import dadosCliente
from models.dadosEndereco import dadosEndereco
from models.editCliente import editCliente
from models.filtroCliente import filtroCliente
from models.filtroEndereco import filtroEndereco
from models.filtroNumeroPedido import filtroNumeroPedido
from models.fiscalCliente import fiscalCliente
from models.listaDeCliente import listaDeCliente

_COLUNAS_CLIENTE = '''
    ID_CLIENTE, NOME_CLIENTE, CPF, ENDERECO_CLIENTE, NUMERO_ENDERECO,
    COMPLEMENTO_ENDERECO, BAIRRO_CLIENTE, CEP_CLIENTE, MUNICIPIO_CLIENTE,
    UF_CLIENTE, TELEFONE_CLIENTE, EMAIL_CLIENTE, ID_EMPRESA, IE, BLACK_LIST,
    NOME_FANTASIA_CLIENTE, OBS_CLIENTE, TAXA_ENTREGA
'''

# Sem ID_CLIENTE/ID_ENDERECO: são autoincrement, o MySQL gera sozinho no INSERT.
_COLUNAS_CLIENTE_INSERT = '''
    NOME_CLIENTE, CPF, ENDERECO_CLIENTE, NUMERO_ENDERECO,
    COMPLEMENTO_ENDERECO, BAIRRO_CLIENTE, CEP_CLIENTE, MUNICIPIO_CLIENTE,
    UF_CLIENTE, TELEFONE_CLIENTE, EMAIL_CLIENTE, ID_EMPRESA, IE, BLACK_LIST,
    NOME_FANTASIA_CLIENTE, OBS_CLIENTE, TAXA_ENTREGA
'''

_COLUNAS_ENDERECO = '''
    ID_ENDERECO, ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
    BAIRRO, CEP, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE
'''

_COLUNAS_ENDERECO_INSERT = '''
    ID_CLIENTE, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
    BAIRRO, CEP, MUNICIPIO, UF, ID_EMPRESA, LATITUDE, LONGITUDE
'''

class Cliente:

    def __init__(self, keep=None, idUser=None):
        self.qBase = qBase(keep)

    async def buscaCliente(self, filtro: filtroCliente) -> List[comboCliente]:
        colunas = 'ID_CLIENTE, NOME_CLIENTE, CPF, TELEFONE_CLIENTE'

        rows = db.query_all(
            f'SELECT {colunas} FROM tb_cliente WHERE CPF = %s',
            (filtro.FILTRO,)
        )

        if len(rows) == 0:
            rows = db.query_all(
                f'SELECT {colunas} FROM tb_cliente WHERE TELEFONE_CLIENTE = %s',
                (filtro.FILTRO,)
            )

        if len(rows) == 0:
            rows = db.query_all(
                f'SELECT {colunas} FROM tb_cliente WHERE NOME_CLIENTE LIKE %s LIMIT 150',
                (f'%{filtro.FILTRO}%',)
            )

        retorno = [comboCliente(
            ID_CLIENTE=item['ID_CLIENTE'],
            NOME_CLIENTE=item['NOME_CLIENTE'],
            CPF=item['CPF'],
            TELEFONE_CLIENTE=item['TELEFONE_CLIENTE']
        ).__dict__ for item in rows]

        return retorno

    async def buscaEndereco(self, filtro: filtroEndereco) -> List[comboEndereco]:
        sql = '''
            SELECT ID_ENDERECO, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO,
                   BAIRRO, CEP, MUNICIPIO, UF
            FROM tb_endereco_cliente
            WHERE ID_CLIENTE = %s AND ENDERECO LIKE %s
            LIMIT 20
        '''

        rows = db.query_all(sql, (filtro.ID_CLIENTE, f'%{filtro.FILTRO}%'))

        retorno = [comboEndereco(
            ID_ENDERECO=item['ID_ENDERECO'],
            ENDERECO=item['ENDERECO'],
            NUMERO_ENDERECO=item['NUMERO_ENDERECO'],
            COMPLEMENTO_ENDERECO=item['COMPLEMENTO_ENDERECO'],
            BAIRRO=item['BAIRRO'],
            CEP=item['CEP'],
            CIDADE=item['MUNICIPIO'],
            UF=item['UF']
        ).__dict__ for item in rows]

        return retorno

    async def getTodosClientes(self) -> List[comboCliente]:
        # Base inteira, sem filtro nem LIMIT -- usada pelo frontend pra
        # cachear em json_temp/clientes.json e buscar localmente quando o
        # backend estiver fora do ar (mesmo espírito de listTributoCompleto
        # pro Zeus). Só ID_CLIENTE/NOME_CLIENTE/CPF/TELEFONE_CLIENTE, mesmo
        # shape de buscaCliente -- não é a ficha completa do cliente.
        rows = db.query_all(
            'SELECT ID_CLIENTE, NOME_CLIENTE, CPF, TELEFONE_CLIENTE FROM tb_cliente'
        )

        return [
            comboCliente(
                ID_CLIENTE=item['ID_CLIENTE'],
                NOME_CLIENTE=item['NOME_CLIENTE'],
                CPF=item['CPF'],
                TELEFONE_CLIENTE=item['TELEFONE_CLIENTE']
            )
            for item in rows
        ]

    async def getTodosEnderecos(self) -> List[comboEndereco]:
        # Base inteira, sem filtro nem LIMIT -- mesmo espírito de
        # getTodosClientes. Inclui ID_CLIENTE (que buscaEndereco não
        # devolve, porque ali quem já manda o ID_CLIENTE é o filtro) pra
        # dar pra filtrar por cliente localmente igual o backend faz.
        rows = db.query_all(
            '''
            SELECT ID_ENDERECO, ID_CLIENTE, ENDERECO, NUMERO_ENDERECO,
                   COMPLEMENTO_ENDERECO, BAIRRO, CEP, MUNICIPIO, UF
            FROM tb_endereco_cliente
            '''
        )

        return [
            comboEndereco(
                ID_ENDERECO=item['ID_ENDERECO'],
                ID_CLIENTE=item['ID_CLIENTE'],
                ENDERECO=item['ENDERECO'],
                NUMERO_ENDERECO=item['NUMERO_ENDERECO'],
                COMPLEMENTO_ENDERECO=item['COMPLEMENTO_ENDERECO'],
                BAIRRO=item['BAIRRO'],
                CEP=item['CEP'],
                CIDADE=item['MUNICIPIO'],
                UF=item['UF']
            )
            for item in rows
        ]

    async def get_Dados_Cliente_Endereco_Transporte(self, dados: Cliente_Endereco_Transporte) -> Cliente_Endereco_Transporte:
        cliente = db.query_all(
            'SELECT ID_CLIENTE, NOME_CLIENTE, TELEFONE_CLIENTE FROM tb_cliente WHERE ID_CLIENTE = %s',
            (dados.ID_CLIENTE,)
        )

        endereco = db.query_all(
            'SELECT ID_ENDERECO, ENDERECO, NUMERO_ENDERECO, COMPLEMENTO_ENDERECO FROM tb_endereco_cliente WHERE ID_ENDERECO = %s',
            (dados.ID_ENDERECO,)
        )

        transporte = db.query_all(
            'SELECT ID_TRANSPORTE, NOME_TRANSPORTE FROM tb_transporte WHERE ID_TRANSPORTE = %s',
            (dados.ID_TRANSPORTE,)
        )

        c1 = (dados.ID_CLIENTE, '')
        e1 = (0, '')
        t1 = (0, '')

        # Mesma guarda que endereço/transporte já tinham -- um pedido pode
        # referenciar um ID_CLIENTE que não existe mais em tb_cliente
        # (cliente excluído, ou o pedido nunca teve um cliente de verdade
        # vinculado). Sem isso, cliente[0] abaixo estourava IndexError e
        # virava 500.
        if len(cliente) > 0:
            c1 = (
                cliente[0]['ID_CLIENTE'],
                ''.join((
                    cliente[0]['NOME_CLIENTE'] or '',
                    f", Tel: {cliente[0]['TELEFONE_CLIENTE'] or ''}"
                ))
            )

        if len(endereco) > 0:
            e1 = (
                endereco[0]['ID_ENDERECO'],
                ' '.join((
                    endereco[0]['ENDERECO'] or '',
                    endereco[0]['NUMERO_ENDERECO'] or '',
                    endereco[0]['COMPLEMENTO_ENDERECO'] or ''
                ))
            )

        if len(transporte) > 0:
            t1 = (
                transporte[0]['ID_TRANSPORTE'],
                transporte[0]['NOME_TRANSPORTE']
            )

        retorno = Cliente_Endereco_Transporte(
            ID_CLIENTE=c1[0],
            NOME_CLIENTE=c1[1],
            ID_ENDERECO=e1[0],
            ENDERECO=e1[1],
            ID_TRANSPORTE=t1[0],
            NOME_TRANSPORTE=t1[1]
        )

        return retorno

    async def getFiscalCliente(self, filtro: filtroNumeroPedido) -> fiscalCliente:
        rec = db.query_one(
            'SELECT CPF FROM tb_pedido WHERE NUMERO_PEDIDO = %s',
            (int(filtro.NUMERO_PEDIDO),)
        )

        return fiscalCliente(
            CPF=rec['CPF'] if rec is not None else ''
        )

    async def gravaDadosCliente(self, dados: editCliente):
        cliente = dados.cliente
        endereco = dados.endereco[0]

        with db.transaction() as conn:
            idCliente = cliente.ID_CLIENTE

            if cliente.ID_CLIENTE == 0:
                sql = f'''
                    INSERT INTO tb_cliente ({_COLUNAS_CLIENTE_INSERT})
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                params = (
                    cliente.NOME_CLIENTE, cliente.CPF, cliente.ENDERECO_CLIENTE,
                    cliente.NUMERO_ENDERECO, cliente.COMPLEMENTO_ENDERECO,
                    cliente.BAIRRO_CLIENTE, cliente.CEP_CLIENTE, cliente.MUNICIPIO_CLIENTE,
                    cliente.UF_CLIENTE, cliente.TELEFONE_CLIENTE, cliente.EMAIL_CLIENTE,
                    cliente.ID_EMPRESA, cliente.IE, cliente.BLACK_LIST,
                    cliente.NOME_FANTASIA_CLIENTE, cliente.OBS_CLIENTE, cliente.TAXA_ENTREGA,
                )

                idCliente = db.execute_in(conn, sql, params)

            elif cliente.ID_CLIENTE > 0:
                sql = '''
                    UPDATE tb_cliente
                    SET NOME_CLIENTE = %s, CPF = %s, ENDERECO_CLIENTE = %s,
                        NUMERO_ENDERECO = %s, COMPLEMENTO_ENDERECO = %s,
                        BAIRRO_CLIENTE = %s, CEP_CLIENTE = %s, MUNICIPIO_CLIENTE = %s,
                        UF_CLIENTE = %s, TELEFONE_CLIENTE = %s, EMAIL_CLIENTE = %s,
                        ID_EMPRESA = %s, IE = %s, BLACK_LIST = %s,
                        NOME_FANTASIA_CLIENTE = %s, OBS_CLIENTE = %s, TAXA_ENTREGA = %s
                    WHERE ID_CLIENTE = %s
                '''
                params = (
                    cliente.NOME_CLIENTE, cliente.CPF, cliente.ENDERECO_CLIENTE,
                    cliente.NUMERO_ENDERECO, cliente.COMPLEMENTO_ENDERECO,
                    cliente.BAIRRO_CLIENTE, cliente.CEP_CLIENTE, cliente.MUNICIPIO_CLIENTE,
                    cliente.UF_CLIENTE, cliente.TELEFONE_CLIENTE, cliente.EMAIL_CLIENTE,
                    cliente.ID_EMPRESA, cliente.IE, cliente.BLACK_LIST,
                    cliente.NOME_FANTASIA_CLIENTE, cliente.OBS_CLIENTE, cliente.TAXA_ENTREGA,
                    cliente.ID_CLIENTE,
                )

                db.execute_in(conn, sql, params)

            if endereco.ID_ENDERECO == 0:
                sql1 = f'''
                    INSERT INTO tb_endereco_cliente ({_COLUNAS_ENDERECO_INSERT})
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
                params1 = (
                    idCliente, endereco.ENDERECO, endereco.NUMERO_ENDERECO,
                    endereco.COMPLEMENTO_ENDERECO, endereco.BAIRRO, endereco.CEP,
                    endereco.MUNICIPIO, endereco.UF, endereco.ID_EMPRESA,
                    endereco.LATITUDE, endereco.LONGITUDE,
                )

            else:
                sql1 = '''
                    UPDATE tb_endereco_cliente
                    SET ID_CLIENTE = %s, ENDERECO = %s, NUMERO_ENDERECO = %s,
                        COMPLEMENTO_ENDERECO = %s, BAIRRO = %s, CEP = %s,
                        MUNICIPIO = %s, UF = %s, ID_EMPRESA = %s,
                        LATITUDE = %s, LONGITUDE = %s
                    WHERE ID_ENDERECO = %s
                '''
                params1 = (
                    idCliente, endereco.ENDERECO, endereco.NUMERO_ENDERECO,
                    endereco.COMPLEMENTO_ENDERECO, endereco.BAIRRO, endereco.CEP,
                    endereco.MUNICIPIO, endereco.UF, endereco.ID_EMPRESA,
                    endereco.LATITUDE, endereco.LONGITUDE,
                    endereco.ID_ENDERECO,
                )

            db.execute_in(conn, sql1, params1)

    async def listaCliente(self, filtro: filtroCliente) -> List[listaDeCliente]:
        sql = '''
            SELECT ID_CLIENTE, NOME_CLIENTE, NOME_FANTASIA_CLIENTE, TELEFONE_CLIENTE
            FROM tb_cliente
        '''
        params = []

        if len(filtro.FILTRO) > 0:
            sql += '''
                WHERE NOME_CLIENTE LIKE %s
                   OR NOME_FANTASIA_CLIENTE LIKE %s
                   OR TELEFONE_CLIENTE LIKE %s
            '''
            like = f'%{filtro.FILTRO}%'
            params = [like, like, like]

        sql += ' LIMIT 200'

        rows = db.query_all(sql, tuple(params))

        retorno = [
            listaDeCliente(
                ID_CLIENTE=item['ID_CLIENTE'],
                NOME_CLIENTE=item['NOME_CLIENTE'],
                NOME_FANTASIA_CLIENTE='' if item['NOME_FANTASIA_CLIENTE'] is None else item['NOME_FANTASIA_CLIENTE'],
                TELEFONE_CLIENTE='' if item['TELEFONE_CLIENTE'] is None else item['TELEFONE_CLIENTE']
            )
            for item in rows
        ]

        return retorno

    async def editCliente(self, filtro: filtroCliente) -> editCliente:
        rec = db.query_one(
            f'SELECT {_COLUNAS_CLIENTE} FROM tb_cliente WHERE ID_CLIENTE = %s',
            (int(filtro.FILTRO),)
        )

        if rec is None:
            raise Exception('Cliente não encontrado na base')

        cliente = dadosCliente(
            ID_CLIENTE=rec['ID_CLIENTE'],
            NOME_CLIENTE='' if rec['NOME_CLIENTE'] is None else rec['NOME_CLIENTE'],
            CPF='' if rec['CPF'] is None else rec['CPF'],
            ENDERECO_CLIENTE=rec['ENDERECO_CLIENTE'],
            NUMERO_ENDERECO='' if rec['NUMERO_ENDERECO'] is None else rec['NUMERO_ENDERECO'],
            COMPLEMENTO_ENDERECO='' if rec['COMPLEMENTO_ENDERECO'] is None else rec['COMPLEMENTO_ENDERECO'],
            BAIRRO_CLIENTE='' if rec['BAIRRO_CLIENTE'] is None else rec['BAIRRO_CLIENTE'],
            CEP_CLIENTE='' if rec['CEP_CLIENTE'] is None else rec['CEP_CLIENTE'],
            MUNICIPIO_CLIENTE='' if rec['MUNICIPIO_CLIENTE'] is None else rec['MUNICIPIO_CLIENTE'],
            UF_CLIENTE='' if rec['UF_CLIENTE'] is None else rec['UF_CLIENTE'],
            TELEFONE_CLIENTE='' if rec['TELEFONE_CLIENTE'] is None else rec['TELEFONE_CLIENTE'],
            EMAIL_CLIENTE='' if rec['EMAIL_CLIENTE'] is None else rec['EMAIL_CLIENTE'],
            ID_EMPRESA=0 if rec['ID_EMPRESA'] is None else rec['ID_EMPRESA'],
            IE='' if rec['IE'] is None else rec['IE'],
            BLACK_LIST=0 if rec['BLACK_LIST'] is None else rec['BLACK_LIST'],
            NOME_FANTASIA_CLIENTE='' if rec['NOME_FANTASIA_CLIENTE'] is None else rec['NOME_FANTASIA_CLIENTE'],
            OBS_CLIENTE='' if rec['OBS_CLIENTE'] is None else rec['OBS_CLIENTE'],
            TAXA_ENTREGA=0 if rec['TAXA_ENTREGA'] is None else rec['TAXA_ENTREGA']
        )

        enderecos = db.query_all(
            f'SELECT {_COLUNAS_ENDERECO} FROM tb_endereco_cliente WHERE ID_CLIENTE = %s',
            (int(filtro.FILTRO),)
        )

        endereco = [
            dadosEndereco(
                ID_ENDERECO=item['ID_ENDERECO'],
                ID_CLIENTE=item['ID_CLIENTE'],
                ENDERECO='' if item['ENDERECO'] is None else item['ENDERECO'],
                NUMERO_ENDERECO='' if item['NUMERO_ENDERECO'] is None else item['NUMERO_ENDERECO'],
                COMPLEMENTO_ENDERECO='' if item['COMPLEMENTO_ENDERECO'] is None else item['COMPLEMENTO_ENDERECO'],
                BAIRRO='' if item['BAIRRO'] is None else item['BAIRRO'],
                CEP='' if item['CEP'] is None else item['CEP'],
                MUNICIPIO='' if item['MUNICIPIO'] is None else item['MUNICIPIO'],
                UF='' if item['UF'] is None else item['UF'],
                ID_EMPRESA=0 if item['ID_EMPRESA'] is None else item['ID_EMPRESA'],
                LATITUDE=0 if item['LATITUDE'] is None else item['LATITUDE'],
                LONGITUDE=0 if item['LONGITUDE'] is None else item['LONGITUDE']
            )
            for item in enderecos
        ]

        return editCliente(
            cliente=cliente,
            endereco=endereco
        )
