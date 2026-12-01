---
name: henduran-ui
description: Regras de UI/UX do Henduran para o designer e o dev. Use ao criar, criticar, prototipar ou implementar qualquer tela, componente ou texto de interface do projeto. Prevalece sobre as outras skills de design deste diretório.
license: Uso interno do projeto Henduran
---

# Henduran UI

Leia o `AGENTS.md` da raiz antes. Esta skill resume as regras de interface já aprovadas; **os documentos em `docs/ui-ux/` e os ADRs prevalecem**. Em conflito com outra skill, vale esta.

## Identidade visual (ADR-069, ADR-068)
- Pixel art feita em CSS: **raio zero**, bordas de **2 a 4 px inteiros**, **sombra dura sem blur**, espaçamento em **múltiplos de 8 px**. Roxo escuro, dourado e pergaminho.
- Use **só os tokens** de `app/src/styles/tokens.css` e os componentes de `app/src/ui/` (guia em `docs/ui-ux/08-guia-de-componentes.md`). Nada de cor, raio ou sombra soltos.
- O texto tem escala própria (`--text-scale`), independente da escala dos elementos.
- Não crie identidade visual nova: a do jogo já está definida. Gradientes decorativos, cartões arredondados e animação de entrada em tudo estão fora do estilo.

## Acessibilidade (obrigatória)
- Contraste WCAG 2.2 AA (4,5 para texto normal; 3 para texto grande, bordas de controle e foco). Os pares estão verificados em `tokens.test.ts`; par novo entra lá.
- Tudo funciona por **teclado**, com foco visível; abas com `role="tab"` e `aria-selected`; diálogos com foco inicial no botão seguro e Esc fechando só o que está por cima.
- Botões **só de ícone** levam dica e nome acessível. Imagem ou glifo decorativo vai com `aria-hidden`, e o rótulo fica no contêiner.
- Respeite movimento reduzido, janela estreita e DPI alto. Tauri real, leitor de tela e DPI ainda **não foram verificados** no projeto: diga isso em vez de afirmar que passou.

## Regras do jogo que mudam a interface
- **O que a personagem não sabe aparece como desconhecido**, nunca como texto do motor. Nome não descoberto: glifos ilegíveis com `aria-label="Nome desconhecido"`; no resto da tela, o identificador curto (o estilo exato do identificador, itálico ou minúscula com glifos, está **em aprovação** no protótipo do Diário: não trate nenhum dos dois como regra). Bloco de ficha não descoberto: "Você ainda não sabe." Revelar (espiar) é spoiler, só da interface, e pede o popup "Tem certeza?".
- Um campo guarda **uma coisa**: o campo Nome tem só o nome; identificador, descrição e papel ficam na aba "O que sei" do NPC.
- A IA propõe e o motor valida: a interface nunca mostra como fato o que o motor não aplicou. Regenerar a resposta desfaz o que ela registrou.
- Chat e Narrador são o centro; mapa, grid e economia são auxiliares. Não presuma que toda Cena é combate.
- Texto de interface em português, voz direta, ação com o mesmo nome em todo o fluxo ("Salvar" gera "Salvo"). Erro diz o que houve e como resolver.

## Processo
- **Tela nova ou redesenho grande só vai ao dev a partir de protótipo navegável aprovado** (`docs/ui-ux/10-prototipagem.md`): HTML único em `docs/ui-ux/prototipos/`, com os tokens do app, dados realistas do Henduran, painel **Protótipo** separado da tela e variações lado a lado quando houver dúvida.
- O protótipo **não é copiado para o app** e não decide regra ou dado: o que for novo entra como **proposta marcada** para aprovação.
- Diferenças entre protótipo e implementação são **reportadas**, não decididas em silêncio, e registradas no documento da tela.
- Verifique de verdade: navegador headless, capturas, console sem erros, janela estreita. Não afirme teste que não rodou.
