-- Colunas da Keeta em tb_pedido/tb_produto, mesmo padrao das colunas do
-- iFood (ID_PEDIDO_IFOOD/NUMERO_PEDIDO_IFOOD, CODIGO_IFOOD).
--
-- tb_pedido.ID_PEDIDO_KEETA: id (uuid) do pedido na Keeta -- chave de dedup
--   (evita gravar o mesmo pedido duas vezes se o evento repetir).
-- tb_pedido.NUMERO_PEDIDO_KEETA: displayId (numero curto voltado pro
--   cliente/loja) -- so pra exibicao/impressao, nao e' chave de nada.
-- tb_produto.CODIGO_KEETA: externalCode do item na Keeta -- usado por
--   parseKeeta/getProduto pra casar item do pedido com produto cadastrado.
--
-- Rode uma vez por ambiente (local/producao). MySQL 8 nao suporta
-- ADD COLUMN IF NOT EXISTS (extensao so do MariaDB) -- rodar de novo falha
-- com "Duplicate column name", o que so confirma que ja rodou antes.

ALTER TABLE tb_pedido
    ADD COLUMN ID_PEDIDO_KEETA VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN NUMERO_PEDIDO_KEETA VARCHAR(50) NOT NULL DEFAULT '';

ALTER TABLE tb_produto
    ADD COLUMN CODIGO_KEETA VARCHAR(100) NOT NULL DEFAULT '';
