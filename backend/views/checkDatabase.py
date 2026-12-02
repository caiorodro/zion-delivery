import infra.db as db

class checkTables:
    def __init__(self):
        pass

    async def impactDatabase(self):

        sql = '''alter table tb_produto modify column CODIGO_IFOOD VARCHAR(50) null;'''

        db.execute(sql)
