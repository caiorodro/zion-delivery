-- Adiciona as colunas de credenciais da Seller Public API do Zé Delivery
-- em tb_empresa, mesmo padrao ja usado para o iFood/Keeta
-- (CLIENT_ID_IFOOD/CLIENT_SECRET_IFOOD/MERCHANT_ID_IFOOD,
-- CLIENT_ID_KEETA/CLIENT_SECRET_KEETA/MERCHANT_ID_KEETA).
--
-- CLIENT_ID_ZE / CLIENT_SECRET_ZE: credenciais OAuth (client_credentials)
--   usadas em POST /auth (https://seller-public-api.ze.delivery/auth) para
--   obter o access_token.
-- MERCHANT_ID_ZE: identificador da loja no Zé Delivery, usado no header
--   x-polling-merchants do polling de eventos (GET /events:polling).
--
-- Rode uma vez por ambiente (local/producao). MySQL 8 nao suporta
-- ADD COLUMN IF NOT EXISTS (extensao so do MariaDB) -- rodar de novo falha
-- com "Duplicate column name", o que so confirma que ja rodou antes.

ALTER TABLE tb_empresa
    ADD COLUMN CLIENT_ID_ZE VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN CLIENT_SECRET_ZE VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN MERCHANT_ID_ZE VARCHAR(100) NOT NULL DEFAULT '';
