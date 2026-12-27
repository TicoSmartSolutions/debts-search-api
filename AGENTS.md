# debts-search-api

## Resumo

Dona da consulta de débitos. Recebe a placa, cria o protocolo da consulta, pede a busca ao `fetch-strategies` e devolve ao cliente os débitos normalizados, com os juros por atraso e o resumo.

Arquitetura implementada (T-13 e T-19): domínio, modelos, repositório, casos de uso (Facades), rotas HTTP, cache Redis e consumidor de `debts.search.completed`. A visão global está no [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md).

## Estrutura atual

```text
app/
  main.py          # create_app, GET /health, TraceMiddleware e lifespan (banco, config, Redis, broker, outbox, notificador, consumidor)
  container.py     # Composição das dependências (Services), canal de notificação e intervalo do publicador da outbox
  config.py        # Settings (DATABASE_URL, REDIS_URL) e chaves de configuração (padrões da seção 9.5)
  models.py        # Schema "search": searches, protocols, debts, raw_responses + outbox, inbox, app_config
  repository.py    # SearchRepository (sem commit: a transação é do caso de uso)
  cache.py         # Porta SearchCache, RedisSearchCache e NullSearchCache (falha do Redis = miss)
  consumer.py      # SearchCompletedConsumer (debts.search.completed)
  errors.py        # ApiError, códigos de erro e handlers ({"erro", "trace_id", "protocolo"?})
  observers.py     # Eventos de domínio e logs (Observer)
  notifications/
    channel.py     # Porta NotificationChannel (Adapter), SearchNotification e LogNotificationChannel
  schemas.py       # Entrada e saída públicas (SearchRequest, ConsultaResponse, ConsultaPendenteResponse)
  routes/
    consultas.py   # POST /api/v1/consultas e GET /api/v1/consultas/{protocolo}
    internal.py    # GET /internal/v1/consultas/{protocolo} (payments-api)
    dependencies.py  # Dependências do FastAPI lidas de app.state
  services/
    start_search.py     # StartSearchFacade: protocolo, cache (marca entregue), busca em andamento ou nova busca + outbox
    follow_search.py    # FollowSearchFacade: acompanhamento pelo protocolo (resultado final marca entregue)
    deliver_search.py   # DeliverSearchFacade: consulta e fetchers para a payments-api (não marca entrega)
    complete_search.py  # CompleteSearchFacade: grava o resultado (inbox), respostas brutas e cache
    search_view.py      # Leitura da busca (aplica o prazo) e o log de resposta
    expiry.py           # Busca PENDENTE vencida vira ERRO (na leitura, na nova consulta e na varredura)
    journey.py          # Journey e journey_scope: executa um trecho na jornada de outro protocolo (varredura, prazo)
    delivery.py         # DeliveryRecorder: marca a busca do protocolo como entregue (delivered_at)
    notify_undelivered.py  # UndeliveredNotifier: vence buscas atrasadas e avisa resultados não entregues (a cada 2 s)
    presenter.py        # Resposta pública (200/202/502) e interna, com juros do dia
  domain/
    interest.py    # Strategy por tipo (IPVA, MULTA) + registro; Debt e UpdatedDebt
    summary.py     # Totais original e atualizado
    search_status.py  # Matriz de transição PENDENTE -> CONCLUIDA | ERRO e prazo da busca
```

### Endpoints

| Método e caminho | Quem chama | Resposta |
|---|---|---|
| `POST /api/v1/consultas` | `api-gateway` | `200` consulta completa (sem `pagamentos`) se houver cache, senão `202 {"protocolo", "mensagem"}` na hora, `400`, `502` |
| `GET /api/v1/consultas/{protocolo}` | `api-gateway` | `200` consulta completa, `202 {"protocolo", "mensagem"}` enquanto pendente, `404`, `502` |
| `GET /internal/v1/consultas/{protocolo}` | `payments-api` | `200` com `InternalSearchResponse` (`status`, `provider_responded_at`, `debts` com o fetcher), `404` |
| `GET /health` | infraestrutura | `200` |

Erros: `{"erro": {"codigo", "mensagem"}, "trace_id", "protocolo"?}`. Códigos: `PLACA_INVALIDA` (400), `REQUISICAO_INVALIDA` (400), `CONSULTA_NAO_ENCONTRADA` (404), `PROVEDORES_INDISPONIVEIS` (502, com `protocolo`) e `ERRO_INTERNO` (500).

### Regras da implementação

- **Resposta imediata:** nenhuma rota espera o provedor. O `POST` sem cache responde `202` na hora com o protocolo e a `mensagem`; o app consulta o protocolo pelo `GET` de tempos em tempos. Busca nova: "Em breve você será notificado quando seus débitos estiverem prontos."; busca pendente (novo `POST` da placa ou `GET`): "Sua consulta já está em andamento. Em breve você será notificado.".
- **Cache (cache-aside):** a chave é `debts-search:plate:{PLACA}`, com o TTL de `cache.ttl_seconds`. Redis fora do ar, lento ou com dado inválido vira *miss* (aviso no log), nunca erro. Um acerto é conferido no banco (busca existente, `CONCLUIDA` e da mesma placa); senão vira *miss*. Só resultado de sucesso é guardado, inclusive sem débitos.
- **Busca única por placa:** só quem cria a busca (`created=True`) cria o protocolo e grava `debts.search.requested` na outbox, na mesma transação do estado. Quem chega com a busca pendente recebe o primeiro protocolo dela (`find_first_protocol_id`), sem criar protocolo nem evento (RN-8).
- **Prazo:** busca `PENDENTE` além de `search.deadline_seconds` é encerrada como `ERRO` ao ser lida, ao chegar uma nova consulta ou, sem depender de leitura, pela varredura do `UndeliveredNotifier` (RF-8); assim, a placa não fica bloqueada pelo índice único. O protocolo responde `502`.
- **Entrega e notificação (RN-5 a RN-7):** `searches.delivered_at` marca a primeira entrega do resultado final a um cliente: resposta do cache (na mesma transação do protocolo novo) ou `GET` do protocolo que devolve `CONCLUIDA` ou `ERRO` (`DeliveryRecorder`, `UPDATE` condicional). A rota interna da `payments-api` **não** marca. A cada 2 s o `UndeliveredNotifier` (iniciado e parado no `lifespan`) (1) vence as buscas `PENDENTE` além do prazo, (2) lista até 100 buscas finalizadas há pelo menos `notification.grace_seconds` sem `delivered_at` nem `notified_at` (índice parcial `ix_searches_undelivered_completed_at`) e (3) reserva cada uma com `UPDATE ... SET notified_at WHERE notified_at IS NULL AND delivered_at IS NULL`, confirma a transação e só então envia; se o envio falhar, devolve a reserva e registra o erro. Assim cada busca é avisada no máximo uma vez, mesmo com várias réplicas. O aviso usa o primeiro protocolo da busca; o único canal é `LogNotificationChannel` (log `search_notification` com a placa mascarada). Novo canal (e-mail, push) = nova classe de `NotificationChannel` injetada em `app/container.py`; o notificador não muda. Limitação: placas iguais compartilham o protocolo, e uma leitura basta para a busca contar como entregue.
- **Jornada (rastreio):** cada protocolo novo grava o `trace_id` da requisição que o criou (`search.protocols.trace_id`); esse é o `trace_id` da jornada, usado só por desenvolvedores, e o protocolo é o identificador do usuário final (um não é calculado do outro). Quem lê o protocolo entra na jornada com `join_journey(trace_id gravado, protocolo)`: leitura pública e interna (`SearchReader.load`), busca reaproveitada (primeiro protocolo da busca) e resultado da busca (`CompleteSearchFacade`, primeiro protocolo). Prazo vencido e notificação de cada protocolo rodam em `journey_scope` (varredura em segundo plano ou consulta nova), sem vazar para o que vem depois. As respostas trazem `X-Trace-Id` e `X-Protocol-Id`. Consulta respondida pelo cache cria outra jornada (protocolo e `trace_id` novos); o log `search_answered` leva também `origin_protocol_id` e `origin_trace_id`, a busca original. O `search_notification` sai com `trace_id` e `protocol_id`. A mensagem da outbox é gravada já dentro da jornada.
- **`provider_responded_at`:** toda consulta `CONCLUIDA` o devolve (inclusive sem débitos e vinda do cache), pois a `payments-api` trata consulta sem ele como expirada. `SUCCESS` sem `provider_responded_at` vai para a DLQ.
- **Consumidor:** idempotente pela inbox (`event_id`). Resultado atrasado ou repetido (`finish_search` devolve `False`) e `search_id` desconhecido são ignorados, sem gravar nem pôr no cache.
- O domínio (`app/domain`) é puro: recebe a data de referência e as taxas por parâmetro.
- Só uma busca `PENDENTE` por placa (índice único parcial `uq_searches_pending_plate`); `acquire_pending_search` resolve a corrida e `finish_search` devolve `False` para resultado atrasado.
- Chaves de configuração (tabela `app_config`): `interest.ipva.rate_per_day`, `interest.ipva.cap_ratio`, `interest.multa.rate_per_day`, `cache.ttl_seconds` (padrão 1500 s), `search.deadline_seconds` (padrão 300 s), `notification.grace_seconds` (padrão 10 s).
- As colunas `delivered_at` e `notified_at` e o índice parcial novos não entram em tabela existente (`create_all`): em ambiente local, recrie o banco (`docker compose -f local/docker-compose.yml down -v`, apaga os dados locais).
- Build da imagem: `docker build --build-context common=../vehicle-debts-common -t debts-search-api .`

## Responsabilidades

Faz:

- Cria um **protocolo** (código que impede repetir a mesma operação) para cada busca nova e para cada resposta vinda do cache. Enquanto a busca da placa está pendente, uma nova consulta recebe o **mesmo protocolo**, sem criar outro.
- Recebe a consulta (placa) e responde pelo cache, se houver resultado recente.
- Reaproveita a busca em andamento para a mesma placa, sem pedir outra aos provedores e devolvendo o protocolo já existente.
- Senão, pede a busca.
- Guarda o resultado normalizado, com o fetcher que encontrou cada débito e as respostas brutas dos provedores.
- **Calcula os juros por atraso** e o resumo a cada resposta, na data de referência. Assim, um resultado guardado em cache sempre sai com os dias de atraso do dia.
- Entrega à `payments-api` a consulta e, de cada débito, o fetcher (para validar o pedido e pedir o boleto à mesma família de fetcher).

Não faz:

- Busca nos provedores e normalização (ficam no `fetch-strategies`).
- Validação da opção escolhida no pagamento (fica na `payments-api`).
- Regras de cada estado: a primeira entrega usa as mesmas regras para todo o país (ver [Melhorias futuras](https://github.com/TicoSmartSolutions/mcp/blob/main/README.md#melhorias-futuras)).

## Fluxo da consulta

1. Recebe a placa pelo `api-gateway`.
2. Se houver resultado no cache (Redis) dentro do prazo, cria um protocolo ligado a esse resultado e devolve os débitos na hora.
3. Se a mesma busca (placa) já estiver em andamento, devolve `202` com o protocolo dela e a mensagem de andamento, sem criar protocolo nem pedir outra busca.
4. Senão, cria a busca e o protocolo, publica `debts.search.requested` pela outbox e devolve `202` com o protocolo e a mensagem, sem esperar o resultado.
5. O app acompanha pelo protocolo, perguntando de tempos em tempos (polling).
6. Ao receber `debts.search.completed`, grava o resultado e as respostas brutas e coloca os débitos no cache. A próxima pergunta de cada protocolo ligado à busca já recebe o resultado.
7. Se ninguém receber o resultado final (sucesso ou falha) em 10 s depois de ele ficar pronto, nem pelo protocolo nem pelo cache, o serviço registra uma notificação (log `search_notification`), no máximo uma por busca. Uma busca sem resultado em 300 s vira `ERRO` mesmo sem ninguém acompanhar, e também é notificada.

A validade da consulta, conferida pela `payments-api` antes de criar o pedido, conta a partir de quando o provedor respondeu, e não da criação do protocolo. Assim, um protocolo criado a partir do cache não ganha mais prazo.

## Resposta da consulta

Formato dos requisitos principais ([task.pdf](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/task.pdf)). Entrada: `{"placa": "ABC1234"}`.

| Campo | O que é |
|---|---|
| `protocolo` | Protocolo da consulta, usado para acompanhar, simular e pagar (extensão) |
| `placa` | Placa consultada |
| `debitos[].tipo` | `IPVA` ou `MULTA` |
| `debitos[].valor_original` | Valor sem juros |
| `debitos[].valor_atualizado` | Valor com juros até a data de referência |
| `debitos[].vencimento` | Data no formato `AAAA-MM-DD` |
| `debitos[].dias_atraso` | Dias corridos desde o vencimento |
| `resumo.total_original` | Soma dos valores originais |
| `resumo.total_atualizado` | Soma dos valores atualizados |

Caso de teste: IPVA 1500,00 → 1800,00 (121 dias) e MULTA 300,50 → 555,93 (85 dias). `total_original` 1800,50 e `total_atualizado` 2355,93.

Os campos do teste ficam como estão; só o `protocolo` é extensão. Os débitos normalizados vêm do `fetch-strategies`; os juros, os dias de atraso e o resumo são calculados aqui. Esta API não devolve `pagamentos`: esse campo é montado pelo `api-gateway`, que junta esta resposta com a simulação da `payments-api`.

## Juros por atraso

Regras dos requisitos principais ([task.pdf](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/task.pdf)). As taxas e o teto são configurados no PostgreSQL. Sem configuração, valem os valores padrão do código, que são os da tabela.

| Tipo | Juros por dia de atraso (padrão) | Teto (padrão) |
|---|---|---|
| IPVA | 0,33% do valor original | 20% do valor original |
| MULTA | 1% do valor original | Sem teto |

- **Quando calcula:** a cada resposta (consulta nova, cache ou acompanhamento do protocolo). O cache e o banco guardam só os débitos normalizados, sem juros.
- **Dias de atraso:** dias corridos entre o vencimento e a data de referência.
- **Data de referência:** vem de um relógio injetável, nunca da data do sistema direto. Nos testes, é fixa em **2024-05-10**.
- **Arredondamento:** decimal, 2 casas, "meio para cima".
- Cada tipo é uma Strategy. Um tipo novo (ex.: licenciamento, melhoria futura) é uma Strategy nova, sem mudar as outras.

Exemplos (casos de teste):

| Tipo | Valor original | Vencimento | Dias de atraso | Juros | Valor atualizado |
|---|---|---|---|---|---|
| IPVA | 1500,00 | 2024-01-10 | 121 | 598,95, limitado a 300,00 | 1800,00 |
| MULTA | 300,50 | 2024-02-15 | 85 | 255,43 | 555,93 |

## Comunicação

| Tipo | Com quem | O quê |
|---|---|---|
| HTTP (recebe) | `api-gateway` | Consultar e acompanhar o protocolo |
| HTTP (recebe) | `payments-api` | Consulta e, de cada débito, o fetcher, para simular, validar o pedido e pedir o boleto |
| Publica | RabbitMQ | `debts.search.requested` |
| Consome | RabbitMQ | `debts.search.completed` |

## Dados

| Banco | O que guarda |
|---|---|
| PostgreSQL | Protocolo (ligado à busca), busca, débitos normalizados (com o fetcher que encontrou cada um), respostas brutas dos provedores em JSONB (ligadas à busca, e assim a todos os protocolos dela, e ao fetcher), `trace_id`, entrega e notificação da busca (`delivered_at`, `notified_at`), outbox e configuração (prazo do cache e parâmetros de juros). |
| Redis | Cache dos débitos normalizados por placa, sem juros, com o TTL configurado no PostgreSQL. |

Acesso ao banco pelo SQLAlchemy (ORM). A API cria o próprio schema e as tabelas na subida e grava a configuração padrão que faltar. Migrations ficam para depois (ver [Melhorias futuras](https://github.com/TicoSmartSolutions/mcp/blob/main/README.md#melhorias-futuras)).

## Padrões

| Problema | Padrão |
|---|---|
| Status da consulta (pendente, concluída, com erro) e as transições permitidas | **State** |
| Um serviço por caso de uso (consultar, acompanhar, entregar à `payments-api`) | **Facade** |
| Resultado da consulta dispara logs | **Observer** |
| Cache na frente da consulta | **Cache-aside** por uma porta (`SearchCache`): adaptador Redis e adaptador nulo |
| Publicar o pedido de busca sem perder a mensagem | **Outbox** (mesma transação do estado) e **Inbox** (consumidor idempotente) |
| Juros por tipo de débito (IPVA com teto, multa sem teto) | **Strategy** |
| Data de referência dos cálculos | **Relógio injetável** (Dependency Injection), fixo nos testes |

## Observabilidade

- Cada consulta gera logs em JSON com `trace_id`, `protocol_id`, placa mascarada, fetcher, uso do cache e resultado.
- Métricas (sucesso da consulta, tempo até o resultado, acerto do cache e consultas reaproveitadas) e o alerta de queda de sucesso ficam para depois (ver [Melhorias futuras](https://github.com/TicoSmartSolutions/mcp/blob/main/README.md#melhorias-futuras)).

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md): visão global, eventos e padrões comuns.
- [fetch-strategies](https://github.com/TicoSmartSolutions/fetch-strategies/blob/main/AGENTS.md): executa a busca nos provedores.
- [debitos-veiculares.md](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/debitos-veiculares.md): regras por UF (referência para as melhorias futuras).
