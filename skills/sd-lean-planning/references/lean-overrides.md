# Overrides to sd-planning review rules

Source rules: sd-planning [verifier-pass.md](../../sd-planning/references/verifier-pass.md) (step 3) and [spec-personas.md](../../sd-planning/references/spec-personas.md) (step 2 persona pass). Apply them unchanged except below.

## Both

| sd-planning says   | Lean reads                                         |
| ------------------ | -------------------------------------------------- |
| `spec.md`          | `plan.md` (short path: `checks.md`)                |
| `validate_spec.py` | `validate_plan.py <feature>`                       |
| `/tlc-spec-driven` | `/tlc-spec-lean` Plan phase                        |
| Spec dir           | `.specs/features/<feature>/`                       |
| Short path         | Always `depth=low`: no personas, no depth question |

## Persona pass (step 2)

| sd-planning says                                                   | Lean reads                                                              |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| Runs inside step 1, before spec approval                           | Runs in step 2 after `validate_plan.py` exits 0, before step 3 verifier |
| Output `review/spec-persona-*.md`                                  | `review/plan-persona-*.md`                                              |
| Resolve 2: one round with `/tlc-spec-driven`'s open spec questions | One round with the plan's open questions                                |
| Resolve 6: `/tlc-spec-driven` presents spec for approval           | Go to step 3; approval waits for step 4                                 |
| `design.md`, `tasks.md`, `requirements.md` inherit gaps            | `checks.md` inherits gaps                                               |

## Verifier loop (step 3)

| sd-planning says                                                     | Lean reads                                                                                                           |
| -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Doc set: `spec.md`, `design.md`, `tasks.md`, `requirements.md`, ADRs | `plan.md` (short path: `checks.md`) + cited ADRs; `requirements.md` does not exist yet                               |
| Checks every `requirements.md` requirement traced to a task          | Every request need traced to a `plan.md` criterion                                                                   |
| Fix per `/sd-review-spec` steps 4-5, 6-7                             | Steps 4-5 only; skip 5.5 (this loop replaces it) and 6 (no taskmaster on lean path); then `validate_plan.py` exits 0 |
| Loop ends → step 4 (taskmaster)                                      | Loop ends → step 4 (approval)                                                                                        |
| Escalation "return to drafting (`/tlc-spec-driven`)"                 | Return to `/tlc-spec-lean` Plan phase                                                                                |
