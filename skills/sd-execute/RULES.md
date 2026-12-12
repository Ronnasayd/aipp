---
rules:
  - id: implement
    require:
      - command(git commit)
    step: "3. Run tlc-spec-driven Execute: one commit per task"
  - id: proofs
    require:
      - command(check_proofs.py)
    step: 3. check_proofs.py on the feature
  - id: gate
    require:
      - command(validate_verification.py)
    step: 3. validate_verification.py exits 0
  - id: quality
    require:
      - skill(ponytail-review)
    skippable: true
    step: 6. ponytail-review once, scoped to this run's commits
  - id: docs
    require:
      - skill(generate-docs)
    skippable: true
    step: 7. generate-docs update mode (skip if nothing doc-worthy)
  - id: taskmaster-sync
    step: 4-5. Sync taskmaster status per task and on the Verifier outcome
  - id: ui-gate
    step: 8. UI touched -> Playwright golden path + edge cases
  - id: memory
    step: 10. Durable memory worth saving? -> ai-memory-durable-pages
---

Checklist for `sd-execute` skill, sequential:

1. **Validate tag** — check `.specs/features/{TAG}/spec.md` exists + matching tag in `.taskmaster/tasks/tasks.json`. Missing spec → stop, report. Missing taskmaster tag → tell user run `sd-insert-taskmaster` first, or proceed w/o sync.
2. **Read spec-driven skill** — read `skills/tech-leads-club/tlc-spec-driven/SKILL.md` + `references/implement.md` once. Load execution conventions (auto-sizing, batching threshold, Verifier contract).
3. **Run Execute phase** — invoke tlc-spec-driven's Execute unmodified (auto-sized: inline Small/Medium, sub-agent batch ~7-8 tasks Large/Complex, always-on Verifier). No wave-parallel, no worktree isolation, no extra evaluator loop. Task changes schema, persisted data, public API, protocol or config → also apply `caveman:migration` to it (rollback path, expand/migrate/verify/contract, no implicit destructive step); skip silently if not installed.
4. **Sync taskmaster per unit** — after each task/batch commits, call `set_task_status` (tag required). Incremental, not batched at end.
5. **Sync on Verifier outcome** — PASS: tasks stay `done`. Gap found → fix task syncs back `pending`/`blocked`, re-sync `done` after fix commit.
6. **Quality review** — invoke `ponytail-review` once, scoped to this run's commits (not per task). Each **Must fix** → fix task, synced like a Verifier gap (step 5). **Should fix** / **Nice to have** → user decides. Skip silently if skill not installed.
7. **Sync docs** — invoke `generate-docs` (update mode) scoped to diff/commits, if warranted. Skip silently if no doc-worthy change.
8. **UI test gate** — if any task touched a UI component/screen, test via Playwright MCP (or similar E2E tool) before done: golden path + edge cases, watch for regressions. Skip silently for non-UI tasks.
9. **Summary** — report tlc-spec-driven output + taskmaster sync confirmation (ids updated) + quality review verdict with open findings + docs sync outcome. User does final commit/push.
10. **Save permanent memory** — at session end, evaluate whether anything is worth saving as permanent memory. Save only what the next session needs and cannot rediscover from code, Git, or CLAUDE.md — the _reason_ behind a decision, a non-obvious invariant, a user preference. Already in repo or conversation-only → do not save. Persist via `ai-memory-durable-pages` skill.

Status mapping: committed+gate pass → `done` | Verifier gap → `pending` | review Must fix pending → `pending` | deferred → `deferred` | skipped → `cancelled` | blocked → `blocked`.
