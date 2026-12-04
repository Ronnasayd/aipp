# sd-planning checklist

Detail: [SKILL.md](SKILL.md) · step 3: [references/verifier-pass.md](references/verifier-pass.md)

- [ ] 0. Depth (`depth=` arg or one `AskUserQuestion`), before step 1
- [ ] 1. `/tlc-spec-driven` → spec docs
  - [ ] `medium`/`high`: `spec.md` passes `validate_spec.py` → opus personas (`medium`: 1 agent, 3 lenses; `high`: 3 agents) ([spec-personas.md](references/spec-personas.md)) → fixes + `validate_spec.py` again → then spec approval
- [ ] 2. Language settled with user → `/spec-to-requirements-table <spec-dir> <language>`
- [ ] 3. Fresh opus/high verifier, `/sd-review-spec` report-only, original request verbatim + spec dir only
  - [ ] Fixes per `/sd-review-spec` steps 4-5, 6-7; skip its Step 5.5
  - [ ] Re-verify only re-verified severities (`medium`: High; `high`: High, plus Medium and Inconsistency only while the round has a High; `low`: none), new scoped verifier + `review/settled.md`
  - [ ] End: `medium` first clean round (zero High); `high` two clean rounds in a row, the second a full-scope confirmation round
  - [ ] Limit 3 (`medium`) / 5 (`high`) rounds, round 1 included; limit with High, or churn → STOP before fixing → BLOCKED / TRIED / NEED, NEED = `AskUserQuestion` (accept / continue past limit / back to drafting)
- [ ] 4. Ask: register in taskmaster? → `/sd-insert-taskmaster <tag>`
- [ ] 5. ADR criteria met? → offer ADR
- [ ] 6. Durable memory worth saving? → `ai-memory-durable-pages`
