# Origem das skills de agentes

Skills de **método** para o designer e o dev do Henduran (não confundir com as skills do Narrador em `backend/henduran/data/skills/caliope`). São instruções para o modelo: foram lidas por inteiro antes de entrar e não têm scripts. Cada pasta mantém o `LICENSE` da origem. Escolhidas em 2026-11-30.

| Pasta | Origem | Licença | Commit | Alterações |
|---|---|---|---|---|
| `accessibility-inclusive-design` | https://github.com/hueyexe/frontend-agent-skills | MIT | 2841c079dd | nenhuma |
| `frontend-ui-engineering` | https://github.com/addyosmani/agent-skills | MIT | e997ac5b9a | nenhuma |
| `game-ui-design` | https://github.com/omer-metin/skills-for-antigravity | Apache-2.0 | e8dcf4e873 | só `SKILL.md` e `references/sharp_edges.md`; uma nota de adaptação local no `SKILL.md` |
| `henduran-ui` | este projeto | interna | — | escrita aqui; prevalece sobre as demais |

Avaliadas e não instaladas: `anthropics/skills · frontend-design` (cria identidade visual nova; a do Henduran já está fixada).

Quem usa: o **designer** lê `henduran-ui`, `accessibility-inclusive-design` e `game-ui-design`; o **dev** lê `henduran-ui`, `frontend-ui-engineering` e `accessibility-inclusive-design`. O planejador cita as skills no plano enviado ao dev (o `dev.md` é global).
