# Hooks

Claude Code hook scripts for this repo. Wiring lives in
[`claude/settings.json`](../claude/settings.json) — that file is the source of
truth for which script fires on which event/matcher. `hooks.json` in this
directory is a stale template (paths point to `.github/hooks/scripts/`,
which doesn't exist) and is not loaded by Claude Code.

Scripts live in [`scripts/`](scripts) and run via
`uv run --project $AI_PROJECT_ROOT_DIR .../scripts/<name>.py` unless noted.

## SessionStart

| Script                         | Purpose                                                                                       |
| ------------------------------ | --------------------------------------------------------------------------------------------- |
| `caveman-activate.js`          | Loads caveman-mode state at session start.                                                    |
| `start_embedding_daemon.py`    | Starts the persistent embedding daemon (`embedding_daemon.py`) used by semantic search hooks. |
| `start_context.py`             | Logs tool calls / seeds session context.                                                      |
| `start_memory_rules.py`        | Injects the project's durable ai-memory pages and a pointer to `_global`.                     |
| `session_resume.py`            | Surfaces the next pending Taskmaster task per tag and the next step of unfinished `.specs`.   |
| `pr_review_context.py`         | Summarizes the branch's open GitHub PR (decision, reviewers, unresolved threads) if reviewed. |
| `ai-memory` session-start hook | Fetches pending cross-session handoff.                                                        |
| `mcp_manager_context`          | Injects mcp-manager server/tool catalog.                                                      |

## UserPromptSubmit

| Script                              | Purpose                                                                                                                                                                                                                                                                                                             |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `secret_guard.py`                   | Blocks prompts carrying plain-text credentials (detect-secrets via `secret_scan.py` plus a `pass:`/`senha=`/`token:` keyword regex); `# pragma: allowlist secret` bypasses a line.                                                                                                                                  |
| `turn_base_sha.py`                  | Pins the turn's starting commit SHA (skipped when tlc records it) for `lint_changed.py`/`test_changed.py --session`, and writes the turn-start marker (the hook's own process start time) read by `stop_server_gate.py`.                                                                                            |
| `skill_activation.py`               | Matches the prompt against local skills, suggests which to invoke.                                                                                                                                                                                                                                                  |
| `skill_rules.py`                    | The first `/<skill>` in the prompt whose skill ships a `RULES.md` activates its rules (see Stop); the active skill's progress is parked and resumes on its next activation. Any prompt zeroes the block count.                                                                                                      |
| `context7_search.py`                | Looks up Context7 docs relevant to the prompt. With Clef configured, `utils.decide_yes` skips prompts not worth a search; backend unavailable: every prompt is searched. Decisions are cached (see `question_tool_enforcer.py`).                                                                                    |
| `global_memory_search.py`           | Runs ai-memory `memory_query` (hybrid FTS5 + vector) over the `_global` project via `AI_MEMORY_HOOK_URL` (default `http://127.0.0.1:49374`) `/mcp` with `AI_MEMORY_AUTH_TOKEN`; injects path + title of up to 3 pages with cosine ≥ 0.35. Skips prompts under 3 words; fails open on missing token or server error. |
| `caveman-mode-tracker.js`           | Tracks caveman-mode state across turns.                                                                                                                                                                                                                                                                             |
| `mcp_manager_context`               | Re-injects mcp-manager catalog.                                                                                                                                                                                                                                                                                     |
| `ai-memory` user-prompt-submit hook | Records the prompt as a memory observation.                                                                                                                                                                                                                                                                         |

## PreToolUse

| Matcher             | Script                        | Purpose                                                                                                                                                                                                                                                                                                        |
| ------------------- | ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `AskUserQuestion`   | `notify_sound.py`             | Plays an alert sound when the user is asked a question. Skipped when `AIPP_AUTONOMOUS=1`.                                                                                                                                                                                                                      |
| `Bash`              | `rtk-rewrite.sh`              | Rewrites commands through the RTK token-saving proxy.                                                                                                                                                                                                                                                          |
| `Bash`              | `smart_approve.py`            | Decomposes compound bash commands and checks each against allow/deny patterns. Built-in rules: `git push` asks even in `bypassPermissions`, `git rebase` is denied; both are lifted when `AIPP_AUTONOMOUS=1`, which also turns every `ask` into `allow` in any permission mode (cloud sessions run in `auto`). |
| `Bash`              | `protect_branches.py`         | Denies git operations that would mutate a protected branch (main/master/develop/homolog) outside a PR flow.                                                                                                                                                                                                    |
| `Bash`              | `dev_server_tmux_check.py`    | Blocks dev-server commands run outside tmux/screen.                                                                                                                                                                                                                                                            |
| `Edit\|Write`       | `md_language_check.py`        | Asks the user before saving Portuguese markdown under `docs/` or `.specs/`.                                                                                                                                                                                                                                    |
| `Edit\|Write`       | `context_refs.py`             | Injects reference-file contents into context when a matched file is about to be edited.                                                                                                                                                                                                                        |
| `Edit\|Write`       | `semantic_similar_refs.py`    | Surfaces semantically similar existing code for content about to be written, via rag-rat (languages it indexes here) or codebase-memory-mcp otherwise; skipped if neither is installed.                                                                                                                        |
| `Write`             | `md_location_check.py`        | Warns when a `.md` file is created outside standard locations.                                                                                                                                                                                                                                                 |
| `Read\|Edit\|Write` | `dir_context_refs.py`         | Walks parent dirs for `CONTEXT.md`/`CLAUDE.md`/`AGENTS.md` and announces them.                                                                                                                                                                                                                                 |
| `Read`              | `large_file_read_warning.py`  | Warns when reading a large file without offset/limit.                                                                                                                                                                                                                                                          |
| _(all)_             | `tooluse_context_rules.py`    | Generic rule engine: injects `additionalContext` when a rule's `match(payload)` is true; a rule with `deny` also denies the call. With `AIPP_AUTONOMOUS=1` it denies `AskUserQuestion` and restates the autonomous rules in `additionalContext`.                                                               |
| _(all)_             | `subagent_guidelines.py`      | Injects launch guidelines for the caller.                                                                                                                                                                                                                                                                      |
| _(all)_             | `protect_files.py`            | Blocks reads/writes/exfiltration of protected paths (secrets, home dir, etc.), hardened against compound/obfuscated commands.                                                                                                                                                                                  |
| _(all)_             | `ai-memory` pre-tool-use hook | Records tool-call observation.                                                                                                                                                                                                                                                                                 |
| _(all)_             | `agent-flow/hook.js`          | External agent-flow integration hook.                                                                                                                                                                                                                                                                          |

## PostToolUse

| Matcher           | Script                                      | Purpose                                                                                                                                                                                    |
| ----------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `AskUserQuestion` | `skill_activation.py`, `context7_search.py` | Re-run after the question resolves.                                                                                                                                                        |
| `EnterWorktree`   | `worktree_init.py`                          | Symlinks `node_modules` from the main repo into a new worktree.                                                                                                                            |
| `Edit\|Write`     | `typescript_lint.py`                        | Runs `tsc`/ESLint on touched JS/TS files.                                                                                                                                                  |
| `Edit\|Write`     | `python_lint.py`                            | Runs `mypy`/`ruff` on touched Python files.                                                                                                                                                |
| `Edit\|Write`     | `golang_lint.py`                            | Runs `go vet`/`golangci-lint`/`gofmt` on touched Go files.                                                                                                                                 |
| `Edit\|Write`     | `jest_coverage_incremental.py`              | Runs scoped `jest --coverage` in the background and merges it into project coverage.                                                                                                       |
| `Edit\|Write`     | `jest_coverage_report.py`                   | Reports the touched file's existing coverage numbers via `additionalContext`.                                                                                                              |
| `Edit\|Write`     | `jest_related_files_report.py`              | Reports which tests cover a touched source file (or which sources a touched test covers), via rag-rat, then codebase-memory-mcp, then a grep fallback.                                     |
| `Edit\|Write`     | `impact_surface_hint.py`                    | Asks rag-rat's `impact_surface` (or codebase-memory-mcp's `trace_path` for languages rag-rat doesn't index here) for blast-radius hints after an edit.                                     |
| `Edit\|Write`     | `structural_clone_ref.py`                   | Asks rag-rat's `clones_for_symbol` whether a written def/class is a structural clone found elsewhere; skipped if `rag-rat` isn't installed.                                                |
| `Edit\|Write`     | `php_lint.py`                               | Runs PHP lint checks on touched PHP files.                                                                                                                                                 |
| `Edit\|Write`     | `comment_policy_hint.py`                    | Flags comments that violate the repo's no-narration comment policy.                                                                                                                        |
| _(all)_           | `scan_secrets_output.py`                    | Redacts secrets detected (via `secret_scan.py`) in tool output.                                                                                                                            |
| _(all)_           | `skill_rules.py`                            | Activates a `Skill` call's `RULES.md` (main loop only) and records the proofs this call satisfies. Failed calls go to `PostToolUseFailure`, which it does not hook, so they prove nothing. |
| _(all)_           | `tooluse_context_rules.py`                  | Same rule engine as PreToolUse.                                                                                                                                                            |
| _(all)_           | `ai-memory` post-tool-use hook              | Records tool-result observation.                                                                                                                                                           |

## Stop / SubagentStop

| Script                               | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `stop_lint_gate.py`                  | Re-runs lint on files changed this turn and blocks the stop if any fail.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `stop_server_gate.py`                | Blocks the first stop of a turn while a TCP listener started this turn runs in the project (cwd at or under the root, started after the turn-start marker, socket not shared with an older process); the reason lists `PID \| ports \| cmd` and asks to kill only what the agent started or say why it keeps running. Any failure passes.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `question_tool_enforcer.py`          | If the last assistant message has a `?` and `utils.decide` (Clef; needs `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`) confirms it asks the user something, nudges toward `AskUserQuestion`. Backend unavailable: the `?` alone triggers it. Skipped when `AIPP_AUTONOMOUS=1`. `utils.decide_yes` caches answers for 30 days in `~/.cache/decision-cache`, keyed by a hash of backend, model, question and state; failures are never cached.                                                                                                                                                                                                                                                                                                                                                                                                           |
| `skill_rules.py`                     | Blocks the stop while a rule of the active skill's current `RULES.md` stage lacks a proof seen once that stage could open (`skill()`; `command()` = program plus its next words in a row, entering `bash -c`, `$(…)`, `(…)`, never `--dry-run`/`--help`; `subagent()` on SubagentStop by `agent_type`; `file()` = Write/Edit or a Bash `>`/`>>`/`tee`, glob per path segment; `tool()`; `mcp(<server>[/<tool>])` incl. mcp-manager `call_tool` and `execute_code`; `a \| b` = any of) or a `RULE_SKIP: <id> — <reason>` line; a `pause` entry holds until the next stage has a proof, a line starting `BLOCKED` lets it through, and after 2 blocks without a new proof it warns and clears. Also records proofs on SubagentStop. State: `~/.cache/claude/skill-rules/` (outside the project, so the agent cannot write it). No-op under Codex (`turn_id`). |
| `subagent_response_format_gate.py`   | Blocks a subagent's stop if its response doesn't match the required output format (SubagentStop only).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `ai-memory` stop/subagent-stop hooks | Closes out the session/subagent observation stream.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |

## SessionEnd

| Script                         | Purpose                                                            |
| ------------------------------ | ------------------------------------------------------------------ |
| `jest_coverage_session_end.py` | Runs a full (non-incremental) `jest --coverage` in the background. |
| `ai-memory` session-end hook   | Finalizes session memory.                                          |

## SubagentStart

| Script                          | Purpose                                                    |
| ------------------------------- | ---------------------------------------------------------- |
| `subagent_guidelines.py`        | Injects the response template into every subagent.         |
| `ai-memory` subagent-start hook | Starts a memory observation stream scoped to the subagent. |

## PreCompact

| Script                       | Purpose                                     |
| ---------------------------- | ------------------------------------------- |
| `ai-memory` pre-compact hook | Snapshots memory before context compaction. |

## Shared utilities

- `utils.py` — shared helpers (logging, payload parsing, `autonomous_mode()` for `AIPP_AUTONOMOUS`) used by most scripts above.
- `embedding_daemon.py` — SentenceTransformer daemon over a Unix socket, backing semantic-search hooks.
- `merge_coverage.py` — merges a partial Istanbul coverage run into the project's coverage dir; used by `jest_coverage_incremental.py`.
- `log_hooks.py` — logs every hook invocation (wired on nearly every event, with `JSON_COLORIZE=1`).
- `secret_scan.py` — shared secret-detection logic used by `protect_files.py` (PreToolUse, deny on match), `scan_secrets_output.py` (PostToolUse, redact on match) and `secret_guard.py` (UserPromptSubmit, block on match).
- `unused/` — retired scripts, not wired anywhere.

Cross-cutting hooks not in `scripts/` (external, run via `node`/shell directly
from `claude/settings.json`): `caveman-activate.js`, `caveman-mode-tracker.js`,
`agent-flow/hook.js`, `rtk-rewrite.sh`, and the `ai-memory` hook set (native
`ai-memory hook --event <event> --capture-mode allowlist`). In allowlist mode
ai-memory records a session only when its folder, or a parent folder under
`$HOME`, has a `.ai-memory.toml` marker. `aipp --<backend>` creates this marker
(empty, git-excluded) in the project. The `agent-flow` and `rtk` entries
are guarded by a file-exists check, so machines without them (e.g. cloud
containers) skip them silently.

## Autonomous mode

To run an agent headless (cloud, CI) with no human to answer prompts, export
`AIPP_AUTONOMOUS=1` in the job environment. The same `claude/settings.json`
serves both modes; see [`ENVIRONMENTS.md`](ENVIRONMENTS.md) for exactly what
changes. Pushes to protected branches stay denied, so the agent delivers via
a feature branch and pull request.
