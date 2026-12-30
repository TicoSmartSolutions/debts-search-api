# Fluxo de `GET /internal/v1/consultas/{protocolo}`

## Resumo

Entrega à `payments-api` o estado interno de uma consulta pelo protocolo. Exemplo usado: protocolo concluído `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, ligado à placa `ABC1234`, com um IPVA de R$ 1.500,00.

## Fluxo feliz

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:125](../app/main.py#L125) | A aplicação registra o router interno `/internal/v1/consultas`. |
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/routes | [dependencies.py:25](../app/routes/dependencies.py#L25) | A dependência resolve `DeliverSearchDep` no estado da aplicação. |
| debts-search-api/app/routes | [dependencies.py:31](../app/routes/dependencies.py#L31) | A dependência resolve `PresenterDep` no estado da aplicação. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o protocolo ao caso de uso interno. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso chama o leitor e transforma o texto em busca, sem esperar provedor. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto em `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | O texto vira o `UUID` `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/services | [search_view.py:96](../app/services/search_view.py#L96) | ↘ Entra em `SearchReader.load`: recebe o `UUID` e abre a leitura da busca. |
| debts-search-api/app/services | [search_view.py:102](../app/services/search_view.py#L102) | Lê o relógio real usado para aplicar o prazo da busca. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | ↘ Entra em `SearchRepository.find_protocol_with_search`: localiza o protocolo e a busca ligada. |
| debts-search-api/app/repository | [repository.py:179](../app/repository.py#L179) | Executa uma consulta SQL que junta protocolo e busca pelo vínculo entre as tabelas. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | Encontra o exemplo e devolve o protocolo com a busca `CONCLUIDA`. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | ↘ Entra em `join_journey`: liga o pedido ao `trace_id` guardado no protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:269](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L269) | Troca o contexto para a jornada original e associa o protocolo ao rastreamento. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Obtém o prazo configurado da busca, cujo padrão é 300 segundos. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | ↘ Entra em `expire_if_overdue`: a busca já está concluída, portanto não vence. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | A condição vê que o status não é `PENDENTE` e retorna sem mudar nada. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | ↘ Entra em `_load_debts`: como o status é `CONCLUIDA`, carrega os débitos persistidos. |
| debts-search-api/app/services | [search_view.py:133](../app/services/search_view.py#L133) | Confirma que o status permite leitura e chama o repositório de débitos. |
| debts-search-api/app/repository | [repository.py:190](../app/repository.py#L190) | ↘ Entra em `list_debts`: consulta os débitos da busca em ordem de inserção. |
| debts-search-api/app/repository | [repository.py:193](../app/repository.py#L193) | Executa a consulta dos débitos ligada ao identificador da busca. |
| debts-search-api/app/repository | [repository.py:198](../app/repository.py#L198) | Converte cada linha em `Debt`, preservando tipo, valor, vencimento, fetcher e família. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com protocolo, placa, status `CONCLUIDA`, instante do provedor e débitos normalizados. |
| debts-search-api/app/services | [search_view.py:127](../app/services/search_view.py#L127) | Termina a leitura e devolve `SearchView` ao caso de uso. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | ↩ Volta para `DeliverSearchFacade.execute` com a visão concluída. |
| debts-search-api/app/services | [deliver_search.py:36](../app/services/deliver_search.py#L36) | Confirma que a visão existe e devolve o objeto ao router interno. |
| debts-search-api/app/routes | [internal.py:23](../app/routes/internal.py#L23) | ↘ Entra em `SearchPresenter.to_internal`: monta o contrato consumido pela `payments-api`. |
| debts-search-api/app/services | [presenter.py:85](../app/services/presenter.py#L85) | Monta `InternalSearchResponse` com protocolo, placa, status e instante de resposta do provedor. |
| debts-search-api/app/services | [presenter.py:96](../app/services/presenter.py#L96) | ↘ Entra em `_update`: recalcula atraso e juros na data de referência, sem persistir o resultado. |
| debts-search-api/app/domain | [interest.py:219](../app/domain/interest.py#L219) | `update_debts` percorre o débito normalizado e aplica a regra pelo tipo. |
| debts-search-api/app/domain | [interest.py:209](../app/domain/interest.py#L209) | Para o IPVA vencido em 10/01/2024 na referência de 10/05/2024, calcula 121 dias de atraso. |
| debts-search-api/app/domain | [interest.py:210](../app/domain/interest.py#L210) | Escolhe a Strategy de IPVA e limita o juro diário ao teto configurado. |
| debts-search-api/app/domain | [interest.py:212](../app/domain/interest.py#L212) | Gera o débito atualizado com valor e dias de atraso arredondados para o contrato. |
| debts-search-api/app/services | [presenter.py:114](../app/services/presenter.py#L114) | ↘ Entra em `_to_internal_debt`: inclui fetcher e família no débito interno. |
| debts-search-api/app/services | [presenter.py:117](../app/services/presenter.py#L117) | Copia tipo, valores, vencimento, dias, fetcher e família para `InternalDebt`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [debts.py:29](../../vehicle-debts-common/src/vehicle_debts_common/contracts/debts.py#L29) | Valida o contrato interno com protocolo, placa, status, `provider_responded_at` e lista de débitos. |
| debts-search-api/app/routes | [internal.py:23](../app/routes/internal.py#L23) | ↩ Volta para `get_internal_search` com o contrato validado. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware entrega a resposta ao chamador já ligada à jornada e adiciona os cabeçalhos de rastreamento. |

## Fluxos alternativos

### A busca ainda está pendente

Exemplo usado: protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, com a busca associada ainda `PENDENTE`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo pendente. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o protocolo ao caso de uso interno. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso chama o leitor sem aguardar o provedor. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto em `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | O texto vira o `UUID` do protocolo pendente. |
| debts-search-api/app/services | [search_view.py:96](../app/services/search_view.py#L96) | ↘ Entra em `SearchReader.load`: localiza a busca pendente. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | ↘ Entra em `find_protocol_with_search`: junta protocolo e busca. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | A consulta encontra a busca e mostra o status `PENDENTE`. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | Liga o pedido à jornada guardada no protocolo. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Obtém o prazo configurado da busca. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | Neste exemplo o prazo ainda não passou, então `expire_if_overdue` devolve `False`. |
| debts-search-api/app/services | [search_view.py:133](../app/services/search_view.py#L133) | `_load_debts` verifica o status e não lê débitos para `PENDENTE`. |
| debts-search-api/app/services | [search_view.py:138](../app/services/search_view.py#L138) | Retorna uma lista vazia porque só `CONCLUIDA` tem débitos. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com status `PENDENTE`, sem débitos e sem instante do provedor. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | ↩ Volta para o caso de uso interno com a visão pendente. |
| debts-search-api/app/services | [deliver_search.py:36](../app/services/deliver_search.py#L36) | Confirma que o protocolo existe e devolve a visão. |
| debts-search-api/app/routes | [internal.py:23](../app/routes/internal.py#L23) | ↘ Entra em `to_internal`: transforma a visão pendente no contrato. |
| debts-search-api/app/services | [presenter.py:85](../app/services/presenter.py#L85) | Monta o corpo com status `PENDENTE`, `provider_responded_at: null` e `debts: []`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [debts.py:29](../../vehicle-debts-common/src/vehicle_debts_common/contracts/debts.py#L29) | O contrato aceita os três campos opcionais de estado e lista vazia. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | A resposta HTTP `200` é enviada ao chamador no contexto da jornada. |

### A busca pendente venceu o prazo

Exemplo usado: protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, cuja busca ficou pendente por mais de 300 segundos.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo vencido. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o protocolo ao leitor. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso chama `SearchReader.load` sem esperar uma nova resposta. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto em `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | Obtém o `UUID` do protocolo vencido. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | Localiza protocolo e busca pendente no banco. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | Confirma que o protocolo existe e que a busca ainda está `PENDENTE`. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | Liga o pedido à jornada guardada no protocolo. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Obtém o prazo configurado de 300 segundos. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | ↘ Entra em `expire_if_overdue`: o prazo da busca foi excedido. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | Confirma que o status é `PENDENTE`. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | `has_exceeded_deadline` resulta em `True`. |
| debts-search-api/app/services | [expiry.py:52](../app/services/expiry.py#L52) | ↘ Entra em `finish_search`: pede a transição de `PENDENTE` para `ERRO`. |
| debts-search-api/app/repository | [repository.py:234](../app/repository.py#L234) | Bloqueia e encontra a linha da busca nesta transação. |
| debts-search-api/app/repository | [repository.py:238](../app/repository.py#L238) | Confirma que a transição `PENDENTE -> ERRO` ainda é permitida. |
| debts-search-api/app/repository | [repository.py:245](../app/repository.py#L245) | Muda o status para `ERRO` e registra o instante de término. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | Como o novo status não é `CONCLUIDA`, não lê débitos. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com status `ERRO`, sem débitos e sem instante do provedor. |
| debts-search-api/app/services | [search_view.py:127](../app/services/search_view.py#L127) | Termina a leitura e devolve a visão com erro. |
| debts-search-api/app/services | [deliver_search.py:36](../app/services/deliver_search.py#L36) | Confirma que o protocolo existe e entrega a visão ao router. |
| debts-search-api/app/routes | [internal.py:23](../app/routes/internal.py#L23) | ↘ Entra em `to_internal`: não transforma `ERRO` em HTTP 502 nesta rota. |
| debts-search-api/app/services | [presenter.py:85](../app/services/presenter.py#L85) | Monta o corpo com status `ERRO`, `provider_responded_at: null` e `debts: []`. |
| vehicle-debts-common/src/vehicle_debts_common/contracts | [debts.py:29](../../vehicle-debts-common/src/vehicle_debts_common/contracts/debts.py#L29) | Valida o contrato interno do estado com erro. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | Retorna HTTP `200` com o status `ERRO` no corpo da resposta. |

### A busca já terminou com erro

Exemplo usado: busca ligada ao protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, já registrada como `ERRO`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo com erro. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o protocolo ao leitor. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso lê o estado sem esperar nem lançar erro HTTP. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto em `UUID`. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | Localiza o protocolo e a busca já finalizada. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | A consulta encontra a busca com status `ERRO`. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | `expire_if_overdue` vê que o status já não é `PENDENTE` e não muda nada. |
| debts-search-api/app/services | [search_view.py:138](../app/services/search_view.py#L138) | `_load_debts` não lê débitos porque só a conclusão aceita débitos. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com status `ERRO`, sem débitos e sem instante do provedor. |
| debts-search-api/app/services | [deliver_search.py:36](../app/services/deliver_search.py#L36) | Devolve a visão ao router interno. |
| debts-search-api/app/routes | [internal.py:23](../app/routes/internal.py#L23) | ↘ Entra em `to_internal`: usa o estado como dado, não como exceção. |
| debts-search-api/app/services | [presenter.py:85](../app/services/presenter.py#L85) | Monta o contrato com status `ERRO` e lista vazia. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | Retorna HTTP `200`, deixando o chamador interpretar o status interno. |

### A busca concluída não tem débitos

Exemplo usado: protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, com busca `CONCLUIDA`, placa limpa e sem débitos persistidos.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo da placa limpa. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o protocolo ao leitor. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | Localiza o protocolo e a busca concluída. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | Encontra a busca com status `CONCLUIDA`. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | `_load_debts` permite a leitura porque o estado está concluído. |
| debts-search-api/app/repository | [repository.py:190](../app/repository.py#L190) | `list_debts` consulta a busca e encontra nenhuma linha. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` concluída com o instante do provedor e uma lista vazia. |
| debts-search-api/app/services | [deliver_search.py:36](../app/services/deliver_search.py#L36) | Devolve a visão concluída à rota. |
| debts-search-api/app/services | [presenter.py:96](../app/services/presenter.py#L96) | `_update` percorre uma lista vazia e não calcula débitos. |
| debts-search-api/app/services | [presenter.py:85](../app/services/presenter.py#L85) | Monta o contrato com status `CONCLUIDA`, instante do provedor e `debts: []`. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | Retorna HTTP `200` ao chamador. |

### O texto do caminho não é um UUID

Exemplo usado: `protocolo-desconhecido`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe `protocolo-desconhecido`. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: envia o texto ao caso de uso. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso chama o parser antes de acessar o banco. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: tenta criar um `UUID`. |
| debts-search-api/app/services | [follow_search.py:30](../app/services/follow_search.py#L30) | `UUID(...)` rejeita o texto e levanta `ValueError`. |
| debts-search-api/app/services | [follow_search.py:32](../app/services/follow_search.py#L32) | Converte o erro em `ProtocolNotFoundError`, sem consultar o banco. |
| debts-search-api/app/errors | [errors.py:49](../app/errors.py#L49) | A exceção padronizada configura HTTP `404` e `CONSULTA_NAO_ENCONTRADA`. |
| debts-search-api/app/errors | [errors.py:92](../app/errors.py#L92) | O handler conhecido transforma a exceção no corpo padrão. |
| debts-search-api/app/errors | [errors.py:82](../app/errors.py#L82) | Monta `erro`, `trace_id` e não inclui `protocolo`, pois a entrada não virou UUID. |
| debts-search-api/app/errors | [errors.py:98](../app/errors.py#L98) | Retorna HTTP `404` ao chamador. |

### O UUID é válido, mas não existe

Exemplo usado: `0f644066-858d-4a33-b6b4-fa786b8efbb0`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o UUID desconhecido. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: entrega o UUID ao leitor. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso chama o parser, que aceita o UUID, e depois o leitor. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | O parser devolve o `UUID` desconhecido. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | O leitor procura protocolo e busca ligados. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | A consulta não encontra linha e devolve `None`. |
| debts-search-api/app/services | [search_view.py:108](../app/services/search_view.py#L108) | `SearchReader.load` encerra a leitura com `None`. |
| debts-search-api/app/services | [deliver_search.py:33](../app/services/deliver_search.py#L33) | O caso de uso confirma que não recebeu visão. |
| debts-search-api/app/services | [deliver_search.py:34](../app/services/deliver_search.py#L34) | Lança `ProtocolNotFoundError` para o protocolo desconhecido. |
| debts-search-api/app/errors | [errors.py:49](../app/errors.py#L49) | A exceção configura HTTP `404` e `CONSULTA_NAO_ENCONTRADA`. |
| debts-search-api/app/errors | [errors.py:92](../app/errors.py#L92) | O handler conhecido monta o corpo padronizado. |
| debts-search-api/app/errors | [errors.py:82](../app/errors.py#L82) | Inclui `erro` e `trace_id`, mas não repete o UUID como protocolo. |
| debts-search-api/app/errors | [errors.py:98](../app/errors.py#L98) | Retorna HTTP `404` ao chamador. |

### Ocorre uma falha inesperada

Exemplo usado: o banco do serviço falha ao executar a leitura do protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [internal.py:11](../app/routes/internal.py#L11) | A rota registra `GET /internal/v1/consultas/{protocolo}`. |
| debts-search-api/app/routes | [internal.py:12](../app/routes/internal.py#L12) | ↘ Entra em `get_internal_search`: recebe o protocolo válido. |
| debts-search-api/app/routes | [internal.py:21](../app/routes/internal.py#L21) | ↘ Entra em `DeliverSearchFacade.execute`: começa a leitura da busca. |
| debts-search-api/app/services | [deliver_search.py:32](../app/services/deliver_search.py#L32) | O caso de uso passa pelo parser e entra no leitor. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | A transação tenta abrir ou usar a sessão do banco. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | A consulta ao banco levanta uma exceção inesperada. |
| debts-search-api/app/errors | [errors.py:112](../app/errors.py#L112) | O handler geral registra o tipo da falha sem mostrar detalhes ao cliente. |
| debts-search-api/app/errors | [errors.py:117](../app/errors.py#L117) | Monta uma resposta padrão de erro interno com HTTP `500`. |
| debts-search-api/app/errors | [errors.py:82](../app/errors.py#L82) | Inclui código `ERRO_INTERNO`, `trace_id` e não inclui dados pessoais. |
| debts-search-api/app/errors | [errors.py:98](../app/errors.py#L98) | Retorna HTTP `500` ao chamador. |

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [Índice da documentação](README.md)
