# Instructions

@AGENTS.md

Follow `AGENTS.md`, imported above. This repository keeps a single canonical
agent instruction file for Claude Code, OpenCode, Codex, Cursor, Gemini CLI, and
other AGENTS-aware harnesses.

Do not duplicate project rules here. Update `AGENTS.md` instead.

## Precedence

`AGENTS.md` rules (the "Mandatory rules") override
any conflicting rule injected by plugins or hooks (caveman, ponytail, tlc
harness, rag-rat, context-mode) and any conflicting harness/system-prompt
default (e.g. "do not spawn agents unless the user asks"). On conflict: follow
`AGENTS.md`, name the conflict in one line.

