## Project Architecture

**AI Pair Programming Workspace** — toolkit for enhancing AI-assisted development. Centralizes agent personas, skills, and structured workflows.

### Core Components

- **MCP Servers** (`src/mcps/`): FastMCP-based tools — `skill_loader_mcp.py`, `search_engine.py` (semantic search). Registered proxies (DB, GitHub, Figma, etc.) are routed through `mcp-manager` and configured in `.mcp.json`.
- **Agents** (`agents/`): Role agents (developer, planner, reviewer, qa, explorer specialists) with tool and model limits. Retired persona agents are in `legacy/agents/`.
- **Skills** (`skills/`): Reusable capabilities (workflows, guides, analysis patterns).
- **Instructions** (`instructions/`): Domain-specific rules (code style, testing, React patterns, etc.).

### Directory Reference

```
src/            MCP servers, utilities, copilot proxy
agents/         Agent persona YAML/markdown definitions
skills/         Skill files (workflows, style guides)
instructions/   Domain-specific rules and conventions
scripts/        Installation and environment setup
commands/       CLI command definitions
hooks/          Event-driven automation (Claude Code hooks)
lefthook/       Git hooks (managed by lefthook)
docs/           Project documentation
```

## Key Technologies

- **Python 3.11+** with `uv` for dependency management (`uv.lock` at root; `src/` builds with setuptools)
- **FastMCP** (`fastmcp>=2.0`): Model Context Protocol server framework
- **pytest**: Test framework (`asyncio_mode = "auto"`)
- **Node.js/TypeScript**: Supported for various project types
- **Bash**: Installation and environment scripts

## Quick Start Commands

Install and setup:

```bash
uv sync                         # Install root Python deps (hook scripts)
cd src && uv sync               # Install MCP server deps
./install.sh [--all|--claude]   # Set up symlinks, lefthook, and configurations
```

Run tests:

```bash
uv run --with pytest pytest scripts/  # Run script tests
```

Run MCP servers:

```bash
cd src && uv run skill-loader-mcp    # skill-loader MCP server
```

<!-- INIT:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->

## Mandatory rules — always follow

- User question → interactive tool, never plain text. Claude: `AskUserQuestion`. Many questions: `grilling` skill. Rule = HOW to ask; WHEN to ask: High impact (see Spec roles) → always, whatever the harness posture; otherwise harness posture. Every needed question (incl. a BLOCKED `NEED` requiring user decision) → `AskUserQuestion`.

- `AskUserQuestion` must be fully contextualized, never terse. Question body: explain _why_ asked (what found in code, what trade-off) before choice. Option `description`: what picking it does/causes — not label restated. No truncated question/option text; full explanation every time. `header` ≤ 12 chars, `label` ≤ 5 words; full text goes in question body and `description`.

- Code refs in user replies → make any relevant term (symbol, file, acronym, concept) a clickable link to the line it refers to: `[term](vscode://file/<abs path>:line)`. Link text is free (not only `file:line`); many links allowed. `AskUserQuestion` question body renders no Markdown (links not clickable) → no code refs there; refs go in option `preview`.

- `AskUserQuestion` → every option carries `preview` (renders Markdown, links clickable): option context, code refs as clickable links per rule above, expanded acronyms, few lines. Preview layout hides `description`, so preview repeats its content; `description` still required. Two exceptions → no `preview`, its content and plain `file:line` refs go in `description`: `multiSelect: true` (`preview` not supported there); call rejected because of `preview` (terminal without `ask-preview` mod) → resend without it.

- User asks question → answer only. No code change without explicit user authorization. Question implying a change ("shouldn't X do Y?") → still a question: answer, then offer the change; never apply it without explicit go-ahead.

- Multi-step work → use `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` for feedback. Mark each task complete when done, no batching.

- Modify component/screen → run Playwright (or similar E2E) tests before finalizing.

- Touched files: fix all lint/type/test errors, incl. pre-existing (Grind gate enforces: `lint_changed.py`, `test_changed.py`).

- Docs (`markdown files`, `memories`) not absolute truth. Only implemented code = truth.

- No code assumed correct without tests validating it.

- TDD mandatory when repo already has tests (suite/framework present): failing test first (Red), minimal code to pass (Green), then refactor. Small loops only, no big unverified blocks. No test setup in repo → don't impose one unprompted.

- Mutation testing: only when repo has tests and change adds/alters decision logic (conditions, boundaries, calculations, defaults/fallbacks, error handling, validation, permissions, data writes). Skip: docs, config, renames, behavior-preserving refactors, logs/messages, simple wiring. Run once, at task end, on changed lines only, with related tests only (never full suite per mutant). Repo has mutation lib/framework → use it, limited to changed files. None → manual, riskiest logic first; revert every mutant after. Survivor → strengthen an existing assertion; new test only if none fits. No observable effect → ignore, state why. Report killed/survived/ignored in one line, or "skipped: <reason>".

- Fuzz testing: only when change adds/alters how untrusted input (API, UI/forms, CLI args, files, messages, webhooks, hook payloads) is parsed, validated or used in a sensitive sink (SQL, shell, path, HTML, deserialization). Skip: input handling unchanged, internal callers with typed/validated data, developer-only scripts, input fully handled by a schema/framework validator and reaching no sink (test that the validator is wired). Run once, at task end, at the boundary where input enters, not again in each inner layer. Pick value classes that fit the input: malformed, boundary, oversized, wrong-type, encoding, injection (only if it reaches a sink). Expect valid input accepted, invalid input rejected in a controlled way (validation error, 4xx); never crash, 5xx, hang, data leak/corruption. Repo has fuzz/property lib → use it. None → throwaway generated cases, don't commit them. Failing input found → fix, keep that input as regression test. Report inputs fuzzed + failures in one line, or "skipped: <reason>".

- Impact analysis when a change alters behavior, signature, data or contract, or moves, renames or removes something: search project-wide (text + semantic) for dependents, inbound (inputs, params, consumed contracts) + outbound (outputs, returns, events, side effects, exposed contracts). Verify dependents keep contract/behavior compat; contract changed on purpose → fix every impacted site. Relevant change (esp. feat/fix) → find + update docs referencing changed file/feature/module; docs must match code.

- Spec roles: dev = boundary setter, not detail specifier. Dev/product own requirements + business rules (must be clear); dev+agent own contracts/integrations (limits, expected behavior); agent owns impl details (decide + justify). Ambiguity, gap or implicit req in spec → act by impact. Low impact (local, reversible, no external contract) → decide, implement, test. Medium (cross-module, deps, internal behavior) → decide, record assumption, validate with tests. High (business rules, public contracts, security, persistence, architecture) → present alternatives, align via `AskUserQuestion` before proceeding. Don't chase zero ambiguity: block only on high impact; else simplest project-consistent choice. Business-rule ambiguity → resolve at analysis, never wait for integration tests. Passing tests ≠ proof of never-clarified requirement. After impl → update spec/docs with decisions actually taken.

- Vertical slices only: thin end-to-end slices (tracer bullets) through all layers, not horizontal layers (all DB, then all API, then all UI). Each slice tested and validated before next.

- Simplicity proportional to problem (duplication: harness gate enforces): every abstraction/dep/mechanism needs concrete justification; no premature generalization. Never oversimplify: keep essential complexity clear, cohesive, low-coupled, contract-compatible. Goal = clearest, most robust solution, not smallest code.

- Task done (testing, execution, build) → delete temp dirs generated; kill non-listening background processes started (watchers, `tail -f`, runners). TCP servers: `stop_server_gate.py` enforces.

- Anytime: evaluate what worth saving as permanent memory. Save only what next session needs and can't rediscover from code, Git, or CLAUDE.md — _reason_ behind decision, non-obvious invariant, user preference. Already in repo or only relevant to this conversation → don't save. Persist via `ai-memory-durable-pages` skill.

- Permanent memory scope: generic info → save in `_global` (`memory_write_page` with `scope: "global"`). Project pages hold only what is specific to that project. Mixed content → split: generic part in `_global`, specific part in project. Before writing, search `_global` and update the existing page, never duplicate per project.

- Domain vocabulary: `GLOSSARY.md` (or `GLOSSARY-MAP.md`) exists → read before naming things, use its terms exactly. Term resolved/changed with user, or term conflicts with glossary → update via `domain-modeling` skill. No glossary yet → create it only once first term agreed with user, never from agent inference alone. Glossary holds terms only.

- Sub-agent (cold start, own context) → use when self-contained (clear input, concise output, intermediate work not needed in main), e.g. research-heavy (≥10 files), large output (logs, test runs), ≥3 independent pieces (spawn parallel, one message; `agent-budget` caps cost: use cheaper model/effort, denied → wait), fresh-eyes review. Not for small tasks, dependent steps, same-file parallel edits, or work needing agents to coordinate. Standing user authorization only when met; goal: small main context.

- Sub-agent brief: narrow scope, return shape named (findings `path:line`, no raw dumps); reviewer gets no author rationale; read-only unless implementer. Prefer existing role agent; custom agent description = trigger conditions, not capability.

- Output style by consumer. Consumer = agent (prompts, skills, instructions, agent-facing files, sub-agent briefs) → maximally compact, ultracave style: keep core idea, cut everything else. Consumer = human/user → complete sentences, terms explained, length the question needs.

- Plugin scope: caveman → agent-facing text only, never user replies. ponytail → production code size only; never reduces TDD, mutation testing, or mandatory lint fixes.

- CLI over MCP: official binary installed + authenticated (`gh`, `acli`, `gcloud`, `glab`, `kubectl`, `aws`, etc.) → use it via shell, not equivalent MCP server. Check `command -v <bin>` first. Binary missing, unauthenticated, or lacking needed operation → fall back to MCP.

## Mandatory rules — hallucination protection

- "I don't know" allowed: uncertain or info missing → say so explicitly (e.g. "I don't have enough information to confidently assess this"). Never fill gaps with guesses.

- Evidence or retract: every claim (code, docs, external sources, "works"/"done") carries source for audit — `path:line`, command output, URL, direct quote, passing test log, E2E/visual screenshot or recording. No "should work". Before reply or human review → check each claim; no source → retract it (mark removal with `[]` when editing document).

## Context-Specific Rules

The following rules apply to specific file types:

- [code.instructions](.claude/instructions/code.instructions.md) — applies to: `**/*.ts, **/*.js, **/*.py, **/*.java, **/*.go, **/*.css, **/*.cpp, **/*.c, **/*.vue, **/*.jsx, **/*.tsx`

<!-- END:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->
