-- Adiciona as credenciais OAuth da AnotaAi (API de Pedidos v2) em tb_empresa,
-- mesmo padrao ja usado para iFood/Keeta/Goomer.
--
-- CLIENT_ID_ANOTAAI / CLIENT_SECRET_ANOTAAI: credenciais client_credentials do
--   parceiro (Portal de Integracao https://integracao.anota.ai -> perfil do
--   parceiro), usadas em POST /integ/integ-oauth-api/oauth-client/token.
--   Enquanto ficarem vazias a integracao continua na API v1 (token da loja
--   no Authorization) -- AnotaAi/views/integracao.py.
--
-- Rode uma vez por ambiente (local/producao). MySQL 8 nao suporta
-- ADD COLUMN IF NOT EXISTS (extensao so do MariaDB) -- rodar de novo falha
-- com "Duplicate column name", o que so confirma que ja rodou antes.

ALTER TABLE tb_empresa
    ADD COLUMN CLIENT_ID_ANOTAAI VARCHAR(100) NOT NULL DEFAULT '',
    ADD COLUMN CLIENT_SECRET_ANOTAAI VARCHAR(250) NOT NULL DEFAULT '';
