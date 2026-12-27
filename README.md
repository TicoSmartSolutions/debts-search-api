# debts-search-api

API de consulta de débitos veiculares: cria o protocolo, responde pelo cache (Redis) ou pede a busca ao `fetch-strategies` (RabbitMQ), calcula os juros por atraso e devolve os débitos com o resumo. Regras e decisões: [AGENTS.md](AGENTS.md) e [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md).

## Variáveis de ambiente

| Variável | Obrigatória | O que é |
|---|---|---|
| `DATABASE_URL` | Sim | PostgreSQL (ex.: `postgresql+asyncpg://user:senha@host:5432/db`). O schema `search` e as tabelas são criados na subida. |
| `REDIS_URL` | Não | Cache por placa. Sem ela, o cache fica desligado. Redis fora do ar não derruba a API. |
| `MESSAGE_BROKER` | Não | `rabbitmq` (padrão) ou `memory` (testes e desenvolvimento sem RabbitMQ). |
| `RABBITMQ_URL` | Com `rabbitmq` | URL do RabbitMQ. A fila `debts-search-api.debts.search.completed` deve existir. |
| `REFERENCE_DATE` | Não | Data fixa dos cálculos (`AAAA-MM-DD`). Sem ela, vale a data do dia em `America/Sao_Paulo`. Nos testes: `2024-05-10`. |

## Endpoints

### `POST /api/v1/consultas`

Entrada: `{"placa": "ABC1234"}`. Não espera o provedor: com resultado em cache (25 min) responde `200` na hora; senão, `202` com o protocolo.

`200` (consulta completa, sem `pagamentos`):

```json
{
  "protocolo": "6983c1c4-b6f5-47f7-b8de-f66c08d29029",
  "placa": "ABC1234",
  "debitos": [
    {"tipo": "IPVA", "valor_original": 1500.0, "valor_atualizado": 1800.0, "vencimento": "2024-01-10", "dias_atraso": 121},
    {"tipo": "MULTA", "valor_original": 300.5, "valor_atualizado": 555.93, "vencimento": "2024-02-15", "dias_atraso": 85}
  ],
  "resumo": {"total_original": 1800.5, "total_atualizado": 2355.93}
}
```

`202` (busca em andamento; acompanhe pelo protocolo):

```json
{"protocolo": "e51f3fbb-8e4c-476c-b051-c42e3dcfcc54", "mensagem": "Em breve você será notificado quando seus débitos estiverem prontos."}
```

Se a placa já tem busca pendente, o `POST` devolve o mesmo protocolo, sem criar outro, com a mensagem `Sua consulta já está em andamento. Em breve você será notificado.`.

### `GET /api/v1/consultas/{protocolo}`

Mesmas respostas do POST (`202` com a mensagem de andamento enquanto pendente). `404` se o protocolo não existir.

### `GET /internal/v1/consultas/{protocolo}`

Uso da `payments-api`. Devolve `status` (`PENDENTE`, `CONCLUIDA` ou `ERRO`), `provider_responded_at` e os `debts` com o `fetcher` e a `family` de cada um:

```json
{
  "protocolo": "0f644066-858d-4a33-b6b4-fa786b8efbb0",
  "placa": "ABC1234",
  "status": "CONCLUIDA",
  "provider_responded_at": "2024-05-10T12:00:00Z",
  "debts": [
    {"type": "IPVA", "original_amount": "1500.00", "updated_amount": "1800.00", "due_date": "2024-01-10", "days_overdue": 121, "fetcher": "provider-a", "family": "provider-a"}
  ]
}
```

### Erros

```json
{
  "erro": {"codigo": "PROVEDORES_INDISPONIVEIS", "mensagem": "Não foi possível consultar os débitos agora. Tente novamente em instantes."},
  "trace_id": "e7524ac11c023bf5ca8b78adf5aaba85",
  "protocolo": "d379bf0c-245a-4b18-a532-d4a7d037d175"
}
```

| HTTP | Código |
|---|---|
| 400 | `PLACA_INVALIDA`, `REQUISICAO_INVALIDA` |
| 404 | `CONSULTA_NAO_ENCONTRADA` |
| 502 | `PROVEDORES_INDISPONIVEIS` (a busca falhou ou passou do prazo) |
| 500 | `ERRO_INTERNO` |

## Notificação de resultado não entregue

Um processo em segundo plano (a cada 2 s) cuida de duas coisas, sem depender de nenhuma chamada:

- Busca `PENDENTE` além de `search.deadline_seconds` (300 s) vira `ERRO`.
- Busca finalizada (`CONCLUIDA` ou `ERRO`) há pelo menos `notification.grace_seconds` (10 s) cujo resultado ninguém recebeu, nem pelo `GET` do protocolo nem pelo cache, gera um log `search_notification` (protocolo, placa mascarada, situação, canal `log` e mensagem), no máximo uma vez por busca, mesmo com várias réplicas. A leitura da `payments-api` não conta como entrega.

As colunas `delivered_at` e `notified_at` são novas: com o banco local já criado, recrie-o (`docker compose -f local/docker-compose.yml down -v`, apaga os dados locais).

## Desenvolvimento

Requer Python 3.13 ou superior e a biblioteca comum (`../vehicle-debts-common`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ../vehicle-debts-common
pip install -e ".[dev]"

ruff check .
ruff format --check .
pytest
pytest --cov=app --cov-branch --cov-report=term-missing  # cobertura de linhas e ramos

# Subir a API (exemplo com broker em memória)
DATABASE_URL=postgresql+asyncpg://postgres:senha@localhost:5432/debts \
REDIS_URL=redis://localhost:6379/0 MESSAGE_BROKER=memory \
uvicorn app.main:app --port 8001
```

## Imagem Docker

```bash
docker build --build-context common=../vehicle-debts-common -t debts-search-api .
```

## Dependências travadas

`requirements.lock` fixa, com hashes, as dependências de terceiros do serviço e da `vehicle-debts-common` (mais o `setuptools`, usado no build). O Dockerfile instala com `pip install --require-hashes`. Depois de mudar o `pyproject.toml` ou as dependências da biblioteca comum, regenere com o [uv](https://docs.astral.sh/uv/):

```bash
printf 'vehicle-debts-common @ file://%s/../vehicle-debts-common\nsetuptools>=68\n' "$PWD" \
  | uv pip compile - pyproject.toml --generate-hashes --universal --python-version 3.13 \
    --no-emit-package vehicle-debts-common --custom-compile-command "see README.md" -o requirements.lock
```
