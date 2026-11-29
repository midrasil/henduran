# 11 — Menu inicial (redesenho)

**Data:** 2026-11-23
**Estado:** menu **aprovado pelo responsável em 2026-11-23** na primeira rodada do protótipo e **implementado em 2026-11-23** (`app/src/screens/MainMenu.tsx` e `app/src/screens/menu/`). A abertura *A paisagem desperta* também foi aprovada visualmente e integrada (seção 6).
**Protótipo de referência:** [`prototipos/menu-inicial.html`](prototipos/menu-inicial.html) (botão **Protótipo**: período, situação, serviço e modelo, animação). Processo em [`10-prototipagem.md`](10-prototipagem.md).
**Substitui:** a parte do menu em `esbocos/ANALISE-ESBOCOS.md` (seção 2.1) e o layout atual de `app/src/screens/MainMenu.tsx`.
**Relacionados:** `07-ambiente-dia-noite.md` (céu), `09-tela-da-jornada.md` (mesma linguagem visual), `ESCOPO-MVP.md` (item 1).

## 1. Princípios

- **Simetria e eixo central**: título e botões centralizados; nada empurra os botões para fora do centro.
- A tela é uma **paisagem viva** em pixel art, com o período do dia da última Jornada jogada (como hoje, `07-ambiente-dia-noite.md`).
- **Modelos não é um botão do menu**: o acesso fica no indicador do rodapé.

## 2. Regiões

O quadro abaixo descreve o menu revelado; a seção 6 substitui o estado de inicialização das seções 2 e 5.

```
┌⌐ estandarte                                             estandarte ¬┐
│          ✦  H E N D U R A N  ✦                                      │
│          ── ◆ ──  Jornada solo de fantasia com Narrador IA          │
│                 [★ Continuar Jornada ]   ┌ Última Jornada ───────┐  │
│                 [⚔ Nova Jornada      ]   │ (retrato) nome, lugar │  │
│                 [▤ Jornadas          ]   │ período e data, Cena  │  │
│                 [⇥ Sair              ]   └ salvo há 2 h  Ver todas┘  │
│  castelo  ~~~ paisagem animada ~~~                         castelo  │
└ ✦ Henduran · v0.0.1          ◆     ● Conectado · modelo pronto · Modelos ▸ ┘
```

1. **Fundo**: céu do período em tela cheia (o mesmo desenho de `sky.ts`), relevo distante, colinas, árvores no primeiro plano e **um castelo em silhueta de cada lado** (simetria), com janelas acesas à noite e no entardecer. Uma vinheta escura nas bordas dá foco ao centro.
2. **Animação** por período, em passos de pixel (cerca de 10 quadros por segundo): nuvens passando (dia), estrelas piscando (noite, madrugada), pássaros (manhã, tarde), vaga-lumes (entardecer, noite). Tudo **parado com `prefers-reduced-motion`** (ADR-068).
3. **Decoração**: cantos dourados em pixel na moldura da tela; **dois estandartes** pendurados nas laterais, balançando de leve (somem em telas estreitas); brilho ocasional na marca do título.
4. **Título**: "Henduran" grande em serifa dourada com sombra em degraus, **rosa dos ventos em pixel dos dois lados**, filete pontilhado com losango e o subtítulo.
5. **Botões no eixo central** (coluna fixa de cerca de 320 px): **Continuar Jornada** (destaque roxo), **Nova Jornada**, **Jornadas**, **Mundos** (acrescentado em 2026-11-24, ver a nota abaixo), **Sair**; ícone em pixel à esquerda, texto centralizado, losangos dourados nas duas pontas ao passar o mouse ou com foco, **gap de 16 px (`--space-2`) entre os botões e nenhuma sombra externa** (só moldura e bisel em pixel). Continuar fica desabilitado sem Jornada utilizável; os quatro primeiros, enquanto o serviço inicia.
6. **Cartão "Última Jornada"** preso **à direita da coluna**, com o topo alinhado ao de **Continuar Jornada** e altura definida pelo conteúdo, sem deslocar o eixo. Em telas largas, aparece ao passar o ponteiro ou focar **Continuar Jornada** e continua aberto durante a interação com o cartão. O pergaminho traz retrato (ou iniciais), nome da Jornada, personagem, lugar e Mundo, **período e data no calendário do Mundo**, a **Cena em andamento** (se houver, em uma linha que usa toda a largura do corpo) e "salvo há…", com "Ver todas" (abre Jornadas). Estados: carregando…, serviço iniciando, erro do serviço e Jornada danificada (aviso com o caminho para Jornadas) mantêm o painel; **sem Jornada, ele não aparece**.
7. **Rodapé**: à esquerda a versão; no centro um losango; à direita o **indicador do serviço e do modelo**, clicável, que **abre Modelos**. Os dois lados usam o mesmo tratamento visual — ícone/LED + texto, sem caixa — e `Modelos ▸` fica visível como pista de clique: luz verde "Conectado · <modelo> pronto · Modelos ▸", vermelha "Conectado · nenhum modelo carregado · Modelos ▸", amarela piscando "Iniciando o serviço · aguarde · Modelos ▸".
8. **Telas estreitas** (abaixo de 1180 px): o cartão fica visível e centralizado abaixo dos botões, sem depender de foco ou ponteiro; estandartes somem. Até 640 px, a versão e o indicador de serviço ficam empilhados no rodapé.

## 3. Dados que faltam no serviço

O cartão precisa, no resumo da Jornada (`GET /journeys`), de: **retrato** (para mostrar sem abrir a Jornada), **data no calendário do Mundo** e **título da Cena em andamento**. **Feito:** cada item da lista traz `calendar` (o mesmo formato de `GET /journeys/current`), `current_scene_title` ("Cena N" sem título; `null` Fora de Cena) e `portrait` (`{crop, url_path}`), lidos em modo somente leitura e só para Jornadas com `status` `ok`; a imagem vem de `GET /journeys/{id}/portrait`, sem abrir a Jornada (contrato em `backend/README.md`). Campos novos e opcionais: clientes antigos continuam funcionando.

## 4. Fora deste desenho

- **Configurações** e **Créditos** (do esboço) entram quando essas telas existirem.
- Ilustrações desenhadas à mão continuam fora do MVP (ADR-069): tudo é desenhado em código.

## 5. Implementação (2026-11-23): diferenças e decisões

- **Paisagem** (`screens/menu/landscape.ts`, `MenuLandscape.tsx`): as cores do céu vêm de `sky.ts` (bandas, astro, estrelas, nuvens, relevo); o astro é menor e mais alto que na faixa do céu, como no protótipo, e as colinas do meio, as janelas acesas, os pássaros e os vaga-lumes são próprios do menu. As janelas dos castelos acendem na madrugada, no amanhecer, no entardecer e à noite, **como no protótipo** (o texto da seção 2 cita só noite e entardecer). A animação roda a 10 quadros por segundo só com a janela visível e fica parada com `prefers-reduced-motion` (estrelas e vaga-lumes acesos, nuvens e pássaros parados).
- **Castelos e astros** (ajuste depois da inspeção visual): no protótipo, o castelo da direita ficava atrás do cartão, a lua e o sol da tarde encostavam no título e o sol do entardecer se escondia atrás do cartão. Na implementação, em telas largas os castelos vão para fora do cartão (simétricos; entre 1180 e cerca de 1330 px encostam na borda com a torre virada para fora), a base de cada castelo desce até o chão da colina (nada flutua em encosta) e os astros ficam nas laterais: lua da noite e sol da tarde a 84% da largura, sol da manhã a 16%, sol do amanhecer e do entardecer se pondo à esquerda, atrás das colinas.
- **Botões**: o componente `Button` do app (foco, desativado e carregando), com o desenho do protótipo por cima (degradê, ícone à esquerda, texto centralizado, losangos nas pontas). **Sair** só aparece dentro do Tauri (no navegador não há como fechar), como antes.
- **Cartão**: `Panel` de pergaminho com o retrato (`Portrait` pequeno, 64 px, no lugar de 88 px) ou as iniciais; a data usa o mesmo texto da barra da Jornada ("12 de Alvorim, Solário · Ano 476"). "Salvo há…" mostra minutos, horas ou dias (até 30 dias; depois, a data), com a data completa no `title`. Sem Jornada, nenhum cartão é renderizado e o texto de convite deixa de existir; **Nova Jornada** continua no menu. Jornada não utilizável: o aviso da lista de Jornadas e o caminho para **Jornadas**. Serviço iniciando: "Preparando o serviço local…"; erro do serviço: aviso curto (o detalhe fica no rodapé).
- **Rodapé**: à esquerda "Henduran · v<versão>" (a versão do app, não "Alpha 0.4"); à direita o mesmo tratamento visual, sem caixa: LED + "Conectado · <detalhe> · Modelos ▸". O detalhe é verde "<modelo> pronto" (com o provedor de teste, "provedor fake pronto", como na barra da Jornada), amarela piscando "Iniciando o serviço", "carregando o modelo…" ou "baixando o motor de IA…", vermelha "nenhum modelo carregado" ou erro do serviço. `Modelos ▸` permanece visível como pista de clique; o nome acessível continua "Conectado, <detalhe>. Abrir Modelos". A barra de status antiga não aparece mais no menu.
- **Telas baixas** (até 820 px de altura): título menor e menos espaço em cima; se ainda faltar altura, a área central rola e o rodapé fica fixo.

## Nota: botão Mundos (2026-11-24)

Por decisão do responsável, o menu ganhou o botão **Mundos**, entre **Jornadas** e **Sair**, com o ícone de globo, que abre a tela de Mundos (`13-mundos.md`). Ele não estava no protótipo aprovado; a tela de Mundos é um modelo inicial provisório e o protótipo dela (previsto para 2026-11-25) pode rever a posição e o ícone do botão.

## 6. Abertura — A paisagem desperta (aprovada e integrada)

O responsável aprovou visualmente o [protótipo do menu](prototipos/menu-inicial.html), incorporado pelo PR #55. Para rever os cenários, selecione **Protótipo → Abertura**; o painel fecha para deixar a cena livre.

| Cenário | O que aparece |
|---|---|
| Abertura rápida | A paisagem, a moldura e o título já estão no lugar. Na área central, a rosa dos ventos dourada ganha brilho em passos de pixel, acima de “Abrindo os caminhos…”. Botões e cartão ficam ocultos durante a espera. |
| Espera longa | Ao completar 2,5 s ainda em inicialização, o mesmo quadro ganha a linha “O serviço local ainda está iniciando.”, sem barra ou porcentagem. |
| Falha | O emblema sai de cena e o menu volta a exibir o aviso “O serviço local não respondeu. Veja o aviso no rodapé.” e o indicador de erro. **Sair** continua disponível onde já existe. |

No app, só `backend.kind === "starting"` exibe a abertura. A paisagem e o título permanecem montados, e o rodapé mantém a versão e reserva o espaço do indicador, que fica oculto durante a espera. Ao conectar, os botões aparecem com uma entrada breve em opacidade e já podem receber foco e ser usados, conforme as regras normais do menu (por exemplo, **Continuar Jornada** exige uma Jornada utilizável). Na falha, o aviso do cartão já fica visível sem passar o ponteiro. O brilho do emblema e a entrada dos botões são desativados com `prefers-reduced-motion` ou `.motion-reduced`.

Os tempos de 0,9 s, 8 s e 1,6 s servem só para reproduzir os cenários no HTML. No jogo, o estado real do serviço encerra a abertura e cancela o temporizador do aviso, sem duração mínima e sem esperar a lista de Jornadas, um modelo ou o fim da animação.
