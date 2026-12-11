---
name: sd-lean
description: "Plan, build and review a feature end to end with tlc-spec-lean 3.x (Plan -> Build -> Review): one reviewed plan approved by the user, slice-by-slice build with migration, quality, docs and UI regression layers, then tlc-spec-lean's fresh-sub-agent review and one fix pass. No checks.md, proofs or gate. Use when user says 'sd-lean', 'lean feature', 'spec-lean this feature', 'plan and build lean', or 'continue the lean feature'."
argument-hint: "<feature request | feature>"
model: opus
effort: high
disable-model-invocation: true
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.0.0"
---

# sd-lean

Wraps `/tlc-spec-lean` 3.x whole: Plan → Build → Review, one skill, one human stop (plan approval). No `checks.md`, proofs or verification gate: 3.x dropped them; for that flow use `/sd-lean-planning` → `/sd-lean-execute`. Its Rules 1-7 hold unchanged; this skill layers on top:

- Plan reviewed (persona + `/sd-review-spec`) **before** it is presented.
- Build adds `caveman:migration`, `ponytail-review`, docs sync, UI regression gate.
- **Everything lands before the review is sent.** `**Review:** sent at <hash>` names the last build commit; review fixes, docs and regression fixes after it are commits the reviewer never saw.

Resolve `/tlc-spec-lean` references and scripts from its own directory. Persona pass = `/sd-planning` [spec-personas.md](../sd-planning/references/spec-personas.md) with [lean-overrides.md](../sd-lean-planning/references/lean-overrides.md), except last row: the build inherits gaps. Author ≠ verifier. Track every step with `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList`. Flow: [diagram.md](references/diagram.md).

| #   | Step         | Action                                                                                                                                                                                                                                                                                                                 | Output / Gate                                                           |
| --- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| 0   | Resume       | Feature dir exists → `/tlc-spec-lean` `references/memory.md` "Where the files put you", jump to that step. New → invoke `/tlc-spec-lean`, save the request verbatim to `request.md` before anything else                                                                                                               | `request.md`, or resume point                                           |
| 1   | Architecture | Open bet meeting [docs-adr](../sd-planning/references/docs-adr.md) criteria → settle in an ADR before the plan. Offer it to the user; none → skip                                                                                                                                                                      | ADR or skipped                                                          |
| 2   | Plan         | `/tlc-spec-lean` `references/plan.md` until `validate_plan.py <feature>` exits 0. Do not present yet. Not short path: persona pass on `plan.md`, then `validate_plan.py` again. Short path (under ~3 files, no one-way door): no `plan.md`, product answers under the request in `request.md`, no persona pass         | `plan.md` (persona-reviewed) or short-path `request.md`                 |
| 3   | Plan review  | `/sd-review-spec <spec-dir>` with `request.md` verbatim, on `plan.md` + cited ADRs. After each fix pass, `validate_plan.py` again. Escalation "return to drafting" → step 2. Never skip, never ask whether to run. Short path: skip (`request.md` is verbatim, never edited; step 9 reviews it)                        | Zero High after round 2, or BLOCKED / TRIED / NEED; short path: skipped |
| 4   | Approval     | Present as `/tlc-spec-lean` `references/plan.md` "Before presenting" says. Offer `/spec-to-requirements-table` as optional review sheet (output language first; runs isolated). **Stop.** `**Approved**: <YYYY-MM-DD> - user: "<their words>"` only from the user's words. Short path: user's go-ahead on `request.md` | Approved plan, or short-path go-ahead                                   |
| 5   | Build        | `/tlc-spec-lean` `references/build.md` slice by slice, S1 first, one commit per slice, `check_commit.py` before each. Slice behind a `Landing` door (schema, persisted data, public API, protocol, config) also applies `caveman:migration`; skip silently if not installed. Stop at "Then send the review"            | Slices committed, repo test/build/lint green                            |
| 6   | Quality      | `ponytail-review` once, scoped to this run's commits. **Must fix** → fix + commit now. **Should fix** / **Nice to have** → user decides; accepted ones fixed + committed here. Skip silently if not installed                                                                                                          | Findings fixed or listed for the report                                 |
| 7   | Docs         | `generate-docs` update mode, scoped to this run's commits, when doc-worthy; commit                                                                                                                                                                                                                                     | `docs/` matches the feature, or skipped                                 |
| 8   | UI gate      | Build touched UI → Playwright MCP (or similar) on screens the feature did not set out to change; `build.md` "Screens" already covers the ones it changed. Broken → fix + commit                                                                                                                                        | No regression elsewhere, or skipped for non-UI                          |
| 9   | Review       | Tree clean, then `/tlc-spec-lean` `references/review.md` "Send it" unchanged: `**Review:** sent at <HEAD>`, fresh sub-agent, fixed prompt, nothing of your own                                                                                                                                                         | `review.md` with verdict                                                |
| 10  | Fix pass     | `references/review.md` "Fix once": one pass, `**Fix pass:**` line, commit, clean tree. A fix that changes documented behavior commits its docs change with it. Product-decision or capture findings → user. No second review                                                                                           | `**Fix pass:** done`, tree clean                                        |
| 11  | Report       | `references/review.md` "Report", plus ponytail verdict with open findings and docs outcome. Red command or unfixed finding first                                                                                                                                                                                       | Local commits only; push/deploy wait for the user's explicit go-ahead   |
| 12  | Memory       | `<project>/.specs/STATE.md` holds feature decisions (`AD-NNN`). Beyond it, save only what the next session can't rediscover from code, Git or CLAUDE.md via `ai-memory-durable-pages`                                                                                                                                  | Durable page, or nothing worth saving                                   |

## Reference files

- [references/diagram.md](references/diagram.md) — mermaid flow of all steps
- [references/troubleshooting.md](references/troubleshooting.md) — common failures and fixes
