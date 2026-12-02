from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import List
from dateutil.relativedelta import relativedelta

from base.qBase import qBase
import infra.db as db
from base.mapTable import mapFechamentoCaixa, mapEmpresa, mapPedido

from models.aberturaCaixa import aberturaCaixa
from models.consistenciasCaixa import consistenciasCaixa
from models.dadosFechamento import dadosFechamento
from models.fechamentoCaixa import fechamentoCaixa
from models.filtroCAIXA import filtroCAIXA
from models.filtroFormasPagtoCaixa import filtroFormasPagtoCaixa
from models.formaPagtoCaixa import formaPagtoCaixa
from models.listaDeCaixa import listaDeCaixa
from models.listaDePagamentos import listaDePagamentos
from models.listaDeUsuario import listaDeUsuario
from models.nsu import nsu
from models.pedidoCaixa import pedidoCaixa
from models.pedidosPorStatus import pedidosPorStatus
from models.resumoFechamento import resumoFechamento
from models.resumoFormaPagto import ResumoFormaPagto
from models.resumoFormaPagtoOrigem import ResumoFormaPagtoOrigem
from models.resumoOrigem import ResumoOrigem
from models.senhaReset import senhaReset
from models.totaisPorFormaPagto import totaisPorFormaPagto
from models.ultimosCaixas import ultimosCaixas
from models.viasImpressao import viasImpressao

from cfg.config import Config

@dataclass
class _DadosAbertura:
    ABERTURA: float
    SANGRIA: float
    REFORCO: float

class Caixa:

    def __init__(self):
        self.qBase = qBase()
        self.idPlanoPagtoFuturo = "1.0.2"

    async def gravaAberturaCaixa(self, dados: aberturaCaixa) -> int:
        # Hora do servidor (fuso de Brasília -- os servidores rodam em UTC).
        # O DATA_ABERTURA vindo do frontend chegava em formatos diferentes
        # (MM/DD, sem hora, ISO) e quebrava o strptime.
        agora = datetime.now(ZoneInfo('America/Sao_Paulo')).replace(tzinfo=None, microsecond=0)

        with db.transaction() as conn:
            # Cada abertura grava um caixa novo, com a data/hora atual --
            # caixas antigos não fechados NÃO são reaproveitados. A única
            # exceção é o clique duplo / retry de rede: o FOR UPDATE
            # serializa as duas requisições e, se o mesmo usuário abriu um
            # caixa no último minuto, devolve esse em vez de duplicar.
            db.query_one_in(
                conn,
                'SELECT ID_USUARIO FROM tb_usuario WHERE ID_USUARIO = %s FOR UPDATE',
                (dados.ID_USUARIO,)
            )

            recente = db.query_all_in(
                conn,
                '''
                SELECT ID_ABERTURA
                FROM tb_abertura_caixa
                WHERE ID_USUARIO = %s
                  AND DATA_ABERTURA >= %s
                ORDER BY ID_ABERTURA DESC
                LIMIT 1
                ''',
                (dados.ID_USUARIO, agora - timedelta(seconds=60))
            )

            if recente:
                return int(recente[0]['ID_ABERTURA'])

            db.execute_in(conn, 'UPDATE tb_usuario SET CAIXA_DELIVERY = 0', ())

            db.execute_in(
                conn,
                'UPDATE tb_usuario SET CAIXA_DELIVERY = 1 WHERE ID_USUARIO = %s',
                (dados.ID_USUARIO,)
            )

            sql = '''
                INSERT INTO tb_abertura_caixa
                    (DATA_ABERTURA, VALOR_ABERTURA, VALOR_FECHAMENTO, ID_USUARIO, DATA_FECHAMENTO)
                VALUES (%s, %s, %s, %s, %s)
            '''
            params = (
                agora,
                dados.VALOR_ABERTURA,
                0,
                dados.ID_USUARIO,
                None,
            )

            idAbertura = db.execute_in(conn, sql, params)

        return int(idAbertura)

    async def listCaixa(self) -> List[listaDeCaixa]:

        hoje = datetime(
            datetime.now().year,
            datetime.now().month,
            datetime.now().day,
            0,
            0,
            0)

        ontem = hoje + relativedelta(days=-1)

        sql = '''
            SELECT a.ID_ABERTURA, a.DATA_ABERTURA, a.VALOR_ABERTURA, a.VALOR_FECHAMENTO,
                   a.ID_USUARIO, a.DATA_FECHAMENTO, u.NOME_USUARIO
            FROM tb_abertura_caixa a
            INNER JOIN tb_usuario u ON a.ID_USUARIO = u.ID_USUARIO
            WHERE a.DATA_ABERTURA >= %s
              AND a.VALOR_FECHAMENTO = 0
              AND NOT EXISTS (
                  SELECT 1 FROM tb_fechamento_caixa f WHERE f.ID_ABERTURA = a.ID_ABERTURA
              )
        '''

        rows = db.query_all(sql, (ontem,))

        retorno = [
            listaDeCaixa(
                ID_ABERTURA=item['ID_ABERTURA'],
                DATA_ABERTURA=datetime.strftime(item['DATA_ABERTURA'], '%d/%m/%Y %H:%M') if item['DATA_ABERTURA'] is not None else '',
                VALOR_ABERTURA=float(item['VALOR_ABERTURA']),
                VALOR_FECHAMENTO=float(item['VALOR_FECHAMENTO']) if item['VALOR_FECHAMENTO'] is not None else 0.00,
                USUARIO=item['NOME_USUARIO'],
                DATA_FECHAMENTO=self.buscaFechamento(item['ID_ABERTURA'])
            ) for item in rows
        ]

        return retorno

    async def listCaixaAbertos(self) -> List[listaDeCaixa]:

        hoje = datetime(
            datetime.now().year,
            datetime.now().month,
            datetime.now().day,
            0,
            0,
            0)

        ontem = hoje + relativedelta(days=-1)

        sql = '''
            SELECT a.ID_ABERTURA, a.DATA_ABERTURA, a.VALOR_ABERTURA, a.VALOR_FECHAMENTO,
                   a.ID_USUARIO, a.DATA_FECHAMENTO, u.NOME_USUARIO
            FROM tb_abertura_caixa a
            INNER JOIN tb_usuario u ON a.ID_USUARIO = u.ID_USUARIO
            WHERE a.DATA_ABERTURA >= %s AND a.VALOR_FECHAMENTO = 0
        '''

        rows = db.query_all(sql, (ontem,))

        retorno = [
            listaDeCaixa(
                ID_ABERTURA=item['ID_ABERTURA'],
                DATA_ABERTURA=datetime.strftime(item['DATA_ABERTURA'], '%d/%m/%Y %H:%M') if item['DATA_ABERTURA'] is not None else '',
                VALOR_ABERTURA=float(item['VALOR_ABERTURA']),
                VALOR_FECHAMENTO=float(item['VALOR_FECHAMENTO']) if item['VALOR_FECHAMENTO'] is not None else 0.00,
                USUARIO=item['NOME_USUARIO'],
                DATA_FECHAMENTO=self.buscaFechamento(item['ID_ABERTURA'])
            ) for item in rows
        ]

        return retorno

    async def listCaixasEmAberto(self) -> List[listaDeCaixa]:
        rows = db.query_all(
            '''
            SELECT a.ID_ABERTURA, a.DATA_ABERTURA, a.VALOR_ABERTURA, a.VALOR_FECHAMENTO,
                   u.NOME_USUARIO
            FROM tb_abertura_caixa a
            INNER JOIN tb_usuario u ON a.ID_USUARIO = u.ID_USUARIO
            WHERE a.VALOR_FECHAMENTO = 0
              AND NOT EXISTS (
                  SELECT 1 FROM tb_fechamento_caixa f WHERE f.ID_ABERTURA = a.ID_ABERTURA
              )
            ORDER BY a.DATA_ABERTURA DESC
            '''
        )

        return [
            listaDeCaixa(
                ID_ABERTURA=item['ID_ABERTURA'],
                DATA_ABERTURA=datetime.strftime(item['DATA_ABERTURA'], '%d/%m/%Y %H:%M') if item['DATA_ABERTURA'] is not None else '',
                VALOR_ABERTURA=float(item['VALOR_ABERTURA']),
                VALOR_FECHAMENTO=0.00,
                USUARIO=item['NOME_USUARIO'],
                DATA_FECHAMENTO=''
            ) for item in rows
        ]

    def buscaFechamento(self, idAbertura):
        rec = db.query_one(
            'SELECT DATA_FECHAMENTO FROM tb_fechamento_caixa WHERE ID_ABERTURA = %s',
            (idAbertura,)
        )

        return datetime.strftime(rec['DATA_FECHAMENTO'], '%d/%m/%Y %H:%M') if rec is not None else ''

    async def listUsuario(self) -> List[listaDeUsuario]:
        rows = db.query_all(
            'SELECT ID_USUARIO, NOME_USUARIO FROM tb_usuario WHERE USUARIO_ATIVO = %s ORDER BY NOME_USUARIO',
            (1,)
        )

        retorno = [
            listaDeUsuario(
                ID_USUARIO=item['ID_USUARIO'],
                NOME_USUARIO=item['NOME_USUARIO']
            ) for item in rows
        ]

        return retorno

    async def getCaixa(self, filtro: filtroCAIXA) -> listaDeCaixa:
        sql = '''
            SELECT a.ID_ABERTURA, a.DATA_ABERTURA, a.VALOR_ABERTURA, a.VALOR_FECHAMENTO,
                   a.ID_USUARIO, a.DATA_FECHAMENTO, u.NOME_USUARIO
            FROM tb_abertura_caixa a
            INNER JOIN tb_usuario u ON a.ID_USUARIO = u.ID_USUARIO
            WHERE a.ID_ABERTURA = %s
        '''

        rec = db.query_one(sql, (filtro.ID_CAIXA,))

        retorno = listaDeCaixa(
            ID_ABERTURA=rec['ID_ABERTURA'],
            DATA_ABERTURA=datetime.strftime(rec['DATA_ABERTURA'], '%d/%m/%Y %H:%M'),
            VALOR_ABERTURA=float(rec['VALOR_ABERTURA']),
            VALOR_FECHAMENTO=float(rec['VALOR_FECHAMENTO']) if rec['VALOR_FECHAMENTO'] is not None else 0,
            USUARIO=rec['NOME_USUARIO'],
            DATA_FECHAMENTO=self.buscaFechamento(rec['ID_ABERTURA'])
        )

        return retorno

    async def busca_Formas_de_Pagto_no_Caixa(self, filtro: filtroFormasPagtoCaixa) -> List[formaPagtoCaixa]:
        sql = '''
            SELECT p.NUMERO_PEDIDO, p.STATUS_PEDIDO, p.ID_CAIXA, a.FORMA_PAGTO
            FROM tb_pedido_pagamento a
            INNER JOIN tb_pedido p ON a.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
        '''

        rows = db.query_all(sql, (3, filtro.ID_CAIXA))

        x = set(
            [item['FORMA_PAGTO'] for item in rows]
        )

        lista = sorted(
            [formaPagtoCaixa(DESCRICAO_FORMA=item) for item in x],
            key=lambda e: e.DESCRICAO_FORMA
        )

        retorno = [
            formaPagtoCaixa(
                DESCRICAO_FORMA=item.DESCRICAO_FORMA
            ) for item in lista]

        return retorno

    def calcula_Totais_Por_Forma_Pagto(self, filtro: filtroFormasPagtoCaixa) -> totaisPorFormaPagto:
        sql = '''
            SELECT pg.FORMA_PAGTO, SUM(pg.VALOR_PAGO) AS TOTAL_PAGO
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s AND pg.FORMA_PAGTO = %s
            GROUP BY pg.FORMA_PAGTO
        '''
        params = (3, filtro.ID_CAIXA, filtro.FORMA_PAGTO)

        totais = db.query_all(sql, params)

        sql2 = '''
            SELECT SUM(p.TROCO) AS TROCO, SUM(p.DESCONTO) AS DESCONTO
            FROM tb_pedido p
            INNER JOIN tb_pedido_pagamento pg ON p.NUMERO_PEDIDO = pg.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s AND pg.FORMA_PAGTO = %s
        '''

        descontos_e_Troco = db.query_all(sql2, params)

        recTroco = descontos_e_Troco[0]

        totalGeral = self.get_Total_Geral_Caixa(filtro)

        valorAbertura = db.query_one(
            'SELECT VALOR_ABERTURA FROM tb_abertura_caixa WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )['VALOR_ABERTURA']

        retorno = totaisPorFormaPagto(
            FORMA_PAGTO="DINHEIRO",
            TROCO=0.00,
            TOTAL_PAGTO=0.00,
            DESCONTO=0.00,
            SANGRIA=0,
            REFORCO=0,
            TOTAL_FINAL=0,
            VALOR_FECHAMENTO=0,
            DIFERENCA=0,
            TOTAL_GERAL=totalGeral,
            VALOR_ABERTURA=float(valorAbertura)
        )

        try:
            retorno = [
                totaisPorFormaPagto(
                    FORMA_PAGTO=item['FORMA_PAGTO'],
                    TROCO=float(recTroco['TROCO']) if recTroco['TROCO'] is not None else 0.00,
                    TOTAL_PAGTO=float(item['TOTAL_PAGO'] or 0) - (float(recTroco['TROCO']) if recTroco['TROCO'] is not None else 0.00),
                    DESCONTO=float(recTroco['DESCONTO'])
                    if recTroco['DESCONTO'] is not None
                    else 0.00,
                    SANGRIA=0,
                    REFORCO=0,
                    TOTAL_FINAL=0,
                    VALOR_FECHAMENTO=0,
                    DIFERENCA=0,
                    TOTAL_GERAL=totalGeral,
                    VALOR_ABERTURA=float(valorAbertura)
                )
                for item in totais
            ][0]
        except:
            pass

        if "DINHEIRO" in filtro.FORMA_PAGTO.upper():
            sangrias = db.query_all(
                'SELECT SUM(VALOR_SANGRIA) AS TOTAL FROM tb_sangria WHERE ID_ABERTURA = %s',
                (filtro.ID_CAIXA,)
            )

            reforcos = db.query_all(
                'SELECT SUM(VALOR_REFORCO) AS TOTAL FROM tb_reforco_caixa WHERE ID_ABERTURA = %s',
                (filtro.ID_CAIXA,)
            )

            fechamento = db.query_all(
                '''
                SELECT DIFERENCA, VALOR_FECHAMENTO, DATA_FECHAMENTO
                FROM tb_fechamento_caixa
                WHERE ID_ABERTURA = %s AND FORMA_PAGTO = %s
                ''',
                (filtro.ID_CAIXA, filtro.FORMA_PAGTO)
            )

            rec = sangrias[0]['TOTAL']
            retorno.SANGRIA = float(rec) if rec is not None else 0.00

            rec = reforcos[0]['TOTAL']
            retorno.REFORCO = float(rec) if rec is not None else 0.00

            retorno.DIFERENCA = float(fechamento[0]['DIFERENCA']) if len(fechamento) > 0 else 0
            retorno.VALOR_FECHAMENTO = float(fechamento[0]['VALOR_FECHAMENTO']) if len(fechamento) > 0 else 0

        retorno.TOTAL_FINAL = (
            (retorno.TOTAL_PAGTO + retorno.REFORCO) - retorno.SANGRIA
        ) #- retorno.TROCO

        retorno.TOTAL_FINAL = round(retorno.TOTAL_FINAL, 2)

        return retorno

    def get_Totais_Por_Forma_Pagto(self, filtro: filtroFormasPagtoCaixa):

        retorno = self.calcula_Totais_Por_Forma_Pagto(filtro)

        return self.qBase.toRoute(retorno.__dict__, 200)

    def get_Total_Geral_Caixa(self, filtro: filtroFormasPagtoCaixa) -> float:
        params = (3, filtro.ID_CAIXA)

        totalDePagamentos = db.query_all(
            '''
            SELECT SUM(pg.VALOR_PAGO) AS VALOR_PAGO
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
            ''',
            params
        )[0]

        try:
            totalDePagamentos = float(totalDePagamentos['VALOR_PAGO'])
        except:
            totalDePagamentos = 0.00

        Troco = db.query_all(
            '''
            SELECT SUM(p.TROCO) AS TROCO
            FROM tb_pedido p
            INNER JOIN tb_pedido_pagamento pg ON p.NUMERO_PEDIDO = pg.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
            ''',
            params
        )

        try:
            Troco = float(Troco[0]['TROCO'])
        except:
            Troco = 0.00

        sangrias = db.query_all(
            'SELECT SUM(VALOR_SANGRIA) AS TOTAL FROM tb_sangria WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        reforcos = db.query_all(
            'SELECT SUM(VALOR_REFORCO) AS TOTAL FROM tb_reforco_caixa WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        rec = sangrias[0]['TOTAL']
        SANGRIA = float(rec) if rec is not None else 0.00

        rec = reforcos[0]['TOTAL']
        REFORCO = float(rec) if rec is not None else 0.00

        TOTAL_FINAL = ((totalDePagamentos + REFORCO) - SANGRIA) - Troco

        return round(TOTAL_FINAL, 2)

    async def verificaCaixaAberto(self, filtro: filtroFormasPagtoCaixa) -> bool:
        # Checa por FORMA_PAGTO, não pela abertura como um todo -- o
        # fechamento é feito forma por forma (uma linha em
        # tb_fechamento_caixa por FORMA_PAGTO), então uma abertura só está
        # "sem essa forma ainda fechada" se não houver fechamento prévio
        # para ESSA forma especificamente. Antes checava se não havia
        # fechamento nenhum pra abertura inteira, o que bloqueava fechar a
        # segunda forma (ex.: débito) depois de já ter fechado a primeira
        # (ex.: dinheiro).
        abertura = db.query_all(
            'SELECT ID_ABERTURA FROM tb_abertura_caixa WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        fechamento = db.query_all(
            'SELECT ID_FECHAMENTO FROM tb_fechamento_caixa WHERE ID_ABERTURA = %s AND FORMA_PAGTO = %s',
            (filtro.ID_CAIXA, filtro.FORMA_PAGTO)
        )

        return len(abertura) > 0 and len(fechamento) == 0

    async def listaPagamentosPorForma(self, filtro: filtroFormasPagtoCaixa) -> List[listaDePagamentos]:
        sql = '''
            SELECT p.NUMERO_PEDIDO, p.DATA_HORA, p.STATUS_PEDIDO, p.NOME_CLIENTE, p.TOTAL_PEDIDO,
                   pg.VALOR_PAGO, pg.CODIGO_NSU, pg.ID_PAGAMENTO, pg.VALOR_PAGO_STONE
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.ID_CAIXA = %s AND pg.FORMA_PAGTO = %s AND p.STATUS_PEDIDO = %s
        '''

        rows = db.query_all(sql, (filtro.ID_CAIXA, filtro.FORMA_PAGTO, 3))

        retorno = [
            listaDePagamentos(
                NUMERO_PEDIDO=item['NUMERO_PEDIDO'],
                DATA_HORA=datetime.strftime(item['DATA_HORA'], '%d/%m/%Y %H:%M'),
                STATUS_PEDIDO=Config.getStatus(item),
                CLIENTE=item['NOME_CLIENTE'],
                TOTAL_PEDIDO=0.00 if item['TOTAL_PEDIDO'] is None else float(item['TOTAL_PEDIDO']),
                TOTAL_PAGO=0.00 if item['VALOR_PAGO'] is None else float(item['VALOR_PAGO']),
                CODIGO_NSU='' if item['CODIGO_NSU'] is None else item['CODIGO_NSU'],
                ID_PAGAMENTO=item['ID_PAGAMENTO'],
                VALOR_PAGO_STONE=0 if item['VALOR_PAGO_STONE'] is None else float(item['VALOR_PAGO_STONE'])
            )
            for item in rows
        ]

        return retorno

    async def gravaNSU(self, dados: nsu):
        db.execute(
            'UPDATE tb_pedido_pagamento SET CODIGO_NSU = %s WHERE ID_PAGAMENTO = %s',
            (dados.NSU, dados.ID_PAGAMENTO)
        )

    async def gravaFechamentoCaixa(self, dados: fechamentoCaixa) -> dadosFechamento:
        with db.transaction() as conn:
            sql = '''
                INSERT INTO tb_fechamento_caixa
                    (ID_ABERTURA, FORMA_PAGTO, VALOR_FECHAMENTO, DATA_FECHAMENTO, DIFERENCA,
                     ID_FECHAMENTO_LOCAL, ID_TERMINAL)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            '''
            params = (
                dados.ID_ABERTURA,
                dados.FORMA_PAGTO,
                dados.VALOR_FECHAMENTO,
                datetime.strptime(dados.DATA_FECHAMENTO, '%d/%m/%Y %H:%M'),
                dados.DIFERENCA,
                0,
                0,
            )

            idFechamento = db.execute_in(conn, sql, params)

            db.execute_in(
                conn,
                '''
                UPDATE tb_abertura_caixa
                SET VALOR_FECHAMENTO = %s, DATA_FECHAMENTO = %s
                WHERE ID_ABERTURA = %s
                ''',
                (
                    dados.VALOR_FECHAMENTO,
                    datetime.strptime(dados.DATA_FECHAMENTO, '%d/%m/%Y %H:%M'),
                    dados.ID_ABERTURA,
                )
            )

        retorno = dadosFechamento(
            ID_FECHAMENTO=idFechamento,
            FORMA_PAGTO=dados.FORMA_PAGTO,
            DATA_FECHAMENTO=dados.DATA_FECHAMENTO,
            VALOR_FECHAMENTO=dados.VALOR_FECHAMENTO,
            DIFERENCA=dados.DIFERENCA
        )

        return retorno

    async def get_Totais_Fechamento(self, filtro: filtroFormasPagtoCaixa) -> List[dadosFechamento]:
        rows = db.query_all(
            'SELECT * FROM tb_fechamento_caixa WHERE ID_ABERTURA = %s AND FORMA_PAGTO = %s',
            (filtro.ID_CAIXA, filtro.FORMA_PAGTO),
            map_cls=mapFechamentoCaixa
        )

        retorno = [
            dadosFechamento(
                ID_FECHAMENTO=record.ID_FECHAMENTO if record.ID_FECHAMENTO is not None else 0,
                FORMA_PAGTO=filtro.FORMA_PAGTO,
                DATA_FECHAMENTO=datetime.strftime(record.DATA_FECHAMENTO, '%d/%m/%Y %H:%M') if record.DATA_FECHAMENTO is not None else '',
                VALOR_FECHAMENTO=float(record.VALOR_FECHAMENTO) if record.VALOR_FECHAMENTO is not None else 0,
                DIFERENCA=float(record.DIFERENCA) if record.DIFERENCA is not None else 0
            )

        for record in rows]

        return retorno

    async def setImpressaoCaixa(self, filtro: filtroFormasPagtoCaixa):
        db.execute(
            'UPDATE tb_abertura_caixa SET IMPRESSAO = %s WHERE ID_ABERTURA = %s',
            (1 if filtro.NUMERO_IMPRESSORA == 0 else filtro.NUMERO_IMPRESSORA, filtro.ID_CAIXA)
        )

    async def get_Inconsistencias_Caixa(self, filtro: filtroFormasPagtoCaixa) -> List[consistenciasCaixa]:
        empresa = db.query_one('SELECT * FROM tb_empresa', map_cls=mapEmpresa)

        # NOTA: tb_empresa não tem coluna HORA_INICIAL (base/mapTable.py::mapEmpresa
        # não a declara) — isso já quebrava aqui antes da migração. Preservado como
        # "não configurado" (getattr com default None) em vez de deixar o AttributeError
        # estourar, para cair no fluxo de erro amigável já existente logo abaixo
        # (bug aprovado para correção pelo usuário).
        horaInicial = getattr(empresa, 'HORA_INICIAL', None)

        datahoraInicial = None

        try:
            datahoraInicial = datetime.today() + timedelta(
                hours=int(horaInicial[0:2]),
                minutes=int(horaInicial[3:2])
            )
        except:
            pass

        if not isinstance(datahoraInicial, datetime):
            raise Exception('Horário inicial de funcionamento da loja não foi cadastrado')

        dataHoraFinal = datetime.now() + timedelta(minutes=1)

        pedidosNoPeriodo = db.query_all(
            'SELECT * FROM tb_pedido WHERE DATA_HORA >= %s AND DATA_HORA < %s AND STATUS_PEDIDO = %s',
            (datahoraInicial, dataHoraFinal, 3),
            map_cls=mapPedido
        )

        numeroDeCaixas = list(
            dict.fromkeys(
                [item.ID_CAIXA for item in pedidosNoPeriodo]
            )
        )

        retorno = []

        # Bug pré-existente corrigido: comparava a lista inteira (`numeroDeCaixas > 1`,
        # que nunca roda em Python 3 — TypeError) em vez da contagem de caixas distintos.
        if len(numeroDeCaixas) > 1:
            periodo = f'{datetime.strftime(datahoraInicial, "%d/%m/%Y %H:%M")} até {datetime.strftime(dataHoraFinal, "%d/%m/%Y %H:%M")}'

            retorno.append(
                consistenciasCaixa(
                    DATA_HORA=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
                    DESCRICAO=f'Existem {len(numeroDeCaixas)} caixa(s) aberto(s) no período de {periodo}'
                )
            )

        porStatus = db.query_all(
            '''
            SELECT STATUS_PEDIDO, COUNT(NUMERO_PEDIDO) AS NUMERO_DE_PEDIDOS
            FROM tb_pedido
            WHERE ID_CAIXA = %s AND STATUS_PEDIDO = %s
            GROUP BY STATUS_PEDIDO
            ''',
            (filtro.ID_CAIXA, 3)
        )

        grouped = [
            pedidosPorStatus(
                STATUS=Config.getStatus(item),
                COUNT=item['NUMERO_DE_PEDIDOS']
            )
            for item in porStatus
        ]

        if len(grouped) > 1:
            retorno.append(
                consistenciasCaixa(
                    DATA_HORA=datetime.strftime(datetime.now(), '%d/%m/%Y %H:%M'),
                    DESCRICAO='\n'.join([
                        f'{item.STATUS_PEDIDO}: {item.NUMERO_DE_PEDIDOS}'
                        for item in grouped
                    ])
                )
            )

        return retorno

    async def listaUltimosCaixas(self) -> List[ultimosCaixas]:
        hoje = datetime(
            datetime.now().year,
            datetime.now().month,
            datetime.now().day,
            0,
            0,
            0
        )

        ontem = hoje + relativedelta(days=-30)

        sql = '''
            SELECT a.ID_ABERTURA, a.DATA_ABERTURA, a.VALOR_ABERTURA, a.VALOR_FECHAMENTO,
                   u.NOME_USUARIO, a.DATA_FECHAMENTO
            FROM tb_abertura_caixa a
            INNER JOIN tb_usuario u ON a.ID_USUARIO = u.ID_USUARIO
            WHERE a.DATA_ABERTURA >= %s
        '''

        rows = db.query_all(sql, (ontem,))

        retorno = [
            ultimosCaixas(
                ID_ABERTURA=item['ID_ABERTURA'],
                DATA_ABERTURA=datetime.strftime(item['DATA_ABERTURA'], '%d/%m/%Y %H:%M') if item['DATA_ABERTURA'] is not None else ''
            ) for item in rows]

        return retorno

    async def alteraCaixaDoPedido(self, dados: pedidoCaixa):
        with db.transaction() as conn:
            db.execute_in(
                conn,
                'UPDATE tb_pedido SET ID_CAIXA = %s WHERE NUMERO_PEDIDO = %s',
                (dados.ID_CAIXA, dados.NUMERO_PEDIDO)
            )

            db.execute_in(
                conn,
                'UPDATE tb_pedido_pagamento SET ID_CAIXA = %s WHERE NUMERO_PEDIDO = %s',
                (dados.ID_CAIXA, dados.NUMERO_PEDIDO)
            )

    async def atualizaViasImpressao(self, vias: viasImpressao):
        db.execute(
            'UPDATE tb_empresa SET VIAS_IMPRESSAO = %s',
            (str(vias.VIAS),)
        )

    async def getDadosAbertura(self, filtro: filtroCAIXA) -> _DadosAbertura:
        """Reconstruído durante a migração: era chamado por
        calculaCaixaPorFormaPagto mas nunca existiu na classe (a rota sempre
        estourava AttributeError). Implementado seguindo o mesmo padrão já
        usado em calcula_Totais_Por_Forma_Pagto/get_Total_Geral_Caixa: valor
        de abertura de tb_abertura_caixa, sangria/reforço somados do caixa.
        Vale confirmar com quem conhece a regra de negócio se é isso mesmo
        que se espera aqui.
        """
        abertura = db.query_one(
            'SELECT VALOR_ABERTURA FROM tb_abertura_caixa WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        sangria = db.query_one(
            'SELECT SUM(VALOR_SANGRIA) AS TOTAL FROM tb_sangria WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        reforco = db.query_one(
            'SELECT SUM(VALOR_REFORCO) AS TOTAL FROM tb_reforco_caixa WHERE ID_ABERTURA = %s',
            (filtro.ID_CAIXA,)
        )

        return _DadosAbertura(
            ABERTURA=float(abertura['VALOR_ABERTURA']) if abertura is not None and abertura['VALOR_ABERTURA'] is not None else 0.00,
            SANGRIA=float(sangria['TOTAL']) if sangria is not None and sangria['TOTAL'] is not None else 0.00,
            REFORCO=float(reforco['TOTAL']) if reforco is not None and reforco['TOTAL'] is not None else 0.00,
        )

    async def calculaCaixaPorFormaPagto(
        self, filtro: filtroCAIXA
        ) -> List[ResumoFormaPagto]:
        retorno = []

        dinheiro = "DINHEIRO"

        params = (3, filtro.ID_CAIXA)

        totais = db.query_all(
            '''
            SELECT pg.FORMA_PAGTO, SUM(pg.VALOR_PAGO) AS TOTAL_PAGO
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
            GROUP BY pg.FORMA_PAGTO
            ''',
            params
        )

        dadosDinheiro = await self.getDadosAbertura(filtro)

        troco = sum(
            [
                float(item['TROCO'])
                for item in db.query_all(
                    '''
                    SELECT p.TROCO
                    FROM tb_pedido p
                    INNER JOIN tb_pedido_pagamento pg ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
                    WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
                    ''',
                    params
                )
            ]
        )

        if not isinstance(troco, float):
            troco = 0.00

        for item in totais:
            total = float(item['TOTAL_PAGO']) if item['TOTAL_PAGO'] is not None else 0

            if item['FORMA_PAGTO'] == dinheiro:
                total = (
                    dadosDinheiro.ABERTURA + float(item['TOTAL_PAGO']) + dadosDinheiro.REFORCO
                ) - dadosDinheiro.SANGRIA - troco

            fechamento = db.query_all(
                '''
                SELECT DATA_FECHAMENTO, VALOR_FECHAMENTO
                FROM tb_fechamento_caixa
                WHERE ID_ABERTURA = %s AND FORMA_PAGTO = %s
                ''',
                (filtro.ID_CAIXA, item['FORMA_PAGTO'])
            )

            dHoraFechamento = ""
            valorFechamento = 0

            for item1 in fechamento:
                dHoraFechamento = (
                    self.qBase.TrataDataHora(item1['DATA_FECHAMENTO'])
                    if item1['DATA_FECHAMENTO'] is not None
                    else ""
                )

                valorFechamento = (
                    float(item1['VALOR_FECHAMENTO'])
                    if item1['VALOR_FECHAMENTO'] is not None
                    else 0.00
                )

            diferenca = valorFechamento - total if valorFechamento > 0.00 else 0.00

            retorno.append(
                ResumoFormaPagto(
                    FORMA_PAGTO=item['FORMA_PAGTO'],
                    ABERTURA=dadosDinheiro.ABERTURA
                    if item['FORMA_PAGTO'] == dinheiro
                    else 0,
                    VALOR_VENDA=float(item['TOTAL_PAGO'])
                    if item['TOTAL_PAGO'] is not None
                    else 0,
                    DESCONTO=0,
                    SANGRIA=dadosDinheiro.SANGRIA
                    if item['FORMA_PAGTO'] == dinheiro
                    else 0,
                    REFORCO=dadosDinheiro.REFORCO
                    if item['FORMA_PAGTO'] == dinheiro
                    else 0,
                    TOTAL=total,
                    DIFERENCA=diferenca,
                    DATA_HORA_FECHAMENTO=dHoraFechamento,
                    VALOR_FECHAMENTO=valorFechamento,
                    TROCO=troco,
                )
            )

        return retorno

    async def calculaCaixaPorOrigem(self, filtro: filtroCAIXA) -> List[ResumoOrigem]:
        sql = '''
            SELECT pg.ORIGEM, SUM(pg.VALOR_PAGO) AS TOTAL_PAGO
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
            GROUP BY pg.ORIGEM
        '''

        totais = db.query_all(sql, (3, filtro.ID_CAIXA))

        retorno = [
            ResumoOrigem(
                ORIGEM=item['ORIGEM'],
                ABERTURA=0,
                VALOR_VENDA=float(item['TOTAL_PAGO'])
                if item['TOTAL_PAGO'] is not None
                else 0,
                DESCONTO=0,
                SANGRIA=0,
                REFORCO=0,
                TOTAL=float(item['TOTAL_PAGO']) if item['TOTAL_PAGO'] is not None else 0,
                DIFERENCA=0,
                DATA_HORA_FECHAMENTO="",
                VALOR_FECHAMENTO=0,
                TROCO=0,
            )
            for item in totais
        ]

        return retorno

    def getTrocoOrigem(self, filtro: filtroCAIXA, ORIGEM: str) -> float:
        somaTroco = db.query_all(
            'SELECT NUMERO_PEDIDO, TROCO FROM tb_pedido WHERE STATUS_PEDIDO = %s AND ID_CAIXA = %s AND ORIGEM = %s',
            (3, filtro.ID_CAIXA, ORIGEM)
        )

        return sum(
            [float(item['TROCO']) for item in somaTroco]
        )

    async def calculaCaixaPorFormaPagtoOrigem(
        self, filtro: filtroCAIXA
        ) -> List[ResumoFormaPagtoOrigem]:
        sql = '''
            SELECT pg.FORMA_PAGTO, pg.ORIGEM, SUM(pg.VALOR_PAGO) AS TOTAL_PAGO
            FROM tb_pedido_pagamento pg
            INNER JOIN tb_pedido p ON pg.NUMERO_PEDIDO = p.NUMERO_PEDIDO
            WHERE p.STATUS_PEDIDO = %s AND p.ID_CAIXA = %s
            GROUP BY pg.FORMA_PAGTO, pg.ORIGEM
        '''

        totais = db.query_all(sql, (3, filtro.ID_CAIXA))

        retorno = [
            ResumoFormaPagtoOrigem(
                FORMA_PAGTO=item['FORMA_PAGTO'],
                ORIGEM=item['ORIGEM'],
                ABERTURA=0,
                VALOR_VENDA=float(item['TOTAL_PAGO'])
                if item['TOTAL_PAGO'] is not None
                else 0,
                DESCONTO=0,
                SANGRIA=0,
                REFORCO=0,
                TOTAL=float(item['TOTAL_PAGO']) if item['TOTAL_PAGO'] is not None else 0,
                DIFERENCA=0,
                DATA_HORA_FECHAMENTO="",
                VALOR_FECHAMENTO=0,
                TROCO=self.getTrocoOrigem(filtro, item['ORIGEM'])
            )
            for item in totais
        ]

        for item in retorno:
            item.VALOR_VENDA -= item.TROCO

        return retorno

    async def getResumoImpressaoFechamento(self, filtro: filtroCAIXA) -> dict:
        caixa = await self.getCaixa(filtro)

        sangrias = db.query_all(
            '''
            SELECT DATA_SANGRIA, DESCRICAO_SANGRIA, VALOR_SANGRIA
            FROM tb_sangria
            WHERE ID_ABERTURA = %s
            ORDER BY DATA_SANGRIA
            ''',
            (filtro.ID_CAIXA,)
        )

        formas = await self.calculaCaixaPorFormaPagto(filtro)
        dadosDinheiro = await self.getDadosAbertura(filtro)

        for forma in formas:
            if forma.FORMA_PAGTO.upper() == 'DINHEIRO':
                forma.ABERTURA = dadosDinheiro.ABERTURA
                forma.SANGRIA = dadosDinheiro.SANGRIA
                forma.REFORCO = dadosDinheiro.REFORCO

        return {
            'DATA_ABERTURA': caixa.DATA_ABERTURA,
            'USUARIO': caixa.USUARIO,
            'FORMAS': formas,
            'ORIGENS': await self.calculaCaixaPorOrigem(filtro),
            'ORIGENS_FORMAS': await self.calculaCaixaPorFormaPagtoOrigem(filtro),
            'SANGRIAS': [
                {
                    'DATA_SANGRIA': datetime.strftime(item['DATA_SANGRIA'], '%d/%m/%Y %H:%M'),
                    'DESCRICAO_SANGRIA': item['DESCRICAO_SANGRIA'] or '',
                    'VALOR_SANGRIA': float(item['VALOR_SANGRIA'] or 0),
                }
                for item in sangrias
            ],
        }

    async def checaSenhaReset(self, dados: senhaReset) -> bool:
        passwordOk = db.query_one(
            'SELECT ID_USUARIO FROM tb_usuario WHERE SENHA_USUARIO = %s AND TIPO_USUARIO = %s',
            (dados.SENHA, 1)
        )

        return passwordOk is not None
