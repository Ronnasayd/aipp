# Review — tool-history-short-diff-labels

Reviewed commit: 6973d5b (base 687042c). Reviewer: fresh independent sub-agent (spec conformance).

Verdict: APPROVE

Evidence: `claude plugin test claude/dev-mods/tool-history` 25 pass, 0 fail. Mutations on a /tmp copy: no shortening (2 fail), Removed row with `diff.file` (1 fail), Button key with label (1 fail), regex allowing empty prefix (5 fail), `openDiffInVscode` with label (0 fail — survived).

AC1–AC4: pass. No captures (terminal mod).

## Findings

- minor `tests/diff-tab.test.tsx:182`: no test presses a shortened-label button; passing `file: diff.label` to `openDiffInVscode` survives. Fix: press `vscode-/repo/src/deep/x.ts`, assert `git show HEAD:./src/deep/x.ts` and `code --diff … /repo/src/deep/x.ts`.
- minor `tests/diff-tab.test.tsx:178`: relative 2-segment path (`src/a.ts`) untested. Fix: add case expecting `↗ src/a.ts`.
- nit `claude/dev-mods/tool-history/AGENTS.md:79`: line 108 chars, not rewrapped.

## Not checked

- Non-POSIX `\` paths (existing code assumes `/`).
- `…` (U+2026) may render 2 cells wide in CJK terminals.
- Duplicate `…/dir/name` labels (accepted by product decision).
