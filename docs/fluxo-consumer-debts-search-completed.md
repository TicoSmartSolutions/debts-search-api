# Fluxo de `queue consumer debts.search.completed`

## Resumo

Recebe o resultado de uma busca de débitos publicado pelo `fetch-strategies` e o aplica uma única vez: grava o estado final, os débitos e as respostas brutas, e atualiza o cache.

Exemplo usado no fluxo feliz:

- Evento `9f1c0c3e-2b7a-4a55-9a3e-5d2f6c1b8e01`, com os cabeçalhos `traceparent` `00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01` e `X-Protocol-Id` `c1a7f3d2-8b4e-4c19-a2f5-7e9d0b6a1234`.
- Busca `4d0b2e90-52e2-4f0d-bdc7-6982f1b7d001`, placa `ABC1234`, status `SUCCESS`, resposta do provedor em `2026-07-16T13:00:00Z`.
- Um débito IPVA de `"1500.00"` (vencimento `2026-01-31`, fetcher `detran-sp`, família `sp`) e uma resposta bruta.

## Fluxo feliz

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:74](../app/main.py#L74) | Na inicialização, manda o consumidor começar a ouvir a fila. |
| debts-search-api/app | [consumer.py:29](../app/consumer.py#L29) | ↘ Entra em `start`: liga a fila `debts-search-api.debts.search.completed` ao método `handle`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:221](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L221) | ↘ Entra em `subscribe` e depois em `connect`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:170](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L170) | ↘ Entra em `_ensure_open`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:254](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L254) | Confirma que o adaptador não foi fechado. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:171](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L171) | ↩ Volta para `connect`: usa uma trava para não abrir duas conexões. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:172](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L172) | A conexão já existe, aberta na inicialização. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:173](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L173) | Sai sem abrir outra conexão. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:222](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L222) | ↩ Volta para `subscribe`: confere se a fila existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:284](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L284) | ↘ Entra em `_assert_exists`: garante que há conexão. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:286](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L286) | Abre um canal descartável só para a conferência. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:287](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L287) | O item conferido não é uma exchange, é uma fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:290](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L290) | A fila existe no RabbitMQ. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:223](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L223) | ↩ Volta para `subscribe`: garante que há um canal de consumo. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:226](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L226) | Pega a referência da fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:228](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L228) | Define a função que receberá cada mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:231](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L231) | Começa a consumir com confirmação manual (a mensagem só sai da fila quando o serviço confirmar). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:232](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L232) | Guarda a inscrição para poder cancelá-la ao desligar. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:229](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L229) | **Chega a mensagem**: `on_message` manda tratá-la com acompanhamento. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:347](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L347) | ↘ Entra em `_track`: identifica a tarefa atual. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:348](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L348) | A tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:349](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L349) | Marca a mensagem como em andamento, para o desligamento esperar por ela. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:352](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L352) | Executa o tratamento. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:362](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L362) | ↘ Entra em `_handle`: pede a leitura do envelope. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:387](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L387) | ↘ Entra em `_decode`: transforma o corpo JSON em `Envelope`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [ports.py:20](../../vehicle-debts-common/src/vehicle_debts_common/messaging/ports.py#L20) | Validação automática do envelope: identificador, tipo, data e dados estão corretos. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:363](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L363) | ↩ Volta para `_handle`: o envelope é válido. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:367](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L367) | Prepara o rastreio a partir dos cabeçalhos da mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:389](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L389) | ↘ Entra em `extract_traceparent`: procura o cabeçalho `traceparent`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:370](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L370) | ↘ Entra em `_find_header`: há cabeçalhos. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:373](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L373) | Passa o nome procurado para minúsculas. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:374](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L374) | Percorre os cabeçalhos. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:375](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L375) | Encontra o cabeçalho com o nome procurado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:378](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L378) | O valor não veio em bytes. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:381](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L381) | Devolve o texto do `traceparent`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:137](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L137) | ↘ Entra em `continue_trace`: interpreta o texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:120](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L120) | ↘ Entra em `parse_traceparent`: o valor é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:123](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L123) | Compara com o formato padrão W3C. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:124](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L124) | O formato confere. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:127](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L127) | Separa `trace_id` e `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:128](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L128) | Nenhum deles é só zeros. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:131](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L131) | Devolve o contexto recebido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:138](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L138) | ↩ Volta para `continue_trace`: o contexto é válido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:141](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L141) | Continua o mesmo rastreio em um novo trecho. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:100](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L100) | ↘ Entra em `child`: mantém o `trace_id` e pede um novo `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:76](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L76) | ↘ Entra em `_new_span_id`: começa com um valor de zeros. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:77](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L77) | Repete enquanto o valor for só zeros. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:78](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L78) | Sorteia o novo `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:80](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L80) | Devolve o `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:368](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L368) | ↩ Volta para `_handle`: vai ler o protocolo e abrir o contexto de rastreio. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:395](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L395) | ↘ Entra em `extract_protocol_id`: procura `X-Protocol-Id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:370](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L370) | ↘ Entra em `_find_header`: há cabeçalhos. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:373](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L373) | Passa o nome procurado para minúsculas. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:374](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L374) | Percorre os cabeçalhos. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:375](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L375) | Compara o nome de cada cabeçalho. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:376](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L376) | Pula o `traceparent`, que não é o procurado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:378](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L378) | No cabeçalho certo, o valor não veio em bytes. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:381](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L381) | Devolve o texto do protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:168](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L168) | ↘ Entra em `_valid_protocol_id`: o valor não é um objeto UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:170](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L170) | O valor é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:172](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L172) | Converte o texto em UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:176](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L176) | O texto já está no formato padrão. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:181](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L181) | É um UUID versão 4, então é aceito. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:265](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L265) | ↘ Entra em `use_trace_context`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:239](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L239) | ↘ Entra em `_journey_scope`: cria o estado de rastreio (valida o protocolo como acima). |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:240](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L240) | Torna esse estado o atual. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:241](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L241) | Abre os campos de log desta mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:243](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L243) | Publica o estado nos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:201](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L201) | ↘ Entra em `publish`: coloca `trace_id` e `protocol_id` nos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:206](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L206) | Não é um pedido HTTP, então não há `request.state`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:244](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L244) | ↩ Volta para `_journey_scope`: entrega o estado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:266](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L266) | ↩ Volta para `use_trace_context`: entrega o contexto. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:370](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L370) | ↩ Volta para `_handle`: chama o consumidor. |
| debts-search-api/app | [consumer.py:39](../app/consumer.py#L39) | ↘ Entra em `handle`: valida os dados do evento pelo contrato. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:96](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L96) | Validação automática: `search_id` é um texto não vazio. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:97](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L97) | Validação automática da placa. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:51](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L51) | ↘ Entra em `validate_plate`: a placa é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:55](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L55) | Só tem caracteres ASCII (sem acentos ou símbolos especiais). |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Pede a placa padronizada. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:24](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L24) | ↘ Entra em `normalize_plate`: tira espaços e hífens e põe em maiúsculas (`ABC1234`). |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | ↩ Volta para `validate_plate`: o formato é aceito. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:62](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L62) | Devolve `ABC1234`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:98](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L98) | `status` `SUCCESS` é um resultado conhecido. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:99](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L99) | O horário do provedor é opcional, tem fuso e veio preenchido. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:100](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L100) | Valida a lista de débitos (um item). |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:43](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L43) | O tipo do débito é `IPVA`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:44](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L44) | O valor original é dinheiro maior que zero. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:64](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L64) | ↘ Entra em `quantize_money`: converte o texto `"1500.00"`. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:23](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L23) | ↘ Entra em `_to_decimal`: o valor não é verdadeiro/falso. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:26](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L26) | Ainda não é um número decimal exato. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:28](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L28) | É um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:29](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L29) | Converte o texto, sem passar por número de ponto flutuante. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:46](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L46) | ↘ Entra em `_decimal_from_text`: cria o decimal `1500.00`. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:36](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L36) | ↩ Volta para `_to_decimal`: o número é finito. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:39](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L39) | Devolve o decimal. |
| vehicle-debts-common/src/vehicle_debts_common | [money.py:67](../../vehicle-debts-common/src/vehicle_debts_common/money.py#L67) | ↩ Volta para `quantize_money`: arredonda para 2 casas. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [base.py:12](../../vehicle-debts-common/src/vehicle_debts_common/contracts/base.py#L12) | ↩ Volta para o contrato: confirma que o valor é maior que zero. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:45](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L45) | Valida o vencimento. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:46](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L46) | Valida o fetcher (quem buscou). |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:47](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L47) | Valida a família. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:101](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L101) | Valida a lista de respostas brutas (um item). |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:57](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L57) | Valida o fetcher da resposta bruta. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:58](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L58) | Valida o número da tentativa. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:59](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L59) | Valida o código de resposta do provedor. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:60](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L60) | Valida o tipo do conteúdo. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:61](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L61) | Valida o corpo recebido do provedor. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:62](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L62) | Valida o horário de recebimento. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:69](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L69) | ↘ Entra em `_strip_nul` para `content_type`: limpa caracteres nulos. |
| vehicle-debts-common/src/vehicle_debts_common | [sanitize.py:18](../../vehicle-debts-common/src/vehicle_debts_common/sanitize.py#L18) | ↘ Entra em `strip_nul`: não há caractere nulo. |
| vehicle-debts-common/src/vehicle_debts_common | [sanitize.py:19](../../vehicle-debts-common/src/vehicle_debts_common/sanitize.py#L19) | Devolve o texto sem mudanças. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:69](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L69) | Repete a limpeza para `body` (mesmo caminho: sem caractere nulo). |
| debts-search-api/app | [consumer.py:40](../app/consumer.py#L40) | ↩ Volta para `handle`: com `data` criado, chama o caso de uso. |
| debts-search-api/app/services | [complete_search.py:79](../app/services/complete_search.py#L79) | ↘ Entra em `execute` (padrão **Facade**, uma porta única para o caso de uso): `completion` começa vazio. |
| debts-search-api/app/services | [complete_search.py:81](../app/services/complete_search.py#L81) | Define o efeito a rodar dentro da transação. |
| debts-search-api/app/services | [complete_search.py:85](../app/services/complete_search.py#L85) | Pede à **Inbox** (registro de eventos já tratados) que rode o efeito uma única vez. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:116](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L116) | ↘ Entra em `process`: abre uma unidade de trabalho no banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | ↘ Entra em `session_scope`: abre a sessão e a **transação** (grava tudo ou nada). |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:165](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L165) | Entrega a sessão a quem chamou. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:117](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L117) | ↩ Volta para `process`: tenta reservar o evento. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:88](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L88) | ↘ Entra em `claim`: o nome do consumidor não está vazio. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:91](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L91) | Monta o registro com consumidor, `event_id` e horário. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: pede o horário. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:42](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L42) | ↘ Entra em `_utc_now`: devolve o horário UTC atual. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:75](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L75) | ↩ Volta para `now`: o horário tem fuso. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:78](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L78) | Devolve o horário em UTC. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:271](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L271) | ↘ Entra em `insert_ignore_conflicts`: descobre qual é o banco (PostgreSQL). |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:272](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L272) | Escolhe o comando de inserção desse banco. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:273](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L273) | O banco é suportado. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:276](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L276) | Insere o registro, ignorando se já existir. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:278](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L278) | Inseriu uma linha: devolve `True` (evento novo). |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:120](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L120) | ↩ Volta para `process`: executa o efeito na mesma transação. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↘ Entra em `effect`: chama `_finish_search`. |
| debts-search-api/app/services | [complete_search.py:100](../app/services/complete_search.py#L100) | ↘ Entra em `_finish_search`: calcula o estado final. |
| debts-search-api/app/services | [complete_search.py:171](../app/services/complete_search.py#L171) | ↘ Entra em `_to_search_status`: o resultado não é `FAILED`. |
| debts-search-api/app/services | [complete_search.py:174](../app/services/complete_search.py#L174) | O horário do provedor está presente. |
| debts-search-api/app/services | [complete_search.py:177](../app/services/complete_search.py#L177) | Devolve `CONCLUIDA`. |
| debts-search-api/app/services | [complete_search.py:101](../app/services/complete_search.py#L101) | ↩ Volta para `_finish_search`: converte o identificador da busca. |
| debts-search-api/app/services | [complete_search.py:184](../app/services/complete_search.py#L184) | ↘ Entra em `_parse_search_id`: o texto vira um UUID. |
| debts-search-api/app/services | [complete_search.py:102](../app/services/complete_search.py#L102) | ↩ Volta para `_finish_search`: o identificador é válido. |
| debts-search-api/app/services | [complete_search.py:105](../app/services/complete_search.py#L105) | Cria o **Repository** (um "arquivista" que guarda e busca os dados). |
| debts-search-api/app | [repository.py:83](../app/repository.py#L83) | ↘ Entra em `SearchRepository.__init__`: guarda a sessão da transação. |
| debts-search-api/app/services | [complete_search.py:106](../app/services/complete_search.py#L106) | ↩ Volta para `_finish_search`: procura a busca. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | ↘ Entra em `find_search`: monta a consulta pelo identificador. |
| debts-search-api/app | [repository.py:149](../app/repository.py#L149) | Não pede bloqueio da linha nesta leitura. |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca `PENDENTE` da placa `ABC1234`. |
| debts-search-api/app/services | [complete_search.py:107](../app/services/complete_search.py#L107) | ↩ Volta para `_finish_search`: a busca existe. |
| debts-search-api/app/services | [complete_search.py:113](../app/services/complete_search.py#L113) | Procura o primeiro protocolo da busca. |
| debts-search-api/app | [repository.py:130](../app/repository.py#L130) | ↘ Entra em `find_first_protocol`: monta a consulta do protocolo mais antigo. |
| debts-search-api/app | [repository.py:137](../app/repository.py#L137) | Devolve o protocolo `c1a7f3d2-...`, com `trace_id` `4bf92f3577b34da6a3ce929d0e0e4736`. |
| debts-search-api/app/services | [complete_search.py:114](../app/services/complete_search.py#L114) | ↩ Volta para `_finish_search`: há protocolo. |
| debts-search-api/app/services | [complete_search.py:115](../app/services/complete_search.py#L115) | Entra na jornada desse protocolo (o rastreio da consulta original). |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:285](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L285) | ↘ Entra em `join_journey`: valida o `trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:151](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L151) | ↘ Entra em `_valid_trace_id`: o valor é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:154](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L154) | Tira espaços das pontas. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:155](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L155) | Tem 32 caracteres hexadecimais e não é só zeros. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:158](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L158) | Devolve o `trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:286](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L286) | ↩ Volta para `join_journey`: valida o protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:168](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L168) | ↘ Entra em `_valid_protocol_id`: aqui o valor já é um UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:169](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L169) | Usa o próprio UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:181](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L181) | É versão 4: devolve o texto do UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:287](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L287) | ↩ Volta para `join_journey`: há valores para aplicar. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:290](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L290) | Usa o estado de rastreio aberto para a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:291](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L291) | Há protocolo válido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:292](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L292) | Liga o protocolo aos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:294](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L294) | O `trace_id` da consulta é diferente do que veio na mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:295](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L295) | Guarda o da mensagem como `request_trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:296](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L296) | Passa a usar o `trace_id` `4bf92f...` da jornada, com um novo `span_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:76](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L76) | ↘ Entra em `_new_span_id`: sorteia o `span_id` (como explicado acima). |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:300](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L300) | ↩ Volta para `join_journey`: publica o estado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:201](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L201) | ↘ Entra em `publish`: atualiza os campos dos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:206](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L206) | Não há `request.state`. |
| debts-search-api/app/services | [complete_search.py:117](../app/services/complete_search.py#L117) | ↩ Volta para `_finish_search`: como é `CONCLUIDA`, converte os débitos. |
| debts-search-api/app/services | [complete_search.py:193](../app/services/complete_search.py#L193) | ↘ Entra em `_to_debts`: cria um `Debt` para cada débito recebido. |
| debts-search-api/app/domain | [interest.py:70](../app/domain/interest.py#L70) | ↘ Entra em `Debt.__post_init__`: `1500.00` é positivo e válido. |
| debts-search-api/app/services | [complete_search.py:118](../app/services/complete_search.py#L118) | ↩ Volta para `_finish_search`: manda encerrar a busca. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: calcula o horário de conclusão (como explicado acima). |
| debts-search-api/app | [repository.py:232](../app/repository.py#L232) | ↘ Entra em `finish_search`: confere se o resultado faz sentido. |
| debts-search-api/app | [repository.py:395](../app/repository.py#L395) | ↘ Entra em `_validate_outcome`: verifica se o estado é final. |
| debts-search-api/app/domain | [search_status.py:43](../app/domain/search_status.py#L43) | ↘ Entra em `is_final`: `CONCLUIDA` não muda mais. |
| debts-search-api/app | [repository.py:398](../app/repository.py#L398) | ↩ Volta para `_validate_outcome`: a conclusão tem horário do provedor. |
| debts-search-api/app | [repository.py:401](../app/repository.py#L401) | Não é um erro com débitos. |
| debts-search-api/app | [repository.py:234](../app/repository.py#L234) | ↩ Volta para `finish_search`: relê a busca, agora bloqueando a linha. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | ↘ Entra em `find_search`: monta a consulta. |
| debts-search-api/app | [repository.py:149](../app/repository.py#L149) | Desta vez o bloqueio foi pedido. |
| debts-search-api/app | [repository.py:150](../app/repository.py#L150) | Acrescenta o **bloqueio de linha** (só um processo altera a busca por vez). |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca bloqueada. |
| debts-search-api/app | [repository.py:235](../app/repository.py#L235) | ↩ Volta para `finish_search`: a busca existe. |
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | Pergunta se a mudança de estado é permitida. |
| debts-search-api/app/domain | [search_status.py:30](../app/domain/search_status.py#L30) | ↘ Entra em `can_transition`: `PENDENTE → CONCLUIDA` é permitida (máquina de estados). |
| debts-search-api/app | [repository.py:245](../app/repository.py#L245) | ↩ Volta para `finish_search`: muda o estado para `CONCLUIDA`. |
| debts-search-api/app | [repository.py:246](../app/repository.py#L246) | Grava o horário de conclusão. |
| debts-search-api/app | [repository.py:247](../app/repository.py#L247) | Grava o horário da resposta do provedor. |
| debts-search-api/app | [repository.py:248](../app/repository.py#L248) | Acrescenta os débitos à sessão. |
| debts-search-api/app | [repository.py:408](../app/repository.py#L408) | ↘ Entra em `_to_debt_records`: cria a linha do IPVA, sem juros. |
| debts-search-api/app | [repository.py:249](../app/repository.py#L249) | ↩ Volta para `finish_search`: acrescenta as respostas brutas. |
| debts-search-api/app | [repository.py:426](../app/repository.py#L426) | ↘ Entra em `_to_raw_response_records`: cria a linha de auditoria em JSON. |
| debts-search-api/app | [repository.py:250](../app/repository.py#L250) | ↩ Volta para `finish_search`: envia as alterações ao banco, ainda sem confirmar. |
| debts-search-api/app | [repository.py:252](../app/repository.py#L252) | Devolve `True`: a busca foi encerrada agora. |
| debts-search-api/app/services | [complete_search.py:126](../app/services/complete_search.py#L126) | ↩ Volta para `_finish_search`: a busca foi mesmo alterada. |
| debts-search-api/app/services | [complete_search.py:129](../app/services/complete_search.py#L129) | Devolve o resumo do que mudou. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↩ Volta para `effect`: guarda o resumo em `completion`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:122](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L122) | ↩ Volta para `process`: devolve `True`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Ao sair de `session_scope`, **confirma a transação**: registro da Inbox e resultado são gravados juntos. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento foi processado agora. |
| debts-search-api/app/services | [complete_search.py:92](../app/services/complete_search.py#L92) | Há algo a fazer depois da gravação. |
| debts-search-api/app/services | [complete_search.py:93](../app/services/complete_search.py#L93) | Chama `_after_commit`. |
| debts-search-api/app/services | [complete_search.py:134](../app/services/complete_search.py#L134) | ↘ Entra em `_after_commit`: é sucesso com horário do provedor. |
| debts-search-api/app/services | [complete_search.py:135](../app/services/complete_search.py#L135) | Monta a entrada do cache. |
| debts-search-api/app | [cache.py:44](../app/cache.py#L44) | ↘ Entra em `CachedSearch.from_domain`: guarda a busca, o horário e o IPVA sem juros. |
| debts-search-api/app/services | [complete_search.py:138](../app/services/complete_search.py#L138) | ↩ Volta para `_after_commit`: grava o **cache** (cópia rápida para as próximas consultas). |
| vehicle-debts-common/src/vehicle_debts_common | [config_proxy.py:268](../../vehicle-debts-common/src/vehicle_debts_common/config_proxy.py#L268) | ↘ Entra em `get`: a chave do tempo de vida do cache é registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [config_proxy.py:271](../../vehicle-debts-common/src/vehicle_debts_common/config_proxy.py#L271) | Devolve o tempo em memória (1500 segundos por padrão). |
| debts-search-api/app | [cache.py:132](../app/cache.py#L132) | ↘ Entra em `RedisSearchCache.put`: grava no Redis com prazo de validade. |
| debts-search-api/app | [cache.py:140](../app/cache.py#L140) | ↘ Entra em `_key`: monta a chave da placa. |
| debts-search-api/app/services | [complete_search.py:140](../app/services/complete_search.py#L140) | ↩ Volta para `_after_commit`: sucesso não tem motivo de falha. |
| debts-search-api/app/services | [complete_search.py:141](../app/services/complete_search.py#L141) | Publica `StatusChanged` (`PENDENTE → CONCLUIDA`) para os observadores (padrão **Observer**: quem se inscreveu é avisado). |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: horário do evento (como explicado acima). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↘ Entra em `publish`: percorre os tipos com inscritos. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento é do tipo `StatusChanged`. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:69](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L69) | Percorre os inscritos desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:70](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L70) | Entrega o evento ao inscrito de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:77](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L77) | ↘ Entra em `_deliver`: chama o inscrito, protegido contra falhas. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:88](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L88) | ↘ Entra em `log_status_change`: o evento é o esperado. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:91](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L91) | Registra `status_changed` no log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↩ Volta para `publish`: olha o próximo tipo (`SearchAnswered`). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento não é desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:67](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L67) | Pula esse tipo e encerra a publicação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: o consumidor terminou sem erro, então confirma a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Ao sair do contexto de rastreio, fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

## Fluxos alternativos

Cada caminho abaixo começa no ponto em que passa a ser diferente do fluxo feliz e vai até o fim. Tudo o que vem antes é igual ao fluxo feliz.

### O envelope está malformado

Exemplo usado: chega o corpo cortado `{"type": "debts.search.completed"`, que não é um JSON válido.

Diverge na leitura do corpo, em [rabbitmq.py:387](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L387).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:387](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L387) | ↘ Entra em `_decode`: a leitura do corpo falha. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:389](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L389) | Registra o erro, sem escrever o corpo no log. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:397](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L397) | Devolve `None`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:363](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L363) | ↩ Volta para `_handle`: não há envelope. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:364](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L364) | Manda rejeitar sem devolver à fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: não é confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:433](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L433) | **Descarta**: vai direto para a fila de mensagens mortas (**DLQ**, onde ficam as que não puderam ser tratadas). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:365](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L365) | ↩ Volta para `_handle` e encerra. O consumidor nunca é chamado. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### Os dados não seguem o contrato

Exemplo usado: envelope válido, com os mesmos cabeçalhos, mas `data` é apenas `{"plate": "ABC1234"}`, sem `search_id` e sem `status`. É a primeira entrega.

Diverge na validação dos dados, em [consumer.py:39](../app/consumer.py#L39).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [consumer.py:39](../app/consumer.py#L39) | ↘ Entra em `handle`: valida os dados pelo contrato. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:96](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L96) | `search_id` está faltando: anota o erro. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:97](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L97) | Validação automática da placa. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:51](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L51) | ↘ Entra em `validate_plate`: é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:55](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L55) | Só tem caracteres ASCII. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Pede a placa padronizada. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:24](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L24) | ↘ Entra em `normalize_plate`: devolve `ABC1234`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | ↩ Volta para `validate_plate`: o formato é aceito. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:62](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L62) | Devolve a placa. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:98](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L98) | `status` está faltando: anota o erro. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:99](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L99) | Sem horário do provedor: usa `None`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:100](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L100) | Sem débitos: usa lista vazia. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [events.py:101](../../vehicle-debts-common/src/vehicle_debts_common/contracts/events.py#L101) | Sem respostas brutas: usa lista vazia. |
| debts-search-api/app | [consumer.py:39](../app/consumer.py#L39) | ↩ Volta para `handle`: lança `ValidationError`. Nada é lido nem gravado no banco. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:373](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L373) | ↩ Volta para `_handle`: captura o erro e o registra. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:377](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L377) | Faz uma pausa antes de devolver a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:402](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L402) | ↘ Entra em `_pause_before_requeue`: lê as configurações. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:403](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L403) | Calcula o expoente pela quantidade de entregas. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:465](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L465) | ↘ Entra em `_delivery_count`: procura o cabeçalho de contagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:466](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L466) | Na primeira entrega, o cabeçalho não existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:467](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L467) | Devolve `0`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:404](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L404) | ↩ Volta para a pausa: 0,5 segundo, dobrando a cada reentrega até 8 (**backoff exponencial**). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:408](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L408) | A pausa é maior que zero. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:412](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L412) | Trata o fim do prazo como normal. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:413](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L413) | Espera a pausa; um desligamento a interromperia. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:378](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L378) | ↩ Volta para `_handle`: manda devolver à fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: não é confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:433](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L433) | **Devolve à fila**. Depois do limite de 5 entregas, o RabbitMQ a move para a **DLQ** (fila de mensagens mortas). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:379](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L379) | ↩ Volta para `_handle` e encerra. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### A mensagem chega duas vezes

Exemplo usado: o evento `9f1c0c3e-2b7a-4a55-9a3e-5d2f6c1b8e01` do fluxo feliz, já gravado, é entregue de novo (por exemplo, porque a confirmação se perdeu).

Diverge quando a Inbox tenta registrar o evento, em [db.py:276](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L276).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common | [db.py:276](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L276) | Tenta inserir: o par consumidor + evento **já existe**, então ignora. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:278](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L278) | Nenhuma linha inserida: devolve `False`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:118](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L118) | ↩ Volta para `process`: devolve `False` sem rodar o efeito (**idempotência**: repetir não muda o resultado). |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | Fecha a transação sem nada a mudar. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento já tinha sido processado. |
| debts-search-api/app/services | [complete_search.py:89](../app/services/complete_search.py#L89) | Registra `search_event_already_processed`. |
| debts-search-api/app/services | [complete_search.py:90](../app/services/complete_search.py#L90) | Encerra sem tocar na busca, no cache nem nos observadores. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a repetida sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### Sucesso sem o horário do provedor

Exemplo usado: o mesmo resultado `SUCCESS`, mas sem `provider_responded_at`. O contrato aceita os dados.

Diverge no cálculo do estado final, em [complete_search.py:174](../app/services/complete_search.py#L174).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [complete_search.py:174](../app/services/complete_search.py#L174) | O horário do provedor não veio. |
| debts-search-api/app/services | [complete_search.py:175](../app/services/complete_search.py#L175) | Lança `InvalidCompletionError`: um sucesso precisa do horário. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | O erro sobe até `session_scope`, que **desfaz a transação** (rollback): o registro da Inbox também some. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:373](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L373) | ↩ Volta para `_handle`: captura o erro e o registra. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:377](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L377) | Faz uma pausa antes de devolver a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:402](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L402) | ↘ Entra em `_pause_before_requeue`: lê as configurações. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:403](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L403) | Calcula o expoente pela quantidade de entregas. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:465](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L465) | ↘ Entra em `_delivery_count`: procura o cabeçalho de contagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:466](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L466) | Na primeira entrega, o cabeçalho não existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:467](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L467) | Devolve `0`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:404](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L404) | ↩ Volta para a pausa: 0,5 segundo, dobrando a cada reentrega até 8 (**backoff exponencial**). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:408](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L408) | A pausa é maior que zero. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:412](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L412) | Trata o fim do prazo como normal. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:413](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L413) | Espera a pausa; um desligamento a interromperia. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:378](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L378) | ↩ Volta para `_handle`: manda devolver à fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: não é confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:433](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L433) | **Devolve à fila**. O erro vai se repetir e, depois do limite de 5 entregas, a mensagem vai para a **DLQ**. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:379](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L379) | ↩ Volta para `_handle` e encerra. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### O identificador da busca não é um UUID

Exemplo usado: `search_id` é `busca-123`.

Diverge na conversão do identificador, em [complete_search.py:184](../app/services/complete_search.py#L184).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [complete_search.py:184](../app/services/complete_search.py#L184) | ↘ Em `_parse_search_id`: `busca-123` não é um UUID e a conversão falha. |
| debts-search-api/app/services | [complete_search.py:186](../app/services/complete_search.py#L186) | Registra `search_result_with_invalid_id`. |
| debts-search-api/app/services | [complete_search.py:187](../app/services/complete_search.py#L187) | Devolve `None`. |
| debts-search-api/app/services | [complete_search.py:102](../app/services/complete_search.py#L102) | ↩ Volta para `_finish_search`: não há identificador. |
| debts-search-api/app/services | [complete_search.py:103](../app/services/complete_search.py#L103) | Devolve `None`: nada muda. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↩ Volta para `effect`: `completion` fica `None`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:122](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L122) | ↩ Volta para `process`: devolve `True`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | **Confirma a transação**: só o registro da Inbox é gravado, então o evento não será tratado de novo. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento foi processado agora. |
| debts-search-api/app/services | [complete_search.py:92](../app/services/complete_search.py#L92) | `completion` é `None`: não mexe no cache nem avisa os observadores. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### A busca não existe

Exemplo usado: `search_id` é `11111111-2222-4333-8444-555555555555`, que não está no banco.

Diverge na procura da busca, em [repository.py:152](../app/repository.py#L152).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Em `find_search`: nenhuma busca tem esse identificador; devolve `None`. |
| debts-search-api/app/services | [complete_search.py:107](../app/services/complete_search.py#L107) | ↩ Volta para `_finish_search`: a busca não existe. |
| debts-search-api/app/services | [complete_search.py:108](../app/services/complete_search.py#L108) | Registra `search_result_for_unknown_search`. |
| debts-search-api/app/services | [complete_search.py:109](../app/services/complete_search.py#L109) | Devolve `None`: nada muda. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↩ Volta para `effect`: `completion` fica `None`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:122](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L122) | ↩ Volta para `process`: devolve `True`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | **Confirma a transação**: só o registro da Inbox é gravado. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento foi processado agora. |
| debts-search-api/app/services | [complete_search.py:92](../app/services/complete_search.py#L92) | `completion` é `None`: não mexe no cache nem avisa os observadores. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### A busca já tinha terminado

Exemplo usado: chega outro evento (com outro `event_id`) para a mesma busca, que já está `CONCLUIDA`. A Inbox o trata como novo.

Diverge na mudança de estado, em [repository.py:238](../app/repository.py#L238).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | Em `finish_search`, com a linha bloqueada: pergunta se a busca, já `CONCLUIDA`, pode mudar. |
| debts-search-api/app/domain | [search_status.py:30](../app/domain/search_status.py#L30) | ↘ Entra em `can_transition`: um estado final não muda; devolve `False`. |
| debts-search-api/app | [repository.py:239](../app/repository.py#L239) | ↩ Volta para `finish_search`: registra que o resultado foi ignorado. |
| debts-search-api/app | [repository.py:243](../app/repository.py#L243) | Devolve `False`, sem alterar a busca. |
| debts-search-api/app/services | [complete_search.py:126](../app/services/complete_search.py#L126) | ↩ Volta para `_finish_search`: nada foi encerrado. |
| debts-search-api/app/services | [complete_search.py:127](../app/services/complete_search.py#L127) | Devolve `None`. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↩ Volta para `effect`: `completion` fica `None`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:122](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L122) | ↩ Volta para `process`: devolve `True`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | **Confirma a transação**: só o registro da Inbox é gravado. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento foi processado agora. |
| debts-search-api/app/services | [complete_search.py:92](../app/services/complete_search.py#L92) | `completion` é `None`: não mexe no cache nem avisa os observadores. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### Os provedores falharam

Exemplo usado: status `FAILED`, sem horário do provedor, sem débitos e com uma resposta bruta.

Diverge no cálculo do estado final, em [complete_search.py:171](../app/services/complete_search.py#L171).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/services | [complete_search.py:171](../app/services/complete_search.py#L171) | ↘ Em `_to_search_status`: o resultado é `FAILED`. |
| debts-search-api/app/services | [complete_search.py:172](../app/services/complete_search.py#L172) | Devolve `ERRO`. |
| debts-search-api/app/services | [complete_search.py:101](../app/services/complete_search.py#L101) | ↩ Volta para `_finish_search`: converte o identificador da busca. |
| debts-search-api/app/services | [complete_search.py:184](../app/services/complete_search.py#L184) | ↘ Entra em `_parse_search_id`: o texto vira um UUID. |
| debts-search-api/app/services | [complete_search.py:102](../app/services/complete_search.py#L102) | ↩ Volta para `_finish_search`: o identificador é válido. |
| debts-search-api/app/services | [complete_search.py:105](../app/services/complete_search.py#L105) | Cria o **Repository**. |
| debts-search-api/app | [repository.py:83](../app/repository.py#L83) | ↘ Entra em `SearchRepository.__init__`: guarda a sessão da transação. |
| debts-search-api/app/services | [complete_search.py:106](../app/services/complete_search.py#L106) | ↩ Volta para `_finish_search`: procura a busca. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | ↘ Entra em `find_search`: monta a consulta. |
| debts-search-api/app | [repository.py:149](../app/repository.py#L149) | Não pede bloqueio da linha nesta leitura. |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca `PENDENTE`. |
| debts-search-api/app/services | [complete_search.py:107](../app/services/complete_search.py#L107) | ↩ Volta para `_finish_search`: a busca existe. |
| debts-search-api/app/services | [complete_search.py:113](../app/services/complete_search.py#L113) | Procura o primeiro protocolo da busca. |
| debts-search-api/app | [repository.py:130](../app/repository.py#L130) | ↘ Entra em `find_first_protocol`: monta a consulta do protocolo mais antigo. |
| debts-search-api/app | [repository.py:137](../app/repository.py#L137) | Devolve o protocolo e o `trace_id` da consulta original. |
| debts-search-api/app/services | [complete_search.py:114](../app/services/complete_search.py#L114) | ↩ Volta para `_finish_search`: há protocolo. |
| debts-search-api/app/services | [complete_search.py:115](../app/services/complete_search.py#L115) | Entra na jornada desse protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:285](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L285) | ↘ Entra em `join_journey`: valida o `trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:151](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L151) | ↘ Entra em `_valid_trace_id`: o valor é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:154](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L154) | Tira espaços das pontas. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:155](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L155) | Tem o formato certo e não é só zeros. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:158](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L158) | Devolve o `trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:286](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L286) | ↩ Volta para `join_journey`: valida o protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:168](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L168) | ↘ Entra em `_valid_protocol_id`: o valor já é um UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:169](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L169) | Usa o próprio UUID. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:181](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L181) | É versão 4: devolve o texto. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:287](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L287) | ↩ Volta para `join_journey`: há valores para aplicar. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:290](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L290) | Usa o estado de rastreio aberto para a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:291](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L291) | Há protocolo válido. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:292](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L292) | Liga o protocolo aos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:294](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L294) | O `trace_id` da consulta é diferente do que veio na mensagem. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:295](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L295) | Guarda o da mensagem como `request_trace_id`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:296](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L296) | Passa a usar o `trace_id` da jornada. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:76](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L76) | ↘ Entra em `_new_span_id`: sorteia o `span_id` (como no fluxo feliz). |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:300](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L300) | ↩ Volta para `join_journey`: publica o estado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:201](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L201) | ↘ Entra em `publish`: atualiza os campos dos logs. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:206](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L206) | Não há `request.state`. |
| debts-search-api/app/services | [complete_search.py:117](../app/services/complete_search.py#L117) | ↩ Volta para `_finish_search`: como é `ERRO`, a lista de débitos fica vazia. |
| debts-search-api/app/services | [complete_search.py:118](../app/services/complete_search.py#L118) | Manda encerrar a busca. |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: horário de conclusão (como no fluxo feliz). |
| debts-search-api/app | [repository.py:232](../app/repository.py#L232) | ↘ Entra em `finish_search`: confere se o resultado faz sentido. |
| debts-search-api/app | [repository.py:395](../app/repository.py#L395) | ↘ Entra em `_validate_outcome`: verifica se o estado é final. |
| debts-search-api/app/domain | [search_status.py:43](../app/domain/search_status.py#L43) | ↘ Entra em `is_final`: `ERRO` não muda mais. |
| debts-search-api/app | [repository.py:398](../app/repository.py#L398) | ↩ Volta para `_validate_outcome`: não é conclusão, então não exige horário do provedor. |
| debts-search-api/app | [repository.py:401](../app/repository.py#L401) | É um erro sem débitos: aceito. |
| debts-search-api/app | [repository.py:234](../app/repository.py#L234) | ↩ Volta para `finish_search`: relê a busca, bloqueando a linha. |
| debts-search-api/app | [repository.py:148](../app/repository.py#L148) | ↘ Entra em `find_search`: monta a consulta. |
| debts-search-api/app | [repository.py:149](../app/repository.py#L149) | Desta vez o bloqueio foi pedido. |
| debts-search-api/app | [repository.py:150](../app/repository.py#L150) | Acrescenta o **bloqueio de linha** (só um processo altera a busca por vez). |
| debts-search-api/app | [repository.py:152](../app/repository.py#L152) | Devolve a busca bloqueada. |
| debts-search-api/app | [repository.py:235](../app/repository.py#L235) | ↩ Volta para `finish_search`: a busca existe. |
| debts-search-api/app | [repository.py:238](../app/repository.py#L238) | Pergunta se a mudança de estado é permitida. |
| debts-search-api/app/domain | [search_status.py:30](../app/domain/search_status.py#L30) | ↘ Entra em `can_transition`: `PENDENTE → ERRO` é permitida. |
| debts-search-api/app | [repository.py:245](../app/repository.py#L245) | ↩ Volta para `finish_search`: muda o estado para `ERRO`. |
| debts-search-api/app | [repository.py:246](../app/repository.py#L246) | Grava o horário de conclusão. |
| debts-search-api/app | [repository.py:247](../app/repository.py#L247) | Não há horário do provedor: fica vazio. |
| debts-search-api/app | [repository.py:248](../app/repository.py#L248) | Acrescenta os débitos, que não existem. |
| debts-search-api/app | [repository.py:408](../app/repository.py#L408) | ↘ Entra em `_to_debt_records`: devolve uma lista vazia. |
| debts-search-api/app | [repository.py:249](../app/repository.py#L249) | ↩ Volta para `finish_search`: acrescenta a resposta bruta. |
| debts-search-api/app | [repository.py:426](../app/repository.py#L426) | ↘ Entra em `_to_raw_response_records`: cria a linha de auditoria. |
| debts-search-api/app | [repository.py:250](../app/repository.py#L250) | ↩ Volta para `finish_search`: envia as alterações ao banco, ainda sem confirmar. |
| debts-search-api/app | [repository.py:252](../app/repository.py#L252) | Devolve `True`. |
| debts-search-api/app/services | [complete_search.py:126](../app/services/complete_search.py#L126) | ↩ Volta para `_finish_search`: a busca foi alterada. |
| debts-search-api/app/services | [complete_search.py:129](../app/services/complete_search.py#L129) | Devolve o resumo do que mudou. |
| debts-search-api/app/services | [complete_search.py:83](../app/services/complete_search.py#L83) | ↩ Volta para `effect`: guarda o resumo em `completion`. |
| vehicle-debts-common/src/vehicle_debts_common | [inbox.py:122](../../vehicle-debts-common/src/vehicle_debts_common/inbox.py#L122) | ↩ Volta para `process`: devolve `True`. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | **Confirma a transação**. |
| debts-search-api/app/services | [complete_search.py:88](../app/services/complete_search.py#L88) | ↩ Volta para `execute`: o evento foi processado agora. |
| debts-search-api/app/services | [complete_search.py:92](../app/services/complete_search.py#L92) | Há algo a fazer depois da gravação. |
| debts-search-api/app/services | [complete_search.py:93](../app/services/complete_search.py#L93) | Chama `_after_commit`. |
| debts-search-api/app/services | [complete_search.py:134](../app/services/complete_search.py#L134) | ↘ Entra em `_after_commit`: não é sucesso, então **não grava no cache**. |
| debts-search-api/app/services | [complete_search.py:140](../app/services/complete_search.py#L140) | Define o motivo da falha (`FAILED_REASON`). |
| debts-search-api/app/services | [complete_search.py:141](../app/services/complete_search.py#L141) | Publica `StatusChanged` (`PENDENTE → ERRO`) para os observadores (**Observer**). |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: horário do evento (como no fluxo feliz). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↘ Entra em `publish`: percorre os tipos com inscritos. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento é do tipo `StatusChanged`. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:69](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L69) | Percorre os inscritos desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:70](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L70) | Entrega o evento ao inscrito de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:77](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L77) | ↘ Entra em `_deliver`: chama o inscrito, protegido contra falhas. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:88](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L88) | ↘ Entra em `log_status_change`: o evento é o esperado. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:91](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L91) | Registra `status_changed` no log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↩ Volta para `publish`: olha o próximo tipo (`SearchAnswered`). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento não é desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:67](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L67) | Pula esse tipo e encerra a publicação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro (a falha dos provedores foi registrada). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### O banco de dados falha

Exemplo usado: o resultado do fluxo feliz, na primeira entrega, mas a conexão com o banco cai no envio das alterações.

Diverge no envio das alterações, em [repository.py:250](../app/repository.py#L250).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [repository.py:250](../app/repository.py#L250) | Em `finish_search`: ao enviar as alterações, **a conexão com o banco cai** e surge um erro. |
| vehicle-debts-common/src/vehicle_debts_common | [db.py:164](../../vehicle-debts-common/src/vehicle_debts_common/db.py#L164) | O erro sobe até `session_scope`: a **transação** é desfeita, e nem a busca nem o registro da Inbox ficam gravados. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:373](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L373) | ↩ Volta para `_handle`: captura o erro e o registra. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:377](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L377) | Faz uma pausa antes de devolver a mensagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:402](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L402) | ↘ Entra em `_pause_before_requeue`: lê as configurações. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:403](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L403) | Calcula o expoente pela quantidade de entregas. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:465](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L465) | ↘ Entra em `_delivery_count`: procura o cabeçalho de contagem. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:466](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L466) | Na primeira entrega, o cabeçalho não existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:467](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L467) | Devolve `0`. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:404](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L404) | ↩ Volta para a pausa: 0,5 segundo, dobrando a cada reentrega até 8 (**backoff exponencial**). |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:408](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L408) | A pausa é maior que zero. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:412](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L412) | Trata o fim do prazo como normal. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:413](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L413) | Espera a pausa. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:378](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L378) | ↩ Volta para `_handle`: manda devolver à fila. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: não é confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:433](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L433) | **Devolve à fila**. Se o banco voltar, a nova entrega segue o fluxo feliz; depois do limite, vai para a **DLQ**. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:379](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L379) | ↩ Volta para `_handle` e encerra. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### O Redis falha na gravação do cache

Exemplo usado: o resultado do fluxo feliz, com o Redis fora do ar.

Diverge na gravação do cache, em [cache.py:132](../app/cache.py#L132).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [cache.py:132](../app/cache.py#L132) | ↘ Em `RedisSearchCache.put`: tenta gravar no Redis. |
| debts-search-api/app | [cache.py:140](../app/cache.py#L140) | ↘ Entra em `_key`: monta a chave da placa. |
| debts-search-api/app | [cache.py:134](../app/cache.py#L134) | ↩ Volta para `put`: a gravação falha, o erro é capturado e só vai para o log. |
| debts-search-api/app | [cache.py:146](../app/cache.py#L146) | ↘ Entra em `_log_unavailable`: registra o aviso `cache_unavailable`. |
| debts-search-api/app | [cache.py:150](../app/cache.py#L150) | Pede a placa mascarada, para não expor o dado no log. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:72](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L72) | ↘ Entra em `mask_plate`: valida a placa. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:51](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L51) | ↘ Entra em `validate_plate`: é um texto. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:55](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L55) | Só tem caracteres ASCII. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:58](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L58) | Pede a placa padronizada. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:24](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L24) | ↘ Entra em `normalize_plate`: devolve `ABC1234`. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:59](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L59) | ↩ Volta para `validate_plate`: o formato é aceito. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:62](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L62) | Devolve a placa. |
| vehicle-debts-common/src/vehicle_debts_common | [plate.py:76](../../vehicle-debts-common/src/vehicle_debts_common/plate.py#L76) | ↩ Volta para `mask_plate`: devolve `ABC***4`. |
| debts-search-api/app/services | [complete_search.py:140](../app/services/complete_search.py#L140) | ↩ Volta para `_after_commit`: segue sem o cache; não há motivo de falha. |
| debts-search-api/app/services | [complete_search.py:141](../app/services/complete_search.py#L141) | Publica `StatusChanged` (`PENDENTE → CONCLUIDA`). |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: horário do evento (como no fluxo feliz). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↘ Entra em `publish`: percorre os tipos com inscritos. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento é do tipo `StatusChanged`. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:69](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L69) | Percorre os inscritos desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:70](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L70) | Entrega o evento ao inscrito de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:77](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L77) | ↘ Entra em `_deliver`: chama o inscrito. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:88](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L88) | ↘ Entra em `log_status_change`: o evento é o esperado. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:91](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L91) | Registra `status_changed` no log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↩ Volta para `publish`: olha o próximo tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento não é desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:67](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L67) | Pula esse tipo e encerra a publicação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### O Redis não está configurado

Exemplo usado: o resultado do fluxo feliz, com o serviço iniciado sem `REDIS_URL`.

Diverge já na inicialização, em [main.py:55](../app/main.py#L55). O tratamento da mensagem só volta a ser diferente na hora de gravar o cache.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:55](../app/main.py#L55) | Na inicialização, pede o cliente do Redis. |
| debts-search-api/app | [main.py:105](../app/main.py#L105) | ↘ Entra em `_build_redis_client`: `REDIS_URL` não está definida. |
| debts-search-api/app | [main.py:106](../app/main.py#L106) | Avisa no log que o cache está desligado. |
| debts-search-api/app | [main.py:107](../app/main.py#L107) | Devolve `None`. |
| debts-search-api/app | [main.py:67](../app/main.py#L67) | ↩ Volta para a inicialização: usa `NullSearchCache` (**Null Object**: um objeto que aceita as chamadas e não faz nada). |
| debts-search-api/app/services | [complete_search.py:138](../app/services/complete_search.py#L138) | Já com a mensagem gravada como no fluxo feliz, `_after_commit` manda gravar o cache. |
| vehicle-debts-common/src/vehicle_debts_common | [config_proxy.py:268](../../vehicle-debts-common/src/vehicle_debts_common/config_proxy.py#L268) | ↘ Entra em `get`: a chave do tempo de vida é registrada. |
| vehicle-debts-common/src/vehicle_debts_common | [config_proxy.py:271](../../vehicle-debts-common/src/vehicle_debts_common/config_proxy.py#L271) | Devolve o tempo em memória. |
| debts-search-api/app | [cache.py:94](../app/cache.py#L94) | ↘ Entra em `NullSearchCache.put`: não faz nada. |
| debts-search-api/app/services | [complete_search.py:140](../app/services/complete_search.py#L140) | ↩ Volta para `_after_commit`: não há motivo de falha. |
| debts-search-api/app/services | [complete_search.py:141](../app/services/complete_search.py#L141) | Publica `StatusChanged` (`PENDENTE → CONCLUIDA`). |
| vehicle-debts-common/src/vehicle_debts_common | [clock.py:74](../../vehicle-debts-common/src/vehicle_debts_common/clock.py#L74) | ↘ Entra em `now`: horário do evento (como no fluxo feliz). |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↘ Entra em `publish`: percorre os tipos com inscritos. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento é do tipo `StatusChanged`. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:69](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L69) | Percorre os inscritos desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:70](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L70) | Entrega o evento ao inscrito de log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:77](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L77) | ↘ Entra em `_deliver`: chama o inscrito. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:88](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L88) | ↘ Entra em `log_status_change`: o evento é o esperado. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:91](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L91) | Registra `status_changed` no log. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:65](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L65) | ↩ Volta para `publish`: olha o próximo tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:66](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L66) | O evento não é desse tipo. |
| vehicle-debts-common/src/vehicle_debts_common | [events_bus.py:67](../../vehicle-debts-common/src/vehicle_debts_common/events_bus.py#L67) | Pula esse tipo e encerra a publicação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:381](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L381) | ↩ Volta para `_handle`: terminou sem erro. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:430](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L430) | ↘ Entra em `_settle`: o pedido é de confirmação. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | **Confirma (`ack`)**: a mensagem sai da fila. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. Fim. |

### A confirmação da mensagem falha

Exemplo usado: o resultado do fluxo feliz já foi gravado, mas o canal com o RabbitMQ cai na hora do `ack`.

Diverge na confirmação, em [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431).

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:431](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L431) | Em `_settle`: tenta confirmar (`ack`), mas o canal caiu. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:435](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L435) | Captura o erro e só registra um aviso. O RabbitMQ entregará a mensagem de novo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:246](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L246) | Fecha os campos de log. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:247](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L247) | Restaura o estado de rastreio anterior. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:354](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L354) | ↩ Volta para `_track`: a tarefa existe. |
| vehicle-debts-common/src/vehicle_debts_common/messaging | [rabbitmq.py:355](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L355) | Tira a mensagem da lista das que estão em andamento. A nova entrega segue o caminho "A mensagem chega duas vezes". |

## A validar

- O comentário de [consumer.py:36](../app/consumer.py#L36) diz que o evento inconsistente é rejeitado para a fila de mensagens mortas, e o de [ports.py:52](../../vehicle-debts-common/src/vehicle_debts_common/messaging/ports.py#L52) diz o mesmo para qualquer erro. No RabbitMQ, o código devolve a mensagem à fila ([rabbitmq.py:378](../../vehicle-debts-common/src/vehicle_debts_common/messaging/rabbitmq.py#L378)); ela só vai para a fila de mensagens mortas depois do limite de 5 entregas ([definitions.json:22](../../infrastructure/local/rabbitmq/definitions.json#L22)).

## Relacionados

- [Índice da documentação](README.md)
