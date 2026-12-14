---
rules:
  - id: implement
    require:
      - command(git commit)
    step: "3. Run tlc-spec-driven Execute: one commit per task"
  - id: proofs
    require:
      - command(check_proofs.py)
    step: 3. check_proofs.py on the feature
  - id: gate
    require:
      - command(validate_verification.py)
    step: 3. validate_verification.py exits 0
  - id: quality
    require:
      - skill(ponytail-review)
    skippable: true
    step: 6. ponytail-review once, scoped to this run's commits
  - id: docs
    require:
      - skill(generate-docs)
    skippable: true
    step: 7. generate-docs update mode (skip if nothing doc-worthy)
  - id: taskmaster-sync
    step: 4-5. Sync taskmaster status per task and on the Verifier outcome
  - id: ui-gate
    require: ["mcp(playwright) | mcp(chrome-devtools) | command(playwright)"]
    skippable: true
    step: 8. UI touched -> Playwright golden path + edge cases
  - id: memory
    require:
      - "skill(ai-memory-durable-pages) | command(ai-memory write-page)
        | mcp(ai-memory/memory_write_page)"
    skippable: true
    step: 10. Durable memory worth saving? -> ai-memory-durable-pages
---
