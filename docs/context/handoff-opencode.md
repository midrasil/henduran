# Handoff do opencode — Última Jornada em janela estreita

Atualizado em 2026-12-01. Branch `fix/ultima-jornada-janela-estreita`, [PR #75](https://github.com/midrasil/henduran/pull/75) aberto para revisão.

- `MainMenu.css` oculta o cartão abaixo de 1180 px, inclusive com hover ou foco. Especificação e protótipo do menu alinhados.
- Validação: 20 testes do menu passaram; verificação de redimensionamento no navegador inconclusiva.
- ⭐ Validar no Tauri/Windows: abrir o cartão em janela larga, estreitar e confirmar que ele some e que **Continuar Jornada** segue funcionando.
- Elaborado por: opencode
