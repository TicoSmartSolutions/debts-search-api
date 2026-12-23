# debts-search-api

## Resumo

Dona da consulta de débitos. Recebe a placa, cria o protocolo da consulta, pede a busca ao `fetch-strategies` e devolve ao cliente os débitos normalizados, com os juros por atraso e o resumo.

Arquitetura **planejada**: o repositório ainda está vazio. A visão global está no [AGENTS.md do mcp](https://github.com/TicoSmartSolutions/mcp/blob/main/AGENTS.md).

## Responsabilidades

Faz:

- Cria um **protocolo** (código que impede repetir a mesma operação) para cada consulta. Isso vale também quando a resposta vem do cache ou de uma busca já em andamento.
- Recebe a consulta (placa) e responde pelo cache, se houver resultado recente.
- Reaproveita a busca em andamento para a mesma placa, sem pedir outra aos provedores. O novo protocolo fica ligado a essa busca.
- Senão, pede a busca.
- Guarda o resultado normalizado, com o fetcher que encontrou cada débito e as respostas brutas dos provedores.
- **Calcula os juros por atraso** e o resumo a cada resposta, na data de referência. Assim, um resultado guardado em cache sempre sai com os dias de atraso do dia.
- Entrega à `payments-api` a consulta e, de cada débito, o fetcher (para validar o pedido e pedir o boleto à mesma família de fetcher).

Não faz:

- Busca nos provedores e normalização (ficam no `fetch-strategies`).
- Validação da opção escolhida no pagamento (fica na `payments-api`).
- Regras de cada estado: a primeira entrega usa as mesmas regras para todo o país (ver [Melhorias futuras](https://github.com/TicoSmartSolutions/mcp/blob/main/README.md#melhorias-futuras)).

## Fluxo da consulta

1. Recebe a placa pelo `api-gateway` e cria o protocolo.
2. Se houver resultado no cache (Redis) dentro do prazo, liga o protocolo a esse resultado e devolve na hora.
3. Se a mesma busca (placa) já estiver em andamento, liga o protocolo a ela, sem pedir outra.
4. Senão, cria a busca e publica `debts.search.requested` pela outbox.
5. Espera o resultado por alguns segundos (long polling). Se demorar mais, devolve o protocolo e o app acompanha por ele, perguntando de tempos em tempos (polling).
6. Ao receber `debts.search.completed`, grava o resultado e as respostas brutas e coloca os débitos no cache. A próxima pergunta de cada protocolo ligado à busca já recebe o resultado.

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
| PostgreSQL | Protocolo (ligado à busca), busca, débitos normalizados (com o fetcher que encontrou cada um), respostas brutas dos provedores em JSONB (ligadas à busca, e assim a todos os protocolos dela, e ao fetcher), `trace_id`, outbox e configuração (prazo do cache e parâmetros de juros). |
| Redis | Cache dos débitos normalizados por placa, sem juros, com o TTL configurado no PostgreSQL. |

Acesso ao banco pelo SQLAlchemy (ORM). A API cria o próprio schema e as tabelas na subida e grava a configuração padrão que faltar. Migrations ficam para depois (ver [Melhorias futuras](https://github.com/TicoSmartSolutions/mcp/blob/main/README.md#melhorias-futuras)).

## Padrões

| Problema | Padrão |
|---|---|
| Status da consulta (pendente, concluída, com erro) e as transições permitidas | **State** |
| Um serviço por caso de uso (consultar, acompanhar, entregar à `payments-api`) | **Facade** |
| Resultado da consulta dispara logs | **Observer** |
| Cache na frente da consulta | **Proxy** (cache-aside) |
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
