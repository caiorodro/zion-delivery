-- Adiciona as colunas de credenciais da Keeta em tb_empresa, mesmo padrao
-- ja usado para o iFood (CLIENT_ID_IFOOD/CLIENT_SECRET_IFOOD/MERCHANT_ID_IFOOD).
--
-- CLIENT_ID_KEETA / CLIENT_SECRET_KEETA: credenciais OAuth (client_credentials)
--   usadas em POST /oauth/token para obter o access_token.
-- MERCHANT_ID_KEETA: identificador da loja na Keeta (usado no header
--   x-polling-merchants do polling de eventos e no header X-API-KEY de
--   getMerchantID) -- ate hoje hardcoded como "apiKey" em Keeta/views/integracao.py.
--
-- Rode uma vez por ambiente (local/producao). MySQL 8 nao suporta
-- ADD COLUMN IF NOT EXISTS (extensao so do MariaDB) -- rodar de novo falha
-- com "Duplicate column name", o que so confirma que ja rodou antes.

ALTER TABLE tb_empresa
    ADD COLUMN CLIENT_ID_KEETA VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN CLIENT_SECRET_KEETA VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN MERCHANT_ID_KEETA VARCHAR(100) NOT NULL DEFAULT '';
