# Handoff do opencode — Protótipo v2 da Tela da Jornada

Atualizado em 2026-12-02. Branch `docs/jornada-sem-cartao-periodo`, entrega para revisão após a integração do [PR #80](https://github.com/midrasil/henduran/pull/80).

- Protótipos: [`tela-da-jornada-v2-designer.html`](../ui-ux/prototipos/tela-da-jornada-v2-designer.html) para a rodada da Cena e [`tela-da-jornada-v2.html`](../ui-ux/prototipos/tela-da-jornada-v2.html) como referência inicial da ficha.
- Cena: rolagem no painel central, escrita integrada ao histórico, quatro sugestões simuladas editáveis e chat flutuante do Narrador em todas as abas. Validação no Edge headless em 1280 × 900 e 420 × 820; sem integração com modelo real.
- Último ajuste: cartão de período e dia removido do cabeçalho comum a todas as abas. `git diff --check` passou e a busca pelos seletores do cartão não encontrou referências.
- ⭐ Conferir o cabeçalho nas seis abas em janela larga e estreita. A revisão visual está pendente.
- Elaborado por: opencode
