# Overrides to sd-planning persona pass

Source: sd-planning [spec-personas.md](../../sd-planning/references/spec-personas.md). Apply unchanged except below. Short path: no persona pass.

| sd-planning says                                                   | Lean reads                                                            |
| ------------------------------------------------------------------ | --------------------------------------------------------------------- |
| `spec.md`                                                          | `plan.md`                                                             |
| `validate_spec.py`                                                 | `validate_plan.py <feature>`                                          |
| Runs inside step 1, before spec approval                           | Runs in step 2 after `validate_plan.py` exits 0, before step 3 review |
| Output `review/spec-persona.md`                                    | `review/plan-persona.md`                                              |
| Resolve 1: one round with `/tlc-spec-driven`'s open spec questions | One round with the plan's open questions                              |
| Resolve 5: `/tlc-spec-driven` presents spec for approval           | Go to step 3; approval waits for step 4                               |
| `design.md`, `tasks.md` inherit gaps                               | `checks.md` inherits gaps                                             |
