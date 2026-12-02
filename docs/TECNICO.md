# Zion Delivery: visão técnica

## Fluxo de um pedido de plataforma

```
Plataforma (iFood, Keeta, Zé, Goomer, Anota Aí, Cardápio Web, 99Food...)
      │  polling da API (a cada poucos segundos)
      ▼
Robô da plataforma  (frontend/<Plataforma>Service/)
      │  1. confirma o recebimento (ACK) na plataforma
      │  2. grava o JSON cru na outbox em disco   ← nada se perde se o backend cair
      │  3. POST integrarPedido<Plataforma>  (retenta até dar certo)
      ▼
Backend FastAPI :2002  (backend/<Plataforma>/views/integracao.py)
      │  mapeia o JSON da plataforma para o modelo interno (pedidoZion / itemPedido / pedidoPagamento)
      ▼
gravaPedidoComum  (uma transação MySQL)
      ├─ cliente e endereço (localiza ou cria)
      ├─ tb_pedido / tb_item_pedido / tb_pedido_pagamento
      ├─ vínculo com o caixa delivery aberto
      ├─ baixa de estoque (inclusive itens de combo)
      └─ lançamento no financeiro
      ▼
Painel do delivery (frontend/)  →  comanda impressa, NFC-e, despacho, conclusão
      │
      └─ status devolvido à plataforma (despacho / conclusão / cancelamento)
```

## Decisões de projeto

**Um robô por plataforma, fora do backend.** O backend não fala direto com as plataformas. Cada integração roda num processo próprio, com log, outbox e configuração de impressão separados. Uma plataforma instável ou com credencial vencida não derruba as outras nem o painel.

**Outbox antes de gravar.** Depois do ACK, a plataforma não reenvia o evento. Por isso o pedido é escrito em disco antes de qualquer chamada ao backend, e o ID do pedido na plataforma serve de chave de deduplicação (`pendente/` → `done/`).

**Modelo interno neutro.** Todas as integrações novas convertem o pedido para o mesmo modelo e usam `base/gravaPedidoComum.py`. A regra de caixa, estoque e financeiro existe num lugar só.

**Credenciais em dois níveis.** O que é de cada loja (client id/secret, merchant id, API key) fica em `tb_empresa` e é editado pelo back-office. O que é do software como um todo vem de variável de ambiente (`backend/.env.example`).

**Fiscal tolerante a falhas.** A NFC-e é assinada e transmitida pela biblioteca .NET Zeus DFe via `pythonnet`. Se a SEFAZ estiver fora, a nota vai para contingência offline e uma thread de fundo retransmite com backoff exponencial (60 s até 1 h). A numeração é protegida por trava de arquivo entre processos, porque o painel e o robô de faturamento emitem em paralelo.

**Painel que funciona com rede ruim.** Gravações do operador (item, pagamento, status) que falham por conexão entram numa fila local genérica (`{método, endpoint, payload}`) e são reenviadas sozinhas. Erros de negócio (validação) não entram na fila, porque repetir não resolveria.

## Estrutura

```
backend/
  main.py              FastAPI + GZip, rotas em routes/
  routes/              routePedido.py (pedidos, caixa, NFC-e, integrações), routeKeeta.py
  views/               regras de negócio (pedido, caixa, cliente, NFC-e, sangria, reforço...)
  base/                gravaPedidoComum, agrupamento/fechamento de formas de pagamento, JWT
  infra/db.py          pool mysql-connector, transaction(), credenciais só por .env
  IFood/ Keeta/ ZeDelivery/ Goomer/ AnotaAi/ CardapioWeb/ NNFoods/ DeliveryDireto/
                       uma pasta por plataforma: models (dataclasses) + views/integracao.py
  sql/                 schema.sql (DDL) + migrações add_*.sql

frontend/
  appLite.py           painel novo (tema claro/escuro)  ·  app.py = painel original
  lite/                telas: pedidos, novo pedido, histórico, caixa
  views/               telas do painel original, impressão de comanda e fechamento
  Zeus/                NFC-e: nfceZeus.py, contingência, fila de atualização, schemas XSD
  fila/                fila offline de gravações
  <Plataforma>Service/ robôs de integração (polling, outbox, impressão)
  botImpressao/        robô de impressão térmica

WaHa/                  protótipo de atendimento por WhatsApp
```

## Testes de integração

Os robôs têm modo de simulação (por exemplo, `IFoodService/IFood/simula_pedido.py`) para gerar um pedido sem depender da plataforma. O Cardápio Web aceita `CARDAPIOWEB_BASE_URL` apontando para o sandbox.
