# Handoff — estado atual do Henduran

Atualizado em 2026-12-01 após a tarefa `provedores-cli` (rodada 1; branch `feat/provedores-cli`, [PR #74](https://github.com/midrasil/henduran/pull/74)). Antes dela, a **restauração das rodadas 3 e 4 do Diário** ([PR #73](https://github.com/midrasil/henduran/pull/73)) e o instalador da esteira ([PR #70](https://github.com/midrasil/henduran/pull/70)) foram integrados à main. Incidente registrado no jornal: o [PR #69](https://github.com/midrasil/henduran/pull/69) (rodada 3, backend) foi revertido por engano pelo [PR #72](https://github.com/midrasil/henduran/pull/72), e o [PR #71](https://github.com/midrasil/henduran/pull/71) (rodada 4) caiu em `feat/diario-redesenho`; o #73 desfez o revert e levou as duas rodadas à main. Também integrados: #57 a #68 (Modelos rodadas 2 e 3, formatação do chat, leitura por trechos, Quadro da Cena, NPCs rodadas 1 e 2, protótipo do Diário e skills dos agentes). Este é o handoff do **desenvolvedor principal** (Claude: planejamento, protótipos, ADRs e rodadas com o dev). Os ajustes e tarefas menores do opencode ficam em [`handoff-opencode.md`](handoff-opencode.md); cada um escreve só no seu e lê os dois ao retomar.

## Estado

- **Provedores por CLI, rodada 1 (ADR-081, aprovado em 2026-11-30):** `ClaudeCliProvider` (um `claude -p` por chamada, `--safe-mode` no lugar de `--bare`, que não aceita o login da assinatura; sem ferramentas, sem MCP, pasta temporária vazia) e `OpenCodeProvider` (`opencode serve` mantido pelo app, ferramentas negadas em três camadas, configuração só no ambiente do processo). Por enquanto escolhidos só por `HENDURAN_PROVIDER=cli-claude|cli-opencode` (com `HENDURAN_CLI_MODEL` e `HENDURAN_CLI_AGENT_MODEL`); rodapé e barra da Jornada mostram o provedor. Validações: backend 907 passando e 1 pulado; typecheck limpo; frontend 429 passando; uma chamada real do Narrador por API com cada CLI (Claude haiku ~6 s ao primeiro trecho; OpenCode `openai/gpt-5.6-terra` ~7,5 s). **Sem Cena completa testada.**
- **Correção do responsável (2026-12-01):** a troca entre modelo local e CLI é **do jogador, na tela Modelos**; a variável fica só para desenvolvimento. Protótipo **aprovado em 2026-12-01** (`14-modelos.md`, seção 13; `prototipos/modelos.html`, grupo "Onde o Narrador roda (CLI)"). **Falta implementar** (rodada 2).
- **Rodada 4 do redesenho do Diário: frontend (branch `feat/diario-frontend-redesenho`, [PR #71](https://github.com/midrasil/henduran/pull/71), empilhado sobre o #69; integrar o #69 primeiro):** `DiaryDialog.tsx` reescrito conforme `prototipos/diario.html` (trilho com busca e 3 abas, O que sei com agrupar/filtrar, Conhecidos em lista que a ficha substitui, ficha numa página com páginas em branco, Anotações, busca no cliente, popup "Tem certeza?", Esc em camadas), em `screens/journey/diary/`; linha "Ilsa descobriu um nome" com "ver no diário" no chat e entrada **Nome** no Log; `Tabs.bothAxes`, `Dialog.titleExtra` e 3 ícones novos. O responsável apontou que a primeira versão não era a do designer; o dev refez a comparação lado a lado com o protótipo (1280, 820 e 420 px) e corrigiu o que destoava.
  - Diferenças do protótipo (item 2.9 do `09`): sem a nota da atitude, sem a frase de como o nome foi descoberto, sem nome curto e sem `roleSrc` (lacunas do backend); a posição em "Nesta Cena" e a busca nas fichas leem as fichas uma a uma; o serviço não avisa a gravação do nome, então a tela relê `/messages` em 2,5, 7 e 15 s; chip "quem fala" e Estado da Cena não existem no app.
  - Validações: `npm run typecheck` limpo; frontend 443 passando (um teste instável da Nova Jornada falhou uma vez e passou isolado); 23 testes do Diário e das abas conferidos pelo planejador; capturas lado a lado em `scratchpad\shots`. **Sem Tauri, leitor de tela, DPI alto nem modelo real.**
- **Rodada 3 do redesenho do Diário: backend do nome desconhecido (branch `feat/diario-redesenho`; a rodada 4, do frontend, será empilhada sobre ela):** migração `0011_npc_names.sql` (`alias` único de até 24 caracteres, `descriptor`, `unnamed`, bloco `nome` nas descobertas, vínculo registro–NPC, marca "novo" em `journey_meta`); participante da proposta passa a `{name, alias, descriptor}` e o motor sorteia o nome real quando só há descrição; extrator com `names_found` e `people` (registro "O nome de … é …", entrada Nome no Log, desfeitos ao regenerar); `Masker` impede o nome não descoberto de sair por qualquer rota; `POST /journeys/current/diary/open`. Decisões aprovadas: artigo a/o pelo gênero sorteado, alias único e limitado pelo motor, marca "novo" no banco, busca no cliente. Decisões do dev a confirmar: regra de migração dos NPCs antigos (nome com minúscula, artigo, 5+ palavras ou palavras em minúscula vira descrição), improvisados nascem com o nome descoberto, origem do registro do nome, o nome não pode ser espiado.
  - Validações: suíte do backend com 904 passando e 1 pulado (6min31s); 18 testes novos em `test_npc_names.py`. **Nada testado com modelo real.** O texto do Narrador não é filtrado: se o modelo disser o nome antes da hora, ele aparece no chat.
  - **Contrato da API mudou:** o Diário atual recebe `name: null` para NPCs com nome não descoberto até a rodada 4; integrar as duas rodadas em sequência.
- **Redesenho do Diário aprovado (protótipo, integrado no PR #67):** nasceu de um problema dos NPCs com modelo real (o nome de NPC vindo da proposta da Cena era uma descrição longa) e virou revisão completa com o **designer** (agente novo, global, `~/.claude/agents/designer.md`). Protótipo próprio em `docs/ui-ux/prototipos/diario.html`; `tela-da-jornada.html` ficou só com a Jornada; `09` item 2.9 reescrito.
  - 3 abas (O que sei, Conhecidos, Anotações), busca, Conhecidos em lista que a ficha substitui, ficha numa página com páginas em branco (personalidade e voz, motivações, segredo);
  - nome desconhecido: identificador curto em minúscula + "nome ainda não conhecido" no cabeçalho, sem glifos; o nome vira bloco descoberto pela Cena (linha no chat, entrada no Log);
  - removidos por decisão do responsável: aba Onde parei, promessas e pedidos, novidades, fixar anotação, glifos, card Nome, sub-abas da ficha. Edição da ficha continua adiada.
  - Causa no código: `cast.py` grava o texto cru de `participants` da proposta como `name` do NPC (`context.py`, prompt da proposta pede "nomes ou descrições curtas").
  - Validações: Edge headless 1280/820/420 px, sem erros de console, teclado, foco, nenhum nome escondido no DOM. **Sem leitor de tela, Tauri nem DPI alto.**
- **Instalador da esteira:** [PR #70](https://github.com/midrasil/henduran/pull/70) (`chore/esteira-designer`) faz `scripts/instalar-esteira-claude.ps1` instalar também os agentes `dev` e `designer`; o `CLAUDE.md` global só ganha a linha do designer quando o responsável rodar o instalador.
- **Skills dos agentes:** `.claude/skills/` (`henduran-ui`, própria; `accessibility-inclusive-design`, `frontend-ui-engineering`, `game-ui-design`, de terceiros com licença MIT e Apache-2.0; `ORIGEM.md`) em PR separado. O planejador cita as skills no plano do dev.
- **NPCs, memórias e "O que sei", rodada 1 só backend (PR #64, integrado):** com base no **ADR-080 (agentes internos do motor, aprovado em 2026-11-30)** e em `docs/main/design/elenco-da-cena.md` (aprovado):
  - elenco da Cena de até 3 NPCs (participantes, depois os do lugar, depois os sorteados das tabelas, com semente);
  - agente **Criador de NPCs** escreve a ficha narrativa em segundo plano, com reserva por tabela;
  - extrator do Quadro ampliado, na mesma chamada: NPCs improvisados, com gênero quando o texto diz, memórias e "O que sei", até 3 de cada por turno, desfeitos ao regenerar;
  - cancelar em vez de esperar 5 s;
  - fichas dos presentes no prompt da Cena (máximo 4); lista de todos os NPCs e fichas dos citados para o Aduran;
  - medição em log (`henduran.services.agents`), `agents_profile` completo ou leve e API do Diário;
  - uma chamada de agente por turno: improvisados recebem o Criador só na troca de Cena.
  - Validações: suíte do backend com 874 passando, 1 pulado e 1 falha intermitente (`test_bloqueio_contra_outro_processo_e_liberado_ao_matar`, que passou sozinha). **Nada testado com modelo real.**
- **Rodada 2 dos NPCs: descoberta por blocos e Diário no frontend (PR #65, integrado):**
  - estilo Hidden Door (decisão do responsável em 2026-11-30): a ficha mostra sempre nome, papel, aparência, lugar, atitude, memórias e estado; os blocos personalidade e voz, motivações e segredo ficam escondidos até serem descobertos;
  - o extrator do Quadro marca as descobertas na mesma chamada (`discoveries`, até 3 por turno, desfeitas ao regenerar); o Narrador recebe "a personagem ainda não conhece: …";
  - espiar (spoiler, só da interface) é separado de descobrir; migração `0010`, rota `POST /npcs/{id}/peek` no lugar de `/secret`; anotações e espiar funcionam durante a narração;
  - Diário (`DiaryDialog.tsx`) com Anotações, O que sei e NPCs que conheço (Narrativa e Stats "ainda não definido"); popup "Tem certeza?"; **sem edição da ficha** (decisão do responsável: vem depois, com acréscimo ao protótipo); diferenças do protótipo no item 2.9 do `09`.
  - Validações: backend 879 passando e 1 pulado; typecheck limpo; frontend 426 passando e 2 falhas por tempo (o teste instável da Nova Jornada e um da leitura com movimento reduzido), que passam isolados; capturas lado a lado com o protótipo. **Sem Tauri, sem modelo real.**
- **Quadro da Cena, fatia 1 do ADR-078** (PR #63, integrado): só backend; falta medir com modelo real.
- **Leitura por trechos** (PR #62) e **formatação do chat** (PR #59): integrados.
- **Telas com protótipo aprovado e já implementadas:** menu inicial, Nova Jornada, Mundos, Modelos (rodadas 1 a 3) e rodapé global.
- **Protótipos aprovados, ainda não implementados:** Diário redesenhado (item 2.9), Estado da Cena e dúvida de continuidade (item 2.8 do `09`), Pontos de retorno (2.11 e `15-jornadas.md`) e a tela Jornadas redesenhada.
- **ADRs desta frente:** ADR-078 (memória e continuidade; item 6 alterado pelo ADR-080), ADR-079 (idioma interno dos prompts, com medição obrigatória) e ADR-080 (agentes internos: só o motor chama agentes; primeiro o código, depois a IA; prioridade do Narrador; uma chamada de agente por turno, mais de uma na troca de Cena; prompt fixo primeiro; no máximo 1 nova tentativa; *slots* fixos; cancelamento; medição; perfil leve automático pelo hardware).

## Pendências

- **Testes com modelo real, adiados para a máquina pessoal do responsável** (a máquina do trabalho não roda o modelo): Quadro da Cena (custo com 1 e 2 *slots*, "o Quadro vence"), NPCs (elenco, fichas do Criador, gênero, memórias ao voltar ao lugar, improvisados, perfil leve) e limites de tokens de saída de cada agente. Roteiro no PR.
- Provedores por CLI: o app trata o CLI como sempre pronto (problema de login ou cota só aparece na primeira chamada); o log do serviço está em `warning` e esconde a medição dos agentes; pastas `%TEMP%\henduran-opencode-*` podem sobrar se o serviço cair; Codex e os termos de uso antes do lançamento continuam pendentes.
- Diário (rodadas 3 e 4, integradas pelo #73): apagar as branches `revert-69-feat/diario-redesenho`, `feat/diario-redesenho` e `feat/diario-frontend-redesenho`; conferir o Diário no Tauri (teclado, leitor de tela, DPI de 125% a 200%) e com modelo real ou CLI (linha de descoberta em até cerca de 15 s).
- Depois do redesenho: chip "quem fala" e "ver ficha" do Estado da Cena; edição da ficha (acréscimo ao protótipo antes).
- Testar com modelo real também a descoberta por blocos (critério do extrator) e a linha "ainda não conhece"; conferir o Diário no Tauri, com teclado e leitor de tela.
- Próximos dos NPCs: edição da ficha pelo jogador (acréscimo ao protótipo antes), chip "quem fala" e o "ver ficha" do Estado da Cena.
- Fora das rodadas 1 e 2: `id_slot` (fixar o Narrador e os agentes em slots diferentes), perfil leve automático e opção na tela, apelidos, edição de memórias e fatos pelo jogador, relações, preenchimento automático do "estado atual".
- Stats do NPC e como descobri-los: dependem da fatia 3 do Astra.
- Em aberto de antes: refazer a lista de sugestões de modelos; licenças das skills; esquema dos pontos de retorno; medir tokens (ADR-079); teste instável da Nova Jornada; Tauri real, leitor de tela e DPI nunca verificados.

## Decisões vigentes

- **Stack (ADR-001):** Tauri, React + TypeScript, PixiJS, Python, só Windows na fase inicial.
- **UI:** pixel art em CSS (ADR-069); telas novas exigem protótipo navegável aprovado (`docs/ui-ux/10-prototipagem.md`).
- **IA local:** `llama-server` + GGUF (ADR-070 a 072); agentes internos conforme o ADR-080.
- **Armazenamento (ADR-075):** `journeys\<id>\journey.db` (migrações até `0011_npc_names.sql`) e `worlds\<id>\world.db`.
- **Regras:** MVP em `ESCOPO-MVP.md`; Cena em ADR-076; nenhum Stat de NPC até a fatia 3 do Astra.

## Código existente

- `app/src/`: telas em `screens/`, cliente de API em `api/`, componentes em `ui/`.
- `backend/henduran/`: `narrative/` (Quadro, elenco `cast.py`/`cast_tables.py`, `npc_maker.py`), `services/` (`scene_board.py`, `npcs.py`, `narration.py`), `storage/`, `api/app.py`, `providers/` (`local.py`, `fake.py`, `claude_cli.py`, `opencode.py`, `cli_common.py`). Rodar com `HENDURAN_PROVIDER=fake|local|cli-claude|cli-opencode` (a escolha pela tela Modelos vem na rodada 2 do ADR-081).
- Comandos: `cd app; npm run tauri dev`; testes `npm run test` e `backend\.venv\Scripts\python -m pytest` (cerca de 10 min); `npm run typecheck`.

## Próximo passo recomendado

⭐ (1) **Rodada 2 dos provedores por CLI:** implementar a seção 13 do `14-modelos.md` (troca de provedor com o app aberto, escolha gravada nos ajustes, estado e teste de cada CLI, tela conforme o protótipo), log em INFO e limpeza das pastas temporárias do OpenCode; depois, nesta máquina, testar uma Cena completa por CLI (Quadro, NPCs, descobertas e o Diário redesenhado, também no Tauri); (2) protótipo da edição da ficha do NPC e o chip "quem fala"; (3) na máquina pessoal, o roteiro de teste com modelo local real (Quadro e NPCs) e, se estiver bom, a tela do Estado da Cena; (4) `id_slot` e o perfil leve automático (precisam de medição real); (5) fatias 2 e 3 do Astra.
