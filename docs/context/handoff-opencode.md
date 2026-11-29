# Handoff do opencode — estado atual dos ajustes e tarefas menores

Atualizado em 2026-11-29. Branch de entrega: `fix/alinhamento-ultima-jornada`. PR #54: https://github.com/midrasil/henduran/pull/54. Merge na `main` não autorizado.

## Estado

- O cartão **Última Jornada** fica alinhado pelo topo com **Continuar Jornada**, sem acompanhar verticalmente o botão **Sair**.
- Em telas largas, o cartão fica oculto por padrão e aparece ao passar o ponteiro ou focar **Continuar Jornada**; permanece interativo ao mover o ponteiro para o cartão.
- O cartão voltou à altura natural e a informação **Em Cena** usa a largura total disponível. Em telas estreitas, permanece visível abaixo dos botões porque não há hover confiável.

## Artefatos e validações

- Código: `app/src/screens/MainMenu.tsx` e `app/src/screens/menu/MainMenu.css`.
- Validações realizadas: `npm test -- --run src/screens/MainMenu.test.tsx` (17 testes), `npm run typecheck` e `git diff --check` passaram.

## Pendências

- Revisão manual no Tauri/Windows para confirmar a transição hover, a passagem do ponteiro do botão ao cartão, o foco por teclado e a apresentação em janela estreita.

## Próximo passo recomendado

⭐ Revisar o PR #54 visualmente no Tauri; fazer merge apenas após aprovação explícita.

- Elaborado por: opencode
