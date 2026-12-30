# Workflows and enforcement

Sources of truth: each skill's own `SKILL.md`, `agents/*.agent.md`, `commands/`, `claude/settings.json` (hook wiring), `hooks/README.md`, `lefthook/lefthook.yml`, `tlc-harness-toolkit/`.

This file lists the default-enabled workflows. For anything else, use `skills-discovery`.

## Choose a workflow

The `sd-*` planning and execution skills (`sd-planning`, `sd-execute`, `sd-lean-planning`, `sd-lean-execute`, `sd-lean`, `sd-grilling`, `sd-judge`) set `disable-model-invocation: true`, so an agent cannot start them on its own: the user types the slash command.

| Situation                                                         | Run                                          |
| ----------------------------------------------------------------- | -------------------------------------------- |
| Idea is still unshaped, unsure whether to build it                | `tlc-discover`                               |
| Plan needs to be pressure-tested through questions                | `/sd-grilling`                               |
| Unsure if a problem needs a spec, a lean plan or none             | `/sd-judge`                                  |
| Feature that needs a spec, a design and a task list               | `/sd-planning`, then `/sd-execute`           |
| Feature that needs one plan and proof-backed checks, no tasks     | `/sd-lean-planning`, then `/sd-lean-execute` |
| Feature that needs one plan and one independent review, no checks | `/sd-lean`                                   |
| See which files a change touches before starting                  | `context-map`                                |
| Audit an existing spec against the code and fix the docs          | `sd-review-spec`                             |
| Compare technical options                                         | `technical-decision-helper`                  |
| Break down a large problem                                        | `dynamic-programming-analysis`               |
| Review a PR                                                       | `the-judge`                                  |
| Write the PR description                                          | `generate-pr-description`                    |
| Resolve merge conflicts                                           | `resolve-merge-conflicts`                    |
| Write or sync docs                                                | `generate-docs`                              |

### Full path: `/sd-planning` then `/sd-execute`

1. `/sd-planning` runs `tlc-spec-driven`, writing `.specs/features/<tag>/` (`spec.md`, `design.md`, `tasks.md`). One independent sub-agent reviews `spec.md` for completeness and comprehension before the user approves it and before the other docs are written. If the feature does not need a design and a task list, `/sd-planning` suggests the lean path first, because fewer documents make the review cheaper.
2. The skill offers `spec-to-requirements-table`, which produces `requirements.md`. This step is optional. It runs isolated, so settle the output language first.
3. `sd-review-spec` audits the docs against the code and the original request. This step always runs. A fresh sub-agent verifies the full set, you approve the fixes, and a second fresh sub-agent verifies the full set again. If a High finding is still open after the second round, the skill asks you what to do.
4. The user may register the feature in Task Master with `sd-insert-taskmaster`, which gives it a tag.
5. `/sd-execute` needs `spec.md` and a matching tag in `.taskmaster/tasks/tasks.json`. It runs the `tlc-spec-driven` Execute phase and syncs task status after each unit. Task Master mirrors progress and does not drive the order.

### Lean path: `/sd-lean-planning` then `/sd-lean-execute`

1. `/sd-lean-planning` writes `plan.md` with `tlc-plan`. One independent sub-agent reviews `plan.md` for completeness and comprehension. Then `sd-review-spec` audits the plan against the code in two rounds, the same as on the full path. After that, the skill offers an optional `requirements.md` review sheet and waits for approval.
2. After approval it writes `checks.md` with `tlc-implement` and freezes it with `validate_checks.py`. It stops there and does not build.
3. A change under roughly three files with no one-way door takes a short path: only `checks.md`, with no persona review.
4. `/sd-lean-execute` needs `checks.md` passing `validate_checks.py`. It builds slice by slice and applies `caveman:migration` (from the caveman plugin) to slices that change a schema, data, an API, a protocol or config. Then it runs `ponytail-review` (from the ponytail plugin) and commits the fixes. After that it runs `check_proofs.py`, a Verifier and `validate_verification.py`.

### Plan-build-review path: `/sd-lean`

1. `/sd-lean` runs `tlc-spec-lean` 3.x in one skill: Plan, Build, Review. It saves the request in `request.md` first. If the feature folder already exists, it continues from the step that the files show.
2. It writes `plan.md` and runs the same persona review and the same two `sd-review-spec` rounds as `/sd-lean-planning`. Then it offers the optional `requirements.md` and stops for your approval. This is the only stop.
3. After approval it builds slice by slice, with one commit for each slice. It applies `caveman:migration` to slices that open a one-way door. Then it runs `ponytail-review`, `generate-docs` and the UI regression gate, and commits all fixes before the review.
4. A fresh sub-agent reviews the work against `request.md` and `plan.md`. One fix pass follows. There is no `checks.md`, no `check_proofs.py` and no `validate_verification.py`.
5. A change under roughly three files with no one-way door skips `plan.md` and the `sd-review-spec` rounds. The answers go into `request.md`, which is also the input for the final review.

`/sd-execute` needs the Task Master tag. If the feature was not registered, run `sd-insert-taskmaster` first. The lean path does not use Task Master.

## Agents

Enabled by default: `developer-specialist`, `planner-specialist`, `reviewer-specialist`, `qa-specialist`, `explorer-specialist`, `design-specialist`, `devops-specialist`, `data-specialist`, `pmo-specialist`, `debugger-specialist`. Their definitions are in `agents/`; retired persona agents live in `legacy/agents/`. Choose by role: planner to research and design before coding (read-only), developer to implement, reviewer for independent review (code, coverage, security, specs; writes at most a report file, never the work under review), QA for end-to-end checks and release sign-off, explorer for cheap read-only codebase search and mapping. Debugger to find and prove the root cause of a failure whose cause is unknown; it changes no project files, the proposed fix comes back to the caller. PMO for read-only status reports from trackers and git history (progress, blockers, risks, dates); it never writes to a tracker, proposed updates come back to the caller. Three domain agents exist only because each carries a hard limit: design (design-system components and tokens only, screenshot proof), devops (lint, build and plan/dry-run only, never applies to a live environment), data (read-only database access, schema changes only as migration files). Other domain knowledge lives in skills, not agents. To gather requirements through questions, use the `grilling` skill (`mattpocock:productivity:grilling`); `/sd-grilling` is the separate slash-command workflow above.

## Commands

| Command                     | Use                                                                                                                                                                                                                          |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/ai-memory-audit`          | Check each durable memory page against the code; delete stale/redundant                                                                                                                                                      |
| `/ai-memory-review-pending` | Check each pending memory proposal against the code and the memory rule; approve, correct or reject                                                                                                                          |
| `/autonomous-e2e`           | From a bug or feature description (`--lang`, default English): validate it in the repo, open an issue, size it with `sd-judge`, build it on the routed `sd-*` path, open the PR. It does not stop for questions or approvals |
| `/create-commit.prompt`     | Create a commit from the current changes                                                                                                                                                                                     |
| `/create-pr.prompt`         | Open a PR from the current branch with a generated description                                                                                                                                                               |
| `/readonly`                 | Toggle readonly mode, which blocks edits and write-capable commands                                                                                                                                                          |
| `/step-by-step.prompt`      | Write up how a result was reached, reusable as a skill later                                                                                                                                                                 |

`/errors-improve` is a skill, not a command. It reports the repeated tool failures, Harness blocks and rejected recommendations of the current project, with a proposed fix for each, and changes nothing. You start it yourself; the agent never runs it on its own.

`/narrated-demo` is also a skill. It records a tutorial video of a feature or fix in a web app, with local text-to-speech narration, step titles and captions, into `.demos/<name>/`. Use `/demo` instead for a silent recording of a real desktop.

The full list is the `commands/` directory. `/save-session-memory` and `/verify-hook` are retired and live only in `legacy/commands/`.

`/readonly` works two ways: while its marker file exists, an inline PreToolUse hook in `claude/settings.json` blocks Write, Edit, MultiEdit and NotebookEdit; and the command writes a Bash deny list into the project's local Claude settings. See `commands/readonly.md`.

## What blocks you and why

Each layer is separate, so check the right one. A branch protection denial, for example, comes from a Claude Code hook and does not appear in the lefthook config or in GitHub's branch protection.

| Symptom                                                                                                             | Layer                                                             | What to do                                                                                                                                                                                                                                  |
| ------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Commit, push, reset, merge, rebase, cherry-pick or branch delete denied on `main`, `master`, `develop` or `homolog` | `protect_branches.py` (PreToolUse, Claude only)                   | Create the branch in a separate command first. The check reads the current branch before a chained `git switch -c ... && git commit` runs. `PROTECTED_BRANCHES` (comma-separated) overrides the list                                        |
| Prompt blocked for carrying a credential                                                                            | `secret_guard.py` (UserPromptSubmit)                              | Remove the secret from the prompt; reference it by env var or file instead                                                                                                                                                                  |
| Bash command denied or asked for approval                                                                           | `smart_approve.py` (PreToolUse)                                   | Each sub-command of a chain is checked against the allow and deny lists in `$CLAUDE_CONFIG_DIR/settings.json`                                                                                                                               |
| New `.md` file denied                                                                                               | `md_location_check.py` (PreToolUse)                               | Create markdown only under the documentation dirs it allows (for example `docs/`, `skills/`, `agents/`, `commands/`); overwriting existing files is allowed                                                                                 |
| Read or write of a sensitive path denied                                                                            | `protect_files.py` (PreToolUse)                                   | Do not work around it. The project's `PROTECT_FILES_EXTRA_ALLOWED` in `.claude/settings.local.json` holds any extra allowed paths                                                                                                           |
| Dev server command denied                                                                                           | `dev_server_tmux_check.py` (PreToolUse)                           | Run it inside tmux or screen                                                                                                                                                                                                                |
| Asked to confirm Portuguese markdown                                                                                | `md_language_check.py` (PreToolUse)                               | Files under `docs/` and `.specs/` are expected in English                                                                                                                                                                                   |
| Turn or commit blocked for lost markdown references                                                                 | `md_path_refs_check.py` via `lint_changed.py` (grind, pre-commit) | Cite only files that are pushed: they must exist inside the repo and not be git-ignored. Only references added since the turn start (grind) or HEAD (pre-commit) are checked; `.specs/`, `docs/plans/` and git-ignored markdown are skipped |
| Turn cannot end, lint or tests fail                                                                                 | tlc harness grind gate                                            | Fix the failure. `AIPP_SKIP_LINT=1` or `AIPP_SKIP_TESTS=1` at Claude launch skips it                                                                                                                                                        |
| Turn cannot end, a server started this turn is listening                                                            | `stop_server_gate.py` (Stop)                                      | Kill the server, or say in the reply why it keeps running; the next stop of the same turn passes                                                                                                                                            |
| Subagent cannot stop                                                                                                | `subagent_response_format_gate.py` (SubagentStop)                 | The final message needs a `status:` field, plus `reason:` when status is not `success` (template: `hooks/markdown/SUBAGENT-RESPONSE-TEMPLATE.md`)                                                                                           |
| Reminded to use `AskUserQuestion` (does not block)                                                                  | `question_tool_enforcer.py` (Stop)                                | Ask through the question tool                                                                                                                                                                                                               |
| Commit rejected at pre-commit                                                                                       | lefthook: format, lint, test, comment policy                      | Run `uv run hooks/scripts/lint_changed.py --staged` to reproduce it. Added comments need a `why:`, `hazard:` or `invariant:` prefix                                                                                                         |
| Commit message rejected                                                                                             | lefthook `commit-msg`                                             | Use Conventional Commits, English only, no emoji, no mention of AI tools. Language detection fails open on messages too short to classify                                                                                                   |
| Push rejected                                                                                                       | lefthook `pre-push`: jest, typecheck                              | Fix the failures. Both are no-ops outside Node projects. `pre-push` also pushes pending version tags                                                                                                                                        |

After each commit, lefthook `post-commit` bumps the semantic version tag (only in repos that already have a `v*` tag, see `tagi`) and runs rag-rat maintenance in the background.

`LEFTHOOK=0` and `git commit --no-verify` bypass git hooks. Mention them only if the user asks how, and never use them on your own initiative.

For the rest of the hook catalog by event, read `hooks/README.md`. For the wiring actually in effect, read `claude/settings.json`. For harness rules, read `tlc-harness-toolkit/rules.md`, and use `tlc harness handoff` to see the saved state.
