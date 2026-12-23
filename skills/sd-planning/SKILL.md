---
name: sd-planning
description: Generate a reviewed feature plan with tlc-spec-driven (spec, design, tasks), a persona pass on the spec before its approval, and an independent review against the code, with an optional requirements table and taskmaster registration. Use when user says 'plan this feature step by step', 'help me plan this properly', 'generate a plan for this problem', or 'walk through planning this feature'.
argument-hint: "<feature request>"
model: opus
effort: high
disable-model-invocation: true
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "3.0.0"
---

# sd-planning

Drives a feature from request to verified plan: `/tlc-spec-driven` writes the docs, one fresh persona agent reviews `spec.md` before approval, and `/sd-review-spec` audits the full set against the code and the original request. Author ≠ verifier. Track every step with `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList`. Flow: [diagram.md](references/diagram.md).

Doc volume drives review cost: six docs give the verifier more claims to sample. Need no design + task breakdown → suggest `/sd-lean-planning` (one `plan.md` + `checks.md`) before step 1.

| #   | Step         | Action                                                                                                                                                                                                                                                                                        | Output / Gate                                               |
| --- | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| 1   | Spec         | Run `/tlc-spec-driven` on the described problem. After `spec.md` passes `validate_spec.py`, before its approval, run the persona pass — [spec-personas.md](references/spec-personas.md)                                                                                                       | `spec.md` (persona-reviewed), `design.md`, `tasks.md`       |
| 2   | Requirements | Offer `/spec-to-requirements-table` as a plain-language review sheet, not a gate. Accepted → settle output language first (it runs isolated, can't ask), then run it                                                                                                                          | `requirements.md`, or skipped by the user                   |
| 3   | Review       | `/sd-review-spec <spec-dir>` with the original request verbatim. It spawns its own fresh verifiers, asks about findings and runs round 2. After each fix pass, `validate_spec.py` again, and `validate_tasks.py` when `tasks.md` exists. Escalation "return to drafting" → `/tlc-spec-driven` | Zero High after round 2, or BLOCKED / TRIED / NEED decision |
| 4   | Taskmaster   | Ask whether to register the feature; yes → `/sd-insert-taskmaster` with the feature tag                                                                                                                                                                                                       | Registered, or skipped by the user                          |
| 5   | ADR          | Check criteria in [docs-adr.md](references/docs-adr.md); offer an ADR when all are met                                                                                                                                                                                                        | ADR offered or not applicable                               |
| 6   | Memory       | Save only what the next session needs and can't rediscover from code, Git or CLAUDE.md (reason behind a decision, non-obvious invariant, user preference) via `ai-memory-durable-pages`                                                                                                       | Durable page, or nothing worth saving                       |

## Reference files

- [references/spec-personas.md](references/spec-personas.md) — step 1: one opus agent, completeness + comprehension lenses, on `spec.md` before its approval
- [references/diagram.md](references/diagram.md) — mermaid flow of all steps
- [references/docs-adr.md](references/docs-adr.md) — ADR template, numbering, and the three criteria for offering one
