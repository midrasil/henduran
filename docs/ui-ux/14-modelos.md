# 14 — Tela Modelos (modelos de IA e Skills)

**Data:** 2026-11-24
**Estado:** **protótipo aprovado pelo responsável em 2026-11-24** (versão 5). **Rodada 1 implementada em 2026-11-24** (cabeçalho de estado, abas Modelos, Procurar neste PC e Downloads, sem a aba Skills; `app/src/components/ModelsView.tsx` e `app/src/components/models/`). **Rodada 2 implementada em 2026-11-29** (aba Skills e seletor nativo de pasta; `app/src/components/models/SkillsPane.tsx`, `SkillImportDialog.tsx` e `backend/henduran/ai/skills.py`), com diferenças e valores provisórios na seção 10.
**Rodada 3 implementada em 2026-11-29:** layout alinhado à tela de Mundos (seção 11, protótipo aprovado), com as diferenças na seção 12.
**Protótipo de referência:** [`prototipos/modelos.html`](prototipos/modelos.html) (botão **Protótipo**: estado do motor e do modelo, aba, filtro, busca online, procura no PC, diálogos e Skills). Processo em [`10-prototipagem.md`](10-prototipagem.md).
**Substitui:** a organização atual da tela Modelos (uma página longa) e a nota do backlog "levar a aba Modelos ao nível do Caliope".
**Relacionados:** ADR-070 a 072 (motor local, `NarratorProvider`, HTTP), `05-narrador-ia.md` (seção 5, Skills), ADR-078 (memória e contexto do Narrador), `auditoria-caliope.md` (skills e `modelhub`), `ESCOPO-MVP.md` (item 11).

> Referência de origem: a descrição do backlog (abas, notas de qualidade, ocultar modelos, ajustes de contexto e de GPU) e o Caliope. A tela do Caliope não estava disponível durante o desenho; se a referência visual do responsável divergir, ajustar.

## 1. Onde a tela aparece

Menu inicial (indicador do rodapé), tela da Jornada (menu ⚙ e indicador da barra) e, na criação de Jornada, num **diálogo** aberto pelo botão **Configurar modelo** da tela Iniciar Jornada. O mesmo conteúdo serve aos três.

## 2. Regiões

- **Cabeçalho com o estado** (sem título nem texto explicativo), em três quadros lado a lado:
  - **Este PC**: placa, memória de vídeo, RAM, CPU e sistema.
  - **Motor de IA**: estado (pronto, parado, carregando, baixando, com erro), variante (Vulkan ou CPU) e versão, com **Baixar o motor** (não instalado), **Parar o motor**, **Ver o log** e **Tentar de novo** (erro).
  - **Narrador**: o modelo carregado (nome, quantização, tamanho) com **Descarregar**; ou o modelo **selecionado** com **Carregar**; ou "Nenhum modelo".
- **Cartão de pergaminho com quatro abas**: **Modelos**, **Skills**, **Procurar neste PC** e **Downloads** (selo com o número de downloads ativos; em Skills, o número de skills ativas).

## 3. Aba Modelos (Meus modelos + Buscar)

- **Um campo de busca** que filtra os seus modelos enquanto você digita (ignora acentos, hífens e caixa) e alimenta o botão **Buscar online** (Hugging Face; só repositórios públicos com arquivos .gguf, ordenados por downloads). Chips de **sugestões de busca**.
- **Filtros em tags**: **Todos**, **Meus modelos** e **Para baixar**, cada um com contador.
  - **Meus modelos**: cartões com nome, quantização com **nota de qualidade** (Q2_K a Q8_0), tamanho, **cabe na placa / roda na CPU, lento / pesado demais**, etiquetas **Carregado** e **Selecionado**, **Pasta extra**. Ações: **Carregar…**, **Descarregar**, **Ocultar** e **Apagar do disco**. Modelos de pastas extras mostram "O Henduran não apaga modelos de pastas extras". Os ocultos ficam numa seção recolhida.
  - **Para baixar**: resultados da busca (ou, antes de buscar, as **sugestões para este PC**), cada um com etiquetas, licença, downloads, curtidas, **Não baixado** ou **Você tem: <quantização>** e aviso de **sem licença informada**. **Ver arquivos** abre o repositório com cada quantização: tamanho, se cabe, nota de qualidade, **Recomendado** (Q4_K_M), **Baixar** com confirmação (SHA-256 quando publicado, licença e espaço livre).
- **Sugestões para este PC**: baseadas na placa e na memória, vindas das listas do Caliope; **só sugestões**, nada é escolhido nem baixado sozinho, e cada uma mostra a licença.
- **Carregar…** abre um diálogo com **tamanho do contexto** (4.096 a 32.768 tokens), **camadas na placa de vídeo** (automático ou controle deslizante) e a **memória de vídeo estimada**.
- **Tela inicial sem modelo** ("Vamos dar uma voz ao Narrador"): dois passos (motor de IA e um modelo), com as sugestões, **Buscar modelos** e **Já tenho modelos neste PC**. Redesenho com o caminho por CLI proposto na **seção 14** (aguarda aprovação).

## 4. Aba Skills

Skills são pastas com `SKILL.md`: **instruções de texto** para o Narrador (estilo, interpretação, geração de acontecimentos); **scripts e arquivos executáveis nunca são executados** (`05-narrador-ia.md`, seção 5; `auditoria-caliope.md`).

- **Lista**: o acervo do sistema (vindo do Caliope; 520 skills, decisão de 2026-11-22 de que todas entram) e as **importadas**. Cartão com nome, descrição, origem (**Do sistema · Caliope** ou **Importada**), licença (aviso de **sem licença informada**), etiqueta **+18** e as ações **Ativar/Desativar**, **Ver detalhes** e **Remover** (só as importadas).
- **Filtros**: Todas, Ativas, Do sistema e Importadas (com contadores), busca por nome ou assunto e a caixa **Ocultar conteúdo adulto (+18)**.
- **Limite de 3**: cada **Cena** usa até **3 skills ativas** ao mesmo tempo (ADR-078, item 7). Nesta tela, Ativar/Desativar define a **disponibilidade**; o aviso aparece ao passar de 3. A escolha **por Cena**, com modo **automático** (o app e o modelo escolhem entre as skills do acervo local) e **manual**, será desenhada na tela da Jornada (aba Estado da Cena).
- **Detalhes**: licença, origem e versão, descrição, o **SKILL.md** e a lista de arquivos, com os scripts marcados como "ignorado: nunca é executado".
- **Adicionar skill** (menu): **Importar do skills.sh ou do GitHub…** e **Importar de uma pasta…**.
  - skills.sh/GitHub: o jogador cola **o comando do skills.sh** (por exemplo `npx skills add https://github.com/dono/repo --skill nome`), o link ou `dono/repositório`; **o Henduran não executa o `npx`**: ele lê o texto colado, extrai o repositório e a skill e **baixa por conta própria**, do GitHub, só os arquivos de texto (procurando no raiz do repositório e em `skills/`; o dev confere o README oficial do `vercel-labs/skills`); o app lista as skills encontradas; o jogador vê o **conteúdo**, a licença e os arquivos ignorados, marca "Li o conteúdo e confio nesta fonte" e importa. A skill **entra desativada**. Há um botão para abrir o skills.sh no navegador.
  - Pasta: escolha pelo diálogo do Windows e a mesma conferência.
- **O skills.sh** é um diretório e ranking de skills hospedadas em repositórios do GitHub, instaladas pelo comando `npx skills add dono/repositório`; **não foi encontrada uma API pública**. A implementação baixa de repositórios públicos do GitHub (só arquivos de texto da pasta da skill) em vez de depender do site.

## 5. Aba Procurar neste PC

- **Pastas de modelos**: a pasta do Henduran e as pastas extras; **Adicionar pasta…** (diálogo do Windows) e **Remover pasta** (nada é apagado; o app só lê as extras).
- **Procurar neste PC**: varre as pastas comuns (Downloads, LM Studio, Documentos) atrás de `.gguf`; cada achado mostra caminho, quantização e tamanho, com **Usar a pasta deste modelo**. Nada é copiado nem movido.

## 6. Aba Downloads

Lista com progresso, velocidade, estado (na fila, baixando, conferindo o SHA-256, concluído, interrompido, erro, cancelado) e **SHA-256 conferido** ou "sem SHA-256 publicado". Ações: **Cancelar**, **Retomar**, **Remover da lista**, **Limpar concluídos**, **Ver em Meus modelos**.

## 7. Diferenças em relação à tela atual

- Uma página longa vira cabeçalho de estado mais quatro abas; Meus modelos e Buscar viram uma aba com filtros.
- **Novo:** notas de qualidade por quantização, ocultar modelos, estimativa de memória de vídeo, ajustes de contexto e de camadas da GPU, sugestões por hardware, aba Skills com importação.
- **Mantido:** motor local (ADR-070), downloads retomáveis com SHA-256, pastas extras que o app nunca apaga.

## 8. Pendências para a implementação

- **Backend**: ocultar modelo, ajustes de contexto e de camadas por modelo, estimativa de memória, busca em pastas, exclusão e listagem de skills (gerenciador `skills.py` do Caliope: importar o gerenciador, não o acervo), importação a partir do GitHub (sem executar nada, só texto, com tamanho máximo e verificação), registro de licenças e atribuições.
- **Decidido em 2026-11-24**: filtro +18 **sem padrão** (todas visíveis, com a etiqueta); **todas as skills do acervo entram**, com o aviso de licença; importação por comando, link ou `dono/repositório` **sem `npx`** e com leitura de texto pelo app; skills **por Cena**, modo padrão automático, troca de no máximo uma skill a cada 6 turnos ou quando o Quadro mudar no essencial, e fixar skill entre Cenas (ADR-078, item 7); idioma interno em inglês (ADR-079). Muitas skills do skills.sh são para programar: a importação avisa "pode não servir para narração".
- **Decisões abertas**: **licenças para o lançamento** (apenas 81 de 520 declaram licença; a origem do restante é pergunta para o autor do Caliope; é pendência de lançamento, não bloqueia o desenvolvimento); conferência de segurança das skills importadas (o texto é instrução para o modelo e pode induzir comportamento).
- **Visual** a verificar: leitor de tela (abas, filtros, diálogos), DPI de 125% a 200% e reflow a 320 px.
- **Dependência**: a lista de sugestões por hardware usa as listas do Caliope, só como sugestão (decisão de 2026-11-22).

## 9. Estado da implementação (rodada 1, 2026-11-24)

- **Feito:** os três quadros do cabeçalho, as abas Modelos, Procurar neste PC e Downloads; busca, filtros, notas de qualidade, ocultar, apagar, Carregar… com contexto, camadas e estimativa de memória; downloads com SHA-256; varredura do PC (só leitura); sugestões por hardware.
- **Diferenças do protótipo:** as sugestões abrem **"Buscar este modelo"** (a lista do Caliope traz termos de busca, não repositórios) e **não informam licença**; **Adicionar pasta…** pede para colar o caminho (o seletor nativo exige `tauri-plugin-dialog` e a permissão `dialog:allow-open`, decisão de segurança); o contexto inicial é 4.096; os botões dos cartões usam o estilo escuro padrão.
- **Conflito entre fontes (a decidir):** esta spec manda usar a lista do Caliope nas sugestões, e `auditoria-caliope.md` (seções 3 e 5) diz que ela deve ser refeita para o Henduran (modelos de roleplay em inglês).
- **Não verificado:** app Tauri real, motor e `.gguf` reais (inclusive o `-ngl` numérico no `llama-server`), qualidade da estimativa de memória, busca real no Hugging Face, varredura real das pastas, leitor de tela e DPI de 125% a 200%.

## 10. Estado da implementação (rodada 2, 2026-11-29)

- **Feito:** aba **Skills** com o acervo do sistema (520 skills do Caliope copiadas sem alteração para `backend/henduran/data/skills/caliope`, ~13,9 MiB no pacote, origem em `ORIGEM.md`) e as importadas (`%LOCALAPPDATA%\Henduran\skills`); cartões com nome, descrição, origem, licença ou **Sem licença informada**, **+18**, **Ativar/Desativar**, **Ver detalhes** e **Remover** (só importadas, com confirmação); filtros Todas, Ativas, Do sistema e Importadas com contadores; busca por nome ou assunto (cada palavra); **Ocultar conteúdo adulto (+18)** desmarcada; aviso ao passar de 3 ativas; selo com as ativas na aba; diálogo de detalhes (licença, origem e versão, SKILL.md, arquivos com "ignorado: nunca é executado"); menu **Adicionar skill** com a importação do skills.sh/GitHub (comando colado, link ou `dono/repositório`, sem `npx`) e de uma pasta, com prévia, "Li o conteúdo e confio nesta fonte" e a skill entrando desativada. **Seletor nativo de pasta** (`tauri-plugin-dialog` 2.8.4, só `dialog:allow-open`) em **Adicionar pasta…** e em **Importar de uma pasta…**; fora do Tauri continua o campo de colar.
- **Diferenças do protótipo:**
  - Ativar a 4ª skill **é permitido** e mostra o aviso (o protótipo bloqueava com "Desative uma antes"): aqui Ativar é só disponibilidade e a seção 4 fala em "aviso ao passar de 3".
  - **Detalhes** abrem num diálogo (o protótipo trocava a lista pela página da skill).
  - **Abrir o skills.sh no navegador** virou **Copiar o endereço do skills.sh**: abrir o navegador exigiria outra permissão do Tauri (`opener`/`shell`), fora do aprovado.
  - **Remover** pede confirmação; a lista mostra 60 cartões por vez (**Mostrar mais**), para não montar 520 de uma vez.
  - Com uma só skill encontrada, a prévia vai direto para **Conferir antes de importar**.
- **Valores provisórios (a aprovar):** `SKILL.md` até 64 KB; outros arquivos de texto até 256 KB; até 100 arquivos e 1 MB por skill; prévia com até 30 skills e 2 MB de `SKILL.md`; respostas da API do GitHub até 8 MB; 20 s por pedido; extensões aceitas como texto (`.md`, `.markdown`, `.txt`, `.json`, `.yaml`, `.yml`, `.csv`, `.tsv`, `LICENSE`, `README`…); a etiqueta **+18** por metadados (`nsfw`, `adult`, `rating`) ou palavras do nome, da descrição e das etiquetas (33 das 520 do acervo).
- **Fora desta rodada:** escolha de skills por Cena (automático/manual, troca a cada 6 turnos) e o uso das skills no prompt do Narrador.
- **Não verificado:** app Tauri real (o seletor de pasta só foi compilado com `cargo check`), GitHub real (testes com GitHub simulado), leitor de tela e DPI de 125% a 200%.

## 11. Proposta de alinhamento à tela de Mundos (2026-11-29, em revisão)

**Estado:** protótipo [`prototipos/modelos.html`](prototipos/modelos.html) **aprovado pelo responsável** (quarta versão) e **implementado na rodada 3** (seção 12). As seções 3 a 6 descrevem a organização anterior; esta seção descreve o **layout atual**, que as substitui, seguindo a linguagem de Mundos (`13-mundos.md`): lista à esquerda, cartão de pergaminho à direita.

- **Cabeçalho numa faixa só:** selo e título **Modelos** à esquerda e, à direita, o estado em **três pílulas de uma linha** (Este PC: placa, memória de vídeo e RAM; Motor de IA: LED, estado, variante e versão, com Parar, Baixar o motor, Ver o log ou Tentar de novo; Narrador: modelo, quantização e Descarregar ou Carregar). CPU e sistema ficam na dica da pílula do PC.
- **Duas abas**, em faixa escura e baixa: **Modelos** e **Skills**. Downloads e Procurar neste PC deixam de ser abas.
- **Botões da área de busca são só ícone** (lupa dentro do campo, funil, globo, +), sem texto; o nome aparece na dica e no rótulo de acessibilidade. Campo, filtro e botão de ação ficam **na mesma linha**.
- **Modelos, coluna da esquerda (340 px): tudo o que ainda não foi baixado, sem categorias.**
  - **Busca:** campo com **lupa** à esquerda e **X** para limpar; filtra a lista enquanto se digita. O botão **Buscar online** (só o ícone de globo, com dica ao passar o mouse) procura no Hugging Face (só repositórios públicos com .gguf); depois de buscar, a lista passa a mostrar os resultados.
  - **Filtro:** um único botão **só com o ícone de funil** (selo com o número de filtros ativos e dica "Filtros") que abre um menu: **Capacidade deste PC** (qualquer modelo, **esconder os pesados demais para este PC** ou **só os que cabem na placa de vídeo**; o "cabe" é calculado do tamanho contra a memória de vídeo e a RAM; resultados de busca online não têm tamanho e não são filtrados por isso) e, só quando há algum modelo oculto, **Mostrar modelos ocultos (n)** (afeta Downloads); **Limpar filtros**.
  - **Lista única, sem cabeçalhos de grupo nem "instalados":** só **sugestões para este PC** ou **resultados da busca**, sem o que já foi baixado. Cada linha mostra nome, quantização, tamanho e se cabe. Clicar abre um **diálogo com os arquivos (quantizações)** do repositório: tamanho, se cabe, nota de qualidade, Recomendado, Baixar com confirmação (SHA-256, licença e espaço livre). Uma linha de rodapé diz de onde vem a lista ("Nada é baixado sozinho").
- **Modelos, cartão da direita: Downloads, sem abas.** É a lista de tudo o que **está sendo baixado ou já foi baixado**, e é daqui que se carrega:
  - no topo, o que está **baixando, interrompido ou com erro** (progresso, velocidade, Cancelar, Retomar, Remover da lista);
  - abaixo, os **modelos baixados** (inclusive os usados de outras pastas), cada um com quantização, tamanho, se cabe na placa, nota de qualidade, caminho (quando não está na pasta do Henduran) e as ações **Carregar… / Descarregar, Ocultar e Apagar do disco**.
  - **Cards de filtro** no cabeçalho do cartão, à esquerda do botão Carregar do computador: **Todos**, **Baixando** (em andamento, interrompidos e com erro) e **Baixados** (modelos prontos para carregar), cada um com contador.
  - **Carregar do computador** (botão no cabeçalho do cartão): abre um diálogo que **procura arquivos .gguf neste computador** (pastas comuns e as pastas adicionadas) e lista os achados com o caminho; **Adicionar** põe o modelo em Downloads **como se fosse baixado**, usado **de onde está** (nada é copiado nem movido), e ele passa a ter o botão Carregar… e mostra o caminho. No mesmo diálogo ficam as **Pastas lidas** (Adicionar pasta… com o seletor do Windows, Remover pasta) e **Procurar de novo**. Substitui a aba Procurar neste PC.
  - **Ocultos:** modelo que o jogador escondeu (Ocultar) sem apagar o arquivo, útil para modelos pesados demais ou de pastas extras, que o app nunca apaga. A opção **Mostrar ocultos** do menu Filtrar os mostra esmaecidos.
- **Skills, no mesmo padrão:**
  - **Esquerda (340 px):** o **acervo do sistema que ainda não está ativo**, sem categorias: busca com lupa e X, botão de **funil** (**Ocultar conteúdo adulto (+18)** e **Esconder as sem licença informada**, com selo e **Limpar filtros**) e botão **+** com o ícone apenas (dica "Adicionar skill"; importar do skills.sh/GitHub ou de uma pasta). Uma linha por skill, com marcas **+18** e **!** (sem licença). Clicar abre um **diálogo** com etiquetas (origem, licença, +18), descrição, **SKILL.md**, arquivos (scripts marcados "ignorado: nunca é executado") e **Ativar**, **Remover** (só importadas) e Fechar.
  - **Direita:** cartão **Skills ativas e importadas**, com "N de 3 ativas · até 3 por Cena · scripts nunca são executados". Cada skill traz nome, etiquetas, descrição e **Ativar/Desativar**, **Ver detalhes** e **Remover** (só importadas). Ativar uma skill do acervo a leva para este cartão; as importadas entram aqui **desativadas**.
- **Diálogo estreito:** abaixo de cerca de 880 px de largura do conteúdo (por exemplo, no diálogo **Configurar modelo** da criação de Jornada), lista e cartão **empilham**, cada um com rolagem própria. O botão **Protótipo** tem o controle **Largura** para ver os dois casos.
- **Correção:** o limite de skills é **por Cena** (ADR-078, item 7); o texto do protótipo dizia "por Jornada".
- **A confirmar:** (1) se a faixa de abas escura agrada; (2) se o estado deve ficar sempre visível na faixa; (3) se o nome **Downloads** serve para a biblioteca inteira, já que ela também lista modelos que não foram baixados pelo app; (4) se o diálogo de arquivos (Modelos) e o de detalhes (Skills) devem ser diálogos ou um painel que ocupa o cartão da direita.

## 12. Estado da implementação (rodada 3, 2026-11-29)

- **Feito:** a seção 11 no app, sem mudar o serviço nem a API. Faixa do cabeçalho com selo, título e as três pílulas (`StatusHeader.tsx`); abas **Modelos** e **Skills**; na aba Modelos, a lista da esquerda (`ModelsPane.tsx`, com `ListTools.tsx`: busca com lupa e X, funil, globo), o cartão **Downloads** (`LibraryCard.tsx`, no lugar de `DownloadsPane.tsx`), o diálogo de arquivos (`RepoDialog.tsx`) e o diálogo **Carregar do computador** (`PcDialog.tsx`, no lugar de `PcPane.tsx`); na aba Skills, o acervo inativo à esquerda e **Skills ativas e importadas** à direita (`SkillsPane.tsx`). Ícones novos de lupa e funil em `app/src/ui/icons.tsx`.
- **Diferenças do protótipo:**
  - **Sugestões continuam sendo termos de busca** (conflito da seção 9): clicar numa sugestão **executa a busca** por ela; os repositórios aparecem como resultados, e é o resultado que abre o diálogo de arquivos. As sugestões não têm tamanho nem licença; cada linha mostra a quantização e "Cabe na placa" ou "Roda na CPU, lento" (campo `gpu` da lista). A tela inicial sem modelo continua com os cartões de sugestão.
  - **Filtro de capacidade** sem fórmula nova: "Só os que cabem na placa de vídeo" usa o campo `gpu` da sugestão; "Esconder os pesados demais" não esconde nenhuma sugestão, porque a lista só sugere o que cabe neste PC; resultados da busca online não são filtrados (não têm tamanho).
  - **"Sem os já baixados":** some da esquerda a sugestão cujo termo de busca aparece no nome de um modelo seu. Os **resultados da busca** continuam aparecendo, com a marca **Você tem: <quantização>**, porque um repositório tem várias quantizações e o jogador pode querer outra.
  - O **X** da busca também sai dos resultados e volta às sugestões; os chips "Sugestões de busca" saíram (não estão no protótipo).
  - **Carregar do computador → Adicionar** passa a ler a **pasta** do modelo (o comportamento de "Usar a pasta deste modelo"): os outros `.gguf` da mesma pasta também aparecem em Downloads. O diálogo procura sozinho ao abrir. Fora do Tauri, Adicionar pasta… continua pedindo o caminho colado.
  - **Downloads:** downloads **cancelados** contam em Baixando (têm Retomar e Remover da lista). Um download concluído não aparece como cartão próprio: a conferência do SHA-256 vai para o cartão do modelo; se o modelo não estiver na lista, o concluído aparece com Remover da lista. **Limpar concluídos** saiu.
  - **Limpar filtros** fecha o menu e devolve o foco ao funil.
  - **Ver o log** aparece só com o motor em erro (como no protótipo); antes aparecia também com o motor pronto.
  - **Empilhar** abaixo de **900 px** de largura do conteúdo (a seção 11 fala em cerca de 880): o conteúdo do diálogo Configurar modelo mede ~884 px e precisa empilhar. Abaixo de 1180 px as pílulas quebram em mais linhas à direita do título, como no protótipo.
- **Correção visual (rodada 3b, 2026-11-29):** densidade e estilo igualados ao protótipo (cartões compactos de ~115 px com nome, etiquetas e meta na linha do topo; botões, etiquetas e barra de progresso no esquema do pergaminho; pílulas de 36 px; abas baixas; título de 1,45rem e selo de 44 px; busca de 40 px e botões-ícone de 42 px; fonte pixel nos rótulos e meta). Pílula do PC como "RTX 3060 · 12 GB · 32 GB RAM" (nome curto da placa; o nome inteiro, CPU e sistema na dica) e Narrador com o nome sem a quantização e sem "carregado". Diferenças que ficaram de propósito:
  - Os **cartões mostram o nome do arquivo** (com a quantização), não o nome curto: dois arquivos do mesmo modelo continuam distinguíveis para quem usa leitor de tela. Só a pílula do Narrador usa o nome curto.
  - O **campo de busca mantém a borda dourada** do kit (a borda escura do protótipo não tem contraste suficiente para o limite do campo).
  - O botão **de perigo** no pergaminho é bege como os outros, mas com o **texto avermelhado** (no protótipo é idêntico aos demais).
  - Os **diálogos** usam o componente `Dialog` do app (barra de título em fonte pixel, largura de 920 px no modo largo); só o conteúdo segue o protótipo (cartões de pergaminho, SKILL.md em pergaminho com fonte serifada, etiquetas pequenas).
  - O rodapé da lista de Skills continua dizendo quantas aparecem ("mostrando N de M"); numa linha, com reticências e o texto inteiro na dica.
- **Não verificado:** app Tauri real (seletor de pasta, motor e `.gguf` reais), leitor de tela, DPI de 125% a 200% e reflow a 320 px. A conferência visual foi feita no Edge headless com dados simulados, em 1280×800, 1024×768 e no diálogo estreito; os testes (jsdom) não avaliam `@container`.
- **Proporção (rodada 3c):** a tela Modelos passa a usar a largura toda da janela, como Mundos: sem o limite de 1200 px do painel (`app__panel--models`) e sem a faixa de céu (`app__sky--modelos` oculta), que gastava altura. Valia só para esta tela; o diálogo Configurar modelo da Nova Jornada não muda.

## 13. Onde o Narrador roda: neste computador ou por CLI (aprovado, 2026-12-01)

**Estado:** **protótipo aprovado pelo responsável em 2026-12-01** (`prototipos/modelos.html`, painel Protótipo, grupo **Onde o Narrador roda (CLI)**); **falta implementar**. Base: ADR-081 (provedores por CLI). Correção pedida pelo responsável: a troca entre modelo local e CLI é **do jogador, na tela Modelos**; a variável `HENDURAN_PROVIDER` fica só para desenvolvimento e testes.

- **Seletor** na linha das abas, à direita, só na aba Modelos: "Onde o Narrador roda: **Neste computador** | **Por CLI**" (grupo de rádio). A opção em uso leva a marca "● em uso". O seletor só muda o que a aba mostra; a troca de verdade acontece pelos botões de cada opção.
- **Neste computador:** a aba Modelos como hoje (sugestões à esquerda, Downloads à direita). **Carregar** um modelo local volta o Narrador para este computador.
- **Por CLI:**
  - à esquerda, um texto curto, a lista **Claude Code**, **OpenCode** e **Codex** (em breve, desabilitado), cada um com o estado (Pronto para usar, Em uso, Não encontrado, Sem login), e o aviso fixo de que **o texto da Jornada sai deste computador**;
  - à direita, o cartão do CLI escolhido: versão e conta logada; **Modelo do Narrador** (campo com sugestões; no OpenCode, `provedor/modelo`); **Modelo dos agentes do motor** (opcional; vazio = o mesmo); **Testar conexão** (uma chamada curta, mostra o tempo); a nota de que roda **sem nenhuma ferramenta** e numa pasta temporária vazia; o botão **Usar {CLI}** ou, se já em uso, **Voltar para o modelo local**;
  - CLI **não encontrado** ou **sem login**: caixa de aviso com o que fazer (instalar; rodar o comando no terminal e fazer login; o Henduran nunca vê senha nem token) e **Procurar de novo** / **Conferir de novo**; campos e botões desabilitados.
- **Confirmação da troca** (popup, na primeira vez): "Usar {CLI} como Narrador?", com o aviso de que o texto sai do computador e gasta a cota da assinatura; se houver modelo local carregado, ele é **descarregado** (continua baixado); caixa "Entendi; não perguntar de novo"; **Cancelar** e **Usar {CLI}**.
- **Cabeçalho** com CLI em uso: "Narrador por CLI · fora deste PC" (dica com o aviso), "{CLI} pronto · CLI {versão}" e "{modelo} · agentes: {modelo}" com **Configurar** (abre a visão Por CLI). O rodapé global mostra "{CLI} · {modelo}".
- **A troca vale a partir da próxima resposta**; a escolha fica gravada nos ajustes do app e volta ao abrir.

### 13.1 Estado da implementação (rodada 2 do ADR-081, 2026-12-01)

- **Feito:** roteador `backend/henduran/providers/router.py` atrás do `NarratorProvider` (local, Claude Code, OpenCode; `fake` só pela variável); escolha gravada (`narrator_provider`, `cli_models`, `cli_privacy_ack`) e restaurada ao abrir; API `GET/POST /narrator`, `GET /narrator/cli` (estado sem gastar cota), `POST /narrator/test`, `POST /narrator/preferences`; `/engine/status` com `provider_model`, `provider_agent_model` e `provider_version`. Na tela: seletor **Onde o Narrador roda** na linha das abas, visão **Por CLI** (`CliPane.tsx`), confirmação da troca com "não perguntar de novo", cabeçalho com o CLI em uso e **Configurar**.
- **Troca com o app aberto:** cada chamada termina no provedor em que começou; o provedor antigo só é desligado quando as chamadas dele acabam (o motor local é descarregado; o `opencode serve` é encerrado). Num mesmo turno, uma chamada de agente que **comece** depois da troca já vai para o provedor novo. Carregar um modelo local (`/engine/start`) volta o Narrador para este computador.
- **Diferenças do protótipo:**
  - Com o CLI em uso, mudar os campos de modelo mostra **Aplicar os modelos** ao lado de **Voltar para o modelo local** (no protótipo os campos mudavam o modelo em uso na hora).
  - O campo **Modelo do Narrador** começa vazio = padrão do CLI (placeholder "Padrão do Claude Code"); o protótipo preenchia "sonnet". As sugestões do campo vêm do CLI: Claude, `sonnet`, `opus`, `haiku`; OpenCode, a lista de `opencode models`.
  - **Conta logada:** Claude mostra o plano ("assinatura Claude Pro", de `claude auth status --json`), nunca o e-mail; OpenCode mostra os provedores com modelos ("provedores: opencode, openai"). OpenCode "sem login" = `opencode models` sem nenhum modelo.
  - `HENDURAN_PROVIDER` definida **trava** a troca pela tela (409 `provedor_fixo`).
- **Não verificado:** troca real no app Tauri com os CLIs logados; leitor de tela; DPI de 125% a 200%.
- **Codex (rodada 3 do ADR-081, 2026-12-01):** o **Codex** deixou de ser "Em breve" e entra na lista como os outros dois (estado, versão, **Testar conexão**, **Usar o Codex**). Conta logada: só o tipo, "conta ChatGPT" ou "chave de API" (de `codex login status`), nunca o e-mail. Sugestões do campo de modelo: os modelos que o Codex lista para a conta (`codex debug models`, sem gastar cota); vazio = o primeiro da lista. Sem login, o comando é `codex login`. Rótulo no rodapé: "Codex · {modelo}". A opção **Por CLI** do seletor diz "Claude Code, OpenCode ou Codex".

## 14. Boas-vindas: dar voz ao Narrador (aprovado, 2026-12-01)

**Estado:** **protótipo aprovado pelo responsável em 2026-12-01**, com as recomendações (⭐) de todos os pontos da seção 14.5; **falta implementar** (rodada 2 do ADR-081). Desenho do designer. Protótipo em `prototipos/modelos.html`, painel Protótipo, grupo **Boas-vindas (proposta)**. Substitui a tela inicial sem modelo da seção 3 ("Vamos dar uma voz ao Narrador", dois passos), que ficou no código do protótipo só como referência. Base: seções 11 e 13 e ADR-081.

**Por que mudar:** a tela atual ocupa uma coluna de 760 px e deixa uns 400 px vazios à direita; repete **Baixar o motor** (cabeçalho e passo 1); o passo 2 não tem ação, e as sugestões ficam soltas abaixo dele, inclusive a **pesada demais para este PC**; não mostra progresso nem o que vem depois; e não oferece o caminho **Por CLI**, o único viável em máquina sem placa de vídeo.

### 14.1 Desenho

- **Quando aparece:** na aba Modelos, quando não há modelo baixado, nenhum download e o Narrador não está em uso por CLI (a mesma condição da tela atual). Enquanto o guia está aberto, o seletor **Onde o Narrador roda** (seção 13) sai da linha das abas, porque o próprio guia faz essa escolha, e a pílula do motor no cabeçalho mostra só o estado, sem o botão **Baixar o motor**. A aba **Skills** continua acessível.
- **Primeira entrada (escolher o caminho), largura toda:** um cartão de pergaminho com o título **Vamos dar uma voz ao Narrador**, uma frase ("O Narrador é a IA que conta a sua Jornada. Escolha onde ele vai rodar; dá para trocar depois, nesta mesma tela."), a faixa **Este PC** (placa, memória de vídeo, RAM e o motivo da recomendação) e **dois cartões lado a lado**, o recomendado primeiro e com a borda e a etiqueta **Recomendado para este PC**:
  - **Neste computador:** nada sai do computador; sem custo por resposta e funciona sem internet depois de baixar; rápido com a placa (ou, sem placa dedicada, "roda na CPU, devagar"); precisa baixar o motor (cerca de 40 MB) e um modelo (faixa de tamanhos das sugestões que rodam). "3 passos: motor de IA · um modelo · carregar". Botão **Começar neste computador**.
  - **Por CLI:** não precisa de placa de vídeo; **o texto da Jornada sai deste computador e cada resposta gasta a cota da assinatura**; precisa de um CLI instalado e com login, com o que foi detectado neste PC ("Claude Code: com login · OpenCode: com login"). "3 passos: ferramenta · instalação e login · modelo e teste". Botão **Começar por CLI**.
  - Cada item tem ícone e texto (Vantagem, Atenção, Precisa, lidos pelo leitor de tela), não só cor. Só o cartão recomendado tem o botão primário.
- **Depois de escolher: guia em duas colunas**, na linguagem das seções 11 e 13:
  - **à esquerda (300 px, escuro):** **Onde o Narrador roda** (grupo de rádio com as duas opções; a recomendada diz "Recomendado para este PC"); **Passos** (três botões numerados com o estado em texto: A fazer, Baixando… 46%, Instalado, Sem login, Falhou; tente de novo; Pronto; o atual destacado como no trilho da Nova Jornada, com `aria-current="step"`); e, embaixo, **Este PC** e a lembrança de privacidade do caminho ("nada da Jornada sai daqui" ou o aviso de que o texto sai do computador);
  - **à direita (pergaminho):** sobrelinha "Neste computador · passo 2 de 3", título do passo, **Pular: já sei o que fazer** no canto, o conteúdo do passo e um **rodapé fixo** com **Passo anterior** à esquerda e **a ação principal à direita**, com o motivo quando ela está desabilitada ("Escolha um modelo primeiro.", "Espere o download terminar.").
  - Os passos podem ser visitados fora de ordem (clicar no passo); o que depende de outro mostra o que falta e um botão para ir até ele.
- **Uma ação principal por vez:** em cada estado há um único botão primário. Quando ele está no conteúdo (por exemplo, **Baixar…** da sugestão principal ou **Testar conexão**), o do rodapé fica secundário até a condição ser cumprida.

### 14.2 Passos e estados

**Neste computador**

1. **Baixar o motor de IA:** explica o que é (llama.cpp, baixa uma vez), versão (Vulkan para a placa; CPU sem placa dedicada) e tamanho.
   - Não instalado: primário **Baixar o motor**.
   - Baixando: barra com porcentagem e "18 de 40 MB"; primário **Próximo: escolher um modelo** ("O download continua enquanto você escolhe o modelo").
   - Falha: caixa de erro ("O download do motor não terminou." com o motivo e "Nada foi instalado."), **Ver o log**; primário **Tentar de novo**.
   - Instalado: confirmação "Motor instalado. Vulkan · versão b6290"; primário **Próximo: escolher um modelo**.
2. **Escolher um modelo:** frase com a placa e a memória deste PC; **sugestões em grade** (duas colunas a 1280 px), cada uma com nome, quantização, tamanho, **Cabe na placa / Roda na CPU, lento**, licença, o porquê, **Baixar…** (abre a confirmação de download já desenhada: SHA-256, licença) e **Outros arquivos** (o diálogo de arquivos da seção 11). A primeira é a **Sugestão principal**, com o botão primário. As **pesadas demais** não aparecem; uma linha diz quais ficaram de fora. Embaixo: **Buscar outros modelos** (fecha o guia e põe o foco na busca) e **Já tenho modelos neste PC** (diálogo Carregar do computador; **Adicionar** conclui o passo).
   - Modelo baixando: a barra do download fica no topo (nome do arquivo, porcentagem, GB, velocidade, **Cancelar**) com "Pode sair desta tela: o download continua e aparece em Downloads."; as outras sugestões se recolhem em **Ver as outras sugestões**.
   - Modelo pronto: confirmação "Você já tem um modelo: … baixado e conferido (SHA-256)" (ou "usado de onde está, em D:\…"); **Baixar outro modelo** recolhido; primário **Próximo: carregar o modelo**.
3. **Carregar o modelo:** frase sobre o que é carregar; cartão do modelo (com escolha por rádio se houver mais de um) com contexto 8.192 tokens e camadas na placa no automático (os padrões do diálogo **Carregar…** já aprovado), **Ajustar e carregar…** (abre esse diálogo); primário **Carregar o modelo**. Carregando: "Carregando o modelo na memória…". Sem motor ou sem modelo: caixa com o que falta e **Ir para o passo 1/2**.

**Por CLI**

1. **Escolher a ferramenta:** três cartões de rádio, **Claude Code**, **OpenCode** e **Codex** (Em breve, desabilitado), cada um com uma linha do que é, o estado detectado (Com login, Sem login, Não encontrado) e a versão; a nota de que o CLI roda **sem nenhuma ferramenta**, numa pasta temporária vazia. Primário **Continuar com o {CLI}**.
2. **Instalar e entrar:**
   - Pronto: "{CLI} {versão} encontrado, com login ({conta})"; primário **Próximo: modelo e teste**.
   - Não encontrado: passos numerados (instalar pelo site oficial; voltar e clicar em **Procurar de novo**), o comando procurado (`claude`, `opencode`) e a lembrança de que **Neste computador** está à esquerda; primário **Procurar de novo**.
   - Sem login: passos numerados (abrir um terminal; rodar o comando e fazer o login; voltar e clicar em **Conferir de novo**), "o Henduran nunca vê a sua senha nem o seu token", **Copiar o comando**; primário **Conferir de novo**.
3. **Escolher o modelo e testar:** o aviso fixo ("O texto da Jornada sai deste computador… Cada resposta gasta a cota da sua assinatura."), **Modelo do Narrador** (campo com sugestões), **Mais opções** recolhido com **Modelo dos agentes do motor**, **Testar conexão** (primário até testar; o resultado, "Respondeu em 6,1 s com sonnet.", aparece ao lado). **Usar o {CLI}** fica no rodapé e vira primário depois do teste; ele abre a **confirmação da seção 13** (sem mudança).

**Concluído (os dois caminhos):** cartão **O Narrador tem voz**, com o que está em uso (modelo local e "Nada da sua Jornada sai daqui", ou CLI e modelo, com o aviso de privacidade) e onde ficam as coisas na tela Modelos (Downloads, sugestões e busca, Onde o Narrador roda, Skills). Primário **Ir para a tela Modelos**, que mostra a tela normal (Neste computador: lista e Downloads; Por CLI: a visão da seção 13). Sem **Pular** nesse estado.

**Pular:** **Pular: já sei o que fazer** fecha o guia e mostra a tela normal; o aviso diz como voltar. Na tela normal, o estado vazio de Downloads ganha **Abrir o guia de primeiros passos**, que reabre o guia onde parou.

**Estados no painel Protótipo (grupo Boas-vindas):** Primeira entrada; Primeira entrada (PC sem placa); Motor baixando; Motor: falha no download; Motor pronto, escolhendo modelo; Modelo baixando; Pronto para carregar; CLI: escolher; CLI: sem login; CLI: não encontrado; CLI: pronto para testar; Concluído (neste computador); Concluído (CLI); Depois de pular. O estado antigo **Estado → Sem modelo (tela inicial)** também abre o guia, e **Largura → Diálogo estreito** mostra o guia empilhado.

### 14.3 Teclado, foco e leitor de tela

- Ordem de Tab: abas, rádio do caminho, passos, conteúdo, rodapé, **Pular**. Os grupos de rádio (caminho, CLI, modelo a carregar) seguem o padrão do WAI-ARIA: Tab entra no item marcado e as **setas** trocam a escolha.
- Ao mudar de caminho ou de passo, o foco vai ao **título do passo** (`h3` com `tabindex="-1"`), que o leitor de tela anuncia com a sobrelinha "passo 2 de 3". Ao concluir ou pular, o foco vai à aba Modelos. Ao abrir a tela, o foco não é movido.
- Cada passo da lista tem "Passo N:" oculto e o estado em texto. Os glifos (✓, aviso) são `aria-hidden`.
- Barras de download com `role="progressbar"` e valor; confirmações com `role="status"` e erros com `role="alert"`; avisos curtos pelo toast (`aria-live="polite"`). Botões desabilitados ligados ao motivo por `aria-describedby`.
- **Movimento reduzido:** nenhuma animação de entrada; o único movimento é o spinner, parado com `prefers-reduced-motion`.
- **Larguras:** a 1280×800 e 1024×768, duas colunas. Abaixo de ~900 px de conteúdo (janela de ~820 px ou o diálogo **Configurar modelo**), o guia empilha: caminho em duas colunas, passos em três colunas, rótulos das seções ocultos visualmente (continuam para o leitor de tela), "Este PC" some (já está no cabeçalho) e o motivo do rodapé vai para a linha de cima. Abaixo de ~560 px, os passos mostram só número e nome (o estado continua para o leitor de tela). No protótipo, abaixo de 600 px de janela, as pílulas do cabeçalho passam a quebrar linha (antes estouravam a largura).

### 14.4 O que muda em relação à tela atual

- **Novo:** o caminho **Por CLI** dentro do guia; a recomendação por hardware; a lista de passos com estado; progresso do motor e do modelo no próprio guia; um rodapé com a ação principal; o estado concluído; **Pular** e **Abrir o guia de primeiros passos**.
- **Melhor uso do espaço:** a escolha usa a largura toda (dois cartões lado a lado); depois, passos à esquerda e conteúdo à direita, como Mundos e Modelos.
- **Removido do guia:** o segundo **Baixar o motor** (cabeçalho) enquanto o guia está aberto; as sugestões pesadas demais.
- **Mantido:** o título, os passos motor e modelo, as sugestões para este PC, **Buscar modelos** e **Já tenho modelos neste PC**; o diálogo de download, o de arquivos, o **Carregar…** e a confirmação do CLI, sem mudança.

### 14.5 Pontos de decisão

**Decididos pelo responsável em 2026-12-01 (todas as recomendações):** (1) recomendar Neste computador quando alguma sugestão cabe na placa, senão Por CLI; (2) primeira entrada com os dois cartões; (3) concluído com **O Narrador tem voz** e **Ir para a tela Modelos**, e **Voltar à Nova Jornada** quando o guia for aberto pelo diálogo Configurar modelo da Nova Jornada; (4) o guia só volta pelo botão em Downloads; (5) nesta rodada, a lista de sugestões ganha o **repositório** de cada sugestão e **Baixar…** abre o diálogo de arquivos desse repositório; tamanho e licença aparecem quando a lista os tiver (refazer o conteúdo da lista continua no backlog); (6) **Copiar o endereço do site** oficial de cada CLI; (7) testar a conexão não é obrigatório. Texto original das opções abaixo.

1. **Regra da recomendação** (proposta): recomendar **Neste computador** quando alguma sugestão cabe na placa de vídeo (o mesmo cálculo de "Cabe na placa"); senão, **Por CLI**. Alternativa: considerar também se há CLI com login. ⭐ A regra proposta: usa um cálculo que já existe e não depende de CLI instalado.
2. **Primeira entrada com escolha ou já num caminho:** (a) ⭐ mostrar os dois cartões antes, como no protótipo (a decisão de privacidade fica explícita, e é uma tela só); (b) entrar direto no caminho recomendado, com o rádio para trocar (um clique a menos, mas quem escolhe CLI precisa notar o rádio).
3. **Concluído:** (a) ⭐ cartão **O Narrador tem voz** com **Ir para a tela Modelos** (diz o que funcionou e onde ficam as coisas); (b) ir direto para a tela normal com um toast. No diálogo **Configurar modelo** da Nova Jornada, a ação principal do concluído talvez deva ser **Voltar à Nova Jornada**: confirmar.
4. **O guia volta depois de pular?** ⭐ Só pelo botão **Abrir o guia de primeiros passos** no estado vazio de Downloads; não volta sozinho em outra abertura da tela, enquanto o jogador não tiver modelo. Alternativa: reabrir a cada vez que a tela abrir sem modelo.
5. **Sugestões com tamanho e licença:** o guia mostra tamanho, licença e **Baixar…** direto, como a spec (seções 3 e 11). O app ainda trata as sugestões como **termos de busca** sem tamanho nem licença (seções 9 e 12). Para o guia funcionar como no protótipo, a lista de sugestões precisa trazer repositório, arquivo, tamanho e licença; sem isso, **Baixar…** vira **Buscar este modelo**. Conflito já registrado: reportar ao planejador.
6. **Instalar o CLI:** o protótipo só diz "seguindo as instruções do site oficial", sem link, porque abrir o navegador exige outra permissão do Tauri (seção 10). Alternativa: **Copiar o endereço do site**, como no skills.sh. ⭐ Copiar o endereço, se o responsável aprovar os endereços oficiais.
7. **Testar antes de usar:** ⭐ não obrigar (o teste é primário até ser feito, e **Usar** continua disponível); alternativa: exigir o teste.

**Não verificado:** app Tauri real, leitor de tela real (NVDA/Narrador do Windows), DPI de 125% a 200% e reflow a 320 px. As capturas são do Edge headless com dados de exemplo. No protótipo, cada atualização do progresso redesenha a tela e tira o foco do botão; no app, o progresso deve atualizar sem remontar os controles.

### 14.6 Estado da implementação (rodada 2 do ADR-081, 2026-12-01)

- **Feito:** guia em `app/src/components/models/WelcomeGuide.tsx` (estilos em `Guide.css`): primeira entrada com os dois cartões e a recomendação (regra 14.5-1, pelo campo `fit` das sugestões); passos dos dois caminhos com estado em texto, rodapé com a ação principal e o motivo ligado por `aria-describedby`, **Passo anterior**, **Pular: já sei o que fazer**; motor (download com %, falha com **Ver o log** e **Tentar de novo**), modelo (grade, pesadas demais fora com a linha que as cita, **Buscar outros modelos**, **Já tenho modelos neste PC**), carregar (rádio com mais de um modelo, **Ajustar e carregar…**), CLI (ferramenta, instalar e entrar com **Copiar o comando** / **Copiar o endereço do site**, **Procurar de novo** / **Conferir de novo**, modelo e **Testar conexão** opcional, **Usar** com a confirmação da seção 13); concluído **O Narrador tem voz** com **Ir para a tela Modelos** e, no diálogo da Nova Jornada, **Voltar à Nova Jornada**. Estado do guia gravado (`welcome_guide`: pulado/concluído); só volta pelo botão **Abrir o guia de primeiros passos** no vazio de Downloads. Durante o guia, somem o seletor da linha das abas e o **Baixar o motor** do cabeçalho. O progresso atualiza no lugar (um teste confere que o foco fica no botão). As sugestões ganharam `repo` (e licença e tamanho conferidos no Hugging Face em 2026-12-01, quando existem): **Baixar…** e a linha da lista abrem o diálogo de arquivos do repositório.
- **Endereços oficiais a confirmar pelo responsável:** Claude Code `https://claude.com/claude-code`; OpenCode `https://opencode.ai`; Codex `https://developers.openai.com/codex/cli` (rodada 3).
- **Codex (rodada 3 do ADR-081, 2026-12-01):** no passo **Escolher a ferramenta**, o Codex virou um cartão habilitado ("Da OpenAI. Usa a sua conta do ChatGPT."), com o estado e a versão detectados; sem login, **Copiar o comando** copia `codex login`; não encontrado, **Copiar o endereço do site** copia o endereço acima. O cartão **Por CLI** da primeira entrada diz "Usa o Claude Code, o OpenCode ou o Codex".
- **Diferenças do protótipo:**
  - Sem **Outros arquivos** na sugestão: **Baixar…** já abre o diálogo de arquivos do repositório (decisão 14.5-5), e os dois botões fariam o mesmo. Sem repositório conhecido, o botão vira **Buscar este modelo**.
  - **Tamanho do motor:** consultado no release (`/engine/release`) no passo 1, não o "cerca de 40 MB" fixo; no cartão da primeira entrada fica "Baixar o motor de IA (uma vez) e um modelo (faixa das sugestões que têm tamanho)".
  - "Você já tem um modelo" diz "baixado" (a lista de modelos não informa se o SHA-256 foi conferido).
  - O contexto do passo 3 mostra o ajuste salvo do modelo (padrão 4.096 tokens, como na rodada 1), não 8.192.
  - Sem placa que caiba as sugestões, o texto diz "Nenhum modelo sugerido cabe na placa de vídeo deste PC" (o app não sabe se a placa é dedicada).
  - **Buscar outros modelos** e **Buscar este modelo** também gravam o guia como pulado.
  - Os nomes dos passos para o leitor de tela vão em `aria-label` ("Passo 2: Um modelo, A fazer").
  - Avisos curtos num toast fixo no canto inferior direito (`role="status"`).
- **Verificado:** testes de componente (jsdom) e uma captura no Edge headless da primeira entrada a 1280×800, lado a lado com o protótipo. **Não verificado:** as demais capturas (1024, 820 e 420 px e os outros estados), porque o servidor local das capturas foi encerrado por falta de memória na máquina; app Tauri real; leitor de tela real; DPI de 125% a 200%; reflow a 320 px.

