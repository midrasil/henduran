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
- Codex.

## Nota de implementação (2026-11-30)

Implementado em `backend/henduran/providers/claude_cli.py`, `opencode.py` e `cli_common.py`, escolhido por `HENDURAN_PROVIDER=cli-claude|cli-opencode` (padrão `local`), com `HENDURAN_CLI_MODEL` e `HENDURAN_CLI_AGENT_MODEL` (detalhes em `backend/README.md`). Conferido com Claude Code 2.1.332 e OpenCode 1.19.6.

- **Claude, desvio de `--bare`:** nesse modo o CLI só aceita `ANTHROPIC_API_KEY` e ignora o login da assinatura (OAuth), que é o objetivo deste ADR. No lugar, `--safe-mode` (sem CLAUDE.md, skills, plugins instalados, hooks, comandos e agentes próprios) com `--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands` e `--no-session-persistence`. O evento `init` gravado confirma `"tools": []`, `"mcp_servers": []` e `"skills": []`. Com `--json-schema`, o CLI acrescenta só a ferramenta interna `StructuredOutput` (registra o JSON; não lê nem executa nada).
- **Claude, entrada:** sistema por `--system-prompt-file` (arquivo fora da pasta de trabalho) e conversa pela stdin. `--input-format stream-json` não foi usado porque só aceita mensagens do usuário; o histórico vai serializado com os papéis marcados (`<mensagem papel="usuário|assistente">`, em ordem, com um aviso antes da última mensagem).
- **OpenCode:** `opencode serve` mantido pelo serviço (iniciado na primeira chamada), com senha aleatória por execução, configuração só no ambiente do processo (`OPENCODE_CONFIG_CONTENT`) e `OPENCODE_DISABLE_CLAUDE_CODE=1`. Três camadas negam ferramentas: agente `henduran` com `"*": "deny"`, sessão criada com a regra "negar tudo" e a mensagem com todas as ferramentas conhecidas desligadas. A única permitida é `StructuredOutput`, necessária para o `format` `json_schema` (sem ela o OpenCode devolve `StructuredOutputError`; nesse caso o provedor usa o texto, e o motor valida). As sessões são apagadas no fim de cada chamada (o banco de sessões do usuário em `~/.local/share/opencode` não guarda as conversas do Henduran). O OpenCode acrescenta ao sistema um bloco próprio de ambiente (pasta de trabalho temporária, plataforma, data).
- **Formato dos eventos:** Claude `stream-json` (`stream_event`/`content_block_delta`/`text_delta`, `assistant` com `error`, `rate_limit_event`, `result` com `usage` e `structured_output`); OpenCode SSE (`message.part.delta` das partes `text` da resposta, `session.error`, `session.idle`, mensagem final com `tokens` e `structured`). Saídas reais gravadas em `backend/tests/fixtures/cli/`.
- **Medição (ADR-080):** tokens do CLI no `LAST_USAGE` (lido por `run_fill`); Claude: entrada = `input_tokens` + cache; OpenCode: entrada = `input` + cache, saída = `output` + `reasoning`. Cada chamada gera uma linha no log `henduran.providers.cli` com tempo e tokens.
- **Interface:** `/engine/status` traz `provider_label` ("Claude CLI · sonnet", "OpenCode · provedor/modelo"), mostrado no rodapé, na barra da Jornada e na tela Iniciar Jornada. Sem tela nova; a opção na tela Modelos continua em aberto.
- **Pendentes:** limpeza de pastas temporárias deixadas por uma queda do serviço (`%TEMP%\henduran-*`); a interface considera o provedor por CLI sempre pronto (o problema aparece na primeira chamada, com a mensagem do código acima); Cena completa na máquina do responsável (verificação deste ADR).
