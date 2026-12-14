---
rules:
  - id: validate-checks
    require: ["command(validate_checks.py)"]
    step: "Validate feature — checks.md exists, validate_checks.py --execute exits 0"
  - id: implement
    require: ["skill(tlc-implement)"]
    step: "Read lean skill — invoke /tlc-implement"
  - id: proofs
    require: ["command(check_proofs.py)"]
    step: "Verify — check_proofs.py, then Verifier + screens sub-agent"
  - id: gate
    require: ["command(validate_verification.py)"]
    step: "Gate — validate_verification.py exits 0"
  - id: quality
    require: ["skill(ponytail-review)"]
    skippable: true
    step: "Quality review — ponytail-review once, scoped to run commits"
  - id: docs
    require: ["skill(generate-docs)"]
    skippable: true
    step: "Sync docs — generate-docs update mode (skip if nothing doc-worthy)"
  - id: ui-gate
    require: ["mcp(playwright) | mcp(chrome-devtools) | command(playwright)"]
    skippable: true
    step: "UI regression gate — Playwright on screens the feature did not set out to change"
  - id: memory
    require:
      - "skill(ai-memory-durable-pages) | command(ai-memory write-page)
        | mcp(ai-memory/memory_write_page)"
    skippable: true
    step: "Save permanent memory — ai-memory-durable-pages, only what the next session cannot rediscover"
---
