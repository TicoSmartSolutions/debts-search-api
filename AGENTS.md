# debts-search-api

## Resumo

Dona da consulta de débitos. Recebe a placa e a UF, cria o protocolo da consulta, pede a busca ao `fetch-strategies` e devolve ao cliente os débitos normalizados, com as regras de seleção (o que pode ou não ser pago junto).

Arquitetura **planejada**: o repositório ainda está vazio. A visão global está no [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md).

## Responsabilidades

Faz:

- Cria um **protocolo** (código que impede repetir a mesma operação) para cada consulta, ligado ao usuário. Isso vale também quando a resposta vem do cache ou de uma busca já em andamento.
- Recebe a consulta (placa e UF) e responde pelo cache, se houver resultado recente.
- Reaproveita a busca em andamento para a mesma placa e UF, sem pedir outra às fontes. O novo protocolo fica ligado a essa busca.
- Senão, pede a busca para a UF.
- Guarda o resultado normalizado, com as regras de seleção e o fetcher que encontrou cada débito, e avisa os clientes de todos os protocolos ligados à busca.
- **Calcula os juros por atraso** e o resumo a cada resposta, na data de referência. Assim, um resultado guardado em cache sempre sai com os dias de atraso do dia.
- Entrega à `payments-api` a consulta, as regras de seleção e, de cada débito, o fetcher (para validar o pedido e pedir o boleto à mesma família de fetcher) e, quando a fonte trouxe, o código de barras ou a marca de pagamento pelo RENAVAM (para não pedir boleto).

Não faz:

- Busca nas fontes, normalização ou regras da UF (ficam no `fetch-strategies`).
- Validação da seleção no pagamento (fica na `payments-api`).

## Fluxo da consulta

1. Recebe a placa e a UF pelo `api-gateway` e cria o protocolo do usuário.
2. Se houver resultado no cache (Redis) dentro do prazo, liga o protocolo a esse resultado e devolve na hora.
3. Se a mesma busca (placa e UF) já estiver em andamento, liga o protocolo a ela, sem pedir outra.
4. Senão, cria a busca e publica `debts.search.requested`, com o atributo `uf`, pela outbox.
5. Espera o resultado por alguns segundos (long polling). Se demorar mais, devolve o protocolo e o app acompanha por ele.
6. Ao receber `debts.search.completed`, grava o resultado, coloca no cache e avisa os clientes de todos os protocolos ligados à busca: grava o aviso no Firestore (tempo real) e envia push pelo `PushSender` (FCM em produção, só log no ambiente local).

A validade da consulta, conferida pela `payments-api` antes de criar o pedido, conta a partir de quando a fonte respondeu, e não da criação do protocolo. Assim, um protocolo criado a partir do cache não ganha mais prazo.

## Resposta da consulta

Formato dos requisitos principais ([task.pdf](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/task.pdf)). Entrada: `{"placa": "ABC1234", "uf": "SP"}`. A UF é obrigatória.

| Campo | O que é |
|---|---|
| `protocolo` | Protocolo da consulta, usado para acompanhar, simular e pagar (extensão) |
| `placa` | Placa consultada |
| `debitos[].id` | Código do débito, usado para escolher o que pagar (extensão) |
| `debitos[].tipo` | `IPVA` ou `MULTA` |
| `debitos[].valor_original` | Valor sem juros |
| `debitos[].valor_atualizado` | Valor com juros até a data de referência |
| `debitos[].vencimento` | Data no formato `AAAA-MM-DD` |
| `debitos[].dias_atraso` | Dias corridos desde o vencimento |
| `resumo.total_original` | Soma dos valores originais |
| `resumo.total_atualizado` | Soma dos valores atualizados |
| `regras_selecao.exclusivos[]` | Grupos de `id` que não podem ser pagos juntos (ex.: IPVA à vista e parcelado do mesmo ano) (extensão) |
| `regras_selecao.dependencias[]` | `id` e `depende_de[]`: o débito só pode ser pago junto com os débitos dos quais depende (extensão) |

Caso de teste: IPVA 1500,00 → 1800,00 (121 dias) e MULTA 300,50 → 555,93 (85 dias). `total_original` 1800,50 e `total_atualizado` 2355,93.

Os campos do teste ficam como estão. Os campos marcados como extensão servem para a tela aplicar as regras de seleção e para o cliente escolher os débitos. Os débitos normalizados e as regras de seleção vêm do `fetch-strategies`; os juros, os dias de atraso e o resumo são calculados aqui. Esta API não devolve `pagamentos`: esse campo é montado pelo `api-gateway`, que junta esta resposta com a simulação da `payments-api`.

## Juros por atraso

Regras dos requisitos principais ([task.pdf](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/task.pdf)). As taxas e o teto são configurados no Firestore (MongoDB no ambiente local). Sem configuração, valem os valores padrão do código, que são os da tabela.

| Tipo | Juros por dia de atraso (padrão) | Teto (padrão) |
|---|---|---|
| IPVA | 0,33% do valor original | 20% do valor original |
| MULTA | 1% do valor original | Sem teto |

- **Quando calcula:** a cada resposta (consulta nova, cache ou acompanhamento do protocolo). O cache e o banco guardam só os débitos normalizados, sem juros.
- **Valor informado pela fonte:** se a fonte já trouxer o valor atualizado, ele é usado como veio, sem recalcular, só quando a data de referência é o mesmo dia em que a fonte calculou. Em outro dia (ex.: resultado vindo do cache), o valor é recalculado pelos juros a partir do valor original.
- **Dias de atraso:** dias corridos entre o vencimento e a data de referência.
- **Data de referência:** vem de um relógio injetável, nunca da data do sistema direto. Nos testes, é fixa em **2024-05-10**.
- **Arredondamento:** decimal, 2 casas, "meio para cima".
- Cada tipo é uma Strategy. Um tipo novo (ex.: licenciamento) é uma Strategy nova, sem mudar as outras.

Exemplos (casos de teste):

| Tipo | Valor original | Vencimento | Dias de atraso | Juros | Valor atualizado |
|---|---|---|---|---|---|
| IPVA | 1500,00 | 2024-01-10 | 121 | 598,95, limitado a 300,00 | 1800,00 |
| MULTA | 300,50 | 2024-02-15 | 85 | 255,43 | 555,93 |

## Comunicação

| Tipo | Com quem | O quê |
|---|---|---|
| HTTP (recebe) | `api-gateway` | Consultar e acompanhar o protocolo |
| HTTP (recebe) | `payments-api` | Consulta, regras de seleção e, de cada débito, o fetcher e, quando houver, o código de barras ou o pagamento pelo RENAVAM, para simular, validar o pedido e pedir o boleto |
| Publica | Pub/Sub | `debts.search.requested` |
| Consome | Pub/Sub | `debts.search.completed` |

## Dados

| Banco | O que guarda |
|---|---|
| PostgreSQL | Protocolo (ligado ao usuário e à busca), busca, débitos normalizados (com o fetcher que encontrou cada um e, quando houver, o código de barras ou o pagamento pelo RENAVAM), regras de seleção, `trace_id` e outbox. |
| Firestore (MongoDB no local) | Caminho (path) do arquivo de cada resposta bruta, ligado à busca (e assim a todos os protocolos dela) e ao fetcher. Lê o prazo do cache (TTL) e os parâmetros de juros. Grava os avisos para o `frontend-web` (no local, no emulador do Firestore). |
| GCS (pasta local no ambiente local) | Respostas brutas das fontes, que chegam no evento de resultado, gravadas como arquivos JSON pelo `FileStorage`. |
| Redis | Cache dos débitos normalizados por placa e UF, sem juros, com o TTL configurado no Firestore. |

## Padrões

| Problema | Padrão |
|---|---|
| Status da consulta (pendente, concluída, com erro) e as transições permitidas | **State** |
| Um serviço por caso de uso (consultar, acompanhar, entregar à `payments-api`) | **Facade** |
| Resultado da consulta dispara aviso em tempo real (Firestore), push (FCM), métricas e auditoria | **Observer** |
| Cache na frente da consulta | **Proxy** (cache-aside) |
| Juros por tipo de débito (IPVA com teto, multa sem teto) | **Strategy** |
| Data de referência dos cálculos | **Relógio injetável** (Dependency Injection), fixo nos testes |

## Observabilidade

- Métricas: sucesso da consulta por UF, tempo até o resultado, taxa de acerto do cache e consultas reaproveitadas.
- Alerta: queda de sucesso da consulta numa UF.

## A validar

Nenhum ponto em aberto no momento.

## Relacionados

- [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md): visão global, eventos e padrões comuns.
- [fetch-strategies](https://github.com/TicoSmartSolutions/fetch-strategies/blob/main/AGENTS.md): executa a busca por UF.
- [debitos-veiculares.md](https://github.com/TicoSmartSolutions/mcp/blob/main/docs/debitos-veiculares.md): regras de negócio por UF.
