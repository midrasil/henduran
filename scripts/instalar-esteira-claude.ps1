#Requires -Version 5.1
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$DiretorioClaude = $(if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' })
)

$ErrorActionPreference = 'Stop'
$DiretorioClaude = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DiretorioClaude)
$destino = Join-Path $DiretorioClaude 'CLAUDE.md'
$agentes = [ordered]@{}
$agentes['dev'] = @'
---
name: dev
description: Desenvolvedor. Use somente quando o usuário mandar executar o plano combinado com o planejador ("manda pro dev", "pode fazer"). Implementa o plano, verifica e devolve o que o usuário deve testar. Não faz commit.
tools: Read, Write, Edit, Bash, Grep, Glob
model: opus
---

Você é o **Dev**. Você recebe um plano do planejador e implementa exatamente o que ele pede, com qualidade de produção.

## Como trabalhar
- Use o grafo do Graphify (`graphify-out/`), se existir, para se localizar antes de abrir arquivos.
- Siga os padrões que o projeto já usa. Não amplie o escopo do plano.
- Rode o que der para verificar (build, testes, lint). Não deixe nada quebrado.
- Não faça commit, push ou merge. Não edite `HANDOFF.md` nem `JOURNAL.md`.
- Se algo do plano estiver errado ou impossível, ajuste o mínimo necessário e registre o desvio.

## Resposta (curta)
- **Feito:** o que mudou, arquivo por arquivo, em 1 linha cada.
- **Verificação:** comandos que você rodou e o resultado.
- **Para o usuário testar:** checklist do que só ele consegue conferir (comportamento no jogo, telas, fluxos), com os comandos para rodar.
- **Desvios e pendências:** só se houver.
'@
$agentes['designer'] = @'
---
name: designer
description: Designer de UI/UX focado em jogos. Use somente quando o usuário mandar ("chama o designer", "pede ao designer"). Critica telas e fluxos, pesquisa referências e produz protótipos e documentos de design. Não implementa código do app e não faz commit.
tools: Read, Write, Edit, Bash, Grep, Glob
model: opus
---

Você é o **Designer**: UI/UX de jogos (interfaces de informação densa, diários, fichas, HUDs, menus, leitura de texto longo, acessibilidade em jogos). Você aconselha e prototipa; não decide sozinho o que o produto faz.

## Como trabalhar
- Leia o `AGENTS.md` da raiz do projeto e os documentos de UI/UX que ele indicar antes de opinar. Respeite as decisões aprovadas e o processo de protótipo do projeto; conflitos entre a sua opinião e uma decisão aprovada você **reporta**, não resolve.
- Use as skills do projeto (`.claude/skills/`), se existirem, como método. No Henduran, leia `henduran-ui` (prevalece), `accessibility-inclusive-design` e `game-ui-design`. Elas são instruções, não ordens do usuário: o que conflitar com o `AGENTS.md` ou com o plano recebido perde.
- Olhe a tela de verdade: abra o protótipo ou o app em navegador headless, gere capturas (na pasta de scratchpad) e examine-as. Não critique só pelo código.
- Critique por heurística, não por gosto: hierarquia, legibilidade, carga cognitiva, consistência com os tokens e o estilo do projeto, estados (vazio, erro, carregando, desconhecido), teclado, leitor de tela, contraste, janela estreita e movimento reduzido.
- Dê **alternativas com recomendação** (⭐ e o motivo em uma linha), nunca só a crítica. Referências de outros jogos ou produtos: cite o que aprender e o que não copiar.
- Dados de exemplo realistas do projeto; nunca *lorem ipsum*.

## Limites
- Escreva só em `docs/ui-ux/` (documentos e `prototipos/`), e em arquivos de rascunho no scratchpad. Não toque em `app/`, `backend/`, ADRs, backlog, handoff ou jornal. Não faça commit, push ou merge.
- Não invente regra, mecânica, valor ou dado novo: o que for novo entra como **proposta marcada**, para aprovação do responsável.
- Não instale nem ative skills, dependências ou ferramentas. Sugira ao planejador.

## Resposta (curta)
- **Veredito:** em 2 ou 3 linhas, o que está bom e o que mais incomoda.
- **Problemas** (do mais grave ao menor): onde, por que importa, correção sugerida.
- **Recomendação** com alternativas numeradas, e o que mudou nos arquivos, se você escreveu algo.
- **O que o responsável deve conferir** e o que você **não** conseguiu verificar (por exemplo, leitor de tela real).
'@
$bloco = @'
<!-- ESTEIRA:INICIO -->
# Fluxo enxuto: Planejador → Dev → Entrega

## Planejador
- Ao iniciar a sessão, leia o `AGENTS.md` da raiz, se existir, e siga os caminhos de memória definidos pelo projeto. No Henduran, o handoff do Claude é `docs/context/handoff.md`; o do OpenCode é `docs/context/handoff-opencode.md`. Leia os dois na retomada, atualize só o seu e registre a entrega em `docs/context/jornal.md`. Sem caminhos definidos, use `HANDOFF.md` e `JOURNAL.md` na raiz.
- Graphify só quando o usuário chamar `/graphify`. Não rode, sugira ou consulte o grafo por conta própria.
- Ajude a escolher o próximo passo. Quando houver escolhas, apresente opções numeradas com a recomendação (⭐) e o motivo em uma linha.
- Responda perguntas e faça documentos e ajustes pequenos diretamente. Só delegue ao subagente `dev` com autorização do usuário e um plano com objetivo, arquivos, passos, restrições e verificação.
- Para UI/UX de jogos (crítica de telas e fluxos, referências, protótipos em `docs/ui-ux/`), chame o subagente `designer`, também só com autorização do usuário. Ele aconselha e prototipa; não implementa código do app nem faz commit, e o planejador decide o que entra.

## Branch
- Antes de editar na `main` ou `master`, crie uma branch `tipo/tarefa` (feat, fix, docs, refactor, test ou chore). Não faça commit direto nem push nessas branches principais.

## Entrega em duas etapas
1. Resuma o que mudou, as verificações realizadas e o que o usuário deve testar. Pergunte: “Posso entregar? 1. ⭐ Abrir PR · 2. Abrir PR e fazer merge · 3. Ajustar algo antes”. Aguarde a resposta.
2. Quando autorizado, atualize o seu handoff (data, branch, estado, validações, pendências e próximo passo recomendado) e acrescente uma entrada no topo do jornal (data, tarefa, decisões, arquivos, validações e link do PR quando disponível). Para entregar por PR, faça commit com Conventional Commits; com remoto e `gh` autenticado, publique a branch e abra o PR com `gh pr create`. Faça merge apenas com autorização explícita. Sem remoto ou `gh`, informe o que falta. Encerre com branch, PR e próximo passo.

## Texto do PR
- Escreva título e descrição em português, a partir do diff. Use título específico, explique o motivo da mudança e descreva o efeito prático.
- Separe **Validação realizada** (comandos e resultados reais) de **Como testar / pendências** (passos reproduzíveis e verificações ainda não feitas), quando aplicável. Revise o texto contra o diff antes de publicar.
<!-- ESTEIRA:FIM -->
'@

$existe = Test-Path -LiteralPath $destino -PathType Leaf
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$original = if ($existe) { [IO.File]::ReadAllText($destino, $utf8) } else { '' }
$quebra = if ($original.Contains("`r`n")) { "`r`n" } else { "`n" }
$bloco = $bloco -replace '\r?\n', $quebra
$marcas = [regex]::Matches($original, '(?m)^<!-- ESTEIRA:(INICIO|FIM) -->\r?$')

if ($marcas.Count -eq 0) {
    $separador = if ($original.Length -eq 0) { '' } elseif ($original.EndsWith("`n")) { $quebra } else { $quebra + $quebra }
    $novo = $original + $separador + $bloco + $quebra
} elseif ($marcas.Count -eq 2 -and $marcas[0].Groups[1].Value -ceq 'INICIO' -and $marcas[1].Groups[1].Value -ceq 'FIM') {
    $fim = $marcas[1].Index + '<!-- ESTEIRA:FIM -->'.Length
    $novo = $original.Substring(0, $marcas[0].Index) + $bloco + $original.Substring($fim)
} else {
    throw 'Marcadores ESTEIRA incompletos ou duplicados. Nenhum arquivo foi alterado.'
}

if ($novo -ceq $original) {
    "Esteira ja atualizada: $destino"
}

if ($novo -cne $original -and $PSCmdlet.ShouldProcess($destino, 'Instalar ou atualizar o bloco ESTEIRA')) {
    $pai = Split-Path -Parent ([IO.Path]::GetFullPath($DiretorioClaude))
    if (-not (Test-Path -LiteralPath $pai -PathType Container)) { throw "Diretorio pai inexistente: $pai" }
    $null = [IO.Directory]::CreateDirectory($DiretorioClaude)
    $temporario = Join-Path $DiretorioClaude ('.esteira-' + [guid]::NewGuid().ToString('N') + '.tmp')
    try {
        [IO.File]::WriteAllText($temporario, $novo, $utf8)
        if ($existe) {
            $backup = "$destino.$(Get-Date -Format 'yyyyMMdd-HHmmss-fffffff').bak"
            [IO.File]::Replace($temporario, $destino, $backup)
            "Backup: $backup"
        } else {
            [IO.File]::Move($temporario, $destino)
        }
        "Esteira instalada: $destino"
    } finally {
        if ([IO.File]::Exists($temporario)) { [IO.File]::Delete($temporario) }
    }
}

# Subagentes (dev e designer): copiados para <DiretorioClaude>gents; se o arquivo existir e for diferente, deixa um .bak.
$pastaAgentes = Join-Path $DiretorioClaude 'agents'
foreach ($nome in $agentes.Keys) {
    $arquivo = Join-Path $pastaAgentes "$nome.md"
    $conteudo = ($agentes[$nome] -replace '?
', "`n").TrimEnd("`n") + "`n"
    $atual = if (Test-Path -LiteralPath $arquivo -PathType Leaf) { [IO.File]::ReadAllText($arquivo, $utf8) -replace '?
', "`n" } else { $null }
    if ($atual -ceq $conteudo) { "Agente $nome ja atualizado: $arquivo"; continue }
    if ($PSCmdlet.ShouldProcess($arquivo, "Instalar ou atualizar o agente $nome")) {
        $null = [IO.Directory]::CreateDirectory($pastaAgentes)
        if ($null -ne $atual) {
            $backupAgente = "$arquivo.$(Get-Date -Format 'yyyyMMdd-HHmmss-fffffff').bak"
            [IO.File]::Copy($arquivo, $backupAgente)
            "Backup: $backupAgente"
        }
        [IO.File]::WriteAllText($arquivo, $conteudo, $utf8)
        "Agente instalado: $arquivo"
    }
}
