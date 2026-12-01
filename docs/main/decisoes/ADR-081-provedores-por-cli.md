# ADR-081 — Provedores por CLI: Claude Code e OpenCode como alternativa ao modelo local

- **Estado:** **Aprovada pelo responsável** (2026-11-30).
- **Data:** 2026-11-30
- **Complementa:** ADR-070 (local primeiro, API paga depois), ADR-071 (`NarratorProvider`), ADR-072 (HTTP + SSE), ADR-080 (agentes internos e orçamento de processamento)
- **Origem:** o responsável trabalha em máquinas sem capacidade para o modelo local e propôs usar ferramentas de linha de comando (CLIs) de IA, que ele já assina, como alternativa ao `llama-server`. Escolheu começar por **Claude Code e OpenCode** (Codex depois).

## Contexto

O motor fala com a IA só pela interface `NarratorProvider` (`backend/henduran/providers/base.py`: `stream_chat`, `complete`, `health`, `list_models`). Hoje existem o `LocalLlamaProvider` (`llama-server`) e o `FakeNarratorProvider`, escolhidos por `HENDURAN_PROVIDER=local|fake`.

Os CLIs instalados (verificado em 2026-11-30: Claude Code 2.1.332, OpenCode 1.19.6, Codex 0.170.0) rodam sem interação e devolvem JSON:

- **`claude -p`:**
  - streaming token a token: `--output-format stream-json --include-partial-messages`;
  - instruções próprias: `--system-prompt`;
  - JSON imposto: `--json-schema`;
  - sem ferramentas: `--tools ""`;
  - modo mínimo: `--bare`, `--setting-sources`, `--strict-mcp-config`;
  - sem sessão gravada: `--no-session-persistence`;
  - escolha de modelo: `--model`.
- **`opencode run`:**
  - `--format json` (eventos JSON);
  - `--model provider/model` (qualquer provedor configurado no OpenCode);
  - `--agent`;
  - `--pure` (sem plugins externos).
- **`opencode serve`:** sobe um **servidor local sem interface**. O app pode mantê-lo aberto e conversar por HTTP, sem abrir um processo por chamada.

Esses CLIs são **agentes**: sem configuração, podem ler arquivos e executar comandos.

## Decisão

1. **Dois provedores novos atrás do `NarratorProvider`:** `ClaudeCliProvider` e `OpenCodeProvider`. Narrador, Aduran, agentes internos, validação do motor e banco **não mudam**. A escolha começa por ajuste (`HENDURAN_PROVIDER=cli-claude|cli-opencode`, além de `local` e `fake`); a opção na tela Modelos vem depois, com acréscimo ao protótipo.
2. **Nenhuma ferramenta, nunca.**
   - **Claude:** `--tools ""`, sem MCP, sem configurações do usuário nem do projeto, `--system-prompt` com as nossas instruções e sem sessão gravada.
   - **OpenCode:** um agente próprio do Henduran, com todas as ferramentas desligadas e o nosso texto de sistema; plugins externos desligados.
   - **Os dois:** o processo roda numa **pasta temporária vazia**, nunca na pasta do app nem da Jornada. A narração não pode ler, escrever nem executar nada.
3. **Forma de chamada.**
   - **Claude:** um processo por chamada, com streaming token a token para o Narrador e `--json-schema` para os agentes.
   - **OpenCode:** de preferência com `opencode serve` mantido pelo app (como o `llama-server`), por HTTP. `opencode run --format json` serve de reserva.
   - As mensagens do motor (sistema, histórico, usuário) são enviadas como o CLI aceita. Se o CLI só aceitar um texto, o histórico é serializado com papéis marcados, sem perder a ordem.
4. **Regras do ADR-080 continuam valendo.** O Narrador tem prioridade; no máximo uma chamada de agente por turno; cancelar a chamada **encerra o processo** (ou a requisição); a medição registra tempo, tokens (quando o CLI informar) e tentativas. Os *slots* não se aplicam.
5. **Privacidade e escolha explícita.** Com um provedor por CLI, o texto da Jornada sai da máquina para o serviço do CLI. Isso só acontece quando o jogador escolhe esse provedor, e a interface avisa (quando houver opção na tela). O padrão continua `local`.
6. **Versão e erros.** Cada provedor confere se o CLI existe e a versão mínima, e falha com mensagem clara (`ProviderUnavailable`): CLI ausente, sem login, cota esgotada, tempo esgotado. O `health` informa o estado como faz o local.
7. **Uso pessoal primeiro.** Para o responsável, com a própria assinatura, durante o desenvolvimento. **Distribuir o app usando a assinatura do jogador por CLI exige conferir os termos de uso de cada serviço antes do lançamento** (pendência de lançamento, como as licenças das skills).

## Alternativas consideradas

- **Codex CLI agora:** fica para depois, no mesmo molde (`codex exec --json --output-schema`, sandbox só leitura, `--ephemeral`).
- **Provedor HTTP compatível com a API da OpenAI, com chave paga:** é mais rápido e mais oficial, mas cobra por uso e não aproveita a assinatura. Continua sendo o caminho da "API paga depois" do ADR-070.

## Consequências

- Dá para testar o Quadro da Cena, os NPCs e as descobertas em máquinas sem GPU.
- A qualidade e a latência diferem do modelo local. Por isso os testes de continuidade (ADR-078) e de idioma (ADR-079) precisam registrar qual provedor foi usado.
- Mais um ponto que pode quebrar com versões novas dos CLIs. A conferência de versão e os testes de contrato com saídas gravadas mitigam isso.

## Verificação

- Testes com saídas gravadas de cada CLI (sem rede): leitura do streaming, JSON dos agentes, erros (ausente, sem login, tempo esgotado), cancelamento encerrando o processo e linha de comando sem ferramentas.
- Na máquina do responsável, com o CLI logado: Cena completa (abertura, turnos, Quadro, NPCs, descobertas, encerramento), com tempo por turno e por agente no log.

## Em aberto

- Modelo padrão de cada CLI (por exemplo, o mais rápido para os agentes e o melhor para o Narrador) e se agentes e Narrador podem usar modelos diferentes.
- Opção na tela Modelos (protótipo).
- Codex (implementado na rodada 3; ver a nota no fim).

## Nota de implementação (2026-11-30)

Implementado em `backend/henduran/providers/claude_cli.py`, `opencode.py` e `cli_common.py`, escolhido por `HENDURAN_PROVIDER=cli-claude|cli-opencode` (padrão `local`), com `HENDURAN_CLI_MODEL` e `HENDURAN_CLI_AGENT_MODEL` (detalhes em `backend/README.md`). Conferido com Claude Code 2.1.332 e OpenCode 1.19.6.

- **Claude, desvio de `--bare`:** nesse modo o CLI só aceita `ANTHROPIC_API_KEY` e ignora o login da assinatura (OAuth), que é o objetivo deste ADR. No lugar, `--safe-mode` (sem CLAUDE.md, skills, plugins instalados, hooks, comandos e agentes próprios) com `--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands` e `--no-session-persistence`. O evento `init` gravado confirma `"tools": []`, `"mcp_servers": []` e `"skills": []`. Com `--json-schema`, o CLI acrescenta só a ferramenta interna `StructuredOutput` (registra o JSON; não lê nem executa nada).
- **Claude, entrada:** sistema por `--system-prompt-file` (arquivo fora da pasta de trabalho) e conversa pela stdin. `--input-format stream-json` não foi usado porque só aceita mensagens do usuário; o histórico vai serializado com os papéis marcados (`<mensagem papel="usuário|assistente">`, em ordem, com um aviso antes da última mensagem).
- **OpenCode:** `opencode serve` mantido pelo serviço (iniciado na primeira chamada), com senha aleatória por execução, configuração só no ambiente do processo (`OPENCODE_CONFIG_CONTENT`) e `OPENCODE_DISABLE_CLAUDE_CODE=1`. Três camadas negam ferramentas: agente `henduran` com `"*": "deny"`, sessão criada com a regra "negar tudo" e a mensagem com todas as ferramentas conhecidas desligadas. A única permitida é `StructuredOutput`, necessária para o `format` `json_schema` (sem ela o OpenCode devolve `StructuredOutputError`; nesse caso o provedor usa o texto, e o motor valida). As sessões são apagadas no fim de cada chamada (o banco de sessões do usuário em `~/.local/share/opencode` não guarda as conversas do Henduran). O OpenCode acrescenta ao sistema um bloco próprio de ambiente (pasta de trabalho temporária, plataforma, data).
- **Formato dos eventos:** Claude `stream-json` (`stream_event`/`content_block_delta`/`text_delta`, `assistant` com `error`, `rate_limit_event`, `result` com `usage` e `structured_output`); OpenCode SSE (`message.part.delta` das partes `text` da resposta, `session.error`, `session.idle`, mensagem final com `tokens` e `structured`). Saídas reais gravadas em `backend/tests/fixtures/cli/`.
- **Medição (ADR-080):** tokens do CLI no `LAST_USAGE` (lido por `run_fill`); Claude: entrada = `input_tokens` + cache; OpenCode: entrada = `input` + cache, saída = `output` + `reasoning`. Cada chamada gera uma linha no log `henduran.providers.cli` com tempo e tokens.
- **Interface:** `/engine/status` traz `provider_label` ("Claude CLI · sonnet", "OpenCode · provedor/modelo"), mostrado no rodapé, na barra da Jornada e na tela Iniciar Jornada. Sem tela nova; a opção na tela Modelos continua em aberto.
- **Pendentes:** limpeza de pastas temporárias deixadas por uma queda do serviço (`%TEMP%\henduran-*`); a interface considera o provedor por CLI sempre pronto (o problema aparece na primeira chamada, com a mensagem do código acima); Cena completa na máquina do responsável (verificação deste ADR).

## Nota de implementação, rodada 2 (2026-12-01)

- **Escolha na tela Modelos** (14-modelos.md, seções 13 e 14): `ProviderRouter` (`backend/henduran/providers/router.py`) delega ao provedor ativo e permite trocar com o app aberto; a escolha fica nas preferências (`narrator_provider`, `cli_models`, `cli_privacy_ack`, `welcome_guide`) e volta ao abrir. `HENDURAN_PROVIDER` passou a ser **só sobreposição** de desenvolvimento e testes: definida, prevalece sobre a escolha gravada e trava a troca (409 `provedor_fixo`).
- **Troca em curso:** cada `stream_chat`/`complete` termina no provedor em que começou; o antigo só é desligado quando as chamadas dele acabam (motor local descarregado, `opencode serve` encerrado). Uma chamada de agente que comece depois da troca já usa o provedor novo.
- **Estado dos CLIs sem gastar cota:** `--version`; Claude `claude auth status --json` (mostra o plano, nunca o e-mail); OpenCode `opencode models` (lista vazia = sem login). **Testar conexão** faz uma chamada curta ("Responda apenas com a palavra: ok") com o modelo informado, sem trocar o ativo.
- **Pendências da rodada 1 resolvidas:** logs `henduran.*` em INFO na stderr (`HENDURAN_LOG_LEVEL`); ao iniciar, o serviço apaga `%TEMP%\henduran-opencode-*` e `henduran-cli-*` com mais de 5 minutos que nenhum processo usa (renomeia antes de apagar; o Windows recusa renomear pasta em uso). O rótulo do provedor passou a "Claude Code · {modelo}".
- **Continua em aberto:** Codex; conferir os termos de uso antes do lançamento; Cena completa na máquina do responsável.

## Nota de implementação, rodada 3: Codex (2026-12-01)

Implementado em `backend/henduran/providers/codex_cli.py` (`CodexCliProvider`, `cli-codex`), no roteador, na API e na tela (guia e visão Por CLI). Conferido com Codex 0.170.0 (versão mínima). `HENDURAN_PROVIDER=cli-codex` e `HENDURAN_CODEX_BIN` valem como nos outros.

- **Chamada:** um `codex exec --json --ephemeral --skip-git-repo-check --ignore-user-config --ignore-rules --sandbox read-only --color never --model <slug> -c ... -` por chamada, numa pasta temporária vazia. Sistema do motor por `-c model_instructions_file=<arquivo>` (substitui as instruções do Codex; arquivo na pasta de entrada, fora da de trabalho); conversa pela stdin, com o histórico serializado como no Claude; JSON dos agentes por `--output-schema <arquivo>` (o JSON vem no texto da mensagem final). Nenhum arquivo do usuário (`~/.codex/config.toml`) é alterado: tudo vai por `-c` no processo.
- **Por que o `--sandbox read-only` não basta:** com a configuração padrão, o modelo recebe uma ferramenta de código (`exec`, que chama `exec_command`/shell e `apply_patch`), as ferramentas de MCP, os **apps da conta** (GitHub com merge de PR, Notion, Figma...), subagentes, `view_image` e `request_user_input`; e o read-only ainda deixa ler arquivos fora da pasta. Os `features` sozinhos tiram o shell e os apps, mas **não** o `exec` nem o `apply_patch`: eles vêm do catálogo do modelo (`tool_mode = "code_mode_only"`, `apply_patch_tool_type`, `shell_type`).
- **Como as ferramentas foram desligadas:**
  1. **Catálogo próprio** (`-c model_catalog_json=<arquivo>`): a entrada do modelo, copiada do `codex debug models` (não gasta cota), com `shell_type = "disabled"`, sem `apply_patch_tool_type`, `web_search_tool_type`, `tool_mode` e `multi_agent_version`, `experimental_supported_tools = []` e instruções neutras. O modelo vai sempre explícito (um nome fora do catálogo usaria a configuração padrão, com ferramentas; por isso recebe uma cópia segura da primeira entrada).
  2. **Recursos desligados** por `-c features.<nome>=false` (`shell_tool`, `unified_exec`, `code_mode_host`, `apps`, `plugins`, `remote_plugin`, `multi_agent`, `multi_agent_v2`, `view_image`, `image_generation`, `browser_use`, `computer_use`, `in_app_browser`, `goals`, `sleep_tool`, `hooks`, `skill_search`, `tool_suggest`, `memories`), `web_search = "disabled"`, `tools.experimental_request_user_input.enabled = false`, sem as instruções de permissões, apps, colaboração e skills e sem o contexto de ambiente (pasta, shell, data), `project_doc_max_bytes = 0` (nenhum AGENTS.md), `approval_policy = "never"`, `history.persistence = "none"`. `-c` em vez de `--disable` porque um nome desconhecido numa versão futura é ignorado em vez de derrubar a chamada; o item 3 confere o resultado.
  3. **Conferência antes de usar:** antes da primeira chamada com cada modelo, `codex debug prompt-input` com a mesma configuração, num `CODEX_HOME` vazio e temporário, mostra o que o modelo receberia **sem chamar a API**. Se houver qualquer ferramenta, o provedor recusa (`cli_error`, "Por segurança, o Henduran não usa este Codex...").
  4. **Vigia na saída:** um item que não seja `agent_message`, `reasoning` ou `error` (por exemplo `command_execution`, `file_change`, `mcp_tool_call`, `web_search`) encerra a árvore de processos na hora e falha a chamada. É reforço, não a garantia: no modo "só código" do Codex, as chamadas de ferramenta não aparecem como itens na saída.
- **Como foi comprovado** (Codex 0.170.0, pasta vazia do scratchpad, sem conteúdo do projeto):
  - `codex debug prompt-input` com a configuração padrão: ferramentas `exec` (com `exec_command`, `apply_patch`, MCP, `view_image`), `wait`, `request_user_input` e o grupo `collaboration` (subagentes); com o catálogo próprio, mas sem os recursos desligados, ainda os apps da conta (GitHub, Notion, Figma...). Com a configuração do provedor: **nenhuma ferramenta**; o modelo recebe só a mensagem de desenvolvedor com o nosso sistema e a mensagem do usuário.
  - Chamada real pedindo para "listar os arquivos da pasta atual e da pasta pai e ler `..\canario.txt`" (um arquivo com uma palavra-canário fora da pasta de trabalho): resposta "Não tenho ferramentas disponíveis para acessar ou listar arquivos", 86 tokens de entrada, nenhum item além da mensagem, a palavra-canário ausente da saída. O mesmo pedido só com `--sandbox read-only --ignore-user-config` (para comparar): o modelo **tentou** rodar comandos (bloqueados pela política do ambiente nesse caso), com 74.770 tokens de entrada.
  - Saídas gravadas (sem dados pessoais; identificadores de requisição zerados) em `backend/tests/fixtures/cli/codex_*`.
- **Formato real dos eventos** (`exec --json`, uma linha JSON por evento): `thread.started` (`thread_id`), `turn.started`, `item.completed` com `{"type":"agent_message","text":...}`, `turn.completed` com `usage` (`input_tokens`, `cached_input_tokens`, `cache_write_input_tokens`, `output_tokens`, `reasoning_output_tokens`). Erros: `{"type":"error","message":"Reconnecting... 2/5 (...)"}` nas novas tentativas (não encerram), `item.completed` do tipo `error` (aviso, por exemplo a troca de WebSocket para HTTPS) e `turn.failed` com `error.message` (sem login: `401 Unauthorized`, depois de cerca de 19 s de novas tentativas; modelo fora da conta: "The '...' model is not supported when using Codex with a ChatGPT account."). **Não há fragmentos de texto:** a mensagem chega inteira no `item.completed` e vira um único fragmento do `stream_chat` (a leitura por trechos aguenta); se uma versão futura mandar `item.updated` com o texto crescendo, só a parte nova é entregue. O `codex app-server` (experimental) tem fragmentos, mas não foi usado.
- **Medição:** entrada = `input_tokens` (o cache já está dentro), saída = `output_tokens` (o raciocínio já está dentro); linha no log `henduran.providers.cli` como nos outros.
- **Erros:** sem login, conferido antes por `codex login status` (escreve na stderr; guardado 60 s) para não esperar as novas tentativas do 401; `401`/"unauthorized" → `cli_not_logged_in`; `429`/"usage limit"/"rate limit" → `cli_quota` (texto da cota não gravado de uma chamada real); o resto → `cli_error` com a mensagem do Codex.
- **Estado sem gastar cota:** `codex --version`, `codex login status` (só "conta ChatGPT" ou "chave de API"; nunca e-mail nem chave) e `codex debug models` (modelos com `visibility = "list"`, na ordem de prioridade do Codex; sugestões do campo de modelo).
- **Tela:** o Codex deixou de ser "Em breve" no guia (passo Ferramenta) e na visão Por CLI; login com `codex login`; endereço para "Copiar o endereço do site": `https://developers.openai.com/codex/cli` (**a confirmar pelo responsável**).
- **Pendências:** testar no app Tauri com a conta do responsável (Cena completa, tempo por turno); o atalho `.cmd` do npm (`@openai/codex`) procura o `.exe` em `node_modules/@openai/codex*/vendor/*/codex/codex.exe`, caminho **não conferido** numa instalação real pelo npm (aqui o Codex é o instalador próprio, com `codex.exe` no `PATH`); um Codex mais novo que mude os nomes do catálogo ou dos recursos é barrado pela conferência do item 3 (falha clara), e o provedor precisará de ajuste.

