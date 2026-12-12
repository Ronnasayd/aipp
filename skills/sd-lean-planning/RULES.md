---
rules:
- id: plan
  require:
  - command(validate_plan.py)
  skippable: true
  step: 2. /tlc-plan -> validate_plan.py exits 0
- id: persona
  require:
  - file(.specs/features/*/review/plan-persona.md)
  skippable: true
  step: 2. Persona agent on plan.md (not short path)
- id: plan-review
  require:
  - skill(sd-review-spec)
  skippable: true
  step: 3. /sd-review-spec on the plan, two rounds
- pause: plan approval
- id: checks
  require:
  - command(validate_checks.py)
  step: 5. checks.md -> validate_checks.py exits 0
- id: checks-review
  require:
  - file(.specs/features/*/review/checks-review.md)
  step: 5. /sd-review-spec report-only criterion-to-check review
- id: memory
  step: 6. Durable memory worth saving? -> ai-memory-durable-pages
---

# sd-lean-planning checklist

Detail: [SKILL.md](SKILL.md) · overrides: [references/lean-overrides.md](references/lean-overrides.md)

- [ ] 1. Open architecture bet meeting docs-adr criteria → ADR before the plan. None → skip
- [ ] 2. `/tlc-plan` → `validate_plan.py` exits 0, not presented. Short path (<~3 files, no one-way door): `checks.md` `## Intent` only, no persona
  - [ ] Not short path: one opus persona agent on `plan.md` (completeness + comprehension) → fixes + `validate_plan.py` again
- [ ] 3. `/sd-review-spec <spec-dir>` + original request verbatim: round 1 → fixes → round 2 → `validate_plan.py` after fixes; High left → BLOCKED / TRIED / NEED
- [ ] 4. Present plan, offer `/spec-to-requirements-table` (optional, language first), stop. `**Approved**:` only from the user's words
- [ ] 5. `/tlc-implement` `references/checks.md` → `checks.md` → `/sd-review-spec report-only` criterion-to-check review (`review/checks-review.md`) → fixes → `validate_checks.py` exits 0. Stop: no Build
- [ ] 6. Durable memory worth saving? → `ai-memory-durable-pages`

Next step for the user: `/sd-lean-execute <feature>`.
