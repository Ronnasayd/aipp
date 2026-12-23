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
    skippable: true
    step: 5. /sd-review-spec report-only criterion-to-check review (not short path)
  - id: memory
    require:
      - "skill(ai-memory-durable-pages) | command(ai-memory write-page)
        | mcp(ai-memory/memory_write_page)"
    skippable: true
    step: 6. Durable memory worth saving? -> ai-memory-durable-pages
---
