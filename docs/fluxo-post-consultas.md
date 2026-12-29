# Fluxo de `POST /api/v1/consultas`

## Resumo

Inicia uma busca de débitos para uma placa, reaproveita uma busca que já esteja em andamento ou
responde com um resultado recente do cache. Sem resultado pronto, devolve o protocolo sem esperar
os provedores.

Exemplo usado no fluxo feliz: o gateway envia `{"placa":"abc-1d23"}`, o Redis não tem resultado e
não existe busca pendente para essa placa. O serviço normaliza a placa para `ABC1D23`, cria uma
busca e um protocolo. `T1`, `S1` e `P1` são identificadores fictícios usados só para facilitar a
leitura.

Padrões que aparecem no fluxo:

- **Facade**: oferece uma entrada única para consultar, reaproveitando ou iniciando a busca.
- **Cache-aside**: consulta o cache antes de criar uma busca.
- **Repository**: concentra as operações de leitura e gravação no banco.
- **Transação**: confirma a busca, o protocolo e o evento juntos.
- **Transactional Outbox**: registra o evento na mesma transação e deixa a publicação para uma
  rotina em segundo plano.
- **Observer**: publica um resultado para os assinantes locais, usados aqui para gerar logs.

## Fluxo feliz

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:121](../app/main.py#L121) | A aplicação registra o middleware que mantém o rastreio da requisição. |
| debts-search-api/app | [main.py:124](../app/main.py#L124) | A aplicação inclui o router público das consultas. |
| debts-search-api/app/routes | [consultas.py:14](../app/routes/consultas.py#L14) | O router aplica o prefixo `/api/v1/consultas`. |
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | Esta linha registra `POST /api/v1/consultas` para `create_search`. |
| debts-search-api/app | [main.py:67](../app/main.py#L67) | Na inicialização, o serviço escolhe cache Redis ou cache desligado. |
| debts-search-api/app | [main.py:69](../app/main.py#L69) | `build_services` monta os casos de uso e o apresentador. |
| debts-search-api/app | [container.py:63](../app/container.py#L63) | Cria o publicador local de eventos e registra seus observadores. |
| debts-search-api/app | [container.py:68](../app/container.py#L68) | Constrói a Facade que inicia ou reaproveita a busca. |
| debts-search-api/app | [container.py:80](../app/container.py#L80) | Constrói o apresentador que prepara respostas públicas. |
| debts-search-api/app | [main.py:83](../app/main.py#L83) | Guarda a Facade em `app.state` para as rotas usarem. |
| debts-search-api/app | [main.py:86](../app/main.py#L86) | Guarda o apresentador em `app.state`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:423](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L423) | Confirma que a chamada é HTTP e segue o fluxo de rastreio. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:407](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L407) | Neste serviço, o padrão aceita o `traceparent` recebido do gateway. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:427](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L427) | Abre o contexto de rastreio da requisição. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:460](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L460) | Lê o `traceparent` que veio do gateway. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:462](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L462) | Continua o rastreio recebido; neste exemplo, o `trace_id` é `T1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:137](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L137) | Tenta interpretar o cabeçalho de rastreio recebido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:141](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L141) | O cabeçalho válido mantém `T1` e cria um novo trecho do rastreio. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:428](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L428) | Prepara o estado da requisição para guardar o contexto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o escopo que liga o rastreio aos logs durante a chamada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:239](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L239) | Cria o contexto da jornada sem protocolo conhecido ainda. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:241](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L241) | Abre o escopo dos campos de log do pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:243](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L243) | Publica `T1` nos campos de log. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O FastAPI valida que `placa` seja texto com 1 a 16 caracteres. |
| debts-search-api/app/routes | [dependencies.py:37](../app/routes/dependencies.py#L37) | A rota declara que precisa da Facade de início da busca. |
| debts-search-api/app/routes | [dependencies.py:13](../app/routes/dependencies.py#L13) | A dependência busca a Facade no estado da aplicação. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | Devolve a Facade para a rota. |
| debts-search-api/app/routes | [dependencies.py:40](../app/routes/dependencies.py#L40) | A rota declara que precisa do apresentador. |
| debts-search-api/app/routes | [dependencies.py:31](../app/routes/dependencies.py#L31) | A dependência busca o apresentador no estado da aplicação. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | Devolve o apresentador para a rota. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | `create_search` chama a Facade com a placa recebida. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | `execute` valida e normaliza `abc-1d23`. |
| debts-search-api/app/services | [start_search.py:239](../app/services/start_search.py#L239) | A Facade chama o validador compartilhado. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:51](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L51) | Confirma que o valor recebido é texto. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:55](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L55) | Confirma que a placa usa caracteres ASCII. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Remove hífen e espaços e converte para maiúsculas: `ABC1D23`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | Confere o formato antigo ou Mercosul; a placa deste exemplo é válida. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:62](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L62) | Devolve a placa normalizada. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | Procura no cache usando `ABC1D23`. |
| debts-search-api/app | [cache.py:114](../app/cache.py#L114) | O adaptador consulta a chave do Redis para a placa. |
| debts-search-api/app | [cache.py:140](../app/cache.py#L140) | A chave consultada é `debts-search:plate:ABC1D23`. |
| debts-search-api/app | [cache.py:119](../app/cache.py#L119) | Não há entrada nessa chave, então o resultado é cache miss. |
| debts-search-api/app | [cache.py:120](../app/cache.py#L120) | O cache devolve `None`, sem interromper a consulta. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Sem resultado útil no cache, inicia ou reaproveita a busca. |
| debts-search-api/app/services | [start_search.py:133](../app/services/start_search.py#L133) | Gera o novo protocolo `P1`. |
| debts-search-api/app/services | [start_search.py:134](../app/services/start_search.py#L134) | Lê o `trace_id` atual, `T1`. |
| debts-search-api/app/services | [start_search.py:247](../app/services/start_search.py#L247) | Busca o contexto de rastreio da requisição. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:218](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L218) | Lê o contexto guardado para esta chamada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:220](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L220) | Devolve o contexto com `T1`. |
| debts-search-api/app/services | [start_search.py:135](../app/services/start_search.py#L135) | Lê a hora real da criação. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | O relógio obtém o instante atual. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:78](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L78) | Devolve o instante em UTC. |
| debts-search-api/app/services | [start_search.py:136](../app/services/start_search.py#L136) | Prepara a lista de buscas antigas que, se houver, serão anunciadas após a transação. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre sessão e transação do banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | A transação confirma ao terminar sem erro e desfaz as gravações se houver falha. |
| debts-search-api/app/services | [start_search.py:139](../app/services/start_search.py#L139) | Cria um Repository ligado à sessão desta transação. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Tenta criar uma busca pendente para `ABC1D23`. |
| debts-search-api/app/services | [start_search.py:202](../app/services/start_search.py#L202) | O caso de uso pede ao Repository uma busca pendente, com um identificador `S1`. |
| debts-search-api/app | [repository.py:104](../app/repository.py#L104) | Tenta adquirir a busca; há até três tentativas se houver uma corrida no banco. |
| debts-search-api/app | [repository.py:105](../app/repository.py#L105) | A inserção foi aceita, então a busca é nova. |
| debts-search-api/app | [repository.py:369](../app/repository.py#L369) | O Repository pede a inserção ignorando conflito do índice único. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:276](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L276) | O banco insere a busca sem criar uma duplicata para a placa. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:278](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L278) | Uma linha foi criada, portanto o resultado é verdadeiro. |
| debts-search-api/app | [repository.py:106](../app/repository.py#L106) | Recarrega a busca recém-criada e marca `created=True`. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | Prepara a leitura da busca `S1`. |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca recém-inserida. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | O caso de uso identifica que esta chamada criou a busca. |
| debts-search-api/app/services | [start_search.py:142](../app/services/start_search.py#L142) | Escolhe o novo protocolo `P1`. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Cria o protocolo ligado a `S1` e a `ABC1D23`. |
| debts-search-api/app | [repository.py:164](../app/repository.py#L164) | Monta o registro do protocolo com `T1`. |
| debts-search-api/app | [repository.py:171](../app/repository.py#L171) | Adiciona o protocolo à transação. |
| debts-search-api/app | [repository.py:172](../app/repository.py#L172) | Envia o registro ao banco sem confirmar ainda a transação. |
| debts-search-api/app/services | [start_search.py:146](../app/services/start_search.py#L146) | Liga `P1` à jornada rastreada por `T1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:285](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L285) | Confere o `trace_id` da jornada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:286](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L286) | Confere o protocolo `P1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:292](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L292) | Guarda `P1` no contexto atual. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:300](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L300) | Atualiza os campos de rastreio usados nos logs. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Registra o pedido aos provedores no outbox, sem chamá-los pela requisição HTTP. |
| debts-search-api/app/services | [start_search.py:221](../app/services/start_search.py#L221) | Monta os dados do evento com `S1`, `P1` e `ABC1D23`. |
| debts-search-api/app/services | [start_search.py:224](../app/services/start_search.py#L224) | Cria o envelope do evento `debts.search.requested`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [ports.py:43](../../vehicle-debts-common/src/vehicle_debts_common/messaging/ports.py#L43) | O envelope gera um identificador para o evento e guarda tipo, dados e horário. |
| debts-search-api/app/services | [start_search.py:227](../app/services/start_search.py#L227) | Pede ao outbox que grave o evento na transação atual. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:168](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L168) | Insere o evento no banco junto da busca e do protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:173](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L173) | Guarda no evento o rastreio atual para a publicação posterior. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:175](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L175) | Registra o horário em que o evento entrou no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Ao sair do bloco, confirma a busca, o protocolo e o evento de uma só vez. |
| debts-search-api/app/services | [start_search.py:153](../app/services/start_search.py#L153) | Percorre a lista de buscas vencidas; neste caso ela está vazia. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a visão da resposta como `PENDENTE`, sem débitos ainda. |
| debts-search-api/app/services | [start_search.py:164](../app/services/start_search.py#L164) | Marca a origem como uma busca nova. |
| debts-search-api/app/services | [start_search.py:165](../app/services/start_search.py#L165) | Anuncia o resultado aos observadores locais. |
| debts-search-api/app/services | [search_view.py:57](../app/services/search_view.py#L57) | Publica o evento local `SearchAnswered`. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | O publicador percorre os inscritos para esse tipo de evento. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:70](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L70) | Entrega o evento ao observador de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:76](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L76) | Protege a chamada ao observador para que uma falha dele não interrompa a consulta. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:77](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L77) | Chama o observador de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:78](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L78) | Captura uma falha do observador e deixa o fluxo seguir. |
| debts-search-api/app | [observers.py:67](../app/observers.py#L67) | Prepara os campos do log e mascara a placa. |
| debts-search-api/app | [observers.py:79](../app/observers.py#L79) | Associa o log ao protocolo `P1`. |
| debts-search-api/app | [observers.py:80](../app/observers.py#L80) | Registra `search_answered`. |
| debts-search-api/app/services | [start_search.py:167](../app/services/start_search.py#L167) | Devolve a visão pendente para a rota. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | O apresentador transforma a visão em resposta pública. |
| debts-search-api/app/services | [presenter.py:63](../app/services/presenter.py#L63) | Converte `P1` para o formato de texto do corpo HTTP. |
| debts-search-api/app/services | [presenter.py:67](../app/services/presenter.py#L67) | Confirma que a busca continua pendente. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Escolhe a mensagem de uma busca recém-criada. |
| debts-search-api/app/services | [presenter.py:69](../app/services/presenter.py#L69) | Monta `{"protocolo":"P1","mensagem":"..."}`. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Define o status HTTP **202**. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa o corpo e o status em uma resposta JSON. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:436](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L436) | O middleware intercepta o início da resposta. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:448](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L448) | Acrescenta `X-Trace-Id: T1`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:450](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L450) | Acrescenta `X-Protocol-Id: P1` neste serviço interno. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:441](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L441) | Entrega a resposta 202 ao gateway. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha o escopo de log ao terminar o pedido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Remove o contexto de rastreio desta execução. |

O publicador periódico do outbox envia `debts.search.requested` depois, sem manter o navegador
esperando. A resposta da busca chega por outro fluxo, `debts.search.completed`.

## Fluxos alternativos

### Corpo ausente ou fora do tamanho aceito

Exemplo usado: o corpo é `{}` e não contém `placa`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:427](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L427) | Abre o contexto de rastreio para a requisição. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Mantém o contexto ativo durante o tratamento do pedido. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | A validação do modelo falha porque `placa` é obrigatória. |
| debts-search-api/app | [errors.py:69](../app/errors.py#L69) | O handler de validação de requisição está registrado. |
| debts-search-api/app | [errors.py:104](../app/errors.py#L104) | O handler monta um erro sem repetir o conteúdo rejeitado. |
| debts-search-api/app | [errors.py:20](../app/errors.py#L20) | O código do erro de validação é `REQUISICAO_INVALIDA`. |
| debts-search-api/app | [errors.py:84](../app/errors.py#L84) | O corpo do erro inclui o `trace_id` da requisição. |
| debts-search-api/app | [errors.py:89](../app/errors.py#L89) | A resposta é **400 `REQUISICAO_INVALIDA`**. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:448](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L448) | O middleware acrescenta `X-Trace-Id` à resposta. |

### Formato da placa inválido

Exemplo usado: o corpo é `{"placa":"AB-12"}`; o campo passa pelo modelo, mas não é uma placa aceita.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o escopo de rastreio e log do pedido. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O texto tem tamanho permitido, então passa pela validação do corpo. |
| debts-search-api/app/routes | [dependencies.py:13](../app/routes/dependencies.py#L13) | A rota recebe a Facade de início da busca. |
| debts-search-api/app/routes | [dependencies.py:31](../app/routes/dependencies.py#L31) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com `AB-12`. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | A Facade inicia a validação da placa. |
| debts-search-api/app/services | [start_search.py:239](../app/services/start_search.py#L239) | Chama `validate_plate`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Normaliza o valor antes de conferir o formato. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | `AB12` não corresponde ao formato aceito. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:60](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L60) | O validador lança `InvalidPlateError`. |
| debts-search-api/app/services | [start_search.py:240](../app/services/start_search.py#L240) | A Facade captura esse erro da biblioteca compartilhada. |
| debts-search-api/app/services | [start_search.py:241](../app/services/start_search.py#L241) | Converte a falha em `InvalidPlateApiError`. |
| debts-search-api/app | [errors.py:68](../app/errors.py#L68) | O handler de `ApiError` está registrado. |
| debts-search-api/app | [errors.py:44](../app/errors.py#L44) | `InvalidPlateApiError` define status **400**. |
| debts-search-api/app | [errors.py:45](../app/errors.py#L45) | O código estável da falha é `PLACA_INVALIDA`. |
| debts-search-api/app | [errors.py:98](../app/errors.py#L98) | Constrói a resposta de erro com status e mensagem da exceção. |
| debts-search-api/app | [errors.py:89](../app/errors.py#L89) | Devolve **400 `PLACA_INVALIDA`** e o `trace_id`; não consulta o cache. |

### Resultado válido no cache

Exemplo usado: a busca do cache existe no banco, pertence a `ABC1D23` e está `CONCLUIDA`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação de tamanho e tipo. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A dependência entrega a Facade à rota. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A dependência entrega o apresentador à rota. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | A rota chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Normaliza e valida a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | Consulta o cache. |
| debts-search-api/app | [cache.py:114](../app/cache.py#L114) | O Redis retorna uma entrada para a placa. |
| debts-search-api/app | [cache.py:123](../app/cache.py#L123) | Converte o JSON em `CachedSearch`. |
| debts-search-api/app/services | [start_search.py:82](../app/services/start_search.py#L82) | Como há entrada, valida-a contra o banco. |
| debts-search-api/app/services | [start_search.py:96](../app/services/start_search.py#L96) | Gera um protocolo novo para a resposta obtida do cache. |
| debts-search-api/app/services | [start_search.py:97](../app/services/start_search.py#L97) | Lê o `trace_id` atual da requisição. |
| debts-search-api/app/services | [start_search.py:98](../app/services/start_search.py#L98) | Abre transação para vincular o protocolo à busca concluída. |
| debts-search-api/app/services | [start_search.py:100](../app/services/start_search.py#L100) | Busca o registro indicado pelo cache. |
| debts-search-api/app/services | [start_search.py:101](../app/services/start_search.py#L101) | A busca existe, a placa confere e o status é `CONCLUIDA`; não entra no ramo de cache antigo. |
| debts-search-api/app/services | [start_search.py:105](../app/services/start_search.py#L105) | Procura o primeiro protocolo da busca original para identificar a origem. |
| debts-search-api/app/services | [start_search.py:106](../app/services/start_search.py#L106) | Obtém a hora em que este resultado chega ao cliente. |
| debts-search-api/app/services | [start_search.py:107](../app/services/start_search.py#L107) | Cria um protocolo novo ligado à busca concluída. |
| debts-search-api/app/services | [start_search.py:109](../app/services/start_search.py#L109) | Marca a busca como entregue para evitar uma notificação posterior. |
| debts-search-api/app | [repository.py:301](../app/repository.py#L301) | Atualiza `delivered_at` somente se ainda estiver vazio. |
| debts-search-api/app | [repository.py:314](../app/repository.py#L314) | Executa a atualização de entrega no banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma o novo protocolo e a marcação de entrega. |
| debts-search-api/app/services | [start_search.py:113](../app/services/start_search.py#L113) | Liga o protocolo novo à jornada deste pedido. |
| debts-search-api/app/services | [start_search.py:115](../app/services/start_search.py#L115) | Monta uma visão `CONCLUIDA` com os dados do cache. |
| debts-search-api/app | [cache.py:59](../app/cache.py#L59) | Converte cada débito guardado em objeto de domínio, sem juros. |
| debts-search-api/app/services | [start_search.py:84](../app/services/start_search.py#L84) | Anuncia que a origem da resposta foi o cache. |
| debts-search-api/app/services | [search_view.py:57](../app/services/search_view.py#L57) | Publica o evento local do resultado. |
| debts-search-api/app | [observers.py:80](../app/observers.py#L80) | Registra o resultado da consulta em log. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | Pede ao apresentador a resposta pública completa. |
| debts-search-api/app/services | [presenter.py:72](../app/services/presenter.py#L72) | Calcula dias de atraso e valores atualizados para a data de referência. |
| debts-search-api/app/services | [presenter.py:99](../app/services/presenter.py#L99) | Aplica o cálculo a todos os débitos usando as regras registradas por tipo. |
| debts-search-api/app/domain | [interest.py:209](../app/domain/interest.py#L209) | Para cada débito, calcula os dias de atraso e seleciona a Strategy do tipo. |
| debts-search-api/app/services | [presenter.py:73](../app/services/presenter.py#L73) | Soma os valores originais e atualizados. |
| debts-search-api/app/domain | [summary.py:23](../app/domain/summary.py#L23) | Começa os dois totais em zero. |
| debts-search-api/app/domain | [summary.py:26](../app/domain/summary.py#L26) | Percorre os débitos atualizados para acumular os valores. |
| debts-search-api/app/domain | [summary.py:30](../app/domain/summary.py#L30) | Devolve os totais arredondados para o corpo da resposta. |
| debts-search-api/app/services | [presenter.py:74](../app/services/presenter.py#L74) | Monta o corpo com protocolo, placa, débitos e resumo. |
| debts-search-api/app/services | [presenter.py:83](../app/services/presenter.py#L83) | Devolve a resposta com status **200**. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa a resposta como JSON. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:448](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L448) | O middleware devolve `X-Trace-Id` na resposta. |

### Redis indisponível ou entrada inválida

Exemplo usado: o Redis não responde ao procurar a placa. O cache não impede a consulta.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O campo `placa` passa pela validação do corpo. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | Tenta ler o cache. |
| debts-search-api/app | [cache.py:114](../app/cache.py#L114) | O pedido de leitura ao Redis falha. |
| debts-search-api/app | [cache.py:115](../app/cache.py#L115) | O adaptador captura falhas de rede e timeout do Redis. |
| debts-search-api/app | [cache.py:116](../app/cache.py#L116) | Registra `cache_unavailable` sem expor a placa inteira. |
| debts-search-api/app | [cache.py:117](../app/cache.py#L117) | Trata a falha como cache miss. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Continua iniciando ou reaproveitando a busca. |
| debts-search-api/app/services | [start_search.py:133](../app/services/start_search.py#L133) | Gera um protocolo novo. |
| debts-search-api/app/services | [start_search.py:134](../app/services/start_search.py#L134) | Obtém o rastreio atual. |
| debts-search-api/app/services | [start_search.py:135](../app/services/start_search.py#L135) | Obtém a hora real. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre uma transação. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Tenta adquirir a busca. |
| debts-search-api/app/services | [start_search.py:202](../app/services/start_search.py#L202) | Pede uma busca pendente para a placa normalizada. |
| debts-search-api/app | [repository.py:105](../app/repository.py#L105) | Como não há busca pendente, o banco aceita a inserção. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | A busca criada segue o ramo de nova consulta. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Cria o protocolo ligado à busca. |
| debts-search-api/app/services | [start_search.py:146](../app/services/start_search.py#L146) | Liga protocolo e rastreio. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Grava `debts.search.requested` no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma busca, protocolo e evento juntos. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a visão pendente. |
| debts-search-api/app/services | [start_search.py:165](../app/services/start_search.py#L165) | Publica o resultado para o observador de log. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | Pede a resposta pública ao apresentador. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Escolhe a mensagem de busca recém-criada. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Define status **202**; não aguarda o Redis nem os provedores. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Devolve a resposta JSON com o protocolo. |

Se o valor recebido do Redis não puder ser interpretado como `CachedSearch`, o serviço registra
`cache_entry_invalid` e trata o caso como cache miss ([cache.py:124](../app/cache.py#L124),
[cache.py:125](../app/cache.py#L125), [cache.py:126](../app/cache.py#L126)). Sem `REDIS_URL`, a
inicialização escolhe `NullSearchCache` ([main.py:67](../app/main.py#L67)), cujo `get` sempre
devolve cache miss ([cache.py:89](../app/cache.py#L89), [cache.py:92](../app/cache.py#L92)).

### Entrada do cache desatualizada

Exemplo usado: o cache aponta para uma busca que não existe mais no banco. A entrada não é usada.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação do modelo. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | O cache devolve uma entrada válida como JSON. |
| debts-search-api/app/services | [start_search.py:82](../app/services/start_search.py#L82) | Tenta conferir a entrada com a fonte de verdade, o banco. |
| debts-search-api/app/services | [start_search.py:96](../app/services/start_search.py#L96) | Reserva um protocolo candidato, ainda não usado. |
| debts-search-api/app/services | [start_search.py:98](../app/services/start_search.py#L98) | Abre transação para verificar a busca apontada. |
| debts-search-api/app/services | [start_search.py:100](../app/services/start_search.py#L100) | Procura a busca indicada no cache. |
| debts-search-api/app/services | [start_search.py:101](../app/services/start_search.py#L101) | Como a busca não existe, entra no caso de entrada desatualizada. |
| debts-search-api/app/services | [start_search.py:102](../app/services/start_search.py#L102) | Registra `cache_entry_stale`. |
| debts-search-api/app/services | [start_search.py:103](../app/services/start_search.py#L103) | Abandona a entrada sem criar o protocolo candidato. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | A transação vazia termina sem alterar a busca antiga. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Continua pela busca normal após descartar o cache. |
| debts-search-api/app/services | [start_search.py:133](../app/services/start_search.py#L133) | Gera o protocolo da nova consulta. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre nova transação para a busca real. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Tenta criar ou reaproveitar uma busca pendente. |
| debts-search-api/app | [repository.py:105](../app/repository.py#L105) | O banco aceita uma busca nova para a placa. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | A Facade segue o ramo de busca nova. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Cria o protocolo na transação. |
| debts-search-api/app/services | [start_search.py:146](../app/services/start_search.py#L146) | Associa o protocolo à jornada atual. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Grava o evento de busca no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma busca, protocolo e evento juntos. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a resposta pendente. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | O apresentador prepara a resposta pública. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Devolve **202** com o novo protocolo. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa e devolve a resposta. |

Também é descartada uma entrada cuja placa não combine com a busca ou cujo status não seja
`CONCLUIDA`.

### Busca da mesma placa já está em andamento

Exemplo usado: há uma busca `PENDENTE` recente para `ABC1D23`, iniciada com o protocolo `P0`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | O cache não encontra resultado pronto. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Tenta criar ou reaproveitar a busca. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre a transação. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Procura adquirir uma busca pendente para a placa. |
| debts-search-api/app | [repository.py:105](../app/repository.py#L105) | O banco não insere outra busca por causa do índice de pendências. |
| debts-search-api/app | [repository.py:108](../app/repository.py#L108) | Procura a busca que já está pendente. |
| debts-search-api/app | [repository.py:110](../app/repository.py#L110) | Devolve a busca existente com `created=False`. |
| debts-search-api/app/services | [start_search.py:206](../app/services/start_search.py#L206) | Lê o prazo máximo configurado para uma busca. |
| debts-search-api/app/services | [start_search.py:207](../app/services/start_search.py#L207) | Confere se a pendência venceu. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | Confirma que a busca está `PENDENTE`. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | O prazo ainda não passou, então não altera a busca. |
| debts-search-api/app/services | [start_search.py:211](../app/services/start_search.py#L211) | Como não venceu e não está em erro, reutiliza a busca atual. |
| debts-search-api/app/services | [start_search.py:149](../app/services/start_search.py#L149) | Procura o protocolo que iniciou a busca. |
| debts-search-api/app/services | [repository.py:130](../app/repository.py#L130) | Ordena os protocolos para escolher o primeiro. |
| debts-search-api/app/services | [start_search.py:150](../app/services/start_search.py#L150) | Usa o protocolo existente `P0`, sem criar outro. |
| debts-search-api/app/services | [start_search.py:151](../app/services/start_search.py#L151) | Entra na jornada original de `P0`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:294](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L294) | Como a jornada original tem outro trace, preserva o trace deste pedido como `request_trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:296](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L296) | Passa a usar o trace que iniciou `P0`. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta uma visão pendente com `newly_started=False`. |
| debts-search-api/app/services | [start_search.py:164](../app/services/start_search.py#L164) | Marca a origem como busca reaproveitada. |
| debts-search-api/app/services | [start_search.py:165](../app/services/start_search.py#L165) | Publica o resultado para o observador de log. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | O apresentador recebe a visão. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Seleciona a mensagem para uma busca já em andamento. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Devolve **202** com o protocolo original `P0`. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa a resposta para o gateway. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:448](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L448) | A resposta carrega o trace da jornada original. |

Neste ramo não se cria protocolo e não se grava outro evento no outbox.

### Busca pendente ultrapassou o prazo

Exemplo usado: a busca pendente de `ABC1D23` passou do prazo; esta chamada a encerra e começa uma
busca nova.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | O cache não tem resultado pronto. |
| debts-search-api/app/services | [start_search.py:87](../app/services/start_search.py#L87) | Segue para iniciar ou reaproveitar a busca. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre a transação do banco. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Encontra a busca pendente já existente. |
| debts-search-api/app/services | [start_search.py:207](../app/services/start_search.py#L207) | Confere o prazo máximo da busca existente. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | O prazo passou, então o caso de uso tenta encerrá-la. |
| debts-search-api/app/services | [expiry.py:52](../app/services/expiry.py#L52) | Muda a busca vencida para `ERRO`. |
| debts-search-api/app | [repository.py:234](../app/repository.py#L234) | Recarrega a busca com trava para resolver concorrência. |
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | Confirma que `PENDENTE` pode mudar para `ERRO`. |
| debts-search-api/app | [repository.py:245](../app/repository.py#L245) | Atualiza o estado para `ERRO`. |
| debts-search-api/app | [repository.py:246](../app/repository.py#L246) | Registra a hora em que a busca terminou. |
| debts-search-api/app | [repository.py:250](../app/repository.py#L250) | Envia a alteração à transação. |
| debts-search-api/app/services | [expiry.py:96](../app/services/expiry.py#L96) | Recupera o primeiro protocolo da busca antiga para atribuir o log à jornada correta. |
| debts-search-api/app/services | [start_search.py:209](../app/services/start_search.py#L209) | Guarda a busca vencida para anunciá-la após confirmar a transação. |
| debts-search-api/app/services | [start_search.py:214](../app/services/start_search.py#L214) | Tenta criar uma nova busca para a mesma placa. |
| debts-search-api/app/services | [repository.py:105](../app/repository.py#L105) | O estado antigo já não bloqueia a placa, então a nova inserção é aceita. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | Segue o ramo de busca nova. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Cria o novo protocolo. |
| debts-search-api/app/services | [start_search.py:146](../app/services/start_search.py#L146) | Liga o protocolo novo à jornada deste pedido. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Grava o evento da busca nova no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma juntos o encerramento antigo, a busca nova, o protocolo e o evento. |
| debts-search-api/app/services | [start_search.py:154](../app/services/start_search.py#L154) | Publica o aviso da busca antiga dentro da jornada dela. |
| debts-search-api/app/services | [expiry.py:106](../app/services/expiry.py#L106) | Abre temporariamente a jornada original para o log de expiração. |
| debts-search-api/app/services | [expiry.py:58](../app/services/expiry.py#L58) | Publica a mudança de estado para o observador. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a visão da busca nova como pendente. |
| debts-search-api/app/services | [start_search.py:165](../app/services/start_search.py#L165) | Registra a resposta da busca nova. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | Pede a resposta pública ao apresentador. |
| debts-search-api/app/services | [presenter.py:68](../app/services/presenter.py#L68) | Escolhe a mensagem para a nova busca. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Devolve **202** com o protocolo novo; a consulta vencida não é devolvida como erro neste POST. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa e devolve a resposta. |

Se outra réplica encerrar primeiro a mesma busca, `expire_with_journey` não a anuncia novamente.
Quando a busca recarregada já está `ERRO`, o caso de uso também tenta adquirir uma busca nova.

### Outra réplica vence a busca ao mesmo tempo

Exemplo usado: uma busca pendente já passou do prazo; enquanto esta chamada espera a trava do banco,
outra réplica a encerra primeiro.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio da chamada. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | Não há resultado no cache. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre a transação da busca. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Encontra a busca pendente da mesma placa. |
| debts-search-api/app/services | [start_search.py:207](../app/services/start_search.py#L207) | Tenta expirar a busca vencida. |
| debts-search-api/app/services | [expiry.py:52](../app/services/expiry.py#L52) | Tenta marcar a busca como `ERRO`; a outra réplica já fez essa mudança. |
| debts-search-api/app | [repository.py:234](../app/repository.py#L234) | Recarrega a linha com trava e enxerga o estado confirmado pela outra réplica. |
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | A transição de `ERRO` para `ERRO` não é permitida. |
| debts-search-api/app | [repository.py:243](../app/repository.py#L243) | Devolve `False`, sem repetir a finalização. |
| debts-search-api/app/services | [expiry.py:93](../app/services/expiry.py#L93) | Como esta chamada não expirou a busca, retorna sem um aviso duplicado. |
| debts-search-api/app/services | [start_search.py:211](../app/services/start_search.py#L211) | A busca recarregada já está `ERRO`, então não é reutilizada. |
| debts-search-api/app/services | [start_search.py:214](../app/services/start_search.py#L214) | Tenta adquirir uma busca nova para a placa. |
| debts-search-api/app | [repository.py:105](../app/repository.py#L105) | A nova busca é inserida depois que o estado antigo deixou de ser pendente. |
| debts-search-api/app/services | [start_search.py:141](../app/services/start_search.py#L141) | Entra no ramo de criação de busca nova. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Cria um protocolo para a busca nova. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Registra o evento da nova busca no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Confirma a busca, o protocolo e o evento. |
| debts-search-api/app/services | [start_search.py:156](../app/services/start_search.py#L156) | Monta a visão pendente. |
| debts-search-api/app/routes | [consultas.py:31](../app/routes/consultas.py#L31) | Pede a resposta pública ao apresentador. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Devolve **202** com o protocolo da busca nova. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Serializa e devolve a resposta. |

### Falha inesperada ao gravar

Exemplo usado: o Redis não tem resultado, a busca nova começa, mas o banco falha ao inserir o evento
no outbox. O estado parcial não deve ser confirmado.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:23](../app/routes/consultas.py#L23) | A rota `POST /api/v1/consultas` está registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware recebe a chamada HTTP. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:429](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L429) | Abre o contexto de rastreio do pedido. |
| debts-search-api/app | [schemas.py:21](../app/schemas.py#L21) | O corpo passa pela validação. |
| debts-search-api/app/routes | [dependencies.py:16](../app/routes/dependencies.py#L16) | A rota recebe a Facade. |
| debts-search-api/app/routes | [dependencies.py:34](../app/routes/dependencies.py#L34) | A rota recebe o apresentador. |
| debts-search-api/app/routes | [consultas.py:29](../app/routes/consultas.py#L29) | Chama a Facade com a placa. |
| debts-search-api/app/services | [start_search.py:78](../app/services/start_search.py#L78) | Valida e normaliza a placa. |
| debts-search-api/app/services | [start_search.py:80](../app/services/start_search.py#L80) | O cache não tem resultado para a placa. |
| debts-search-api/app/services | [start_search.py:138](../app/services/start_search.py#L138) | Abre a transação. |
| debts-search-api/app/services | [start_search.py:140](../app/services/start_search.py#L140) | Cria a busca pendente. |
| debts-search-api/app/services | [start_search.py:143](../app/services/start_search.py#L143) | Adiciona o protocolo à mesma transação. |
| debts-search-api/app/services | [start_search.py:147](../app/services/start_search.py#L147) | Tenta gravar o evento no outbox. |
| vehicle-debts-common/src/vehicle_debts_common | [outbox.py:168](../../vehicle-debts-common/src/vehicle_debts_common/outbox.py#L168) | O comando de inserção do evento falha no banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | A falha sai da transação, que desfaz as alterações não confirmadas. |
| debts-search-api/app | [errors.py:70](../app/errors.py#L70) | O handler genérico está registrado para falhas inesperadas. |
| debts-search-api/app | [errors.py:115](../app/errors.py#L115) | Registra o tipo do erro sem devolver detalhes internos ao cliente. |
| debts-search-api/app | [errors.py:117](../app/errors.py#L117) | Monta o erro interno padrão. |
| debts-search-api/app | [errors.py:89](../app/errors.py#L89) | Devolve **500 `ERRO_INTERNO`** com o `trace_id`. |

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [README do `debts-search-api`](../README.md)
- [Índice da documentação](README.md)
