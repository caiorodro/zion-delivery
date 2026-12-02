# Zion Delivery

**Gerenciador de delivery e concentrador de pedidos** para adegas, bares e restaurantes. Recebe numa única tela os pedidos de **iFood, 99Food, Keeta, Zé Delivery, Anota Aí, Goomer, Cardápio Web e Delivery Direto**, além do delivery próprio e do balcão, e grava cada um no mesmo banco da **gestão de caixa, estoque e financeiro**.

Quando um pedido entra por qualquer plataforma, o sistema faz o cadastro ou a localização do cliente e do endereço, vincula o pedido ao caixa aberto, baixa o estoque (inclusive de combos), lança o recebimento no financeiro, imprime a comanda e, se for o caso, emite a NFC-e. Do lado da loja, o operador acompanha tudo numa fila só, com status e sem trocar de painel.

Faz parte do ecossistema **Zion PDV**, usado em produção por estabelecimentos no Brasil, e compartilha o banco MySQL com o PDV, o atendimento de mesas e o back-office.

## Módulos

| Pasta | O que é | Stack |
|---|---|---|
| [`backend/`](backend/) | Microsserviço REST com 116 endpoints: pedidos, clientes, caixa, NFC-e e as integrações com as plataformas | FastAPI, Uvicorn, mysql-connector (pool), PyJWT |
| [`frontend/`](frontend/) | Painel do delivery (desktop Windows): fila de pedidos, novo pedido, pagamento, caixa, NFC-e e impressão | Flet 0.26, pythonnet + Zeus DFe (.NET), BrazilFiscalReport, pywin32 |
| `frontend/*Service/` | Um robô por plataforma (`IFoodService`, `KeetaService`, `ZeService`, `GoomerService`, `AnotaAiService`, `CardapioWebService`): faz o polling da API, confirma o pedido, envia ao backend e imprime | Python, requests, threads |
| [`frontend/botImpressao/`](frontend/botImpressao/) | Robô de impressão de comandas em impressora térmica | pywin32, ESC/POS, qrcode |
| [`WaHa/`](WaHa/) | Protótipo de atendimento por WhatsApp (máquina de estados que busca produtos no estoque) | WAHA, asyncio, Docker |

## Destaques técnicos

- **Integração com 8 plataformas de delivery**, cada uma com seu modelo de autenticação: OAuth2 *client credentials* com renovação de token (iFood, Zé Delivery, Goomer, Anota Aí, Delivery Direto), **assinatura HMAC-SHA256** das requisições (Keeta) e API key por loja (Cardápio Web).
- **Recebimento confiável de pedidos**: cada robô grava o pedido numa **fila durável em disco (outbox)** logo depois do ACK na plataforma. Se o backend ou o banco estiverem fora, nada se perde; o envio é retentado e a deduplicação é feita pelo ID do pedido na plataforma.
- **Gravação de pedido única para todas as integrações** (`backend/base/gravaPedidoComum.py`): pedido, itens, pagamentos, baixa de estoque e lançamento financeiro numa só transação, a partir de um modelo interno neutro. Uma nova plataforma só precisa mapear o JSON dela para esse modelo.
- **Status de volta às plataformas**: despacho, conclusão e cancelamento feitos no painel são enviados à API de origem do pedido.
- **NFC-e (modelo 65)** emitida a partir do Python, chamando a biblioteca .NET *Zeus DFe* via `pythonnet`: assinatura, transmissão à SEFAZ, **contingência offline com backoff exponencial** e trava de arquivo entre processos para a numeração.
- **Fila offline no painel** (`frontend/fila/filaGravacoes.py`): se a rede cair, gravações de item, pagamento e status ficam na máquina e são reenviadas sozinhas quando a conexão volta.
- **Gestão de caixa** integrada: abertura, sangria, reforço, fechamento por forma de pagamento, agrupamento de formas e resumo por origem do pedido.
- **Arquitetura em camadas** no backend: `routes/` → `views/` (regras de negócio) → `infra/db.py` (pool de conexões, SQL parametrizado, credenciais só por `.env`).
- **Interface "lite"** (`frontend/appLite.py`), uma versão nova do painel com tema claro/escuro que reutiliza os mesmos endpoints da interface original.
- Empacotamento em executável Windows com **PyInstaller** e deploy do backend em Linux (systemd + nginx), com várias lojas no mesmo servidor.

Mais detalhes em [`docs/TECNICO.md`](docs/TECNICO.md).

## Como rodar (desenvolvimento)

Requer Python 3.10+ e um MySQL. A estrutura do banco está em [`backend/sql/schema.sql`](backend/sql/schema.sql), e as migrações das integrações mais novas em `backend/sql/add_*.sql`.

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # preencha DB_* e SECRET_KEY
python main.py              # http://127.0.0.1:2002  (/docs = Swagger)

# painel do delivery
cd ../frontend
pip install -r requirements.txt
python appLite.py

# um robô de integração (exemplo: iFood)
cd IFoodService
pip install -r requirements.txt
python service.py
```

As credenciais de cada loja nas plataformas ficam na tabela `tb_empresa`. As credenciais de nível "software" (Keeta, Goomer) vêm de variáveis de ambiente, listadas em `backend/.env.example`. Os arquivos de configuração versionados (`cfg/*.json`, `frontend/Zeus/`) trazem só valores de exemplo.

> As DLLs da biblioteca Zeus DFe não estão no repositório. Obtenha-as no projeto de origem e coloque-as em `frontend/Zeus/lib/`.

## Como foi construído

Projeto desenvolvido por um Forward Deployed Engineer: requisitos levantados direto na operação dos clientes e software entregue em produção. A engenharia usa IA de forma intensiva, com **Claude / Claude Code** como par de programação em arquitetura, implementação, revisão, migrações e scripts de deploy.

## Autor

**Caio Rodrigues**, Forward Deployed Engineer · Python · IA aplicada

Disponível para **projetos freelance**: sistemas sob medida, integrações com plataformas de delivery, integrações fiscais (NFC-e/NFS-e), pagamentos e automação com IA.
[GitHub](https://github.com/caiorodro) · [LinkedIn](https://www.linkedin.com/in/caio-rodrigues-300a8414/)
