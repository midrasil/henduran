# Handoff do opencode — abertura do menu inicial

Atualizado em 2026-11-29. Branch [`docs/abertura-menu-inicial`](https://github.com/midrasil/henduran/tree/docs/abertura-menu-inicial). [PR de entrega](https://github.com/midrasil/henduran/pulls?q=is%3Apr+head%3Adocs%2Fabertura-menu-inicial).

- O protótipo `docs/ui-ux/prototipos/menu-inicial.html` acompanha o menu implementado e simula abertura rápida, espera longa e falha de **A paisagem desperta**.
- O documento `docs/ui-ux/11-menu-inicial.md` registra os estados e identifica a abertura como proposta em revisão.
- Validação: Chrome headless confirmou alinhamento, foco, passagem do ponteiro até o cartão, layout estreito, cenários da abertura e movimento reduzido. `git diff --check` passou.
- ⭐ Revisar a abertura no navegador antes de integrar ao aplicativo e validar no Tauri/Windows.
- Elaborado por: opencode
