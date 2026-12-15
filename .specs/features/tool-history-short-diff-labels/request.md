# tool-history: encurtar caminhos na aba de diffs

Issue: https://github.com/Ronnasayd/aipp/issues/157

> em tool-history na aba de diffs alguns arquivos tem caminhos muito grandes. é melhor que apresente somente o nome do arquivo e talvez a pasta anterior mas mostrar todo oh caminho é muito grande

## Critérios de aceite (EARS)

1. QUANDO o rótulo de um arquivo tiver mais de 2 segmentos (ex.: `/home/u/proj/src/deep/x.ts`), o sistema DEVE exibir `…/deep/x.ts`.
2. QUANDO o rótulo tiver até 2 segmentos (ex.: `a.ts`, `src/a.ts`, `/repo/a.ts`), o sistema DEVE exibi-lo sem mudança.
3. QUANDO um arquivo não rastreado tiver sido removido, o sistema DEVE exibir o mesmo rótulo encurtado seguido de ` --- Removed`.
4. O sistema DEVE continuar usando o caminho completo na key do Button (`vscode-<path>`) e em `openDiffInVscode`.

## Decisões de produto (modo autônomo)

- "Talvez a pasta anterior" → pasta pai + nome, prefixo `…/` indica encurtamento.
- Colisões de `pasta/nome`: sem tratamento.

**Approved**: 2026-12-15 - auto-approved, autonomous mode (issue #157)

**Review:** pending

**Fix pass:** pending
