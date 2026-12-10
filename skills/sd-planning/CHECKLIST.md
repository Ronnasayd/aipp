# sd-planning checklist

Detail: [SKILL.md](SKILL.md) · persona pass: [references/spec-personas.md](references/spec-personas.md)

- [ ] No design + task breakdown needed → suggest `/sd-lean-planning` first
- [ ] 1. `/tlc-spec-driven` → spec docs
  - [ ] `spec.md` passes `validate_spec.py` → one opus persona agent (completeness + comprehension) → fixes + `validate_spec.py` again → then spec approval
- [ ] 2. Offer `/spec-to-requirements-table` (optional; language first)
- [ ] 3. `/sd-review-spec <spec-dir>` + original request verbatim: round 1 → fixes → round 2 → High left → BLOCKED / TRIED / NEED
- [ ] 4. Ask: register in taskmaster? → `/sd-insert-taskmaster <tag>`
- [ ] 5. ADR criteria met? → offer ADR
- [ ] 6. Durable memory worth saving? → `ai-memory-durable-pages`
