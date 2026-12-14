---
rules:
  - id: request
    require:
      - file(.specs/features/*/request.md)
    skippable: true
    step: "0. request.md saved verbatim first (resume: feature dir exists)"
  - id: plan
    require:
      - command(validate_plan.py)
    skippable: true
    step: "2. tlc-spec-lean plan.md -> validate_plan.py exits 0 (short path: no plan.md, so RULE_SKIP: plan)"
  - id: persona
    require:
      - file(.specs/features/*/review/plan-persona.md)
    skippable: true
    step: 2. Persona agent on plan.md (not short path)
  - id: plan-review
    require:
      - skill(sd-review-spec)
    skippable: true
    step: "3. /sd-review-spec on the plan, two rounds (short path: skip)"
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
    require: ["mcp(playwright) | mcp(chrome-devtools) | command(playwright)"]
    skippable: true
    step: 8. UI touched -> Playwright on screens not meant to change
  - id: review
    require:
      - file(.specs/features/*/review.md)
    step: 9. Review by a fresh sub-agent, written to review.md
  - id: memory
    require:
      - "skill(ai-memory-durable-pages) | command(ai-memory write-page)
        | mcp(ai-memory/memory_write_page)"
    skippable: true
    step: 12. Durable memory beyond .specs/STATE.md -> ai-memory-durable-pages
---
