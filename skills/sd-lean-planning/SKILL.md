---
name: sd-lean-planning
description: Generate a lean feature plan with tlc-plan and an independent review, stopping at frozen, proof-backed checks with no task breakdown. Use when user says 'lean plan', 'plan this feature lean', 'sd-lean-planning', or wants one reviewed plan and obligations instead of a spec, design and task list.
argument-hint: "<feature request>"
model: opus
effort: high
disable-model-invocation: true
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "2.1.0"
---

# sd-lean-planning

Wraps the lean split upstream: `/tlc-plan` (Plan) then the first phase of `/tlc-implement` (Checks). `/tlc-spec-lean` has no Checks phase, so it is not used here. Changes two things, because `plan.md` and `checks.md` freeze early and review must land first:

- The plan is reviewed **before** it is presented, so the user approves the corrected version. Questions raised by `/tlc-plan`, the persona pass and `/sd-review-spec` are still asked when they come up.
- It stops after Checks. `references/checks.md` says continue into Build without waiting; here Build belongs to `/sd-lean-execute`.

Persona pass reuses `/sd-planning` [spec-personas.md](../sd-planning/references/spec-personas.md) with the overrides in [lean-overrides.md](references/lean-overrides.md). Review = `/sd-review-spec`; author ≠ verifier. Track every step with `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList`. Flow: [diagram.md](references/diagram.md).

| #   | Step         | Action                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Output / Gate                                               |
| --- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| 1   | Architecture | Open bet meeting [docs-adr](../sd-planning/references/docs-adr.md) criteria (which of two architectures, job or request cycle) → settle in an ADR before the plan, which records the shape that won. Offer it to the user; none → skip                                                                                                                                                                                                                                                                                                   | ADR or skipped                                              |
| 2   | Plan         | `/tlc-plan` `references/plan.md` until `validate_plan.py <feature>` exits 0. Do not present yet. Short path (change under ~3 files, no one-way door): write only `checks.md` with its `## Intent` per `/tlc-implement` `references/checks.md`, no `validate_checks.py` yet, no persona pass; step 3 reads it, step 4 presents it, step 5 runs only `validate_checks.py`, with `RULE_SKIP: checks-review — short path, reviewed in step 3` in the final message. Not short path: persona pass on `plan.md`, then `validate_plan.py` again | `plan.md` (persona-reviewed) or short-path `checks.md`      |
| 3   | Review       | `/sd-review-spec <spec-dir>` with the original request verbatim, on `plan.md` (short path: `checks.md`) + cited ADRs. After each fix pass, `validate_plan.py` again. Escalation "return to drafting" → `/tlc-plan`. Never skip, never ask whether to run                                                                                                                                                                                                                                                                                 | Zero High after round 2, or BLOCKED / TRIED / NEED decision |
| 4   | Approval     | Present the plan as `/tlc-plan` `references/plan.md` "Then confirm" says. Offer `/spec-to-requirements-table` as a plain-language review sheet, not a gate: only if the user accepts, settling output language first (it runs isolated, can't ask). Then stop. `**Approved**: <YYYY-MM-DD> - user: "<their words>"` only from the user's words. Short path: no `plan.md`, no approval line; the user's go-ahead on `checks.md` lets step 5 run                                                                                           | Approved plan, or short-path go-ahead                       |
| 5   | Checks       | `/tlc-implement` `references/checks.md` writes `checks.md` from the approved plan. Before `validate_checks.py` freezes them: `/sd-review-spec report-only <spec-dir>` confirms every `plan.md` criterion has a check and each proof reaches its claim (`validate_checks.py` checks structure only, not traceability); output `<spec-dir>/review/checks-review.md`. Apply fixes, then `validate_checks.py <feature>` until exit 0. **Stop: no Build**                                                                                     | Frozen `checks.md`                                          |
| 6   | Memory       | Save only what the next session needs and can't rediscover from code, Git or CLAUDE.md (reason behind a decision, non-obvious invariant, user preference) via `ai-memory-durable-pages`                                                                                                                                                                                                                                                                                                                                                  | Durable page, or nothing worth saving                       |

Tell the user the next step is `/sd-lean-execute <feature>`.

## Reference files

- [references/lean-overrides.md](references/lean-overrides.md) — how sd-planning's persona pass maps to `plan.md`
- [references/diagram.md](references/diagram.md) — mermaid flow of all steps
