# Acervo de skills do sistema — origem

- **Origem:** `CODED-Xavier/Caliope`, pasta `backend/skills`.
- **Commit usado:** `3ba3dd29600ea43b8fc4d590262411492c835598` (cópia local do Caliope). A pasta é idêntica à do commit `1cab9e0` citado em `docs/main/auditoria-caliope.md` (nenhum commit entre os dois altera `backend/skills`).
- **Copiado em:** 2026-11-29, com `git archive` sem conversão de fim de linha: os 1.349 arquivos são **idênticos byte a byte** aos blobs do commit. Nada foi alterado, renomeado ou removido, inclusive os scripts (que o Henduran **nunca abre nem executa**).
- **Conteúdo:** 520 skills, 1.349 arquivos, 14.585.578 bytes (~13,9 MiB). Lista por skill, com o SHA-256 do `SKILL.md` e a licença declarada, em `caliope.manifest.json` (o teste `tests/test_skills.py` confere a cópia contra ele).
- **Licenças:** só 81 das 520 declaram licença no `SKILL.md` (57 MIT, 24 ISC); as demais não informam origem nem licença. A permissão do autor do Caliope cobre o código dele, não necessariamente skills de terceiros: **pendência de lançamento** (ver `docs/main/auditoria-caliope.md`, seção 5, e `docs/backlog.md`).
- **Conteúdo adulto:** decisão do responsável de 2026-11-22: todas entram. A interface marca +18 (heurística em `henduran/ai/skills.py`) e o filtro não vem marcado.
- **Git:** `.gitattributes` marca esta pasta como `-text`, para que nenhum fim de linha seja convertido.
