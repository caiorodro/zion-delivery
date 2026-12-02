import json
import os

from models.prefServer import prefServer
from IFood.models.statusDePedido import statusDePedido
from infra.db import DB_HOST, DB_PORT, DB_NAME as _DB_NAME, DB_USER, DB_PASSWORD

class Config(object):
    DEBUG = False
    TESTING = False
    SECRET_KEY = os.getenv("SECRET_KEY") or __import__("secrets").token_hex(32)

    # Credenciais de banco: nunca em texto puro aqui — vêm do .env via infra/db.py.
    PORT_MYSQL = DB_PORT
    DB_SERVER_NAME = f"{DB_HOST}:{DB_PORT}"
    DB_NAME = _DB_NAME
    DB_USERNAME = DB_USER
    DB_PASSWORD = DB_PASSWORD

    ZIP_ADDRESS = 'http://127.0.0.1:1199/csv/'
    URL_PRODUTOS = 'app/templates/assets/images/'

    PDF_FILES = 'PDF'

    SESSION_COOKIE_SECURE = False
    URL_SERVER = '0.0.0.0'
    PORT_SERVER = 2002

    filePref = 'cfg/prefServer.json'
    objPref = None

    try:
        if os.path.exists(filePref):
            with open(filePref, 'r', encoding='utf-8') as fi:
                objPref = prefServer(**json.loads(fi.read()))

            URL_SERVER = objPref.SERVER
            PORT_SERVER = objPref.PORT

            # PORT_MYSQL/DB_SERVER_NAME aqui são só valores derivados/legado
            # (compatibilidade com cfg/prefServer.json existentes). A conexão
            # real ao banco é sempre via infra/db.py, que lê exclusivamente
            # do .env — este bloco não afeta mais qual porta MySQL é usada.
            PORT_MYSQL = objPref.PORT_MYSQL
            DB_SERVER_NAME = f"localhost:{PORT_MYSQL}"
    except Exception as ex:
        print(ex.args)

    ORIGEM_DELIVERY = (
        'Zé delivery',
        'IFood',
        'AnotaAi',
        'Goomer',
        'CardapioWeb',
        'Delivery próprio'
    )

    ORIGEM = (
        'Todos',
        'Zé delivery',
        'IFood',
        '99Food',
        'AnotaAi',
        'Goomer',
        'CardapioWeb',
        'Delivery próprio',
        'Balcão',
        'Delivery Direto'
    )

    STATUS = [
        statusDePedido(
            ID_STATUS=3,
            DESCRICAO='Finalizado'
        ),
        statusDePedido(
            ID_STATUS=5,
            DESCRICAO='Cancelado'
        ),
        statusDePedido(
            ID_STATUS=8,
            DESCRICAO='Em rota'
        ),
        statusDePedido(
            ID_STATUS=9,
            DESCRICAO='Motoboy retornando'
        ),
        statusDePedido(
            ID_STATUS=1,
            DESCRICAO='Enviado'
        ),
        statusDePedido(
            ID_STATUS=16,
            DESCRICAO='Pronto'
        )
    ]

    def getStatus(item):
        # `item` pode ser uma linha em dict (SELECT parcial via infra/db.py) ou um
        # objeto com atributo (map_cls de base/mapTable.py) — aceita os dois.
        status = item['STATUS_PEDIDO'] if isinstance(item, dict) else item.STATUS_PEDIDO

        list1 = list(
            filter(lambda e: e.ID_STATUS == status, Config.STATUS)
        )

        return list1[0].DESCRICAO if len(list1) > 0 else ''

class ProductionConfig(Config):
    pass

class DevelopmentConfig(Config):
    DEBUG = False
    TESTING = False
    SECRET_KEY = os.getenv("SECRET_KEY") or __import__("secrets").token_hex(32)

    # DB_SERVER_NAME / DB_NAME / DB_USERNAME / DB_PASSWORD: herdados de Config,
    # vindos do .env via infra/db.py — nunca texto puro aqui.

    ZIP_ADDRESS = 'http://127.0.0.1:1199/csv/'

    SESSION_COOKIE_SECURE = False
    URL_PRODUTOS = 'app/templates/assets/images/'

    URL_RELATORIOS = 'app/templates/PDF/'

class TestingConfig(Config):
    TESTING = True

    # DB_NAME de teste é diferente do de produção ("zion_thermo"); ajuste via
    # a variável de ambiente DB_NAME no .env usado ao rodar os testes.
    DB_NAME = os.getenv("DB_NAME_TESTE", "zion_thermo")

    ZIP_ADDRESS = 'http://127.0.0.1:1199/csv'

    SESSION_COOKIE_SECURE = False
