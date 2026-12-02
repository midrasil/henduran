# 09 — Tela da Jornada (MVP)

**Data:** 2026-11-23
**Estado:** **aprovado pelo responsável em 2026-11-23**, depois de seis rodadas de protótipo. Ajustes e adições virão depois, mas este é o desenho a implementar.
**Protótipo de referência:** [`prototipos/tela-da-jornada.html`](prototipos/tela-da-jornada.html) (abrir no navegador; o botão **Protótipo**, no canto inferior esquerdo, troca estado, período, dano e modelo). O **Diário** tem protótipo próprio, [`prototipos/diario.html`](prototipos/diario.html) (item 2.9); na tela da Jornada, as entradas do Diário abrem um aviso com o link para ele. Processo em [`10-prototipagem.md`](10-prototipagem.md).
**Substitui:** a seção 2.3 e os itens 1, 2 e 4 da seção 3 de `esbocos/ANALISE-ESBOCOS.md`.
**Relacionados:** ADR-076 (Cena inicial e ciclo de Cena), `ESCOPO-MVP.md` (item 6), `07-ambiente-dia-noite.md`, `08-guia-de-componentes.md`, `rules/04-vida.md`, `rules/05-vontade.md`.

## 1. Princípios

- **Sem barra de abas.** No topo há só uma barra fina com o céu do período ao fundo (item 3).
- O jogador sabe **de relance** se está numa Cena ou falando com o Aduran: a Cena é a **página de pergaminho**; o Aduran e o Log são a **margem escura do cronista** (visual **livro**).
- Tudo o que é estado vem do serviço. A interface não decide abrir nem encerrar Cenas por conta própria, nem duplica regras.

## 2. Regiões

```
┌[céu do período]  A Garça de Três Penas · Ilsa de Vel   [☾ Noite·Dia 1] [● Modelo] [⚙]┐
├────────────┬────────────────────────────────────────┬──────────────────────┤
│ ARCOS   «  │ ☾ Noite · Taverna do Corvo Manco       │ FICHA            [⤢] │
│ ▾ Arco 1   │ A carta da garça ✎   [✒][📜] | [🚪]     │ (retrato) Ilsa       │
│  Ambição   │ ────────────────────────────────────── │ VIDA     ♥♥♥♥♥♥  5/6 │
│  ☀ Portões │  Narrador: ...                         │ VONTADE  🔥🔥🔥… 7/7 │
│  ☀ Cais    │                      Ilsa: ...         │ Atributos (placas)   │
│ ▌☾ A carta │  [ escreva...                    ➤ ]   │ Perícias (lista)     │
└────────────┴────────────────────────────────────────┴──────────────────────┘
```

### 2.1 Barra superior

- À esquerda, o **nome da Jornada** dado pelo jogador, com o personagem e o Mundo.
- À direita: o **período e a data no calendário do Mundo** (ícone e texto curto, sem seletor; por exemplo "Noite · 12 de Alvorim, Solário · Ano 476"; ADR-076, item 16), o **indicador do modelo** (pronto ou não; clicar leva à configuração de modelo) e o botão **⚙** (**Editar Jornada**, Mundo com o registro de lugares, Modelos, Voltar ao menu).
  - *Editar Jornada* (decisão do responsável em 2026-11-24, sem protótipo próprio): diálogo com **Nome da Jornada** e **Descrição**, opcionais como na Nova Jornada (nome em branco volta a "A Jornada de <nome>"; descrição até 2.000 caracteres). Salvar grava pelo serviço (`PATCH /journeys/current`); em erro, aviso no diálogo e nada muda. O nome novo aparece na barra e no menu inicial; o Narrador lê a descrição nova no próximo contexto.
- **O céu do período em pixel art ocupa o fundo da barra inteira**, com o mesmo desenho do menu inicial (`SkyBackdrop`, `sky.ts`): bandas pontilhadas, sol ou lua, estrelas, nuvens, relevo e árvores. Os textos ficam legíveis por sombra dura e fundos escuros translúcidos nos controles.

### 2.2 Coluna dos Arcos (esquerda)

- **Recolhível**: expandida, mostra os arcos; recolhida, vira um trilho só com os ícones de período das Cenas.
- **Arco** é o conjunto de Cenas de uma Ambição. Cada arco mostra o número, a Ambição e quantas Cenas tem. **Trocar a Ambição abre um arco novo**, e as Cenas seguintes entram nele. Arcos anteriores ficam recolhidos, com o estado da Ambição (por exemplo, concluída).
- **Ordem cronológica**: arcos do primeiro ao atual; Cenas de cada arco da primeira à última.
- **Card da Cena**: só o **ícone em pixel art do período** à esquerda e o **nome da Cena**. Sem "Cena X", sem etiquetas de estado. A Cena em andamento se distingue pelo visual (card de pergaminho com fita vermelha). Cenas encerradas são **só leitura**: abrem no centro com o resumo no fim e um botão para voltar ao chat atual.
- O chat do Aduran **não** entra nesta lista.

### 2.3 Centro: o chat ativo

- **Cabeçalho**: período (ícone e nome) e lugar, o **nome da Cena** e o motivo. O nome é proposto pelo Narrador e **o jogador pode renomear** (lápis ao lado do título; a troca entra no Log).
- **Ícones no canto direito do cabeçalho**: **Aduran** (com aviso de mensagem nova), **Estado da Cena** (com selo "1" enquanto houver dúvida de continuidade aberta), **Log** e, separado, **Encerrar Cena** (porta). Durante a Cena, os quatro aparecem nos quatro modos (Cena, Aduran, Estado da Cena e Log); fora da Cena, só o Aduran e o Log. Nos modos que não são a Cena aparece também **voltar à Cena**.
- **Em Cena**: página de pergaminho, letra capitular na abertura, narração em serifa; falas do jogador em balão roxo à direita.
- **Aduran durante a Cena**: o centro vira a margem do cronista. O que se fala ali **não entra no contexto do Narrador da Cena** nem vira fato da história (`ESCOPO-MVP.md`, item 6).
- **Log**: durante a Cena, **só o que aconteceu naquela Cena**; Fora de Cena, o Log da Jornada inteira. Eventos com ícone por tipo (Cena aberta, Cena encerrada, lugar, renomeada) e o momento (Dia e período). Depois: rolagens (o desenho do teste e da sua entrada no Log está no item 2.13, aprovado), memórias e outros eventos do motor.
- **Fora de Cena**: o centro é o chat do Aduran; o Aduran pode propor uma Cena num cartão (título, lugar, marcado quando for **lugar novo**, motivo e participantes) com **Começar a Cena**, **Pedir outra** e **Agora não** (ADR-076, item 12).
- A troca entre página e margem é uma **virada de página** curta (desligada com *reduced motion*, ADR-068).

### 2.4 Mensagens e campo de escrita

- As mensagens usam a **largura disponível da coluna central**; as falas do jogador ficam à direita, com o balão ajustado ao texto e limite de 100% da coluna.
- **Ações da mensagem** só aparecem **ao passar o mouse** ou com foco do teclado: ícones pequenos num canto, com dica. **Copiar** (todas), **Regenerar** (só a última resposta do Narrador; a nova substitui a anterior) e **Continuar** (resposta interrompida). Editar e apagar ficam para depois.
- **Campo de escrita**: começa com **uma linha** e **cresce** com o texto ou com **Shift+Enter** (até um limite, depois rola). **Enter envia.** O envio é um **ícone** dentro do campo; durante a resposta vira **parar**.
- **Barras de rolagem** em pixel: douradas no tema escuro, marrons no pergaminho e roxas na margem do Aduran.

### 2.5 Ficha (direita, mais larga)

- Cabeçalho "Ficha" com o **ícone de abrir a ficha completa** na extremidade direita.
- **Retrato** em moldura circular em degraus de pixel, nome e Conceito. Sem retrato, as iniciais.
- **Vida e Vontade em ícones de pixel art**, soltos, sem caixa de fundo: **Vida é vermelha** (coração), **Vontade é azul** (chama). Cada espaço tem três estados, na ordem da regra (agravado à esquerda, superficial depois, livres à direita; `rules/04` e `05`):

  | | Livre | Superficial | Agravado |
  |---|---|---|---|
  | Vida | coração cheio, com brilho | coração desbotado e rachado | coração partido, escuro, com a quebra em brasa |
  | Vontade | chama azul com miolo claro | chama baixa e fraca | brasa fria soltando fumaça |

  Abaixo, a legenda com as contagens e, quando houver, o estado (Debilitado, Incapacitado, −2 dados em todas as rolagens).
- **Atributos** em placas com o valor e marcadores (físicos em dourado, espirituais em roxo).
- **Perícias em lista de uma coluna**, com o Atributo ligado e marcadores de 0 a 5; o resumo mostra as treinadas, com opção de ver as 22.
- **Objetivos e Convicções não aparecem no resumo.**

### 2.6 Ficha completa

Janela com **abas na lateral** (retrato grande acima) e conteúdo em pergaminho:

1. **Visão geral**: trilhas, Atributos e as 22 Perícias, em duas colunas.
2. **Convicções**: Objetivos (Ambição, com o arco e quantas Cenas, e Desejo) acima das Convicções, cada uma com o Pilar e as Fraturas desenhadas.
3. **Descrição**: Conceito, **idade, altura, origem e personalidade** (campos **opcionais, sem efeito de regra**, novos), aparência e histórico.

A ficha expandida tem dimensões fixas entre as abas; o conteúdo de cada aba rola internamente. Em telas estreitas, a composição responsiva mantém a coluna única.

### 2.7 Retrato

O jogador escolhe uma imagem do computador, **recorta** num enquadramento de perfil (arrastar e aproximar) e vê a prévia. A **imagem original fica guardada** (anexo da Jornada em `assets\`, ADR-075; PNG, JPEG ou WebP até 20 MB, ADR-076 item 18) e o recorte é guardado como enquadramento, para poder ser refeito depois. O retrato aparece no resumo e na ficha completa.

### 2.8 Estado da Cena (aba do chat) e dúvida de continuidade

**Estado:** protótipo aprovado em 2026-11-24 (ADR-078, proposta). A **Ficha da coluna da direita continua como era**.

- **Aba Estado da Cena** (ícone no cabeçalho do chat, margem escura como o Aduran e o Log): é a memória narrativa do que está acontecendo agora, mantida pelo motor e **editável pelo jogador**. Mostra:
  - **Aqui e agora**: lugar, momento e clima.
  - **Quem está presente**: um cartão por personagem (inclui o do jogador), com **Postura, Posição, Segura, Humor e Sabe**. Cada linha tem um **lápis** ("isso está errado") para corrigir; o que mudou na última resposta ganha a etiqueta **novo** e o que o jogador corrigiu, **corrigido por você**. O Narrador segue a correção do jogador.
  - **Em aberto**: os fios da história ainda sem resposta.
  - **Skills desta Cena** (n de 3): o Aduran pode sugerir uma skill de situação, que só entra se o jogador **aceitar** (ADR-078, item 7).
  - **Dúvidas de continuidade**: histórico das perguntas e respostas (da Cena e das anteriores), com **Ver no chat**.
  - Um texto explica que é memória narrativa, **não regra de jogo** (Vida, Vontade e testes continuam com o motor).
- **"Sabe" não é um campo do Quadro**: em cada NPC em Cena, a linha mostra só o link **ver na ficha** (e, no cartão do jogador, **ver no diário**). O conhecimento do NPC vem **da ficha dele**, a única fonte; o que ele aprende na Cena entra na ficha com a Cena de origem, e o jogador corrige lá (ADR-078, item 6). O cartão de cada NPC também tem o botão **ver ficha** no cabeçalho.
- **Dúvida de continuidade no chat**: quando o Narrador precisa de um fato ou o motor acha uma contradição (modo padrão "só em contradição clara"), aparece um **cartão que ocupa toda a largura do chat**, como uma mensagem, apenas com um destaque (borda roxa) e o rótulo "Dúvida de continuidade". O texto traz a pergunta e o que o Narrador acha. **Não há botões de escolha**, só **Você decide** (o Narrador escolhe a hipótese dele).
  - **A próxima mensagem digitada pelo jogador responde ao cartão e não vai para o chat**: o campo de escrita mostra "Responda à dúvida do Narrador…", fica destacado e a dica avisa isso. A resposta fica **dentro do cartão**, que se recolhe, para não encher o chat.
  - **Reabrir**: na mensagem do Narrador à qual a dúvida pertence, um ícone **"?"** entre as ações que aparecem ao passar o mouse (junto com Copiar etc.) reabre o cartão, logo abaixo dela, com a pergunta e a resposta; há **Fechar**.
  - **Registro**: a resposta entra no **Log da Cena** como "Continuidade", atualiza o Estado da Cena e fica no histórico de dúvidas da aba.
- **Menu ⚙ > Continuidade**: **Sempre perguntar**, **Só em contradição clara** (padrão) e **Nunca** (o Narrador escolhe e segue); no máximo uma pergunta a cada 6 turnos.
- **A decidir**: enquanto a dúvida está aberta, a mensagem seguinte sempre a responde; falta definir se haverá um jeito de **adiar** a resposta e agir na Cena antes (por exemplo, "Responder depois").

### 2.9 Diário (O que sei, Conhecidos e Anotações)

**Estado:** **aprovado pelo responsável em 2026-11-30** (redesenho do Diário). **Protótipo próprio:** [`prototipos/diario.html`](prototipos/diario.html), com uma casca mínima (cabeçalho da Ficha e um trecho de chat) só para simular as entradas; o painel **Protótipo** troca os estados (Diário vazio, poucos dados, muitos dados, nome desconhecido, nome conhecido, fora da Cena, busca sem resultado, descobrir o nome e voltar a não saber, Chat Cena 1, casos-limite do identificador e a edição da ficha, que **não** está aprovada). Os dados do protótipo (NPCs, registros, segredos, anotações) são de exemplo. ADR-078 e ADR-080; dados do NPC em `docs/main/design/elenco-da-cena.md`.

**Integração com a tela da Jornada** (descrita aqui porque o protótipo do Diário é separado; em `tela-da-jornada.html` esses pontos abrem um aviso com o link para `diario.html`):

- O botão **Diário** (só ícone, dica "Diário") no cabeçalho da Ficha, à esquerda do de expandir, abre o Diário **na aba em que estava** ("O que sei" na primeira vez).
- O **rótulo de fala** de um NPC no chat (nome, ou identificador quando o nome é desconhecido; item 2.10) abre o Diário em **Conhecidos, já na ficha** dele.
- **"ver no diário"** da linha de descoberta do nome abre a ficha daquele NPC.
- No **Estado da Cena** (item 2.8), "ver ficha" e "ver na ficha" abrem o Diário na ficha do NPC; "ver no diário" do cartão do jogador abre "O que sei".
- Ao fechar o Diário, o foco **volta ao ponto de origem** (o botão, o rótulo ou o link que o abriu).

**Janela e abas.** Diálogo largo ("Diário de Ilsa"), com um trilho escuro à esquerda: **busca** e as três abas verticais com a contagem (**O que sei**, **Conhecidos**, antes "NPCs que conheço", e **Anotações**). O conteúdo fica em pergaminho. Em janela estreita (até 900 px) o trilho vira uma faixa no topo, com as abas na horizontal (roláveis); até 640 px, o diálogo ocupa a tela inteira. O Diário lê o banco pelo serviço e funciona sem modelo; só as anotações são escritas pelo jogador.

**Busca.** Um campo "Buscar no diário" procura no que a personagem sabe (registros do "O que sei" e o que é visível nas fichas: nome ou identificador, papel, aparência, onde costuma estar, atitude e os blocos já descobertos) e nas anotações, com o termo destacado e resultados agrupados (NPCs, O que sei, Anotações). **Nunca** acha um nome não descoberto nem o que foi espiado. Sem resultado, diz "Nada encontrado", sugere outra palavra, explica o alcance da busca e oferece **Limpar a busca**. Esc no campo limpa a busca sem fechar o Diário.

**O que sei.** O que a **personagem** descobriu, com a origem e a Cena; é a **única lista de fatos** do Diário (a ficha do NPC lê os mesmos registros). Só leitura.

- **Agrupar por** Assunto (padrão), Cena ou Pessoa, e **filtrar pela origem** (Todas, Viu, Ouviu dizer, Suspeita), com a contagem ("4 de 18 registros").
- A **origem** aparece por ícone, texto e borda, não só por cor: *viu* (olho, borda cheia), *ouviu dizer* (orelha, borda tracejada), *suspeita* (interrogação, borda pontilhada e texto em itálico).
- Cada registro mostra a Cena ("Cena 3, A carta da garça") e **chips das pessoas** ligadas, que abrem a ficha; a marca **novo** indica o que entrou desde a última abertura do Diário.
- Vazio: "Ilsa ainda não descobriu nada." com a explicação; filtro sem resultado oferece "Mostrar todas as origens".

**Conhecidos.** Lista em **largura total**, uma coluna em qualquer largura, agrupada em **Nesta Cena** e **Fora da Cena** (com a contagem), com os filtros **Todos**, **Nesta Cena** e **Fora da Cena** (botões com estado pressionado e a contagem). Cada linha mostra o nome (ou o identificador), o papel quando conhecido, a presença ("Nesta Cena: atrás do balcão" ou "Fora da Cena · visto na Cena 2"), a atitude com você, quanto Ilsa sabe ("Ilsa sabe 3 coisas · 2 de 3 páginas") e a marca **novo** ou **nome novo**. Ordem: visto por último primeiro.

- **Clicar troca a lista pela ficha** daquele NPC, com **Voltar à lista** no topo (ou "Voltar aos resultados de “…”" quando veio da busca). Ao voltar, o foco vai ao item clicado e o filtro, a rolagem e a busca são preservados. Setas para cima e para baixo andam entre os itens.
- Vazio: "Ilsa ainda não conhece ninguém."; filtro vazio: "Ninguém além de Ilsa nesta Cena." (ou "Ilsa está Fora de Cena: ninguém está com ela agora.").

**Ficha do NPC, numa página só** (sem sub-abas):

1. **Cabeçalho:** o nome (ou o identificador), a linha "papel · visto pela primeira vez na Cena N" e as etiquetas **Nesta Cena** ou **Fora da Cena**, **Atitude com você: …**, **Pouco conhecido(a)** (nenhum bloco descoberto) e **nome novo · Cena N** logo depois da descoberta.
2. **Em poucas linhas:** primeira impressão (a frase da Cena em que apareceu), aparência, onde costuma estar, agora (do Estado da Cena, se estiver presente; senão "Visto por último na Cena N"), a nota da atitude e, depois de descoberto o nome, **Antes do nome** (o identificador antigo).
3. **O que Ilsa sabe de…:** os registros do "O que sei" ligados ao NPC (com o nome, quando descoberto, e como foi descoberto), com **Ver em O que sei** (agrupado por pessoa).
4. **Blocos descobertos**, cada um com o selo "descoberto na Cena N": **Personalidade e voz** (traços, voz, trejeito, o que nunca faria, fala de exemplo) e **Motivações** (quer, teme); o **Segredo**, se descoberto.
5. **O que sabe e lembra:** as memórias do NPC, com a confiança e a Cena.
6. **Páginas em branco:** o que Ilsa ainda não descobriu, junto, no fim: **Personalidade e voz**, **Motivações** e **Segredo**, cada um com uma dica de como se descobre ("Aparece quando a Cena mostrar…"; o segredo: "Se houver um, aparece quando a história o revelar.") e o **olho de espiar**. Espiar abre o popup **"Tem certeza?"** (espiar é spoiler, não dá para desler e não muda a história nem o que o Narrador recebe), com **Cancelar** (foco inicial) e **Revelar mesmo assim**; o conteúdo aparece marcado como spoiler, e o olho riscado esconde de novo, sem confirmação.
7. **Suas anotações** sobre o NPC (lista e "Anotar").
8. Rodapé: **"Ficha de regras: ainda não definida (vem da fatia 3 do Astra)."** e a nota de que o Aduran vê a ficha inteira e o Narrador da Cena recebe só as fichas de quem está presente.

**Anotações.** Só do jogador; o Narrador não as lê, a menos que o jogador as comente no chat. Nova anotação com **Sobre** (opcional: um NPC, pelo vínculo que já existe), lista da mais recente para a mais antiga, com o momento e "editada …", e **Editar** e **Apagar** (com confirmação na própria anotação). Vazio: "Nenhuma anotação ainda."

**Nome desconhecido.**

- A personagem não sabe o nome de quem acabou de ver. Enquanto o nome não é descoberto, a lista, o cabeçalho da ficha, os chips de pessoas, a busca, a opção "Sobre" e os rótulos de fala do chat mostram **só o identificador curto, em minúscula**, como uma descrição ("ouvinte do pátio", "jovem pastora"), e não como um nome. Só o **cabeçalho da ficha** acrescenta, discreto, **"nome ainda não conhecido"**. Não há glifos nem marcador gráfico.
- Identificador **repetido** ganha " · Cena N" (a Cena em que cada um apareceu); sem identificador, o texto de reserva é **"desconhecido"**.
- O estado do nome vem **só do registro da descoberta** (`nameFound`: Cena, origem e como); sem ele, o nome nunca aparece, nem no DOM. O nome não é um bloco das páginas em branco e não pode ser espiado.
- **Descobrir o nome** só acontece quando a Cena o mostra (alguém diz o nome, a pessoa se apresenta ou Ilsa o lê). Então: o cabeçalho e os demais lugares passam a mostrar o nome; **Antes do nome** guarda o identificador; o chat ganha, abaixo do trecho, a linha **"Ilsa descobriu um nome: Nessa (a jovem pastora)"** com **ver no diário**; o **Log** registra a entrada **Nome**; o registro entra no "O que sei"; e uma região `aria-live` anuncia a descoberta. Regenerar a resposta desfaz a descoberta (como as demais, ADR-078).
- Leitor de tela: o cabeçalho é "<identificador>, nome desconhecido" (`aria-label`); na lista e nos chips, o texto oculto ", nome desconhecido"; os rótulos de fala, "Ver a ficha de jovem pastora (nome desconhecido)".

**Teclado e acessibilidade.** Abas com `role="tab"`, ativação automática, setas (nos dois sentidos), Home e End e tabulação só na ativa; filtros com `aria-pressed`; foco preso no Diário e no popup; o resto da tela fica inerte; **Esc em camadas** (fecha o popup; cancela a edição aberta ou a confirmação de apagar; limpa a busca, se o foco estiver nela; volta da ficha para a lista ou para os resultados; só então fecha o Diário e devolve o foco ao ponto de origem). Região `aria-live` própria do Diário para contagens, resultados da busca, anotação salva e descobertas. Foco visível azul no pergaminho e ciano no escuro; contraste medido no protótipo acima de 6,9:1. Sem animação.

**Removido por decisão do responsável (2026-11-30):** a aba de reorientação "Onde parei" (e a variante em faixa), promessas e pedidos, "novidades desde a última vez" como seção, fixar anotação, os glifos do nome desconhecido, o card "Nome" das páginas em branco (com o espiar do nome) e as sub-abas Narrativa, Stats e O que sei da ficha do NPC.

**Adiado:**

- **Edição da ficha pelo jogador** (no protótipo, só como proposta não aprovada: corrigir aparência e onde costuma estar, com "corrigido por você"; o jogador não escreve o que a personagem descobriu, a origem dos registros nem um nome não descoberto).
- **Ficha de regras (Stats) do NPC** e como descobri-la: fatia 3 do Astra.
- **Fios em aberto** e **"Voltar à Cena"** ficam para o **Estado da Cena** (item 2.8).

**Estado da implementação (rodada 4, 2026-12-01; frontend sobre o backend da rodada 3).** `app/src/screens/journey/DiaryDialog.tsx`, com as partes em `app/src/screens/journey/diary/` (O que sei, Conhecidos, ficha, Anotações, busca e textos), cliente `app/src/api/diary.ts` e rotas em `backend/README.md`. Implementado conforme o protótipo: diálogo largo "Diário de <personagem>" com o trilho escuro (busca e as abas O que sei, Conhecidos e Anotações, com ícone e contagem; primeira abertura em O que sei; a última aba é lembrada enquanto a Jornada está aberta), conteúdo em pergaminho, faixa no topo até 900 px e tela inteira até 640 px; O que sei agrupado (Assunto, Cena, Pessoa) e filtrado pela origem (ícone, texto e borda), com a Cena por extenso, chips de pessoas e "novo"; Conhecidos em lista (Nesta Cena e Fora da Cena, filtros com contagem e `aria-pressed`, setas entre os itens) que a ficha substitui, com "Voltar à lista" ou "Voltar aos resultados de “…”" e o foco devolvido ao item; ficha numa página (cabeçalho, Em poucas linhas, O que <personagem> sabe de…, blocos descobertos com "descoberto na Cena N", O que sabe e lembra, páginas em branco com dica e o olho de espiar com "Tem certeza?", Suas anotações, linha da ficha de regras); Anotações com "Sobre", Editar e Apagar com confirmação na própria anotação; busca no cliente com o termo destacado; nome desconhecido só pelo identificador (minúscula, "desconhecido" de reserva, " · Cena N" quando ainda repete; `aria-label` "<identificador>, nome desconhecido" no cabeçalho e texto oculto ", nome desconhecido" na lista e nos chips); Esc em camadas; região viva própria. Na Jornada: o botão Diário da Ficha abre na última aba; a linha "<personagem> descobriu um nome: **Nessa** (a jovem pastora)" com "ver no diário" aparece abaixo da resposta (de `names_found`), com região viva própria e marcação fixa; a entrada **Nome** aparece no Log. Testes em `DiaryDialog.test.tsx`, `diary/diaryText.test.ts` e `JourneyScreen.test.tsx`; capturas lado a lado com o protótipo a 1280, 820 e 420 px.

Diferenças do protótipo e lacunas (reportadas, não decididas):

- **"Com você" (nota da atitude) não aparece** em Em poucas linhas: o serviço só devolve o rótulo da atitude (`attitude`), sem a nota. Lacuna do backend.
- **O registro do nome** em "O que <personagem> sabe de…" é o que o motor grava ("O nome do taberneiro é Osvaldo Breu."), e não a linha montada do protótipo ("O nome: **Osvaldo Breu**. Tibo o chamou pelo nome…"): o serviço guarda só `how` (`se apresentou`, `alguém disse`, `leu`), sem a frase de como foi.
- **Nome curto**: o protótipo usa um nome curto nos chips e títulos ("Osvaldo"); o serviço tem só o nome inteiro ("Osvaldo Breu"), que é o usado.
- **Papel**: aparece sempre que o serviço o envia; o protótipo escondia o papel de quem tem o nome desconhecido quando ele não tinha sido visto (`roleSrc`), dado que o serviço não tem.
- **"Nesta Cena: <posição>"** na lista vem da linha do Quadro na ficha (`presence`): o Diário lê, ao abrir, as fichas de quem está na Cena; sem Quadro, a linha fica só "Nesta Cena".
- **Busca nas fichas**: o "que é visível nas fichas" (aparência e blocos descobertos) só existe na ficha completa; na primeira busca de cada abertura o Diário lê as fichas que faltam (uma chamada por NPC). Um registro também é achado pelo **assunto**, como no protótipo (o assunto não aparece no resultado).
- **Data das anotações** no formato do protótipo ("30/11, 21:14"), sem "Hoje" e "Ontem".
- **Ao reabrir**, o Diário volta à aba em que estava (e à ficha, se estava numa); a busca é limpa.
- **"Tem certeza?"** usa o `Dialog` do app (moldura dourada, título em versalete, 480 px), com Cancelar com o foco inicial; Esc e o fundo fecham só o popup.
- **Linha de descoberta no chat**: o extrator roda em segundo plano depois da resposta e o serviço não avisa quando termina; a tela relê `GET /messages` três vezes (2,5 s, 7 s e 15 s) depois de cada resposta da Cena. Enquanto a resposta ainda está sendo lida por trechos (item 2.12), a linha não aparece, para não antecipar o nome.
- **Rótulo "quem fala"** (item 2.10): ainda não existe como chip no app (só o texto do rótulo na leitura por trechos), por isso não abre o Diário; continua no backlog. O **Estado da Cena** (item 2.8) também não existe na interface, então "ver ficha", "ver na ficha" e "ver no diário" dele ficam para quando ele for feito.
- Componentes compartilhados ganharam o mínimo: `Tabs` aceita as setas dos dois eixos (`bothAxes`), `Dialog` aceita controles na barra de título (`titleExtra`) e há três ícones novos (`ear`, `question`, `close-x`).
- **Não verificado:** Tauri real, leitor de tela, DPI alto e modelo real.

- **Decidido pelo planejador (rodada 3, 2026-11-30):**
  - **artigo a/o:** derivado do gênero que o elenco já sorteia (sem campo novo); a API o devolve em `article`;
  - **identificador:** único por Jornada, garantido pelo motor (em colisão, " 2", " 3"... de forma determinística), sempre em minúscula, com até 24 caracteres (palavras inteiras) e "desconhecido" quando falta; o " · Cena N" da tela só vale se ainda sobrar repetição;
  - **vínculo registro–NPC:** o extrator grava a lista de pessoas de cada registro; o motor valida contra os NPCs registrados e descarta o que não bater;
  - **marca "novo":** guardada no banco da Jornada (última abertura do Diário, `POST /journeys/current/diary/open`);
  - **busca:** no cliente, sobre o que o Diário já carregou; nenhuma rota devolve um nome não descoberto.
- **Backend da rodada 3 implementado** (rotas e campos em `backend/README.md`); a interface é a rodada 4, acima.

### 2.10 Formatação do texto do chat (narração, fala e ação) e campo de escrita

**Estado:** protótipo aprovado em 2026-11-24 (estilo "A · Simples"), com a aparência de livro de RPG. Vale só para o chat da Cena; o chat do Aduran mantém texto normal (decisão do responsável em 2026-11-30).

- **Convenção de marcas**, a mesma para o Narrador e para o jogador (as marcas são o que o modelo escreve e o jogador digita; a conversão para o visual é só da interface):
  - **Narração**: sem marca, serifa normal.
  - **Fala**: entre aspas, `"assim"`. Aparece **com travessão (—)**, em **itálico**, no mesmo estilo da ação, e **sem aspas**. O travessão **abre** a fala e a **fecha só quando ainda há texto depois dela** no mesmo parágrafo: `Eu pego a maçã e digo — Tu é feio macho.` e `Eu pego a maçã e digo — Tu é feio macho — Em seguida jogo a maçã nele.`
  - **Ação**: entre asteriscos, `*assim*`. Aparece em **itálico**, na mesma cor e estilo da fala, sem marcador.
- **Quem fala**: quando o texto começa com um nome conhecido seguido de dois pontos e uma fala (`Osvaldo: "…"`), a interface mostra um **chip roxo com o nome** (pixel, borda dourada) **acima da fala, sem recuo**, e o chip **abre a ficha do NPC no Diário** (em Conhecidos, já na ficha; item 2.9). Para um NPC de **nome desconhecido**, o chip mostra o **identificador curto em minúscula** ("jovem pastora"), com o nome acessível "Ver a ficha de jovem pastora (nome desconhecido)" (item 2.9). Sem esse prefixo, a fala aparece só com o travessão.
- **Pensamento do personagem não é um tipo de texto do chat**: nem o do jogador nem o dos NPCs é expresso no chat (decisão do responsável, 2026-11-24); não há marca nem estilo para ele.
- **No campo de escrita**: não há barra de botões. Digitar **/** abre um menu com **fala**, **ação** e **ajuda** (a legenda com exemplos): setas escolhem, Enter ou Tab inserem, Esc fecha, e a lista filtra conforme se digita. Fala e ação inserem o par de marcas com o cursor no meio. **Texto sem marca que o jogador escreve conta como ação.** A dica sob o campo diz "Enter envia · Shift+Enter pula linha · / para formatar". (O `@` fica para o `@Aduran`, backlog.)
- **Melhorar texto**: botão com ícone, **à esquerda do botão de enviar**. O modelo analisa o que o jogador escreveu e **reescreve para melhorar a redação**, **sem mudar o que o personagem faz ou diz e sem inventar fatos**; o resultado substitui o texto do campo, com o aviso "Texto melhorado: revise antes de enviar" e **Desfazer**; **não envia sozinho**. Fica desabilitado com o campo vazio, sem modelo ou durante a resposta, e a dica diz o motivo. No protótipo o texto melhorado é um exemplo fixo. É uma chamada extra ao modelo (`NarratorProvider`), sem entrar no histórico.
- **Segurança**: o texto vindo do modelo é **escapado** antes de aplicar as marcas; HTML solto nunca é interpretado.
- **Acessibilidade**: o destaque não depende só de cor (ADR-068); cada tipo difere pela forma (travessão, itálico, chip); o menu **/** e o botão Melhorar texto têm nome acessível e funcionam pelo teclado.
- **Se o modelo esquecer as marcas**, o trecho aparece como narração comum, sem erro; o teste de continuidade pode medir a aderência à convenção.
- Estilos descartados no protótipo: faixa lateral, placa de nome (card) e duas colunas.
- **Estado da implementação (rodada 1, 2026-11-29):** implementado no chat da Cena, menos o chip "quem fala" (depende do registro de NPCs e do Diário; `Nome: "fala"` aparece como texto e a fala só com o travessão). As marcas são lidas por `app/src/screens/journey/messageMarkup.ts` e postas em elementos React (o texto nunca vira HTML); copiar, regenerar, continuar, o motor e o contexto usam o texto original. O Melhorar texto chama `POST /narrator/improve` (`backend/README.md`), que não grava nada; o motor recusa a resposta que cria ou apaga falas ou perde as ações marcadas. A convenção entra nos prompts do Narrador da Cena e da abertura da Cena. O chat do Aduran (Fora de Cena e durante a Cena) mostra as mensagens como foram escritas, sem interpretar as marcas, sem o menu `/` e sem Melhorar texto, com a dica "Enter envia · Shift+Enter pula linha"; o prompt do Aduran não traz a convenção. Diferenças do protótipo:
  - o texto **sem marca do jogador** aparece em **itálico** (conta como ação), como pede a convenção; no protótipo ele ficava em letra normal;
  - quando o travessão **fecha** a fala, o **ponto final, a vírgula ou o ponto e vírgula** antes dele saem (`"Tu é feio macho." Em seguida` vira `— Tu é feio macho — Em seguida`), como no exemplo da convenção; interrogação, exclamação e reticências ficam. O protótipo mantinha o ponto;
  - aspas curvas (`“fala”`) também valem como fala; `**assim**` (negrito do Markdown que o modelo às vezes escreve) aparece como ação; par vazio (`""`, `**`) e marca ainda aberta ficam como texto;
  - o botão Melhorar texto tem nome acessível fixo ("Melhorar texto") e a dica (`title`) diz o motivo quando está desabilitado (campo vazio, sem modelo, resposta do Narrador em curso); enquanto trabalha, o campo fica só leitura e o envio, indisponível. Em erro, a mensagem aparece sob o campo e o texto não muda;

### 2.12 Leitura da resposta da Cena por trechos (proposta, 2026-11-30)

**Estado:** **protótipo aprovado pelo responsável em 2026-11-30** (`prototipos/tela-da-jornada.html`: menu ⚙ → **Leitura por trechos**, ou o painel Protótipo, grupo **Leitura por trechos**: Nova resposta longa, Ligada, Desligada, Gerar devagar). Inspirada no Hidden Door, que, segundo o relato do responsável, não mostra a descrição do narrador de uma vez. É uma versão de **apresentação**: o Narrador escreve o mesmo texto e a interface o mostra aos poucos. A versão **estrutural** (o Narrador gera por batidas, com Reserva de Dados e interrupção do jogador entre elas) fica como ideia futura, com ADR próprio.

- **Só no chat da Cena** (como a formatação do item 2.10); o Aduran continua com texto normal. **Sempre ativa, sem opção para desligar por enquanto** (decisão do responsável em 2026-11-30: o app funciona assim por padrão; uma configuração pode vir depois). Quem quer ler tudo de uma vez usa **Mostrar tudo**.
- **Um trecho por voz:** o Narrador fala um trecho; quando um personagem fala, é outro trecho; se outro personagem responde, é outro; quando o Narrador volta, é outro. Parágrafos seguidos da mesma voz formam um só trecho. **Narração longa também é dividida** (decisão do responsável em 2026-11-30, depois de um teste em que uma descrição de sete parágrafos só do Narrador veio inteira): um trecho do Narrador se fecha quando já passou de cerca de **400 caracteres** e vem outro parágrafo, sempre em limite de parágrafo (um parágrafo nunca é dividido; um parágrafo sozinho acima do limite fica inteiro). Falas de personagem não são divididas por tamanho. Em streaming, um trecho do Narrador fica pronto quando atinge o limite e chega o parágrafo seguinte, quando outra voz aparece ou quando a resposta termina, assim o primeiro trecho de uma descrição longa aparece sem esperar o fim da geração. A **narração curta colada a uma fala** (até 60 caracteres, como "Ele abaixa a voz.") fica com a fala, para não picotar o diálogo. Trechos de personagem aparecem com a barra lateral roxa, o fundo suave e o rótulo de quem fala (item 2.10); trechos do Narrador, em texto normal.
- **Continuar:** o primeiro trecho aparece sozinho. Abaixo do texto, **no meio do chat**, fica o botão **Continuar** (roxo, com a seta, entre dois traços pontilhados), e embaixo dele, pequeno, o link **Mostrar tudo**. **Sem contador, sem marcas de progresso e sem indicar quantos trechos existem.** **Enter** ou **espaço** também continuam (fora do campo de escrita), e o foco fica no Continuar. **Animações (só estas):** (1) **antes do primeiro trecho**, no centro do chat e **sem rótulo nem texto**, uma **pena escrevendo**: a pena de pixel desliza da esquerda para a direita, balançando, e deixa um traço tracejado atrás; repete até o primeiro trecho ficar pronto; (2) **cada trecho novo é "escrito" na tela** (máquina de escrever com cursor piscando), no primeiro e a cada clique em Continuar, com duração proporcional ao tamanho do trecho (de 0,7 a 2,8 s); o cursor some ao terminar; a animação continua mesmo se a tela for redesenhada enquanto o Narrador gera; (3) a **seta do botão Continuar** se movimenta de leve enquanto o botão está ativo. **Durante a escrita, Continuar (ou Enter ou espaço) completa o trecho na hora; o clique seguinte avança.** O campo de escrita só libera depois que o último trecho termina de ser escrito. Com movimento reduzido, nada se anima: o trecho aparece inteiro e a pena fica parada.
- **Campo de escrita bloqueado enquanto houver texto a ler** (decisão do responsável): enquanto o Narrador ainda gera ou existir trecho não lido, o campo fica desabilitado, com o aviso fixo "Continue lendo para poder responder…" e a dica "O campo libera quando você ler tudo · Enter ou espaço continua". Ao mostrar o último trecho, o campo libera e recebe o foco. **Mostrar tudo** (só aparece quando há mais de um trecho pronto) revela o que já foi escrito, mas o campo só libera quando o Narrador termina.
- **Enquanto o próximo trecho ainda não está pronto** (o Narrador continua gerando): o botão **Continuar** aparece **desabilitado e esmaecido**, no mesmo lugar, sem animação; quando o trecho fica pronto, o botão habilita sozinho. Antes do primeiro trecho não há botão, só a pena escrevendo.
- **Histórico, Copiar e Regenerar** usam sempre o texto completo; ao enviar a próxima mensagem, a resposta volta ao texto normal com a formatação do item 2.10, e mensagens antigas e Cenas encerradas aparecem inteiras. Não muda o que é gravado nem o que o motor recebe.
- **Acessibilidade:** o botão é um grupo nomeado, com o nome "Continuar" e a descrição de quem fala a seguir para leitor de tela; o botão desabilitado explica o motivo na dica e no nome acessível. Quem prefere ler tudo de uma vez usa **Mostrar tudo**.
- **Cortes:** o protótipo usa regras simples (prefixo `Nome:`, aspas, asteriscos); com modelos reais isso depende de o Narrador seguir a convenção do item 2.10.
- **A decidir:** (1) se o nome **Continuar** do botão pode coincidir com o **Continuar** que retoma uma resposta interrompida (hoje são botões em lugares diferentes); (2) se o texto sem marcas de um personagem com `Nome:` deve ser sempre tratado como trecho próprio.
- **Estado da implementação (rodada 1, 2026-11-30):** implementado só no frontend (`messageSegments.ts`, `useSceneReading.ts`, `ReadingReply.tsx`), sempre ativo na Cena e sem opção para desligar; texto gravado, Copiar, Regenerar, Continuar, o motor e o backend não mudam. Diferenças do protótipo: o rótulo de quem fala é texto simples (o chip do item 2.10 ainda não existe) e vale para **qualquer** nome com `Nome:` antes de uma fala (não há registro de NPCs), e só quando o parágrafo tem fala (sem fala, o nome fica no texto do Narrador); com o texto real chegando aos poucos, um trecho só fica pronto quando chega depois dele um parágrafo completo de outra voz, quando é narração que passou de 400 caracteres (`SEGMENT_NARRATOR_MAX`) e o parágrafo seguinte começou a chegar, ou quando a resposta termina; só a resposta nova ao vivo (envio, abertura e aceite de proposta) é lida por trechos: **Regenerar** e **Continuar** (retomar) aparecem como antes, com o texto inteiro, e encerram a leitura; durante a escrita do trecho o Continuar fica ativo (completa o trecho), inclusive no último, e Mostrar tudo também aparece; o Continuar indisponível usa `aria-disabled` (continua focável, para Enter e espaço) em vez de `disabled`; o ícone é a seta do app.

### 2.11 Pontos de retorno

No menu de opções (engrenagem do topo direito), o item **Pontos de retorno** abre a mini-tela de salvamentos manuais e automáticos da Jornada (criar, carregar, salvar por cima, renomear, excluir). Detalhes e decisões em `15-jornadas.md`.

### 2.13 Cartão de teste (Reserva de Dados) no chat da Cena

**Estado:** **protótipo aprovado pelo responsável em 2026-12-01 (v6, Popup em pergaminho).** Em `prototipos/tela-da-jornada.html`, painel **Protótipo**, grupo **Teste (Reserva de Dados)**. Regras em `rules/01-mecanica-basica.md` (decisões de 2026-12-01) e `rules/05-vontade.md`; fluxo em ADR-006 e `05-fluxos-e-interacoes.md` (seções 3 e 4); critério visual na skill `henduran-ui` ("Ícone antes de texto"). Testes, números e textos do protótipo são de exemplo (ficha de Ilsa).

**Decisões aprovadas**

*Fluxo*

- O Narrador **propõe** o teste (Atributo, Perícia, Dificuldade de 1 a 6, motivo); o jogador só **confirma ou recusa**; o **motor rola** depois da confirmação; a IA nunca rola. Testes opostos contra NPC ficam fora.
- A mensagem do Narrador que propõe o teste termina com a faixa **Entrar no teste** (d10, título curto, Reserva e Dificuldade em ícones, "Entrar no teste ›"). Ela só aparece depois que a resposta foi lida inteira (leitura por trechos, item 2.12). Se o jogador saiu depois de rolar, a faixa diz **Voltar ao teste** e os dados continuam os mesmos.
- O teste abre num **Popup** modal em pergaminho. **Sair** (✕) ou **Esc** fecham **sem decidir**: o teste continua pendente na mensagem.
- Enquanto o teste está pendente, o **campo de escrita fica bloqueado** ("Entre no teste para continuar…"); o Aduran segue aberto.
- Ao **Aceitar o resultado**, ser **dispensado** ou **desistir**, o Popup fecha; a faixa vira o **registro** (ícone do veredito com o placar, título, dados em miniatura, chama com o número de rerrolagens e **Ver teste**, que reabre em modo leitura); o Log recebe **Teste**, **Vontade** (a cada rerrolagem), **Teste dispensado** ou **Ação desistida**; o Narrador narra o desfecho.
- Depois de rolar, a mensagem que propôs o teste perde o Regenerar; a narração do resultado pode ser regenerada sem rolar de novo. Encerrar a Cena descarta o teste pendente; salvar e retomar o traz igual.

*Popup (v6)*

- Pergaminho `--parch-100` com moldura de três camadas (marrom-escuro, filete dourado entre linhas de papel) e sombra dura; raio zero; só tokens. **Tamanho do conteúdo**, de 440 a 600 px; **a 420 px ocupa a tela**.
- **Título curto centralizado** no topo, em letra de pixel vermelha entre rebites dourados. **Na proposta, só o título**: a frase longa do Narrador vai para a **dica de um ícone ⓘ** ao lado do título (focável; nome acessível "Motivo do Narrador: …"; o cartão também a tem como descrição acessível).
- **✕ de sair no canto superior esquerdo** (32 px, marrom neutro, botão em relevo; "Sair do teste (continua pendente)", "Fechar o teste" no modo leitura, indisponível durante a rolagem). **Veredito no canto superior direito como selo** de 52 px que sai um pouco da moldura, com o placar ("2/3") logo abaixo. Os dois ✕ diferem em lugar, tamanho, cor, forma e papel (o de sair é botão; o do veredito é imagem com dica).
- Proposta: Reserva e Dificuldade como ícones centralizados ("Astúcia 3 + Perceber 2 [−2] = [d10] 3   [alvo] 3 desafiador"); o −2 é uma etiqueta com dica do motivo. Com a Vontade toda agravada, o −2 vale para todas as rolagens **no lugar** do −2 Espiritual (não soma); a Reserva nunca fica abaixo de 1 dado.
- **Dados centralizados**, 64 px (52 px a 420 px), numa bandeja rebaixada, na ordem da rolagem.
- **Botões embaixo, alinhados à direita**: **Confirmar e rolar** e **Recusar**; no resultado, **Aceitar o resultado** e, à direita, **Rerrolar** com **uma chama de Vontade** (sem trilha e sem "1 de Vontade") e o contador dos marcados ("Rerrolar 2").
- **Rolando:** os dados saltam e giram em passos de 90° por cerca de 1 s; com movimento reduzido, o resultado aparece direto.

*Estados*

- **Proposta** (com e sem −2; no mínimo de 1 dado), **rolando**, **resultado** (passou, falhou, par de 10), **Romper Limite**, **toda agravada**, **recusar escrevendo**, **analisando**, **discorda**, **concorda** (registro "dispensado"), **desistiu** e **Ver teste** (modo leitura, sem ações, com a conta, a penalidade, a contestação e as rerrolagens numa linha centralizada).
- **Rerrolagem:** marcar até 3 dados (botões de alternância; o quarto fica indisponível) e pagar 1 de Vontade; repetível. **Trilha cheia:** o botão fica vermelho e a chama vira brasa agravada (Romper Limite: 1 superficial vira agravado), sem linha de aviso. **Toda agravada:** botão indisponível, chama apagada, dica com o motivo.

*Contestação ("Recusar é contestar")*

- Recusar abre no Popup um campo curto **"Por que não precisa de teste?"**, com **Enviar** e **Voltar**; o motivo é **obrigatório** (até 200 caracteres).
- Enquanto o Narrador analisa, aparece a pena escrevendo. **Concorda:** o teste é dispensado, a ação acontece sem rolagem e o Narrador narra. **Discorda:** o cadeado aparece no canto, com o motivo e a resposta, e só **Rolar mesmo assim** (a mesma proposta, sem nova confirmação) e **Desistir da ação** (sem rolagem nem consumo; o campo de escrita volta com "O que Ilsa faz em vez disso?").
- **Uma contestação por teste.** O motivo e a resposta ficam **no Popup** e no registro (balão roxo e pena vermelha), não como mensagens do chat.

*Ícones*

- Estado, custo e resultado como **ícone com forma e cor**, sem texto expositivo: Passou = quadrado verde cheio com ✓; Falhou = quadrado vermelho tracejado com ✕; cadeado = o Narrador manteve o teste; d10 riscado = teste dispensado; voltar = ação desistida; chama azul = 1 de Vontade; brasa = Romper Limite; d10 e alvo = Reserva e Dificuldade; ⓘ = motivo do Narrador.
- Dados: Sucesso cheio, em relevo e com marcador; 1 a 5 vazado e tracejado; 10 de par com moldura dourada e **PAR**; rerrolado com ↻ e **NOVO**; marcado com **MARCADO**.

*Acessibilidade*

- Foco: ao terminar a leitura, na faixa Entrar no teste; ao abrir, no **cartão** (não num botão: um Enter a mais não decide nada); foco **preso** no Popup; Shift+Tab a partir do cartão leva ao ✕. **Esc em camadas:** no campo do motivo, volta à proposta; fora dele, sai sem decidir. O foco volta à faixa (ou ao Ver teste); depois de Aceitar ou Dispensar, vai ao registro; depois de Desistir, ao campo de escrita. O clique no fundo não fecha.
- Região viva própria para o resultado, as rerrolagens, as marcações, o erro do motivo, a análise e as respostas do Narrador.
- Todo ícone de estado tem `role="img"`, nome acessível e dica focável; botões indisponíveis usam `aria-disabled` e explicam o motivo na dica.
- **Contraste AA medido:** título 7,5:1; texto 13,4:1; secundário 7,4:1 (6,9:1 na bandeja); PAR 5,4:1; Aceitar 8,7:1; Romper Limite 7,7:1; Passou 6,3:1; Falhou 7,5:1; −2 6,9:1; foco azul 6,2:1 (5,7:1 na bandeja); ✕ 12,4:1.

**Pendências do motor**

- O **registro da rolagem** (`rules/01`, pendente) deve guardar: proposta (Atributo, Perícia, Dificuldade, motivo), penalidade aplicada, dados, cada rerrolagem com o custo, quem confirmou, a contestação (motivo, resposta, desfecho) e o desfecho (aceito, dispensado, desistido).
- Quando o Narrador **concorda**, a ação é narrada como **sucesso simples** (sem efeito de Sucessos excedentes), como no protótipo: confirmar com a regra.
- No protótipo, as respostas do Narrador à contestação são textos fixos por teste; com o modelo real virão da análise.

**Versões descartadas.** v1: cartão no chat com textos explicativos e recusa sem resposta do Narrador. v2: proposta enxuta, resultado numa linha e a contestação (mantida). v3: ícone antes de texto num cartão de placa escura em toda a largura do chat (o conteúdo foi mantido). v4: cartão centralizado com ornamentos laterais. v5: Popup × Mesa (a Mesa, que trocava a área do chat, foi descartada; o Popup foi refeito em pergaminho na v6).

**Não verificado:** leitor de tela real, Tauri/WebView2, DPI alto e modelo real propondo e analisando testes.

## 3. Estados

- **Jornada sem abertura**: o centro mostra a preparação da Cena inicial; digitação e envio **desabilitados** (ADR-076, item 10); sem modelo, aviso com o caminho para a configuração e **Gerar abertura** desabilitado.
- **Encerrar Cena**: confirmação; depois o resumo aparece na Cena encerrada e no Log, e o centro volta ao Aduran.
- **Telas estreitas**: as colunas viram abas (Arcos, Chat, Ficha).

## 4. Em aberto

- Reflow a 320 px e DPI de 125% a 200% (ADR-068), a verificar na implementação.
- `@Aduran` dentro do chat da Cena (entrega 3b).
- Como o jogador **descobre** os stats de um NPC na história (observação, testes, informações): não definido; a ficha de regras do NPC só será definida na fatia 3 do Astra (o protótipo do Diário mostra só "Ficha de regras: ainda não definida").
