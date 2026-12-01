# Handoff — estado atual do Henduran

Atualizado em 2026-12-01 após a tarefa `reserva-de-dados-prototipo` (protótipo do teste com Reserva de Dados aprovado; branch `feat/reserva-de-dados`, [PR #77](https://github.com/midrasil/henduran/pull/77)). Antes dela, o [PR #76](https://github.com/midrasil/henduran/pull/76) (provedores por CLI pela tela, guia e Codex) foi integrado. Este é o handoff do **desenvolvedor principal** (Claude: planejamento, protótipos, ADRs e rodadas com o dev). Os ajustes do opencode ficam em [`handoff-opencode.md`](handoff-opencode.md); cada um escreve só no seu e lê os dois ao retomar.

## Estado

- **Teste com Reserva de Dados (fatia 1, ADR-006), protótipo aprovado em 2026-12-01 (branch `feat/reserva-de-dados`):** era a maior lacuna do MVP (não havia rolagem no código; `backend/henduran/rules/` só tem `creation.py` e `fatia1.py`).
  - **Regras decididas** (`rules/01-mecanica-basica.md` e `rules/05-vontade.md`): Dificuldade de 1 a 6, validada pelo motor (fora disso, recusa e pede outra); o jogador confirma ou recusa, sem alterar a proposta; **recusar é contestar**: o jogador escreve um motivo, o Narrador concorda (a ação acontece sem teste, Log "Teste dispensado") ou discorda (o jogador escolhe Rolar mesmo assim ou Desistir da ação); uma contestação por teste; encerrar a Cena descarta o teste pendente; salvar e retomar o mantém; rerrolagem com Vontade marcando até 3 dados; trilha toda agravada dá −2 **no lugar** do Espiritual (conferido no Astra); testes opostos contra NPC fora (fatia 3).
  - **Interface aprovada (v6, Popup em pergaminho)** no item 2.13 de `docs/ui-ux/09-tela-da-jornada.md` e em `prototipos/tela-da-jornada.html` (painel Protótipo → Teste): a mensagem do Narrador termina em **Entrar no teste**; o Popup traz título com ⓘ (motivo na dica), Reserva e Dificuldade em ícones, dados grandes centralizados, veredito como selo no canto direito com placar, ✕ de sair (sem decidir) à esquerda, Aceitar e Rerrolar 🔥 embaixo; depois vira registro com **Ver teste**. Versões descartadas (cartão largo, centralizado com ornamentos, Mesa) registradas no item.
  - **Skill `henduran-ui`:** nova seção "Ícone antes de texto" (pedido do responsável): estado, custo e resultado como ícone; nada de texto expositivo.
  - Validações: Edge headless a 1280, 820 e 420 px, teclado, Esc em camadas, movimento reduzido, contraste AA medido, console sem erros. **Sem leitor de tela real, Tauri nem DPI alto.**
- **Incidente:** durante a tarefa, a árvore de trabalho foi trocada para `docs/prototipo-jornada-v2` (opencode) com as mudanças sem commit; voltei para `feat/reserva-de-dados` sem perda. Recomendação: o opencode usar um *worktree* separado.

### Estado anterior (provedores, Diário, NPCs)

- **Provedores por CLI (ADR-081):** rodada 1 integrada (PR #74: `ClaudeCliProvider` e `OpenCodeProvider` sem ferramentas). **Rodadas 2 e 3 (branch `feat/provedores-cli-tela`):**
  - **escolha pela tela** (seção 13 do `14-modelos.md`, aprovada em 2026-12-01, correção do responsável): `ProviderRouter` troca entre local, Claude Code, OpenCode e Codex com o app aberto (a chamada em curso termina no provedor onde começou), escolha gravada nos ajustes; `HENDURAN_PROVIDER` só sobrepõe e trava a troca (desenvolvimento); rotas `/narrator`, `/narrator/cli`, `/narrator/test`, `/narrator/preferences`; estado dos CLIs sem gastar cota;
  - **guia de boas-vindas** (seção 14, desenho do designer, aprovado em 2026-12-01 com todas as recomendações): dois caminhos (Neste computador e Por CLI), recomendação pelo hardware, passos com progresso, Pular e reabrir por Downloads, Voltar à Nova Jornada; sugestões com repositório, tamanho e licença conferidos no Hugging Face;
  - **Codex** (`CodexCliProvider`, pedido do responsável): sem nenhuma ferramenta em 4 camadas (catálogo próprio sem shell, recursos desligados por `-c` ignorando a config do usuário, conferência por `codex debug prompt-input` antes de usar, vigia na saída); conferido pelo planejador: com a configuração do Henduran o modelo recebe `[]`, sem ela recebe `exec`, `spawn_agent` e outras; `codex exec` não manda trechos (resposta num fragmento);
  - log do serviço em INFO (`HENDURAN_LOG_LEVEL`) e limpeza das pastas temporárias que sobraram;
  - Validações: backend 977 passando e 1 pulado; typecheck limpo; frontend 461 passando (teste instável da Nova Jornada falhou uma vez); conferidos pelo planejador 116 testes da rodada 2, 41 do Codex e roteador, fixtures sem dados pessoais e `~/.codex/config.toml` intocado; chamadas reais pela API com cada CLI. Capturas do guia só da primeira entrada a 1280 px. **Sem Cena completa por CLI no Tauri.**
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
- Provedores por CLI: **OpenCode sem modelo escolhido trava** (o padrão do OpenCode foi o gratuito `opencode/big-pickle`, com a cota esgotada, e o OpenCode fica tentando sem devolver o erro); correção proposta no backlog, adiada pelo responsável em 2026-12-01. Faltam: Cena completa por CLI no Tauri, capturas do guia em 1024/820/420 px e nos outros estados, a borda de baixo dos cartões da primeira entrada a 800 px de altura, confirmar os endereços oficiais dos CLIs, Codex instalado pelo npm e os termos de uso antes do lançamento.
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

⭐ (1) Plano do dev para o teste com Reserva de Dados, **rodada 1 só backend**: marcação de teste no fim da resposta do Narrador da Cena (como a proposta de Cena do Aduran), validação pelo motor (Atributo, Perícia, Dificuldade 1–6, penalidades da Vontade), rolagem com semente injetável, rerrolagem com Vontade (Romper Limite), contestação (chamada ao Narrador que concorda ou discorda), registro da rolagem e entrada no Log, desfazer ao regenerar, teste pendente persistido; decidir antes o formato do registro (pendência do `rules/01`). (2) Rodada 2: o Popup no frontend conforme o item 2.13. (3) Testar no Tauri uma Cena completa por CLI. (4) Fatias 2 e 3 do Astra.
