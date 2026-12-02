-- Agrupamento de formas de pagamento vindas das integrações (Zé delivery,
-- AnotaAi, IFood, 99Food, Goomer, Keeta, Delivery Direto, Delivery próprio).
--
-- Cada linha troca FORMA_ORIGINAL por FORMA_AGRUPADA antes de gravar em
-- tb_pedido_pagamento (e antes do lançamento em tb_financeiro, que busca a
-- forma em tb_forma_pagto pela descrição -- então FORMA_AGRUPADA deve existir
-- em tb_forma_pagto). Exemplo:
--     CREDITO -> CARTAO
--     DEBITO  -> CARTAO
--
-- ORIGEM = '' vale para todas as integrações; preenchida (mesmo texto de
-- tb_pedido.ORIGEM: 'IFood', 'Zé delivery', 'AnotaAi', '99Food', 'Goomer',
-- 'Keeta', 'Delivery Direto', 'Delivery próprio') vale só para aquela e tem
-- prioridade sobre a regra geral.
--
-- Rode uma vez por ambiente (local/producao).

CREATE TABLE IF NOT EXISTS tb_agrupamento_forma_pagto (
    ID_AGRUPAMENTO INT NOT NULL AUTO_INCREMENT,
    FORMA_ORIGINAL VARCHAR(50) NOT NULL,
    FORMA_AGRUPADA VARCHAR(30) NOT NULL,
    ORIGEM VARCHAR(30) NOT NULL DEFAULT '',
    PRIMARY KEY (ID_AGRUPAMENTO),
    UNIQUE KEY UK_AGRUPAMENTO_FORMA_ORIGEM (FORMA_ORIGINAL, ORIGEM)
);
