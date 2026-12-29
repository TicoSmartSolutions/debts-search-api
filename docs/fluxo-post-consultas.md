# Fluxo de `POST /api/v1/consultas`

## Resumo

Este documento acompanha a execução da criação de uma consulta de débitos veiculares no `debts-search-api`.

Exemplo usado: o gateway envia `{"placa":"abc-1d23"}`. A placa é normalizada para `ABC1D23`, sem resultado em cache e sem uma busca pendente da mesma placa. Os identificadores imaginados são `T1` para o `trace_id` e `P1` para o protocolo.

Padrões usados:

- **Middleware**: executa preparação e limpeza ao redor do pedido HTTP.
- **Facade**: oferece uma porta única para criar ou juntar uma busca.
- **Dependency Injection**: o framework entrega o caso de uso e o apresentador para a rota.
- **Repository**: separa o caso de uso das consultas ao banco.
- **Cache-aside**: consulta primeiro o cache rápido e só depois inicia o fluxo normal.
- **Transaction**: confirma busca, protocolo e evento juntos ou desfaz tudo.
- **Transactional Outbox**: guarda o evento no banco junto da busca e o publica depois em segundo plano.
- **Observer**: avisa inscritos locais sobre respostas e mudanças de status.
- **Adapter**: traduz o evento da aplicação para o RabbitMQ.
- **Strategy**: escolhe a regra de juros pelo tipo do débito.

## Fluxo feliz

### 1. Registro da rota e inicialização

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:136](../app/main.py#L136) | Ao carregar o módulo, chama `create_app`. |
| debts-search-api/app | [main.py:120](../app/main.py#L120) | `create_app` cria a aplicação FastAPI. |
| debts-search-api/app | [main.py:121](../app/main.py#L121) | Liga o middleware de rastreio. |
| debts-search-api/app | [main.py:122](../app/main.py#L122) | `register_error_handlers` registra os tratamentos conhecidos e inesperados de erro. |
| debts-search-api/app | [main.py:124](../app/main.py#L124) | Inclui o router de consultas. |
| debts-search-api/app/routes | [consultas.py:14](../app/routes/consultas.py#L14) | Define o prefixo `/api/v1/consultas`. |
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | Registra o `POST` na função `create_search`. |
| debts-search-api/app | [main.py:69](../app/main.py#L69) | Na inicialização, monta os serviços. |
| debts-search-api/app | [container.py:68](../app/container.py#L68) | Cria o `StartSearchFacade`. |
| debts-search-api/app | [main.py:83](../app/main.py#L83) | Guarda o serviço no estado da aplicação. |
| debts-search-api/app | [main.py:72](../app/main.py#L72) | Inicia o publicador periódico do outbox em segundo plano. |

### 2. Chegada do pedido e rastreio

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api | [Dockerfile:35](../Dockerfile#L35) | O servidor `uvicorn`, na porta 8001, recebe o pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:423](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L423) | `TraceMiddleware` identifica o pedido como HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:427](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L427) | Entra em `_open_trace`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:457](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L457) | Como este é um serviço interno, aceita o `traceparent` recebido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:462](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L462) | Continua o rastreio recebido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:137](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L137) | `continue_trace` interpreta o `traceparent`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:120](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L120) | `parse_traceparent` confere o formato W3C. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:127](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L127) | Extrai o `trace_id=T1` e o `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:141](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L141) | Cria um rastreio filho mantendo `T1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:428](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L428) | Guarda o contexto no estado do pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o escopo da jornada. |
| vehicle-debts-common/src/vehicle_debts_common | [logging.py:88](../../vehicle-debts-common/src/vehicle_debts_common/logging.py#L88) | `open_request_log_scope` começa os campos de log do pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:201](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L201) | Publica `T1` no contexto dos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:430](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L430) | Passa o pedido adiante com acompanhamento da resposta. |
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | O FastAPI encontra a rota e lê o corpo JSON. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | Injeta o `StartSearchFacade` na rota. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | Injeta o apresentador da resposta. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | Valida o campo `placa` com tamanho entre 1 e 16 caracteres. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Entra em `create_search` e chama o caso de uso com `abc-1d23`. |

### 3. Validação e cache

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Entra em `execute`. |
| debts-search-api/app/services | [start_search.py:239](../app/services/start_search.py#L239) | Entra em `_validate_plate`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:51](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L51) | Confirma que a placa é texto válido. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Normaliza a placa. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:24](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L24) | Remove hífen e espaços e usa maiúsculas: `ABC1D23`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:62](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L62) | Devolve `ABC1D23`. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | Volta ao caso de uso e procura no cache. |
| debts-search-api/app | [cache.py:114](../app/cache.py#L114) | `RedisSearchCache.get` consulta o Redis. |
| debts-search-api/app | [cache.py:140](../app/cache.py#L140) | Usa a chave `debts-search:plate:ABC1D23`. |
| debts-search-api/app | [cache.py:119](../app/cache.py#L119) | Não existe resposta para essa chave. |
| debts-search-api/app | [cache.py:120](../app/cache.py#L120) | Devolve “nada”. |
| debts-search-api/app/services | [start_search.py:81](../app/services/start_search.py#L81) | Vai iniciar ou juntar uma busca. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Entra em `_start_or_join_search`. |

### 4. Criação da busca e da transação

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [start_search.py:133](../app/services/start_search.py#L133) | Sorteia o protocolo `P1`. |
| debts-search-api/app/services | [start_search.py:134](../app/services/start_search.py#L134) | Obtém o `trace_id=T1`. |
| debts-search-api/app/services | [start_search.py:135](../app/services/start_search.py#L135) | Obtém a hora atual. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | `now` usa o relógio do sistema. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre uma transação no banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | `session_scope` abre sessão e transação. |
| debts-search-api/app/services | [start_search.py:139](../app/services/start_search.py#L139) | Cria o Repository. |
| debts-search-api/app | [repository.py:83](../app/repository.py#L83) | O Repository recebe a sessão do banco. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Chama `_acquire_search` para criar `S1` para `ABC1D23`. |
| debts-search-api/app/services | [start_search.py:202](../app/services/start_search.py#L202) | Tenta até três vezes obter uma busca pendente. |
| debts-search-api/app | [repository.py:104](../app/repository.py#L104) | `acquire_pending_search` insere a busca. |
| debts-search-api/app | [repository.py:369](../app/repository.py#L369) | `_insert_pending_search` cria `S1` como `PENDENTE`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:276](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L276) | Usa `INSERT ON CONFLICT DO NOTHING`; um índice permite só uma busca pendente por placa. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:278](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L278) | Uma linha foi criada: `created=True`. |
| debts-search-api/app | [repository.py:106](../app/repository.py#L106) | Rele a busca criada pelo banco. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | `find_search` procura `S1` pelo identificador. |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca encontrada. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | A busca foi criada agora. |
| debts-search-api/app/services | [start_search.py:142](../app/services/start_search.py#L142) | Liga `P1` a `S1`. |
| debts-search-api/app | [repository.py:164](../app/repository.py#L164) | `add_protocol` cria o protocolo com `T1`. |
| debts-search-api/app | [repository.py:172](../app/repository.py#L172) | Coloca o novo protocolo na transação. |

### 5. Ligações de rastreio e evento

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [start_search.py:146](../app/services/start_search.py#L146) | Liga o protocolo à jornada atual. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:285](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L285) | `join_journey` valida `T1` e `P1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:291](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L291) | Há um protocolo válido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:292](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L292) | Guarda `P1` no contexto da jornada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:294](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L294) | Como `T1` já é o rastreio atual, não troca o `trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:300](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L300) | Atualiza os campos usados pelos próximos logs. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Pede a criação da solicitação aos provedores. |
| debts-search-api/app/services | [start_search.py:221](../app/services/start_search.py#L221) | `_request_search` cria os dados com `S1`, `P1` e `ABC1D23`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:90](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L90) | Valida novamente a placa no contrato da mensagem. |
| debts-search-api/app/services | [start_search.py:224](../app/services/start_search.py#L224) | Cria o envelope da mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [ports.py:43](../../vehicle-debts-common/src/vehicle_debts_common/messaging/ports.py#L43) | `Envelope.create` gera `event_id`, tipo e dados. |
| debts-search-api/app/services | [start_search.py:227](../app/services/start_search.py#L227) | Grava o evento no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:162](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L162) | `OutboxWriter.add` prepara a entrega. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:168](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L168) | Grava o evento usando `P1` como chave de roteamento. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:173](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L173) | Guarda o `traceparent` da jornada no mesmo evento. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:175](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L175) | Registra a hora de criação. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma juntos a busca, o protocolo e o evento. |

### 6. Resposta HTTP

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a visão da busca como `PENDENTE`. |
| debts-search-api/app/services | [start_search.py:164](../app/services/start_search.py#L164) | Marca a origem como `NEW_SEARCH`. |
| debts-search-api/app/services | [start_search.py:165](../app/services/start_search.py#L165) | Anuncia o resultado aos inscritos locais. |
| debts-search-api/app/services | [search_view.py:57](../app/services/search_view.py#L57) | `announce_answered` publica `SearchAnswered`. |
| debts-search-api/app | [observers.py:63](../app/observers.py#L63) | O observador de log recebe o evento. |
| debts-search-api/app | [observers.py:66](../app/observers.py#L66) | Monta os campos da linha de log. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:71](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L71) | Mascara `ABC1D23` como `ABC***3` antes do log. |
| debts-search-api/app | [observers.py:79](../app/observers.py#L79) | Liga `P1` ao log. |
| debts-search-api/app | [observers.py:80](../app/observers.py#L80) | Grava `search_answered`. |
| debts-search-api/app/services | [start_search.py:167](../app/services/start_search.py#L167) | Devolve a visão da busca. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | Monta o corpo público da resposta. |
| debts-search-api/app/services | [presenter.py:63](../app/services/presenter.py#L63) | Converte o protocolo. |
| debts-search-api/app/services | [presenter.py:67](../app/services/presenter.py#L67) | Identifica o status `PENDENTE`. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Escolhe a mensagem de busca nova. |
| debts-search-api/app/services | [presenter.py:69](../app/services/presenter.py#L69) | Gera `{"protocolo":"P1","mensagem":"..."}`. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Resposta HTTP **202**. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Converte o apresentador em `JSONResponse`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:436](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L436) | O middleware prepara os cabeçalhos da resposta. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:448](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L448) | Adiciona `X-Trace-Id=T1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:450](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L450) | Em comunicação interna, adiciona `X-Protocol-Id=P1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:441](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L441) | Entrega o 202 ao chamador. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha o escopo de log do pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Remove o contexto da jornada da execução atual. |

### 7. Publicação em segundo plano

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:232](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L232) | O publicador percorre o outbox em ciclos. |
| vehicle-debts-common/src/vehicle_debts_common | [_periodic.py:36](../../vehicle-debts-common/src/vehicle_debts_common/_periodic.py#L36) | Executa a rotina periodicamente. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:265](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L265) | Publica os eventos pendentes do lote. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:276](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L276) | Abre uma transação e reserva o próximo evento. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:301](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L301) | Busca o evento pendente mais antigo com `FOR UPDATE SKIP LOCKED`. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:315](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L315) | Recria o envelope da mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:320](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L320) | Restaura `T1` e `P1`. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:322](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L322) | Publica no RabbitMQ. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:194](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L194) | `RabbitMQPublisher.publish` recebe o envelope. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:308](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L308) | Garante a conexão. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:331](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L331) | Obtém ou declara o exchange. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:310](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L310) | Acrescenta rastreio aos cabeçalhos. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:311](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L311) | Monta a mensagem persistente. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:321](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L321) | Publica em `debts.search.requested` e espera confirmação. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:340](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L340) | Marca o evento como publicado. |
| vehicle-debts-common/src/vehicle_debts_common | [_periodic.py:44](../../vehicle-debts-common/src/vehicle_debts_common/_periodic.py#L44) | Espera 0,25 segundo antes do próximo ciclo. |
| infrastructure/local/rabbitmq | [definitions.json:52](../../infrastructure/local/rabbitmq/definitions.json#L52) | Encaminha a mensagem à fila do `fetch-strategies`. |
| fetch-strategies | [worker.py:370](../../fetch-strategies/worker.py#L370) | O worker assina essa fila. |
| fetch-strategies | [worker.py:200](../../fetch-strategies/worker.py#L200) | A outra aplicação processa a busca e depois publica `debts.search.completed`. |

## Fluxos alternativos

### Corpo inválido

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | JSON sem `placa`, com objeto inválido ou placa com tamanho inválido não passa pela schema. |
| debts-search-api/app | [errors.py:104](../app/errors.py#L104) | `RequestValidationError` chama o handler de validação. |
| debts-search-api/app | [errors.py:82](../app/errors.py#L82) | Monta o formato padrão com `trace_id`. |
| debts-search-api/app | [errors.py:89](../app/errors.py#L89) | Responde **400 `REQUISICAO_INVALIDA`**. |

### Formato da placa inválido

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | `AB-12` não corresponde ao formato esperado. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:60](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L60) | Lança `InvalidPlateError`. |
| debts-search-api/app/services | [start_search.py:240](../app/services/start_search.py#L240) | Captura o erro da biblioteca comum. |
| debts-search-api/app/services | [start_search.py:241](../app/services/start_search.py#L241) | Converte em `ApiError`. |
| debts-search-api/app | [errors.py:95](../app/errors.py#L95) | O handler conhece o erro da aplicação. |
| debts-search-api/app | [errors.py:98](../app/errors.py#L98) | Responde **400 `PLACA_INVALIDA`**. |

### Resultado concluído no cache

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [cache.py:123](../app/cache.py#L123) | Converte o valor JSON do Redis em débitos. |
| debts-search-api/app/services | [start_search.py:82](../app/services/start_search.py#L82) | Usa `_answer_from_cache`. |
| debts-search-api/app/services | [start_search.py:100](../app/services/start_search.py#L100) | Confirma no banco que a busca existe, pertence à placa e está concluída. |
| debts-search-api/app/services | [start_search.py:105](../app/services/start_search.py#L105) | Recupera o primeiro protocolo da busca. |
| debts-search-api/app/services | [start_search.py:109](../app/services/start_search.py#L109) | Marca o resultado como entregue. |
| debts-search-api/app | [repository.py:301](../app/repository.py#L301) | Faz o `UPDATE` somente se a entrega ainda não foi registrada. |
| debts-search-api/app/services | [start_search.py:115](../app/services/start_search.py#L115) | Monta a visão `CONCLUIDA`. |
| debts-search-api/app/services | [presenter.py:72](../app/services/presenter.py#L72) | Atualiza débitos e juros. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:66](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L66) | Obtém a data de referência dos cálculos. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:69](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L69) | Sem data fixa, usa hoje em São Paulo. |
| debts-search-api/app/domain | [interest.py:224](../app/domain/interest.py#L224) | Aplica a atualização em cada débito. |
| debts-search-api/app/domain | [interest.py:210](../app/domain/interest.py#L210) | Escolhe a regra pelo tipo, com Strategy. |
| debts-search-api/app/domain | [interest.py:113](../app/domain/interest.py#L113) | Calcula juros quando há atraso. |
| debts-search-api/app/domain | [interest.py:121](../app/domain/interest.py#L121) | Aplica teto de 20% ao IPVA. |
| debts-search-api/app/domain | [interest.py:119](../app/domain/interest.py#L119) | Multa não tem teto. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:64](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L64) | Quantiza o valor em duas casas decimais. |
| debts-search-api/app/services | [presenter.py:73](../app/services/presenter.py#L73) | Pede o resumo dos totais. |
| debts-search-api/app/domain | [summary.py:23](../app/domain/summary.py#L23) | Soma os valores original e atualizado. |
| debts-search-api/app/services | [presenter.py:83](../app/services/presenter.py#L83) | Responde **200**. |

Exemplo: um IPVA de R$ 1.000,00 vencido há 30 dias recebe juros de R$ 99,00 e retorna R$ 1.099,00.

### Busca já em andamento

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [db.py:278](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L278) | O índice único impede outra busca pendente da mesma placa. |
| debts-search-api/app | [repository.py:117](../app/repository.py#L117) | Procura a busca pendente existente. |
| debts-search-api/app | [repository.py:110](../app/repository.py#L110) | Marca como `não criada agora`. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | Confere se a busca existe há mais de 300 segundos. |
| debts-search-api/app/domain | [search_status.py:55](../app/domain/search_status.py#L55) | Enquanto dentro do prazo, não vence. |
| debts-search-api/app/services | [start_search.py:149](../app/services/start_search.py#L149) | Recupera o protocolo original da busca. |
| debts-search-api/app/services | [start_search.py:151](../app/services/start_search.py#L151) | Liga o novo pedido à jornada original. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:295](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L295) | Mantém o novo `trace_id` em `request_trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:296](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L296) | Passa a usar o `trace_id` da busca original. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Responde **202** com o mesmo protocolo e a mensagem de consulta em andamento. |

### Busca pendente venceu

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | O prazo de 300 segundos foi excedido. |
| debts-search-api/app/services | [expiry.py:52](../app/services/expiry.py#L52) | Tenta encerrar a busca como `ERRO`. |
| debts-search-api/app | [repository.py:234](../app/repository.py#L234) | Rele a busca com trava de linha. |
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | Confirma que `PENDENTE` pode mudar para `ERRO`. |
| debts-search-api/app | [repository.py:245](../app/repository.py#L245) | Troca o status para `ERRO`. |
| debts-search-api/app | [repository.py:246](../app/repository.py#L246) | Grava a hora de término. |
| debts-search-api/app/services | [start_search.py:214](../app/services/start_search.py#L214) | Tenta adquirir uma busca nova. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Responde **202** para a nova busca. |

Se outra réplica vencer a busca primeiro, a primeira chamada vê `ERRO` e pode juntar-se à nova busca criada pela concorrente.

### Cache indisponível ou inválido

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:105](../app/main.py#L105) | Sem `REDIS_URL`, desliga o cache. |
| debts-search-api/app | [main.py:67](../app/main.py#L67) | Usa `NullSearchCache`, que se comporta como cache vazio. |
| debts-search-api/app | [cache.py:115](../app/cache.py#L115) | Redis fora ou lento é capturado com timeout. |
| debts-search-api/app | [cache.py:117](../app/cache.py#L117) | Trata a indisponibilidade como cache vazio. |
| debts-search-api/app | [cache.py:124](../app/cache.py#L124) | Conteúdo corrompido falha na conversão. |
| debts-search-api/app | [cache.py:125](../app/cache.py#L125) | Registra `cache_entry_invalid`. |
| debts-search-api/app | [cache.py:126](../app/cache.py#L126) | A consulta continua pelo fluxo normal. |

### Entrada desatualizada no cache

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [start_search.py:101](../app/services/start_search.py#L101) | A busca não existe, pertence a outra placa ou não está concluída. |
| debts-search-api/app/services | [start_search.py:102](../app/services/start_search.py#L102) | Registra `cache_entry_stale`. |
| debts-search-api/app/services | [start_search.py:103](../app/services/start_search.py#L103) | Ignora o valor desatualizado. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Segue o fluxo normal de busca. |

### Falha ao adquirir a busca

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [repository.py:104](../app/repository.py#L104) | A inserção é recusada e a busca não pode ser reobtida em até três tentativas. |
| debts-search-api/app | [repository.py:112](../app/repository.py#L112) | Lança `SearchAcquisitionError`. |
| debts-search-api/app/services | [start_search.py:180](../app/services/start_search.py#L180) | Também falha se uma busca pendente não tiver protocolo. |
| debts-search-api/app | [errors.py:117](../app/errors.py#L117) | O erro inesperado vira **500 `ERRO_INTERNO`**. |

### Erro inesperado

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Uma falha na transação desfaz tudo que foi escrito. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | O middleware fecha o escopo do pedido. |
| debts-search-api/app | [errors.py:115](../app/errors.py#L115) | `_handle_unexpected_error` registra o erro. |
| debts-search-api/app | [errors.py:117](../app/errors.py#L117) | Responde **500 `ERRO_INTERNO`**, sem detalhes internos. |

### Falha ao publicar o evento

O pedido já recebeu a resposta 202 antes desta etapa.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:283](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L283) | Captura falha do broker. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:284](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L284) | Registra o problema no log. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:353](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L353) | `_record_failure` prepara o próximo passo. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:367](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L367) | Calcula a espera com backoff exponencial. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:369](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L369) | Tenta novamente após 1, 2, 4, 8 segundos e assim por diante até 60 segundos. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:354](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L354) | Atualiza tentativas, próxima tentativa e última falha. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:289](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L289) | Deixa o evento pendente para a próxima tentativa. |
| vehicle-debts-common/src/vehicle_debts_common | [_periodic.py:40](../../vehicle-debts-common/src/vehicle_debts_common/_periodic.py#L40) | Se o banco falha durante o ciclo, a rotina registra e recomeça depois. |

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [README do `debts-search-api`](../README.md)
- [Índice da documentação](README.md)
