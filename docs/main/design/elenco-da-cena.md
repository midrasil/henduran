# Elenco da Cena: regras e tabelas de sorteio

- **Estado:** **aprovado pelo responsável** (2026-11-30), com as recomendações da seção 7.
- **Base:** ADR-080 (agentes internos do motor, aprovado em 2026-11-30) e ADR-078, item 6 (fichas de NPC).
- **O que é:** o que o motor faz **por código**, sem IA, para montar o elenco da Cena e sortear os ingredientes de cada NPC novo. A ficha narrativa é escrita depois pelo agente **Criador de NPCs**. Quando o agente falha ou o perfil leve está ligado, a ficha sai só destas tabelas.
- **Sem regra de jogo:** nada aqui é atributo, perícia ou valor do Astra. Os Stats aguardam a fatia 3.

## 1. Montagem do elenco

O motor monta o elenco ao preparar a Cena: no aceite da proposta de Cena do Aduran ou ao abrir a Cena inicial.

- **Tamanho:** **alvo de 2 NPCs, no máximo 3** (ADR-080).
- **Ordem de preenchimento:**
  1. **participantes citados na proposta** da Cena que já existem no registro;
  2. **NPCs ligados ao lugar** (onde costumam estar), começando pelo visto mais recentemente;
  3. **NPCs novos**, sorteados por estas tabelas, até chegar ao alvo.
- Um participante citado na proposta que **ainda não existe** vira NPC novo, com o nome da proposta (o sorteio cobre o resto).
- **NPC novo fica ligado ao lugar da Cena** ("onde costuma estar"), para ser reaproveitado na próxima visita.
- **Semente:** semente da Jornada + id da Cena. A mesma Cena sorteia sempre o mesmo elenco.
- **Improvisados:** quem o Narrador cria no meio da Cena é registrado pelo extrator (nome e papel). O motor sorteia o resto pelas seções 3 a 6 e liga o NPC ao lugar da Cena.

## 2. Papel por tipo de lugar

Os tipos são os do gerador de mundo. Lugares criados na Jornada (texto livre) são ligados ao tipo pela palavra-chave do tipo. Sem correspondência, vale **Genérico**. Sorteio uniforme, sem repetir o papel de quem já está no elenco quando der.

| Tipo | Papéis |
|---|---|
| vila | lavrador, ferreiro, curandeira, taberneiro, ancião da vila, pastor |
| aldeia | caçador, tecelã, chefe da aldeia, contador de histórias, coletora de ervas, criança curiosa |
| cidade | mercador, guarda da cidade, escriba, artesão, mendigo, nobre menor |
| porto | marinheiro, pescador, estivador, capitão, contrabandista, dono de armazém |
| fortaleza | soldado, sargento, ferreiro de armas, cozinheiro da guarnição, prisioneiro, mensageiro |
| mosteiro | monge, noviço, abade, copista, peregrino, herbanário |
| estalagem | estalajadeiro, cozinheira, viajante, bardo, cavalariço, hóspede misterioso |
| mina | mineiro, capataz, carregador, ferreiro, dono da mina, curandeiro |
| floresta | lenhador, caçador, eremita, guarda-florestal, fora da lei, coletora de ervas |
| vale | pastor, lavrador, moleiro, viajante, guia, sentinela |
| montanha | guia, pastor de cabras, eremita, mineiro, caçador, sentinela |
| pântano | pescador, coletora de ervas, barqueiro, eremita, caçador de rãs, contrabandista |
| ruína | saqueador, estudioso, eremita, guardião, peregrino, viajante perdido |
| Genérico | viajante, mercador ambulante, guarda, peregrino, artesão, morador |

## 3. Pessoa

- **Faixa de idade:** jovem, adulto, maduro, idoso (adulto e maduro com o dobro do peso). Papéis como "criança curiosa" fixam a idade: "criança curiosa" fixa a faixa **criança**, que só existe por papel (não é sorteada), e "ancião da vila" fixa **idoso** (aceito pelo responsável em 2026-11-30).
- **Gênero:** mulher ou homem, meio a meio. Serve para a concordância do texto em português. Papéis no feminino ("curandeira", "tecelã") fixam mulher; o agente ajusta o papel ao gênero sorteado ("curandeiro"). Sem o agente, o motor ajusta pelos pares masculino/feminino dos papéis das tabelas (`ROLE_FEMININE_FORMS`, em `backend/henduran/narrative/cast_tables.py`); papéis sem par ficam como estão. Nos improvisados, o gênero vem do texto quando ele deixa claro (extrator); só sem isso é sorteado.
- **Nome:** gerador de mundo (`make_name`), único na Jornada. O agente não troca o nome.

## 4. Traços: dois eixos, um polo de cada

Para dois traços nunca se contradizerem, o motor sorteia **2 eixos diferentes** e **um polo** de cada.

| Eixo | Polo A | Polo B |
|---|---|---|
| fala | falador | calado |
| confiança | desconfiado | crédulo |
| humor | bem-humorado | rabugento |
| coragem | corajoso | medroso |
| honestidade | franco | dissimulado |
| generosidade | generoso | avarento |
| paciência | paciente | impaciente |
| fé | devoto | cético |
| ambição | ambicioso | acomodado |
| orgulho | orgulhoso | humilde |
| calor | caloroso | frio |
| curiosidade | curioso | indiferente |
| ordem | metódico | desleixado |
| temperamento | calmo | esquentado |
| lealdade | leal | interesseiro |
| gosto por fofoca | fofoqueiro | discreto |

## 5. Atitude inicial com a personagem do jogador

Cordial, neutra ou desconfiada (neutra com o dobro do peso). É ponto de partida narrativo, não regra. Muda com a história (memórias e relações da ficha).

## 6. Reserva por tabela (perfil leve ou falha do agente)

Sem o agente, a ficha leva só o sorteado acima e mais um item de cada tabela abaixo. Os campos sem tabela (fala de exemplo, segredo) ficam vazios.

- **Quer:** dinheiro para a família; ser respeitado; sair daqui; proteger alguém; descobrir uma verdade; vingar uma ofensa; paz e sossego; subir de posição; reaver algo perdido; ser lembrado.
- **Teme:** a fome; perder o que tem; ser descoberto; a guerra; os mortos; os poderosos; ficar sozinho; a doença; o desconhecido; envelhecer sem nada.
- **Trejeito:** mexe nas mãos quando fala; evita olhar nos olhos; ri alto demais; fala baixo; repete a última palavra dos outros; mastiga alguma coisa; coça a barba ou o queixo; gesticula muito; suspira antes de responder; sempre ocupado com algo.

## 7. Decisões e pendências (responsável, 2026-11-30)

- **Gênero:** só mulher e homem **por enquanto**; outros gêneros podem entrar depois.
- **Pesos por papel** (um ferreiro por vila, por exemplo) e limite de NPCs ligados a um lugar: **depois do teste com modelo real**.
- **Ligar papéis às religiões e ao tom do Mundo:** **depois**; o agente já recebe o Mundo resumido e adapta a ficha.
