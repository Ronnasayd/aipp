---
name: sd-lean-planning
description: Generate a lean feature plan with tlc-spec-lean and an independent review, stopping at frozen, proof-backed checks with no task breakdown. Use when user says 'lean plan', 'plan this feature lean', 'plan with spec-lean', 'sd-lean-planning', or wants one reviewed plan and obligations instead of a spec, design and task list.
argument-hint: "[depth=low|medium|high] <feature request> — depth skips the step 0 depth question"
model: opus
effort: high
disable-model-invocation: true
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.1.0"
---

# sd-lean-planning

Wraps the first two phases of `/tlc-spec-lean` (Plan, Checks) and changes two things, because `plan.md` and `checks.md` freeze early and review must land first:

- The plan is reviewed **before** it is presented: approval is the one default human stop.
- It stops after Checks. `references/checks.md` says continue into Build without waiting; here Build belongs to `/sd-lean-execute`.

Review rules are shared with `/sd-planning`, not copied: follow its references with the overrides in [lean-overrides.md](references/lean-overrides.md). Verifier pass always-on, author ≠ verifier. Track every step with `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList`. Flow: [diagram.md](references/diagram.md).

| #   | Step          | Action                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Output / Gate                                                                               |
| --- | ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| 0   | Depth         | `depth=` arg, else ask once (`low`/`medium`/`high`) per sd-planning [verifier-pass.md](../sd-planning/references/verifier-pass.md) 3a. Short path → `low`, no question                                                                                                                                                                                                                                                                                                                    | Depth settled                                                                               |
| 1   | Architecture  | Open bet meeting [docs-adr](../sd-planning/references/docs-adr.md) criteria (which of two architectures, job or request cycle) → settle in an ADR before the plan, which records the shape that won. Offer it to the user; none → skip                                                                                                                                                                                                                                                    | ADR or skipped                                                                              |
| 2   | Plan          | `/tlc-spec-lean` `references/plan.md` until `validate_plan.py <feature>` exits 0. Do not present yet. Short path (change under ~3 files, no one-way door): write only `checks.md` with its `## Intent`, no `validate_checks.py` yet; step 3 reads it, step 4 presents it, step 5 skips to its gate. `medium`/`high` (not short path): persona pass on `plan.md` per sd-planning [spec-personas.md](../sd-planning/references/spec-personas.md) + overrides, then `validate_plan.py` again | `plan.md` (persona-reviewed at `medium`/`high`) or short-path `checks.md`                   |
| 3   | Verifier pass | Fresh opus/high sub-agent runs `/sd-review-spec` report-only on `plan.md` (short path: `checks.md`) + cited ADRs; depth-driven fix loop per sd-planning [verifier-pass.md](../sd-planning/references/verifier-pass.md) 3b-3c + overrides. Never skip, never ask whether to run; only ask what to do with findings                                                                                                                                                                         | Clean round (`high`: confirmed by a full-scope round), or BLOCKED / TRIED / NEED escalation |
| 4   | Approval      | Present the plan as `/tlc-spec-lean` `references/plan.md` "Then confirm" says. Offer `/spec-to-requirements-table` as a plain-language review sheet, not a gate: only if the user accepts, settling output language first (it runs isolated, can't ask). Then stop. `**Approved**: <YYYY-MM-DD> - user: "<their words>"` only from the user's words. Short path: no `plan.md`, no approval line; the user's go-ahead on `checks.md` lets step 5 run                                       | Approved plan, or short-path go-ahead                                                       |
| 5   | Checks        | `/tlc-spec-lean` `references/checks.md` writes `checks.md` from the approved plan. Before `validate_checks.py` freezes them: fresh opus/high sub-agent, `/sd-review-spec` report-only, spec dir only, confirms every `plan.md` criterion has a check and each proof reaches its claim (`validate_checks.py` checks structure only, not traceability); writes `<spec-dir>/review/checks-review.md`. Apply fixes, then `validate_checks.py <feature>` until exit 0. **Stop: no Build**      | Frozen `checks.md`                                                                          |
| 6   | Memory        | Save only what the next session needs and can't rediscover from code, Git or CLAUDE.md (reason behind a decision, non-obvious invariant, user preference) via `ai-memory-durable-pages`                                                                                                                                                                                                                                                                                                   | Durable page, or nothing worth saving                                                       |

Tell the user the next step is `/sd-lean-execute <feature>`.

## Reference files

- [references/lean-overrides.md](references/lean-overrides.md) — how sd-planning's verifier-pass and spec-personas rules map to `plan.md`/`checks.md`
- [references/diagram.md](references/diagram.md) — mermaid flow of all steps
