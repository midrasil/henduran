# Handoff do opencode — estado atual dos ajustes e tarefas menores

Atualizado em 2026-11-29. Branch de entrega: `fix/carregar-ultimo-modelo`. PR #53: https://github.com/midrasil/henduran/pull/53. Merge na `main` não autorizado.

## Estado

- O serviço local agora tenta carregar automaticamente o último modelo salvo em `active_model` depois que o servidor HTTP fica pronto.
- O carregamento ocorre em segundo plano e só é tentado quando o motor está instalado e o modelo salvo existe e está completo.
- Na primeira execução, ou quando o modelo foi removido/incompleto, o serviço continua iniciando normalmente e a escolha manual permanece disponível na tela Modelos.

## Artefatos e validações

- Código: `backend/henduran/ai/engine.py` e `backend/henduran/__main__.py`.
- Testes: `backend/tests/test_engine.py` cobre modelo salvo e ausência de configuração válida.
- Validações realizadas: 79 testes direcionados passaram; `python -m compileall -q backend/henduran` passou; `git diff --check` passou.
- A suíte backend completa (708 testes) iniciou sem falhas, mas excedeu 5 minutos durante a execução, na região de `test_migration_sets.py`.

## Pendências

- Revisão manual no Tauri/Windows: carregar um modelo, fechar o jogo, reabrir e confirmar que o carregamento automático aparece no indicador do serviço.
- Confirmar visualmente o comportamento quando o arquivo do último modelo foi removido ou quando o motor ainda não foi instalado.

## Próximo passo recomendado

⭐ Acompanhar a revisão do PR #53; depois validar o fluxo no app Tauri com um `.gguf` real.

- Elaborado por: opencode
