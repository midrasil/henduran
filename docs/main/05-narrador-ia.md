# 05 — Narrador IA

**Status:** requisitos funcionais e limites de autoridade. Não define prompts definitivos nem APIs.

## 1. Papel

O Narrador IA é o principal mediador da experiência do Henduran. Conduz a ficção, interpreta NPCs, descreve lugares e acontecimentos, improvisa situações coerentes e reage às decisões do jogador. Deve servir à Jornada, à Ambição e ao Desejo do personagem sem impor um roteiro fixo.

## 2. Dois contextos de conversa

### Fora de Cena

Diálogo direto entre jogador e Narrador: explicações, dúvidas, planos, consulta de informações e orientação durante exploração. Mensagens dessa conversa não são automaticamente falas/ações do personagem nem justificam, sozinhas, mudanças de estado.

### Em Cena

Chat contextualizado em uma situação específica. O Narrador representa o ambiente e os NPCs; o jogador declara ações e falas do personagem. Uma Cena pode iniciar por vontade do jogador, por NPCs, por consequências anteriores ou por eventos procedurais. Uma Cena não precisa envolver combate.

## 3. Regras e autoridade

O motor é a autoridade sobre ficha, testes, inventário, efeitos, rolagens, recursos, posição tática e fatos persistentes oficiais. O Narrador pode propor operações por ferramentas validadas; não pode assegurar um resultado mecânico sem retorno do motor. A liberdade de narrativa deve permanecer ampla dentro dessa fronteira.

O Narrador não escolhe ações voluntárias do personagem do jogador e não deve alterar estados por insinuação textual.

## 4. Contexto e memória

O contexto de uma geração deve priorizar:

1. regras relevantes **da wiki própria Henduran**, não regras originais conflitantes do Astra;
2. estado oficial pertinente e informação que o Narrador pode conhecer;
3. resumo da Jornada e sua Ambição/Desejo;
4. contexto ativo da Cena (participantes, lugar, situação e mensagens recentes);
5. memória recuperada de fatos antigos relevantes, com procedência e confiabilidade.

Memória narrativa e estado oficial são diferentes. Rumores, suposições, mentiras de NPCs e fatos confirmados não podem ser misturados indistintamente. A troca de LLM não pode apagar a continuidade do mundo.

**Quadro da Cena — fatia 1 implementada (2026-11-30, só backend; ADR-078, "Nota de implementação").** O motor guarda o estado narrativo da Cena aberta (lugar, momento e clima; quem está presente, com postura, posição, o que segura e humor; fios em aberto), com procedência "narrada" e sem números de regra. Depois de cada resposta concluída do Narrador da Cena (inclusive a abertura da Cena), uma chamada pequena com JSON de esquema fixo propõe as mudanças, em segundo plano; o motor valida (tamanhos, nomes que existem no Quadro, na Cena ou no texto, linhas corrigidas intocadas) e grava. O Quadro entra no fim do prompt do Narrador da Cena com a regra "se o texto contradiz o Quadro, o Quadro vence"; o Aduran não o recebe. Ainda sem painel, correção pelo jogador nem dúvida de continuidade.

## 5. Skills

Skills podem fornecer instruções especializadas de interpretação, estilo, geração de acontecimentos ou consulta, mas **não substituem o motor de regras**. Estudar o sistema `SKILL.md` do Caliope como referência. **Decidido em 2026-11-24** (ADR-078, item 7): skills por Cena, até 3, texto completo das ativas, modo automático (filtro por código no acervo local e escolha do modelo) e manual, prioridade abaixo das regras e do Cânone. **Idioma:** instruções e skills em inglês, resposta em português (ADR-079). Política de scripts: **nunca executados**. Conteúdo de skill importado não deve ter permissão implícita para executar código ou alterar arquivos.

## 6. Modelos

- **Local:** baixar/importar modelos compatíveis, gerenciar GGUF, carregar/descarregar e apresentar indicadores de compatibilidade de hardware.
- **Online:** permitir provedores por API key e configurações próprias, deixando explícito quando dados da narrativa são enviados ao provedor.
- **Independência:** mesmo protocolo lógico de mensagens, streaming, erros e ferramentas para modelos diferentes, com tratamento para capacidades distintas.

O produto deve funcionar como uma aplicação desktop, sem exigir navegador nem serviço de IA online quando um modelo local adequado estiver disponível.

## 6.1 Narrador que preenche dados (Nova Jornada)

Implementado em 2026-11-24 (ADR-077, item 3): `POST /narrator/fill` (contrato em `backend/README.md`). O serviço monta o contexto (Mundo escolhido, lugar inicial, o que o jogador já preencheu, a descrição da Jornada e a ideia opcional) e pede ao `NarratorProvider` uma resposta com **esquema JSON fixo** por tipo de pedido (`field`, `missing`, `attributes`, `skills`, `history`). **A IA propõe, o motor valida**: textos pelos limites da criação, Atributos e Perícias pela distribuição do catálogo (os já escolhidos ficam fixos no esquema), História por HTML saneado com o limite de 4.000 caracteres de texto puro. Resposta inválida volta ao modelo com o motivo, até 2 novas tentativas. Cancelável, com tempo limite de 120 s e erros explícitos; nada é gravado (o cliente aplica no formulário e oferece Desfazer).

## 6.2 Convenção de formatação do texto

No chat da Cena, o Narrador e o jogador escrevem com marcas leves (`"fala"` e `*ação*`); o resto é narração, e `Nome: "fala"` indica quem fala (`09-tela-da-jornada.md`, item 2.10). O prompt do Narrador da Cena deve dizer a convenção em poucas linhas (custo de tokens desprezível) e que **pensamentos de personagens não são expressos no chat**. A formatação é só visual: o motor e o extrator tratam o conteúdo, e o texto do modelo é sempre escapado. O chat do Aduran mantém texto normal, sem a convenção no prompt (decisão do responsável em 2026-11-30).

**Melhorar texto (jogador):** chamada extra e pequena ao modelo que reescreve a mensagem do jogador sem mudar o que o personagem faz ou diz e sem inventar fatos; o jogador revisa antes de enviar e pode desfazer. Não faz parte do histórico nem do contexto da Cena.

## 7. Comportamentos a validar

- Narrador mantém identidade e personalidade de NPCs ao longo de Cenas diferentes.
- Narrador não transforma perguntas Fora de Cena em ações fictícias.
- Solicitações de teste não resultam em rolagem inventada.
- Compra de item só altera recursos após operação válida.
- Memória não cria retroativamente fatos que contradizem o estado oficial.
- Mudanças de modelo e de janela de contexto preservam a Jornada.
- O modelo segue a convenção de marcas (fala e ação) e não expressa pensamentos no chat.
- "Melhorar texto" preserva o que o personagem faz e diz e não inventa fatos.
- Resposta interrompida, erro de inferência ou retry não duplicam transações.

## 8. Pendências

- Política exata de confirmação e contestação.
- Contratos e schemas de ferramentas.
- Medir o custo em tokens dos prompts em inglês e em português e testar a aderência ao idioma (ADR-079).
- Roteamento de contexto, memória, resumos e possíveis embeddings.
- Suspender e reabrir Cenas. A abertura (inclusive a Cena inicial da Jornada) e o encerramento no MVP estão no ADR-076.
- Estratégia para minimizar alucinações em modelos locais menores: **proposta no ADR-078** (Quadro da Cena, Cânone, fichas de NPC, compactação, orçamento de tokens e pergunta de continuidade), aguardando confirmação.
- Extensão do suporte a serviços de API que não implementam ferramentas de forma uniforme.

## 9. Frentes futuras (não fazem parte do MVP)

### 9.1 Modelo ajustado ao Henduran (LoRA)

**Estado:** ideia registrada em 2026-11-29; nenhuma decisão tomada.

- **O que se ajustaria:** o uso das funções do sistema, não a aplicação das regras. Exemplos: saber quando uma ação pede rolagem, qual Atributo ou Convicção se aplica, que Dificuldade propor, quando propor Cena, passagem de tempo ou mudança de estado; emitir propostas e marcações (`[[propor_cena]]`, Quadro da Cena, extrator de estado) no formato certo; narrar em português no tom do Henduran; usar o vocabulário do Astra adaptado.
- **O que continua no motor:** rolar dados, calcular resultados, validar propostas, atualizar e persistir estado. O princípio "a IA propõe, o motor valida e aplica" não muda; o ajuste só reduz a taxa de propostas ruins.
- **Alternativas mais baratas a tentar antes:** saída estruturada do llama.cpp (gramática ou `json_schema`) para garantir o formato; regras e exemplos em prompt e skills.
- **Desenho provável:** adaptador LoRA sobre um modelo base, distribuído junto do GGUF (o llama.cpp carrega adaptadores), treinado em pares (situação → proposta correta) **gerados e verificados pelo motor**, que conhece o resultado certo de cada cenário.
- **Condições para começar:** regras do MVP congeladas (cada mudança invalida parte dos dados); conjunto de avaliação (teste de continuidade do ADR-078 e teste de idioma do ADR-079); licença do modelo base que permita derivados e distribuição; se houver dados sintéticos de outro modelo, conferir os termos de uso dele; se houver transcrições reais, consentimento e remoção de dados pessoais.
- **Critério para decidir:** só se, depois de medir os modelos existentes, os erros restantes forem de julgamento sobre o sistema e de formato, e não de regra ou de continuidade.

### 9.2 Referência: Hidden Door

Plataforma de RPG narrativo com narrador de IA em mundos de ficção licenciados (online, multijogador). Os detalhes técnicos não são públicos; o que a imprensa descreve (GamesBeat, PC Gamer, AI Game Changers, TechCrunch, Game Developer; consultados em 2026-11-29): entradas livres do jogador mapeadas para um estado de jogo estruturado (personagens, lugares, itens, relações); narrativa dividida em muitas tarefas pequenas de IA, combinando "beats" narrativos e um banco de tropos; regras do mundo impostas ao narrador, que também imita o estilo do autor. **Não se sabe qual LLM ou motor eles usam.**

Ideias que valem para o Henduran, sem copiar nada: (1) tarefas pequenas em vez de um prompt gigante, coerente com o Quadro da Cena e o extrator do ADR-078 e com janelas curtas de modelos locais; (2) um banco de tropos e situações como ferramenta de variedade para eventos procedurais (poderia virar acervo ou skills próprios); (3) regras do mundo como restrição explícita, coerente com o Cânone. O Henduran difere em ser solo, local e com sistema de regras mecânico próprio (Astra adaptado).
