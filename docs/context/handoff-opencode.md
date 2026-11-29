# Handoff do opencode — abertura do menu inicial

Atualizado em 2026-11-29. Branch `feat/abertura-menu-inicial`. [PR de integração](https://github.com/midrasil/henduran/pulls?q=is%3Apr+head%3Afeat%2Fabertura-menu-inicial). O protótipo foi aprovado e o [PR #55](https://github.com/midrasil/henduran/pull/55) foi integrado à main.

- **A paisagem desperta** integrada em `app/src/screens/MainMenu.tsx` e `app/src/screens/menu/MainMenu.css`: aviso após 2,5 s, menu disponível assim que o serviço conecta e aviso de erro visível em caso de falha.
- Validação: 32 testes direcionados, typecheck, build e `git diff --check` passaram. Chrome headless com serviço simulado confirmou estabilidade do título e rodapé, foco, clique e movimento reduzido.
- ⭐ Validar no Tauri/Windows com `npm run tauri dev` em `app/`, incluindo a legibilidade em janela estreita.
- Elaborado por: opencode
