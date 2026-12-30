# Fluxo de `GET /api/v1/consultas/{protocolo}`

## Resumo

Busca o estado de uma consulta pelo protocolo e devolve o resultado completo, deixa a consulta em andamento ou informa que ela falhou. Exemplo usado: protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, ligado a uma busca concluída da placa `ABC1234`.

## Fluxo feliz

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app | [main.py:121](../app/main.py#L121) | A aplicação registra o `TraceMiddleware`, que prepara o rastreamento da requisição antes da rota. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:420](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L420) | O middleware entra em `__call__`, cria o contexto da jornada do pedido HTTP e chama a aplicação dentro dele. |
| debts-search-api/app/routes | [consultas.py:34](../app/routes/consultas.py#L34) | A rota registra `GET /api/v1/consultas/{protocolo}` como entrada pública deste fluxo. |
| debts-search-api/app/routes | [consultas.py:35](../app/routes/consultas.py#L35) | ↘ Entra em `get_search`: recebe o protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/routes | [dependencies.py:19](../app/routes/dependencies.py#L19) | A dependência resolve `FollowSearchDep` e busca o caso de uso `follow_search` no estado da aplicação. |
| debts-search-api/app/routes | [dependencies.py:31](../app/routes/dependencies.py#L31) | A dependência resolve `PresenterDep` e busca o apresentador no estado da aplicação. |
| debts-search-api/app/routes | [consultas.py:40](../app/routes/consultas.py#L40) | ↘ Entra em `FollowSearchFacade.execute`: entrega o protocolo ao caso de uso que acompanha a busca. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto do caminho em um `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | O texto vira o `UUID` `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, sem consultar o banco ainda. |
| debts-search-api/app/services | [follow_search.py:67](../app/services/follow_search.py#L67) | ↘ Entra em `SearchReader.load`: recebe o `UUID` do protocolo para localizar a busca. |
| debts-search-api/app/services | [search_view.py:102](../app/services/search_view.py#L102) | Lê o relógio real e prepara o instante usado na conferência do prazo. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura com o padrão Unit of Work. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | ↘ Entra em `SearchRepository.find_protocol_with_search`: procura o protocolo e a busca ligada a ele. |
| debts-search-api/app/repository | [repository.py:179](../app/repository.py#L179) | Executa uma consulta SQL que junta `ProtocolRecord` e `SearchRecord` pelo identificador da busca. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | A consulta encontra a linha do exemplo e devolve o protocolo com a busca concluída. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | ↘ Entra em `join_journey`: liga o pedido ao `trace_id` guardado no protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:269](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L269) | A função troca o contexto de rastreamento para a jornada original e guarda o protocolo como `protocol_id`. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Busca o prazo configurado da consulta, cujo padrão é 300 segundos. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | ↘ Entra em `expire_if_overdue`: a busca já está `CONCLUIDA`, então não muda para `ERRO`. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | A condição vê que o status não é `PENDENTE`, então não aplica a regra de vencimento. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | ↘ Entra em `_load_debts`: como a busca está concluída, busca os débitos persistidos. |
| debts-search-api/app/services | [search_view.py:133](../app/services/search_view.py#L133) | A leitura entra em `_load_debts`; uma busca concluída usa o bloco que lê os débitos persistidos. |
| debts-search-api/app/repository | [repository.py:190](../app/repository.py#L190) | ↘ Entra em `list_debts`: consulta os débitos desta busca em ordem de inserção. |
| debts-search-api/app/repository | [repository.py:193](../app/repository.py#L193) | Executa a consulta dos débitos e ordena pelo identificador da linha. |
| debts-search-api/app/repository | [repository.py:198](../app/repository.py#L198) | Converte cada linha em um objeto de domínio `Debt`, sem juros persistidos. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com o protocolo, a placa `ABC1234`, o status `CONCLUIDA` e os débitos normalizados. |
| debts-search-api/app/services | [search_view.py:127](../app/services/search_view.py#L127) | Termina o trecho com resultado e volta para `FollowSearchFacade.execute`. |
| debts-search-api/app/services | [follow_search.py:71](../app/services/follow_search.py#L71) | ↘ Entra na conferência `is_final`: `CONCLUIDA` é um estado final. |
| debts-search-api/app/domain | [search_status.py:40](../app/domain/search_status.py#L40) | A matriz de estados confirma que `CONCLUIDA` não aceita outra transição. |
| debts-search-api/app/services | [follow_search.py:72](../app/services/follow_search.py#L72) | ↘ Entra em `DeliveryRecorder.mark_delivered`: registra que o usuário recebeu o resultado final. |
| debts-search-api/app/services | [delivery.py:41](../app/services/delivery.py#L41) | Abre uma transação curta própria para marcar a entrega da busca. |
| debts-search-api/app/services | [delivery.py:43](../app/services/delivery.py#L43) | ↘ Entra em `mark_delivered_by_protocol`: atualiza a busca ligada ao protocolo. |
| debts-search-api/app/repository | [repository.py:301](../app/repository.py#L301) | Monta um `UPDATE` pela busca do protocolo, desde que `delivered_at` ainda esteja vazio. |
| debts-search-api/app/repository | [repository.py:309](../app/repository.py#L309) | Grava o instante da primeira entrega e não altera entregas já registradas. |
| debts-search-api/app/services | [follow_search.py:74](../app/services/follow_search.py#L74) | ↘ Entra em `announce_answered`: publica o evento de domínio usado pelo log de observação. |
| debts-search-api/app/services | [search_view.py:57](../app/services/search_view.py#L57) | Publica `SearchAnswered` com protocolo, placa mascarável, status, origem e os fetchers dos débitos. |
| debts-search-api/app/services | [follow_search.py:76](../app/services/follow_search.py#L76) | ↩ Volta para `get_search` com a `SearchView` concluída. |
| debts-search-api/app/routes | [consultas.py:42](../app/routes/consultas.py#L42) | ↘ Entra em `SearchPresenter.to_public`: monta a resposta pública de acordo com o status. |
| debts-search-api/app/services | [presenter.py:63](../app/services/presenter.py#L63) | Lê o protocolo e confirma que o status não é `ERRO` nem `PENDENTE`. |
| debts-search-api/app/services | [presenter.py:72](../app/services/presenter.py#L72) | ↘ Entra em `_update`: calcula juros e atraso na data de referência do relógio injetado. |
| debts-search-api/app/domain | [interest.py:219](../app/domain/interest.py#L219) | `update_debts` percorre todos os débitos normalizados sem alterar os valores persistidos. |
| debts-search-api/app/domain | [interest.py:209](../app/domain/interest.py#L209) | Para cada débito, calcula os dias corridos a partir da data de vencimento e da data de referência. |
| debts-search-api/app/domain | [interest.py:210](../app/domain/interest.py#L210) | Escolhe a Strategy pelo tipo do débito e calcula o juro, com teto apenas quando ele existe. |
| debts-search-api/app/domain | [interest.py:212](../app/domain/interest.py#L212) | Cria `UpdatedDebt` com dias de atraso e valor atualizado arredondado uma vez. |
| debts-search-api/app/services | [presenter.py:73](../app/services/presenter.py#L73) | ↘ Entra em `summarize`: soma o original e o atualizado dos débitos calculados. |
| debts-search-api/app/domain | [summary.py:20](../app/domain/summary.py#L20) | Percorre os débitos atualizados e acumula os dois totais. |
| debts-search-api/app/domain | [summary.py:30](../app/domain/summary.py#L30) | Quantiza os totais para duas casas e devolve o resumo final. |
| debts-search-api/app/services | [presenter.py:74](../app/services/presenter.py#L74) | Monta `ConsultaResponse` com protocolo, placa, débitos atualizados e resumo. |
| debts-search-api/app/services | [presenter.py:83](../app/services/presenter.py#L83) | Devolve `PublicAnswer` com status HTTP `200`. |
| debts-search-api/app/routes | [consultas.py:45](../app/routes/consultas.py#L45) | ↘ Entra em `_to_response`: serializa o corpo JSON sem transformar dinheiro em ponto flutuante. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Retorna `JSONResponse` `200` ao chamador HTTP; o middleware acrescenta o cabeçalho da jornada. |

## Fluxos alternativos

### O protocolo está pendente

Exemplo usado: o mesmo protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, mas a busca ligada a ele ainda está `PENDENTE`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:34](../app/routes/consultas.py#L34) | A rota registra `GET /api/v1/consultas/{protocolo}` como entrada pública deste fluxo. |
| debts-search-api/app/routes | [consultas.py:35](../app/routes/consultas.py#L35) | ↘ Entra em `get_search`: recebe o protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/routes | [consultas.py:40](../app/routes/consultas.py#L40) | ↘ Entra em `FollowSearchFacade.execute`: entrega o protocolo ao acompanhamento. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: converte o texto do caminho em `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | O texto vira o `UUID` `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/services | [follow_search.py:67](../app/services/follow_search.py#L67) | ↘ Entra em `SearchReader.load`: procura o protocolo e a busca ligada. |
| debts-search-api/app/services | [search_view.py:102](../app/services/search_view.py#L102) | Lê o instante real usado para comparar com o prazo da busca. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | ↘ Entra em `find_protocol_with_search`: consulta protocolo e busca juntos. |
| debts-search-api/app/repository | [repository.py:179](../app/repository.py#L179) | Executa a consulta SQL ligada ao identificador do protocolo. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | Encontra o protocolo e revela que a busca associada está `PENDENTE`. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | ↘ Entra em `join_journey`: liga o pedido à jornada guardada no protocolo. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:269](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L269) | Troca o contexto para o `trace_id` da jornada e associa o protocolo. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Obtém o prazo configurado da busca. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | ↘ Entra em `expire_if_overdue`: verifica se a busca deixou de estar dentro do prazo. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | Confirma que o status é `PENDENTE`, portanto a busca pode vencê-la. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | Neste exemplo o prazo ainda não passou, então `expire_if_overdue` devolve `False`. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | ↘ Entra em `_load_debts`: uma busca pendente não possui débitos a devolver. |
| debts-search-api/app/repository | [repository.py:190](../app/repository.py#L190) | A leitura tem o status `PENDENTE` e não executa `list_debts`. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com status `PENDENTE` e lista de débitos vazia. |
| debts-search-api/app/services | [search_view.py:127](../app/services/search_view.py#L127) | Termina a leitura e volta para `FollowSearchFacade.execute`. |
| debts-search-api/app/services | [follow_search.py:71](../app/services/follow_search.py#L71) | `is_final` resulta em `False`, pois `PENDENTE` pode virar `CONCLUIDA` ou `ERRO`. |
| debts-search-api/app/services | [follow_search.py:74](../app/services/follow_search.py#L74) | Publica `SearchAnswered` com status `PENDENTE` para observação. |
| debts-search-api/app/services | [follow_search.py:76](../app/services/follow_search.py#L76) | ↩ Volta para `get_search` com a visão pendente. |
| debts-search-api/app/routes | [consultas.py:42](../app/routes/consultas.py#L42) | ↘ Entra em `SearchPresenter.to_public`: trata o status pendente. |
| debts-search-api/app/services | [presenter.py:67](../app/services/presenter.py#L67) | Monta a mensagem de consulta já em andamento e um corpo com protocolo e mensagem. |
| debts-search-api/app/services | [presenter.py:70](../app/services/presenter.py#L70) | Devolve `PublicAnswer` com status HTTP `202`. |
| debts-search-api/app/routes | [consultas.py:45](../app/routes/consultas.py#L45) | ↘ Entra em `_to_response`: serializa o protocolo e a mensagem. |
| debts-search-api/app/routes | [consultas.py:48](../app/routes/consultas.py#L48) | Retorna `JSONResponse` `202` ao chamador. |

### O protocolo existe, mas a busca venceu o prazo

Exemplo usado: o protocolo `6983c1c4-b6f5-47f7-b8de-f66c08d29029`, cuja busca `PENDENTE` foi criada há mais de 300 segundos.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:34](../app/routes/consultas.py#L34) | A rota registra `GET /api/v1/consultas/{protocolo}` como entrada pública deste fluxo. |
| debts-search-api/app/routes | [consultas.py:35](../app/routes/consultas.py#L35) | ↘ Entra em `get_search`: recebe o protocolo vencido. |
| debts-search-api/app/routes | [consultas.py:40](../app/routes/consultas.py#L40) | ↘ Entra em `FollowSearchFacade.execute`: entrega o protocolo ao acompanhamento. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: transforma o texto em `UUID`. |
| debts-search-api/app/services | [follow_search.py:31](../app/services/follow_search.py#L31) | Obtém o `UUID` `6983c1c4-b6f5-47f7-b8de-f66c08d29029`. |
| debts-search-api/app/services | [follow_search.py:67](../app/services/follow_search.py#L67) | ↘ Entra em `SearchReader.load`: procura o protocolo e a busca. |
| debts-search-api/app/services | [search_view.py:102](../app/services/search_view.py#L102) | Lê o instante atual da busca. |
| debts-search-api/app/services | [search_view.py:105](../app/services/search_view.py#L105) | Abre uma transação curta de leitura. |
| debts-search-api/app/services | [search_view.py:107](../app/services/search_view.py#L107) | ↘ Entra em `find_protocol_with_search`: junta o protocolo à busca pendente. |
| debts-search-api/app/repository | [repository.py:179](../app/repository.py#L179) | Executa a consulta SQL que encontra o protocolo e a busca. |
| debts-search-api/app/repository | [repository.py:184](../app/repository.py#L184) | Encontra a busca pendente criada há mais de 300 segundos. |
| debts-search-api/app/services | [search_view.py:112](../app/services/search_view.py#L112) | ↘ Entra em `join_journey`: liga o pedido à jornada da busca. |
| vehicle-debts-common/src/vehicle_debts_common | [tracing.py:269](../../vehicle-debts-common/src/vehicle_debts_common/tracing.py#L269) | Troca o contexto para o `trace_id` guardado no protocolo. |
| debts-search-api/app/services | [search_view.py:114](../app/services/search_view.py#L114) | Obtém o prazo configurado de 300 segundos. |
| debts-search-api/app/services | [search_view.py:115](../app/services/search_view.py#L115) | ↘ Entra em `expire_if_overdue`: confirma o vencimento da busca. |
| debts-search-api/app/services | [expiry.py:46](../app/services/expiry.py#L46) | Confirma que o status é `PENDENTE`. |
| debts-search-api/app/services | [expiry.py:49](../app/services/expiry.py#L49) | `has_exceeded_deadline` resulta em `True`, pois o tempo passou do limite. |
| debts-search-api/app/services | [expiry.py:52](../app/services/expiry.py#L52) | ↘ Entra em `finish_search`: pede a mudança da busca de `PENDENTE` para `ERRO`. |
| debts-search-api/app/services | [search_view.py:118](../app/services/search_view.py#L118) | `_load_debts` recebe o novo status `ERRO` e não lê débitos. |
| debts-search-api/app/services | [search_view.py:119](../app/services/search_view.py#L119) | Cria `SearchView` com status `ERRO` e lista de débitos vazia. |
| debts-search-api/app/services | [search_view.py:127](../app/services/search_view.py#L127) | Termina a leitura e volta para `FollowSearchFacade.execute`. |
| debts-search-api/app/services | [follow_search.py:71](../app/services/follow_search.py#L71) | `is_final` resulta em `True`, pois `ERRO` não aceita outra transição. |
| debts-search-api/app/services | [follow_search.py:72](../app/services/follow_search.py#L72) | Tenta marcar o resultado como entregue ao cliente. |
| debts-search-api/app/services | [delivery.py:41](../app/services/delivery.py#L41) | Abre uma transação curta própria para entregar o estado final. |
| debts-search-api/app/services | [delivery.py:43](../app/services/delivery.py#L43) | Atualiza `delivered_at` pela busca ligada ao protocolo quando ainda está vazio. |
| debts-search-api/app/services | [follow_search.py:74](../app/services/follow_search.py#L74) | Publica `SearchAnswered` com status `ERRO` e origem `FOLLOW_UP`. |
| debts-search-api/app/services | [follow_search.py:76](../app/services/follow_search.py#L76) | ↩ Volta para `get_search` com a visão de falha. |
| debts-search-api/app/routes | [consultas.py:42](../app/routes/consultas.py#L42) | ↘ Entra em `SearchPresenter.to_public`: encontra o estado `ERRO`. |
| debts-search-api/app/services | [presenter.py:64](../app/services/presenter.py#L64) | Lança `SearchFailedError` com o protocolo da consulta vencida. |
| debts-search-api/app/errors | [errors.py:57](../app/errors.py#L57) | A exceção padronizada recebe HTTP `502`, código `PROVEDORES_INDISPONIVEIS` e mensagem de indisponibilidade. |
| debts-search-api/app/errors | [errors.py:92](../app/errors.py#L92) | O handler conhecido transforma a exceção no formato padrão de erro. |
| debts-search-api/app/errors | [errors.py:82](../app/errors.py#L82) | Monta `erro`, `trace_id` e o campo `protocolo` no corpo da resposta. |
| debts-search-api/app/errors | [errors.py:98](../app/errors.py#L98) | Retorna HTTP `502` com o corpo padronizado ao chamador. |

### O protocolo não existe ou o texto não é um UUID

Exemplo usado: protocolo textual `protocolo-desconhecido`.

| Pasta | Arquivo:linha | Explicação |
|---|---|---|
| debts-search-api/app/routes | [consultas.py:34](../app/routes/consultas.py#L34) | A rota registra `GET /api/v1/consultas/{protocolo}` como entrada pública deste fluxo. |
| debts-search-api/app/routes | [consultas.py:35](../app/routes/consultas.py#L35) | ↘ Entra em `get_search`: recebe `protocolo-desconhecido` no caminho. |
| debts-search-api/app/routes | [consultas.py:40](../app/routes/consultas.py#L40) | ↘ Entra em `FollowSearchFacade.execute`: envia o texto ao caso de uso. |
| debts-search-api/app/services | [follow_search.py:23](../app/services/follow_search.py#L23) | ↘ Entra em `parse_protocol_id`: tenta transformar o texto em `UUID`. |
| debts-search-api/app/services | [follow_search.py:30](../app/services/follow_search.py#L30) | `UUID(...)` não consegue interpretar o texto e levanta `ValueError`. |
| debts-search-api/app/services | [follow_search.py:32](../app/services/follow_search.py#L32) | Traduz a exceção em `ProtocolNotFoundError`, sem consultar o banco. |
| debts-search-api/app/errors | [errors.py:49](../app/errors.py#L49) | A exceção conhecida tem HTTP `404`, código `CONSULTA_NAO_ENCONTRADA` e mensagem neutra. |
| debts-search-api/app/errors | [errors.py:92](../app/errors.py#L92) | O handler conhecido recebe `ProtocolNotFoundError`. |
| debts-search-api/app/errors | [errors.py:82](../app/errors.py#L82) | Monta `erro`, `trace_id` e não inclui `protocolo`, pois não houve um protocolo válido. |
| debts-search-api/app/errors | [errors.py:98](../app/errors.py#L98) | Retorna HTTP `404` com o corpo padronizado ao chamador. |

O caso de texto que já é um `UUID` válido mas não existe segue até `SearchReader.load`, recebe `found is None` em [search_view.py:108](../app/services/search_view.py#L108), volta `None` e `FollowSearchFacade.execute` lança o mesmo `ProtocolNotFoundError` em [follow_search.py:68](../app/services/follow_search.py#L68).

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [Índice da documentação](README.md)
