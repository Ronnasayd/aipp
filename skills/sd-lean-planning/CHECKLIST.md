# sd-lean-planning checklist

Detail: [SKILL.md](SKILL.md) · overrides: [references/lean-overrides.md](references/lean-overrides.md)

- [ ] 0. Depth (`depth=` arg or one `AskUserQuestion`); short path → `low`, no question
- [ ] 1. Open architecture bet meeting docs-adr criteria → ADR before the plan. None → skip
- [ ] 2. `/tlc-spec-lean` Plan → `validate_plan.py` exits 0, not presented. Short path (<~3 files, no one-way door): `checks.md` `## Intent` only
  - [ ] `medium`/`high`, not short path: opus personas on `plan.md` (`medium`: 1 agent, 3 lenses; `high`: 3 agents) → fixes + `validate_plan.py` again
- [ ] 3. Fresh opus/high verifier, `/sd-review-spec` report-only, original request verbatim + spec dir only
  - [ ] Fixes per `/sd-review-spec` steps 4-5; skip 5.5 and 6; `validate_plan.py` again
  - [ ] Re-verify per depth (`medium`: High; `high`: High, plus Medium and Inconsistency only while the round has a High; `low`: none), new scoped verifier + `review/settled.md`
  - [ ] Limit 3 (`medium`) / 5 (`high`) rounds, round 1 included; limit with High, or churn → STOP before fixing → BLOCKED / TRIED / NEED
- [ ] 4. Present plan, offer `/spec-to-requirements-table` (optional, language first), stop. `**Approved**:` only from the user's words
- [ ] 5. `checks.md` → fresh opus/high criterion-to-check review (`review/checks-review.md`) → fixes → `validate_checks.py` exits 0. Stop: no Build
- [ ] 6. Durable memory worth saving? → `ai-memory-durable-pages`

Next step for the user: `/sd-lean-execute <feature>`.
