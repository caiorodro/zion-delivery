"""Importa o cardápio em PDF (ex.: Cardapio_Completo_Esfiha_de_Ouro.pdf) para
tb_familia_produto e tb_produto.

Layout esperado do PDF:
  - linha toda em MAIÚSCULAS (faixa preta)  -> família
  - linha do título do item
  - linha(s) de descrição
  - "R$ 10,00"  (ou "A partir de R$" + "80,00" na linha de baixo)
  - bebidas numa linha só: "Coca-Cola 2L R$ 16,00"

DESCRICAO_PRODUTO = "{FAMILIA} - {TITULO} {Descrição}" (cortado em 150).

Uso:
  # só lê o PDF e mostra o que encontrou (não conecta no banco)
  python scripts/importa_cardapio_pdf.py cardapio.pdf

  # simula no banco (faz tudo numa transação e dá rollback)
  python scripts/importa_cardapio_pdf.py cardapio.pdf --host 127.0.0.1 --user root --database zion_cliente --empresa 1

  # grava de verdade
  python scripts/importa_cardapio_pdf.py cardapio.pdf --host ... --database ... --empresa 1 --aplicar

  # servidor sem pypdfium2/pymysql: gera .sql aqui e roda lá com "mysql base < arquivo.sql"
  # (o arquivo termina em ROLLBACK = simulação; troque por COMMIT para gravar)
  python scripts/importa_cardapio_pdf.py cardapio.pdf --empresa 1 --sql cardapio.sql

Pode rodar de novo sem duplicar: família existente (mesmo nome + empresa) é
reaproveitada e produto com a mesma DESCRICAO_PRODUTO na empresa é pulado.

Dependências: pip install pypdfium2 pymysql
"""
import argparse
import getpass
import re
import sys
from dataclasses import dataclass

import pypdfium2

RE_PRECO = re.compile(r'^R\$\s*([\d.]+,\d{2})$')
RE_A_PARTIR = re.compile(r'^A partir de R\$\s*([\d.]+,\d{2})?$', re.IGNORECASE)
RE_LINHA_UNICA = re.compile(r'^(.+?)\s+R\$\s*([\d.]+,\d{2})$')
RE_VALOR = re.compile(r'^([\d.]+,\d{2})$')

# CODIGO_PRODUTO provisório; depois do insert vira o próprio ID_PRODUTO
MARCA_CODIGO = '#IMPORTANDO'

# cabeçalho/rodapé repetido nas páginas
IGNORAR = [
    re.compile(r'P[áa]gina\s+\d+\s*$', re.IGNORECASE),
    re.compile(r'^ESFIHA DE OURO$'),
    re.compile(r'^CARD[ÁA]PIO COMPLETO', re.IGNORECASE),
    re.compile(r'^Rela[çc][ãa]o elaborada', re.IGNORECASE),
]


@dataclass
class Item:
    familia: str
    titulo: str
    descricao: str
    preco: float

    @property
    def descricaoProduto(self) -> str:
        texto = f'{self.familia} - {self.titulo}'
        if self.descricao:
            texto += f' {self.descricao}'
        return texto[:150]


def valor(s: str) -> float:
    return float(s.replace('.', '').replace(',', '.'))


def ehFamilia(linha: str) -> bool:
    letras = [c for c in linha if c.isalpha()]
    return len(letras) >= 3 and all(c.isupper() for c in letras) and 'R$' not in linha


def linhasDoPdf(arquivo: str) -> list:
    pdf = pypdfium2.PdfDocument(arquivo)
    linhas = []
    for pagina in pdf:
        texto = pagina.get_textpage().get_text_range()
        for linha in texto.splitlines():
            linha = ' '.join(linha.split())
            if linha and not any(r.search(linha) for r in IGNORAR):
                linhas.append(linha)
    return linhas


def lerCardapio(arquivo: str) -> list:
    itens = []
    familia = None
    pendente = []   # título + descrição do item em andamento
    aguardandoValor = False

    def fecha(preco: float):
        if not familia:
            raise ValueError(f'item antes de qualquer família: {pendente}')
        if not pendente:
            raise ValueError(f'preço sem título na família {familia}')
        itens.append(Item(familia, pendente[0], ' '.join(pendente[1:]), preco))
        pendente.clear()

    for linha in linhasDoPdf(arquivo):
        if aguardandoValor:
            m = RE_VALOR.match(linha)
            if not m:
                raise ValueError(f'esperava valor depois de "A partir de R$", veio: {linha}')
            fecha(valor(m.group(1)))
            aguardandoValor = False
            continue

        if ehFamilia(linha):
            if pendente:
                raise ValueError(f'item sem preço antes da família {linha}: {pendente}')
            familia = linha
            continue

        m = RE_PRECO.match(linha)
        if m:
            fecha(valor(m.group(1)))
            continue

        m = RE_A_PARTIR.match(linha)
        if m:
            if m.group(1):
                fecha(valor(m.group(1)))
            else:
                aguardandoValor = True
            continue

        m = RE_LINHA_UNICA.match(linha)
        if m and not pendente:
            pendente.append(m.group(1))
            fecha(valor(m.group(2)))
            continue

        pendente.append(linha)

    if pendente:
        raise ValueError(f'sobrou item sem preço no fim do PDF: {pendente}')

    return itens


def gravar(itens: list, args):
    import pymysql

    senha = args.senha if args.senha is not None else getpass.getpass(f'Senha MySQL ({args.user}): ')
    conn = pymysql.connect(
        host=args.host, port=args.port, user=args.user, password=senha,
        database=args.database, charset='utf8mb4', autocommit=False,
    )
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute('SELECT ID_EMPRESA, NOME_FANTASIA FROM tb_empresa WHERE ID_EMPRESA = %s', (args.empresa,))
            empresa = cur.fetchone()
            if not empresa:
                raise SystemExit(f'ID_EMPRESA {args.empresa} não existe em {args.database}.tb_empresa')
            print(f'Empresa: {empresa["ID_EMPRESA"]} - {empresa["NOME_FANTASIA"]}')

            cur.execute('SELECT ID_TRIBUTO FROM tb_tributo ORDER BY ID_TRIBUTO LIMIT 1')
            rec = cur.fetchone()
            idTributo = rec['ID_TRIBUTO'] if rec else None

            familias = {}
            novasFamilias = novosProdutos = pulados = 0

            for ordem, item in enumerate(itens, start=1):
                if item.familia not in familias:
                    cur.execute(
                        'SELECT ID_FAMILIA FROM tb_familia_produto WHERE DESCRICAO_FAMILIA = %s AND ID_EMPRESA = %s',
                        (item.familia[:60], args.empresa),
                    )
                    rec = cur.fetchone()
                    if rec:
                        familias[item.familia] = rec['ID_FAMILIA']
                        print(f'  família já existe: {item.familia} (ID {rec["ID_FAMILIA"]})')
                    else:
                        cur.execute(
                            'INSERT INTO tb_familia_produto (DESCRICAO_FAMILIA, ID_EMPRESA, ICONE, TAMANHO_PIZZA, PREPARO_COZINHA) '
                            'VALUES (%s, %s, %s, %s, %s)',
                            (item.familia[:60], args.empresa, '#000000', '0', 0),
                        )
                        familias[item.familia] = cur.lastrowid
                        novasFamilias += 1
                        print(f'+ família: {item.familia} (ID {cur.lastrowid})')

                descricao = item.descricaoProduto
                cur.execute(
                    'SELECT ID_PRODUTO FROM tb_produto WHERE DESCRICAO_PRODUTO = %s AND ID_EMPRESA = %s',
                    (descricao, args.empresa),
                )
                if cur.fetchone():
                    pulados += 1
                    print(f'  já existe, pulando: {descricao}')
                    continue

                cur.execute(
                    '''
                    INSERT INTO tb_produto (
                        CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, DESCRICAO_DETALHADA,
                        PRECO_VENDA, PRECO_BALCAO, PRECO_DELIVERY, PRECO_CUSTO, PRECO_ATACADO,
                        PRODUTO_ATIVO, ID_TRIBUTO, ID_FAMILIA, ID_EMPRESA, ORDEM_RELEVANCIA,
                        ARQUIVO_FOTO, ARQUIVO2_FOTO, NCM, CFOP, CODIGO_ZE_DELIVERY, METADE, UM_TERCO,
                        DESCRICAO_ESTOQUE_ZE, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ,
                        DOSE_ML, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI
                    ) VALUES (
                        %s, '', %s, %s,
                        %s, %s, %s, 0, 0,
                        1, %s, %s, %s, %s,
                        '', '', '', '', 0, 0, 0,
                        '', 0, '', '', '',
                        0, '', '', 0, '', ''
                    )
                    ''',
                    (
                        MARCA_CODIGO, descricao, f'{item.titulo} {item.descricao}'.strip()[:500],
                        item.preco, item.preco, item.preco,
                        idTributo, familias[item.familia], args.empresa, ordem,
                    ),
                )
                idProduto = cur.lastrowid
                cur.execute('UPDATE tb_produto SET CODIGO_PRODUTO = %s WHERE ID_PRODUTO = %s', (str(idProduto), idProduto))
                print(f'+ [{idProduto}] {descricao}  R$ {item.preco:.2f}')
                novosProdutos += 1

        if args.aplicar:
            conn.commit()
            print(f'\nGRAVADO: {novasFamilias} famílias novas, {novosProdutos} produtos novos, {pulados} já existiam.')
        else:
            conn.rollback()
            print(f'\nSIMULAÇÃO (rollback): {novasFamilias} famílias novas, {novosProdutos} produtos novos, '
                  f'{pulados} já existiam. Rode com --aplicar para gravar.')
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def sqlStr(s) -> str:
    if s is None:
        return 'NULL'
    return "'" + str(s).replace('\\', '\\\\').replace("'", "''") + "'"


def gerarSql(itens: list, empresa: int, arquivo: str):
    """Gera um .sql idempotente (pode rodar de novo sem duplicar), pra rodar
    com o cliente mysql no servidor quando lá não há pypdfium2/pymysql.
    Termina com ROLLBACK; trocar por COMMIT (ou usar --aplicar) pra gravar."""
    linhas = ['SET NAMES utf8mb4;', 'START TRANSACTION;', '']

    for familia in dict.fromkeys(i.familia for i in itens):
        f = sqlStr(familia[:60])
        linhas.append(
            f"INSERT INTO tb_familia_produto (DESCRICAO_FAMILIA, ID_EMPRESA, ICONE, TAMANHO_PIZZA, PREPARO_COZINHA) "
            f"SELECT {f}, {empresa}, '#000000', '0', 0 FROM DUAL "
            f"WHERE NOT EXISTS (SELECT 1 FROM tb_familia_produto WHERE DESCRICAO_FAMILIA = {f} AND ID_EMPRESA = {empresa});"
        )
    linhas.append('')

    for ordem, item in enumerate(itens, start=1):
        d = sqlStr(item.descricaoProduto)
        f = sqlStr(item.familia[:60])
        det = sqlStr(f'{item.titulo} {item.descricao}'.strip()[:500])
        p = f'{item.preco:.2f}'
        linhas.append(
            'INSERT INTO tb_produto (CODIGO_PRODUTO, CODIGO_PRODUTO_PDV, DESCRICAO_PRODUTO, DESCRICAO_DETALHADA, '
            'PRECO_VENDA, PRECO_BALCAO, PRECO_DELIVERY, PRECO_CUSTO, PRECO_ATACADO, PRODUTO_ATIVO, ID_TRIBUTO, '
            'ID_FAMILIA, ID_EMPRESA, ORDEM_RELEVANCIA, ARQUIVO_FOTO, ARQUIVO2_FOTO, NCM, CFOP, CODIGO_ZE_DELIVERY, '
            'METADE, UM_TERCO, DESCRICAO_ESTOQUE_ZE, ESTOQUE_MINIMO, CODIGO_IFOOD, CODIGO_GOOMER, CODIGO_WABIZ, '
            'DOSE_ML, SKU, CODIGO_WOO, MARKUP, CODIGO_ZE, CODIGO_ANOTAAI) '
            f"SELECT '{MARCA_CODIGO}', '', {d}, {det}, "
            f"{p}, {p}, {p}, 0, 0, 1, (SELECT MIN(ID_TRIBUTO) FROM tb_tributo), "
            f"(SELECT MIN(ID_FAMILIA) FROM tb_familia_produto WHERE DESCRICAO_FAMILIA = {f} AND ID_EMPRESA = {empresa}), "
            f"{empresa}, {ordem}, '', '', '', '', 0, 0, 0, '', 0, '', '', '', 0, '', '', 0, '', '' FROM DUAL "
            f"WHERE NOT EXISTS (SELECT 1 FROM tb_produto WHERE DESCRICAO_PRODUTO = {d} AND ID_EMPRESA = {empresa});"
        )

    linhas += [
        '',
        # CODIGO_PRODUTO = ID_PRODUTO (MAX+1 antes do insert falha se o auto_increment tiver buracos)
        f"UPDATE tb_produto SET CODIGO_PRODUTO = CAST(ID_PRODUTO AS CHAR) WHERE CODIGO_PRODUTO = '{MARCA_CODIGO}';",
        '',
        f'SELECT f.DESCRICAO_FAMILIA, COUNT(p.ID_PRODUTO) AS PRODUTOS FROM tb_familia_produto f '
        f'LEFT JOIN tb_produto p ON p.ID_FAMILIA = f.ID_FAMILIA WHERE f.ID_EMPRESA = {empresa} GROUP BY f.ID_FAMILIA ORDER BY f.ID_FAMILIA;',
        'ROLLBACK;',
        '',
    ]

    with open(arquivo, 'w', encoding='utf-8', newline='\n') as fo:
        fo.write('\n'.join(linhas))
    print(f'SQL gerado em {arquivo} (termina com ROLLBACK; troque por COMMIT para gravar).')


def main():
    ap = argparse.ArgumentParser(description='Importa cardápio em PDF para tb_familia_produto / tb_produto')
    ap.add_argument('pdf')
    ap.add_argument('--host', help='sem --host só lê o PDF e mostra os itens')
    ap.add_argument('--port', type=int, default=3306)
    ap.add_argument('--user', default='root')
    ap.add_argument('--senha', help='se omitida, é perguntada')
    ap.add_argument('--database')
    ap.add_argument('--empresa', type=int, default=1, help='ID_EMPRESA (default 1)')
    ap.add_argument('--aplicar', action='store_true', help='grava (sem isso faz rollback)')
    ap.add_argument('--sql', help='em vez de conectar, gera este arquivo .sql para rodar com o cliente mysql')
    args = ap.parse_args()

    itens = lerCardapio(args.pdf)

    familiaAtual = None
    for item in itens:
        if item.familia != familiaAtual:
            familiaAtual = item.familia
            print(f'\n== {familiaAtual}')
        print(f'   R$ {item.preco:>7.2f}  {item.descricaoProduto}')
    print(f'\n{len(itens)} itens em {len({i.familia for i in itens})} famílias.\n')

    if args.sql:
        gerarSql(itens, args.empresa, args.sql)
        return

    if not args.host:
        return
    if not args.database:
        sys.exit('informe --database')

    gravar(itens, args)


if __name__ == '__main__':
    main()
