# ADR-080 — Agentes internos do motor, com orçamento de processamento

- **Estado:** **Aprovada pelo responsável** (2026-11-30), com medição obrigatória antes de ligar cada agente por padrão.
- **Data:** 2026-11-30
- **Complementa:** ADR-070 a 072 (`llama-server`, `NarratorProvider`, HTTP + SSE), ADR-078 (memória, Quadro da Cena, fichas de NPC) e ADR-079 (idioma interno dos prompts)
- **Origem:** conversa de 2026-11-30 sobre a criação de NPCs. O responsável citou o Hidden Door, que, visto de fora, prepara cartões de lugares e NPCs ao iniciar a Cena, e propôs agentes internos com funções específicas que o motor consulta. O responsável também exigiu um processamento mínimo e rápido mesmo com esses agentes.

## Contexto

O motor já faz chamadas pequenas ao modelo, fora do Narrador, todas no mesmo molde (`FillPlan`, em `narrative/fill.py`: instruções fixas, esquema JSON, validação do motor e nova tentativa com o motivo): o Narrador que preenche dados (ADR-077), o Melhorar texto (`narrative/improve.py`) e o extrator do Quadro da Cena (ADR-078, fatia 1). Faltavam um nome para esse padrão e regras de custo.

Em modelo local existe **um único `llama-server`**. Toda chamada extra disputa a mesma GPU com o Narrador. Com um *slot*, a chamada de um agente também apaga o cache do Narrador, e a resposta seguinte reprocessa o contexto inteiro. Hoje o `engine.py` sobe 2 *slots* (cada um com o contexto inteiro) e cai para 1 se faltar memória. O `llm_client.py` não fixa `id_slot`.

## Decisão

### 1. O que é um agente interno

Uma tarefa de IA com **uma única função**, chamada pelo motor:
- instruções internas fixas no código (uma "skill interna", só texto, nunca executa nada);
- entrada mínima, montada pelo motor (nunca o histórico inteiro da Cena);
- saída em JSON de esquema fixo e curto;
- validação do motor: **a IA propõe, o motor valida e aplica**, como em todo o projeto.

### 2. Só o motor chama agentes

Um agente **não chama outro**. Quando o Narrador ou o Aduran precisa de algo, ele **pede** por marcação, como o `[[propor_cena]]` que já existe. O motor decide se atende, qual agente chama, quando e o que fazer com o resultado. Isso mantém o custo, a ordem e os testes sob controle.

### 3. Primeiro o código, depois a IA

Antes de chamar um agente, o motor tenta resolver sem inferência:
1. **reaproveitar** o que já existe (por exemplo, NPCs já ligados ao lugar da Cena);
2. **sortear ingredientes** por código e com semente (nome pelo gerador de mundo, papel pelo tipo de lugar, traços), o que os modelos pequenos fazem mal (nomes e perfis repetidos);
3. só então chamar o agente, para **dar forma** ao que foi sorteado.

As mesmas tabelas servem de **reserva**: se o agente falhar ou estiver desligado, a ficha sai só das tabelas, sem erro para o jogador.

### 4. Orçamento de processamento

- **O Narrador tem prioridade.** Nenhum agente segura a resposta do Narrador. Agentes rodam em segundo plano ou nos momentos em que a GPU está ociosa: enquanto o jogador lê a resposta por trechos (`09-tela-da-jornada.md`, item 2.12) ou escreve, e na troca de Cena.
- **No máximo uma chamada de agente por turno do jogador.** O que precisa ser feito a cada turno vai **numa chamada só**: o extrator do Quadro passa a carregar também os NPCs improvisados, as memórias dos NPCs e o "O que sei" (ADR-078). **Durante a Cena, por turno do jogador, só o extrator roda além do Narrador.** **Na troca de Cena** (preparação e abertura da Cena, encerramento), **mais de uma chamada é permitida**; os NPCs improvisados ficam com a ficha por tabela e **recebem o Criador na troca de Cena** (decisão do responsável, 2026-11-30).
- **Prompt curto e estável.** As instruções fixas vêm primeiro e são iguais em toda chamada, para o `llama-server` reaproveitar o cache do prefixo (`cache_prompt`). Dados variáveis vão no fim. Idioma das instruções conforme o ADR-079.
- **Saída curta e garantida.** Limite de tokens de saída por agente e esquema JSON imposto pelo servidor (`json_schema` do llama.cpp) para evitar novas tentativas. Agentes de segundo plano têm **no máximo uma nova tentativa**; depois disso, a reserva por tabela ou nada.
- **Slots.** Com 2 *slots*, fixar o Narrador num *slot* e os agentes no outro (`id_slot`), para a chamada do agente não apagar o cache do Narrador. Com 1 *slot*, preferir rodar agentes onde o cache do Narrador já seria refeito (troca de Cena) e agrupar o trabalho do turno. A escolha final depende da medição.
- **Cancelável.** Uma chamada de agente em segundo plano pode ser cancelada quando o jogador envia a próxima mensagem e refeita depois, em vez de atrasar o Narrador (substitui, se aprovado, a espera de até 5 s da fatia 1 do ADR-078).
- **Medição sempre ligada.** O motor registra em log o tempo, os tokens de entrada e de saída e as novas tentativas de cada agente, para comparar modelos e máquinas.
- **Perfil leve.** Em hardware fraco, agentes opcionais podem ser desligados (por exemplo, fichas só por tabela e Quadro a cada N turnos). O jogo continua funcionando sem eles.

### 5. Primeiro agente novo: Criador de NPCs

- **Quando:** ao preparar a Cena (de preferência no aceite da proposta, antes da abertura), só para os NPCs **novos** do elenco; reaproveitar quem já existe não custa nada. NPCs improvisados no meio da Cena são registrados pelo extrator (nome e papel) e ganham a ficha em segundo plano.
- **Entrada:** ingredientes sorteados pelo motor (nome, papel, traços), o Mundo resumido, o lugar e o motivo da Cena.
- **Saída:** a parte narrativa da ficha (ADR-078, item 6): aparência, voz e fala de exemplo, trejeitos, o que nunca faria, quer, teme e um segredo. **Nenhum valor de regra.** Os Stats aguardam a fatia 3 do Astra.
- O nome sorteado não pode ser trocado pelo agente.

### 6. Candidatos futuros

Criador de lugares (sublugares), dúvida de continuidade (ADR-078, item 9), escolha das skills por Cena (ADR-078, item 7) e o resumo da Cena. O extrator do Quadro e o Melhorar texto já seguem este molde.

## Consequências

- Muda o ADR-078, item 6: os NPCs deixam de ser "criados pelo Narrador" no texto. Eles nascem **no motor** (elenco da Cena e sorteio), com a ficha escrita pelo Criador de NPCs; o Narrador recebe o elenco e é instruído a usá-lo. Os improvisados continuam possíveis e são registrados pelo extrator.
- Novos dados e tabelas pequenas (papéis por tipo de lugar e traços), a aprovar.
- Cada agente novo precisa de teste com o provedor falso e de medição com modelo real antes de ficar ligado por padrão.

## Riscos

- Fila no `llama-server`: mitigada pela prioridade do Narrador, pelo limite de uma chamada por turno, pelos *slots* fixos e pelo cancelamento.
- Agentes que discordam do Narrador: mitigado pela validação do motor e porque o Narrador recebe o resultado como dado (fichas e Quadro), e não como instrução solta.
- Fichas genéricas no perfil leve: aceitável, pois é a reserva.

## Verificação

- Testes com o `FakeNarratorProvider`: elenco reaproveitado, sorteio determinístico por semente, reserva por tabela quando o agente falha, cancelamento.
- Medição com modelo real, na máquina do responsável: tempo da abertura da Cena com 0, 1 e 3 NPCs novos; tempo do turno com e sem o extrator ampliado; 1 e 2 *slots*, com e sem `id_slot`.

## Decisões complementares (responsável, 2026-11-30)

- **Elenco por Cena:** até **3 NPCs**, reaproveitando primeiro os já ligados ao lugar da Cena; só os que faltam são novos.
- **Limites de tokens de saída** de cada agente: medidos com modelo real antes de fixar.
- **Perfil leve:** **automático pelo hardware** (`hardware.py`), com opção para o jogador trocar.
- **Atualização pendente do Quadro** quando o jogador envia a próxima mensagem: **cancelar e refazer depois** (item 4), no lugar da espera de até 5 s da fatia 1 do ADR-078.

## Nota de implementação — rodada 1: elenco, Criador de NPCs e extrator ampliado, só backend (2026-11-30, branch `feat/npcs-diario`)

Implementa os itens 1 a 5 (com o Criador de NPCs) e as decisões complementares de elenco, cancelamento e perfil leve, **sem interface** e **sem medição com modelo real** (feita depois, na máquina do responsável).

- **Elenco** (`narrative/cast.py`, tabelas em `narrative/cast_tables.py`, copiadas de `docs/main/design/elenco-da-cena.md`): montado por código ao preparar a Cena (Cena inicial e aceite da proposta), **antes da narração**, para a abertura já receber as fichas; a transação que abre a Cena grava os NPCs novos (ligados ao lugar da Cena) e põe o elenco no Quadro inicial. Ordem: participantes que já existem, participantes novos (com o nome da proposta; se o texto do participante cita um papel das tabelas, como "o mercador", esse é o papel), NPCs do lugar (o visto mais recentemente primeiro) e novos sorteados; participantes enchem até 3, os demais só até o alvo de 2.
- **Semente**: a Jornada não grava semente própria; a semente dela é o SHA-256 do id da Jornada (estável), combinada com o id que a Cena vai receber (o próximo id da tabela `scenes`). Improvisados usam também o nome.
- **Criador de NPCs** (`narrative/npc_maker.py`, execução em `services/npcs.py`): uma tarefa por Jornada, em segundo plano, **só na troca de Cena** (depois da abertura ou do aceite da Cena, depois do encerramento e Fora de Cena sem Cena aberta), esperando o extrator; durante a Cena ele não é retomado (se a primeira mensagem do jogador o cancelar, as fichas pendentes do elenco ficam com a tabela até a próxima troca); instruções fixas primeiro e dados variáveis no fim; no máximo uma nova tentativa (`run_fill(retries=1)`); falha → reserva por tabela (`sheet_source = 'tabela'`), sem erro para o jogador. O nome não muda; o papel só pode ser ajustado ao gênero (mesmas palavras, mesmas três primeiras letras); textos com números de regra são recusados.
- **Extrator ampliado** (`narrative/board.py`, mesma chamada, no máximo uma nova tentativa): `new_npcs` (nome, papel e, opcional, o gênero quando o texto o deixa claro: `mulher`, `homem` ou vazio; o sorteio só entra vazio), `npc_memories` e `knowledge`, até 3 de cada; o improvisado nasce com a ficha por tabela e `sheet_pending` (no completo) até a troca de Cena; nomes com a mesma regra do Quadro; quem já está registrado é ignorado; memórias e fatos só são acrescentados (sem repetir). Regenerar apaga o que a resposta refeita registrou.
- **Cancelar em vez de esperar** (`services/scene_board.py`): cada geração do Narrador (Narrador da Cena e Aduran) cancela a atualização pendente do Quadro e o Criador; nada da tarefa cancelada é gravado (a gravação confere uma marca de cancelamento dentro da transação, e o cancelamento espera uma gravação já começada). O extrator lê **todas as mensagens desde a última atualização gravada** (até 6), então a resposta que ficou sem atualização entra na próxima chamada, **sem somar outra chamada no turno**; se a resposta seguinte não for concluída, a atualização é refeita sobre a última resposta concluída. `BOARD_WAIT_S` foi removido.
- **Medição**: log `henduran.services.agents` por chamada de agente (tempo, chamadas ao modelo, tokens de entrada e saída do `usage` do `llama-server`, ou estimados a 4 caracteres por token).
- **Papel e gênero**: o motor faz o papel concordar com o gênero por uma tabela pequena de pares masculino/feminino dos papéis das tabelas (`ROLE_FEMININE_FORMS` em `narrative/cast_tables.py`: lavrador/lavradora, curandeiro/curandeira...); papéis sem par (escriba, guia, soldado, bardo...) ficam como estão. Vale para todo sorteio, então a reserva por tabela (perfil leve ou falha do Criador) já sai concordando.
- **Perfil leve mínimo**: preferência `agents_profile` (`completo` padrão, `leve`) nas configurações do app; no leve o Criador não roda. A escolha automática pelo hardware e a opção na tela ficam para depois.
- **Prompts**: o Narrador da Cena recebe as fichas dos NPCs registrados presentes no Quadro (no máximo 4, cerca de 600 caracteres cada, com segredo e as 3 últimas memórias), logo antes do Quadro, com a ordem de usar o elenco; o Aduran recebe a lista curta de todos (até 30) e a ficha completa dos citados nas últimas 6 mensagens do canal dele, também na proposta de Cena.

**Fora desta rodada / pendente:** `id_slot` e slots fixos, perfil leve automático, interface (Diário, chip "quem fala"), apelidos, edição de memórias e fatos pelo jogador, relações entre NPCs, estado atual preenchido pelo extrator, medição com modelo real e os limites de tokens de saída de cada agente. O extrator passou de 2 para **1** nova tentativa (item 4; decisão do responsável, 2026-11-30).
