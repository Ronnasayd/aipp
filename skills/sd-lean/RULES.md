---
rules:
- id: request
  require:
  - file(.specs/features/*/request.md)
  skippable: true
  step: '0. request.md saved verbatim first (resume: feature dir exists)'
- id: plan
  require:
  - command(validate_plan.py)
  skippable: true
  step: '2. tlc-spec-lean plan.md -> validate_plan.py exits 0 (short path: answers in request.md)'
- id: persona
  require:
  - file(.specs/features/*/review/plan-persona.md)
  skippable: true
  step: 2. Persona agent on plan.md (not short path)
- id: plan-review
  require:
  - skill(sd-review-spec)
  skippable: true
  step: '3. /sd-review-spec on the plan, two rounds (short path: skip)'
- pause: plan approval
- id: build
  require:
  - command(git commit)
  step: 5. Build slice by slice, one commit per slice
- id: quality
  require:
  - skill(ponytail-review)
  skippable: true
  step: 6. ponytail-review on the run's commits
- id: docs
  require:
  - skill(generate-docs)
  skippable: true
  step: 7. generate-docs update mode (skip if nothing doc-worthy)
- id: ui-gate
  step: 8. UI touched -> Playwright on screens not meant to change
- id: review
  require:
  - file(.specs/features/*/review.md)
  step: 9. Review by a fresh sub-agent, written to review.md
- id: memory
  step: 12. Durable memory beyond .specs/STATE.md -> ai-memory-durable-pages
---

# sd-lean checklist

Detail: [SKILL.md](SKILL.md) · flow: [references/diagram.md](references/diagram.md)

- [ ] 0. Feature dir exists → `/tlc-spec-lean` `references/memory.md` resume table. New → `request.md` verbatim first
- [ ] 1. Open architecture bet meeting docs-adr criteria → ADR before the plan. None → skip
- [ ] 2. `/tlc-spec-lean` `references/plan.md` → `validate_plan.py` exits 0, not presented. Short path (<~3 files, no one-way door): answers in `request.md`, no `plan.md`, no persona
  - [ ] Not short path: one opus persona agent on `plan.md` → fixes + `validate_plan.py` again
- [ ] 3. `/sd-review-spec <spec-dir>` + `request.md` verbatim: round 1 → fixes → round 2; `validate_plan.py` after fixes; High left → BLOCKED / TRIED / NEED. Short path: skip
- [ ] 4. Present plan, offer `/spec-to-requirements-table` (optional, language first), stop. `**Approved**:` only from the user's words
- [ ] 5. `/tlc-spec-lean` `references/build.md`: S1 first, slice per commit, `check_commit.py`. `Landing` door slice → `caveman:migration`. Repo test/build/lint green
- [ ] 6. `ponytail-review` on run commits. **Must fix** → commit now; rest → user decides
- [ ] 7. `generate-docs` update mode → commit. Skip if nothing doc-worthy
- [ ] 8. UI touched → Playwright on screens not meant to change. Skip for non-UI
- [ ] 9. Tree clean → `/tlc-spec-lean` `references/review.md` send: `**Review:** sent at <HEAD>`, fresh sub-agent
- [ ] 10. Fix once → `**Fix pass:**` line → commit, clean tree. No second review
- [ ] 11. Report: outcome first, review verdict, ponytail open findings, docs. Push/deploy wait for the user
- [ ] 12. Durable memory beyond `<project>/.specs/STATE.md`? → `ai-memory-durable-pages`

Invariant: every commit of steps 5-8 lands before `**Review:** sent at <hash>`; after it, only the fix pass commits.
