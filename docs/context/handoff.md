# Handoff — estado atual do Henduran

Atualizado em 2026-12-01 após a tarefa `provedores-cli` (rodada 1; branch `feat/provedores-cli`, [PR #74](https://github.com/midrasil/henduran/pull/74)). Os PRs #57 a #65 já foram integrados (Modelos rodadas 2 e 3, formatação do chat, leitura por trechos, Quadro da Cena, NPCs e Diário).

- **Provedores por CLI, rodada 1 (ADR-081, aprovado em 2026-11-30):** `ClaudeCliProvider` (um `claude -p` por chamada, `--safe-mode` no lugar de `--bare`, que não aceita o login da assinatura; sem ferramentas, sem MCP, pasta temporária vazia) e `OpenCodeProvider` (`opencode serve` mantido pelo app, ferramentas negadas em três camadas, configuração só no ambiente do processo). Por enquanto escolhidos só por `HENDURAN_PROVIDER=cli-claude|cli-opencode` (com `HENDURAN_CLI_MODEL` e `HENDURAN_CLI_AGENT_MODEL`); rodapé e barra da Jornada mostram o provedor. Validações: backend 907 passando e 1 pulado; typecheck limpo; frontend 429 passando; uma chamada real do Narrador por API com cada CLI (Claude haiku ~6 s ao primeiro trecho; OpenCode `openai/gpt-5.6-terra` ~7,5 s). **Sem Cena completa testada.**
- **Correção do responsável (2026-12-01):** a troca entre modelo local e CLI é **do jogador, na tela Modelos**; a variável fica só para desenvolvimento. Protótipo **aprovado em 2026-12-01** (`14-modelos.md`, seção 13; `prototipos/modelos.html`, grupo "Onde o Narrador roda (CLI)"). **Falta implementar** (rodada 2). Este é o handoff do **desenvolvedor principal** (Claude: planejamento, protótipos, ADRs e rodadas com o dev). Os ajustes e tarefas menores do opencode ficam em [`handoff-opencode.md`](handoff-opencode.md); cada um escreve só no seu e lê os dois ao retomar.

## Estado

- **NPCs, memórias e "O que sei", rodada 1 só backend (branch `feat/npcs-diario`):** com base no **ADR-080 (agentes internos do motor, aprovado em 2026-11-30)** e em `docs/main/design/elenco-da-cena.md` (aprovado):
  - elenco da Cena de até 3 NPCs (participantes, depois os do lugar, depois os sorteados das tabelas, com semente);
  - agente **Criador de NPCs** escreve a ficha narrativa em segundo plano, com reserva por tabela;
  - extrator do Quadro ampliado, na mesma chamada: NPCs improvisados, com gênero quando o texto diz, memórias e "O que sei", até 3 de cada por turno, desfeitos ao regenerar;
  - cancelar em vez de esperar 5 s;
  - fichas dos presentes no prompt da Cena (máximo 4); lista de todos os NPCs e fichas dos citados para o Aduran;
  - medição em log (`henduran.services.agents`), `agents_profile` completo ou leve e API do Diário;
  - uma chamada de agente por turno: improvisados recebem o Criador só na troca de Cena.
  - Validações: suíte do backend com 874 passando, 1 pulado e 1 falha intermitente (`test_bloqueio_contra_outro_processo_e_liberado_ao_matar`, que passou sozinha). **Nada testado com modelo real.**
- **Rodada 2 dos NPCs: descoberta por blocos e Diário no frontend (branch `feat/diario-frontend`, PR empilhado sobre o #64):**
  - estilo Hidden Door (decisão do responsável em 2026-11-30): a ficha mostra sempre nome, papel, aparência, lugar, atitude, memórias e estado; os blocos personalidade e voz, motivações e segredo ficam escondidos até serem descobertos;
  - o extrator do Quadro marca as descobertas na mesma chamada (`discoveries`, até 3 por turno, desfeitas ao regenerar); o Narrador recebe "a personagem ainda não conhece: …";
  - espiar (spoiler, só da interface) é separado de descobrir; migração `0010`, rota `POST /npcs/{id}/peek` no lugar de `/secret`; anotações e espiar funcionam durante a narração;
  - Diário (`DiaryDialog.tsx`) com Anotações, O que sei e NPCs que conheço (Narrativa e Stats "ainda não definido"); popup "Tem certeza?"; **sem edição da ficha** (decisão do responsável: vem depois, com acréscimo ao protótipo); diferenças do protótipo no item 2.9 do `09`.
  - Validações: backend 879 passando e 1 pulado; typecheck limpo; frontend 426 passando e 2 falhas por tempo (o teste instável da Nova Jornada e um da leitura com movimento reduzido), que passam isolados; capturas lado a lado com o protótipo. **Sem Tauri, sem modelo real.**
- **Quadro da Cena, fatia 1 do ADR-078** (PR #63, integrado): só backend; falta medir com modelo real.
- **Leitura por trechos** (PR #62) e **formatação do chat** (PR #59): integrados.
- **Telas com protótipo aprovado e já implementadas:** menu inicial, Nova Jornada, Mundos, Modelos (rodadas 1 a 3) e rodapé global.
- **Protótipos aprovados, ainda não implementados:** Estado da Cena e dúvida de continuidade (item 2.8 do `09`), Pontos de retorno (2.11 e `15-jornadas.md`) e a tela Jornadas redesenhada.
- **ADRs desta frente:** ADR-078 (memória e continuidade; item 6 alterado pelo ADR-080), ADR-079 (idioma interno dos prompts, com medição obrigatória) e ADR-080 (agentes internos: só o motor chama agentes; primeiro o código, depois a IA; prioridade do Narrador; uma chamada de agente por turno, mais de uma na troca de Cena; prompt fixo primeiro; no máximo 1 nova tentativa; *slots* fixos; cancelamento; medição; perfil leve automático pelo hardware).

## Pendências

- **Testes com modelo real, adiados para a máquina pessoal do responsável** (a máquina do trabalho não roda o modelo): Quadro da Cena (custo com 1 e 2 *slots*, "o Quadro vence"), NPCs (elenco, fichas do Criador, gênero, memórias ao voltar ao lugar, improvisados, perfil leve) e limites de tokens de saída de cada agente. Roteiro no PR.
- Provedores por CLI: o app trata o CLI como sempre pronto (problema de login ou cota só aparece na primeira chamada); o log do serviço está em `warning` e esconde a medição dos agentes; pastas `%TEMP%\henduran-opencode-*` podem sobrar se o serviço cair; Codex e os termos de uso antes do lançamento continuam pendentes.
- Testar com modelo real também a descoberta por blocos (critério do extrator) e a linha "ainda não conhece"; conferir o Diário no Tauri, com teclado e leitor de tela.
- Próximos dos NPCs: edição da ficha pelo jogador (acréscimo ao protótipo antes), chip "quem fala" e o "ver ficha" do Estado da Cena.
- Fora das rodadas 1 e 2: `id_slot` (fixar o Narrador e os agentes em slots diferentes), perfil leve automático e opção na tela, apelidos, edição de memórias e fatos pelo jogador, relações, preenchimento automático do "estado atual".
- Stats do NPC e como descobri-los: dependem da fatia 3 do Astra.
- Em aberto de antes: refazer a lista de sugestões de modelos; licenças das skills; esquema dos pontos de retorno; medir tokens (ADR-079); teste instável da Nova Jornada; Tauri real, leitor de tela e DPI nunca verificados.

## Decisões vigentes

- **Stack (ADR-001):** Tauri, React + TypeScript, PixiJS, Python, só Windows na fase inicial.
- **UI:** pixel art em CSS (ADR-069); telas novas exigem protótipo navegável aprovado (`docs/ui-ux/10-prototipagem.md`).
- **IA local:** `llama-server` + GGUF (ADR-070 a 072); agentes internos conforme o ADR-080.
- **Armazenamento (ADR-075):** `journeys\<id>\journey.db` (migrações até `0010_npc_discoveries.sql`) e `worlds\<id>\world.db`.
- **Regras:** MVP em `ESCOPO-MVP.md`; Cena em ADR-076; nenhum Stat de NPC até a fatia 3 do Astra.

## Código existente

- `app/src/`: telas em `screens/`, cliente de API em `api/`, componentes em `ui/`.
- `backend/henduran/`: `narrative/` (Quadro, elenco `cast.py`/`cast_tables.py`, `npc_maker.py`), `services/` (`scene_board.py`, `npcs.py`, `narration.py`), `storage/`, `api/app.py`. Rodar com `HENDURAN_PROVIDER=fake|local`.
- Comandos: `cd app; npm run tauri dev`; testes `npm run test` e `backend\.venv\Scripts\python -m pytest` (cerca de 10 min); `npm run typecheck`.

## Próximo passo recomendado

⭐ (1) **Rodada 2 dos provedores por CLI:** implementar a seção 13 do `14-modelos.md` (troca de provedor com o app aberto, escolha gravada nos ajustes, estado e teste de cada CLI, tela conforme o protótipo), log em INFO e limpeza das pastas temporárias do OpenCode; depois, nesta máquina, testar uma Cena completa por CLI (Quadro, NPCs, descobertas); (2) protótipo da edição da ficha do NPC e o chip "quem fala"; (3) na máquina pessoal, o roteiro de teste com modelo local real (Quadro e NPCs) e, se estiver bom, a tela do Estado da Cena; (4) `id_slot` e o perfil leve automático (precisam de medição real); (5) fatias 2 e 3 do Astra.
