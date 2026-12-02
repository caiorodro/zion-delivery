-- Colunas da integracao com o Cardapio Web (https://docs.cardapioweb.com/),
-- mesmo padrao das colunas da Keeta/Goomer.
--
-- tb_empresa.API_KEY_CARDAPIOWEB: chave X-API-KEY da loja (Portal do
--   Cardapio Web > Configuracoes > Integracoes > API). Usada pelo robo
--   CardapioWebService (polling/aceite) e pelo backend (despachar/
--   finalizar/cancelar). Vazia = integracao desligada.
-- tb_pedido.ID_PEDIDO_CARDAPIOWEB: `id` do pedido no Cardapio Web -- chave
--   de dedup (evita gravar o mesmo pedido duas vezes) e id usado nas
--   chamadas de status.
-- tb_pedido.NUMERO_PEDIDO_CARDAPIOWEB: `display_id` (numero curto que a
--   loja/cliente ve) -- so exibicao/impressao, nao e' unico.
-- tb_produto.CODIGO_CARDAPIOWEB: `external_code` do item -- usado pra casar
--   o item do pedido com o produto cadastrado.
--
-- Rode uma vez por ambiente (local/producao). MySQL 8 nao suporta
-- ADD COLUMN IF NOT EXISTS (extensao so do MariaDB) -- rodar de novo falha
-- com "Duplicate column name", o que so confirma que ja rodou antes.

ALTER TABLE tb_empresa
    ADD COLUMN API_KEY_CARDAPIOWEB VARCHAR(100) NOT NULL DEFAULT '';

ALTER TABLE tb_pedido
    ADD COLUMN ID_PEDIDO_CARDAPIOWEB VARCHAR(50) NOT NULL DEFAULT '',
    ADD COLUMN NUMERO_PEDIDO_CARDAPIOWEB VARCHAR(50) NOT NULL DEFAULT '',
    ADD INDEX IX_PEDIDO_CARDAPIOWEB (ID_PEDIDO_CARDAPIOWEB);

ALTER TABLE tb_produto
    ADD COLUMN CODIGO_CARDAPIOWEB VARCHAR(100) NOT NULL DEFAULT '';
