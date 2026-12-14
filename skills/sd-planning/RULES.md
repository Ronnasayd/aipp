---
rules:
  - id: spec
    require:
      - skill(tlc-spec-driven)
    skippable: true
    step: 1. /tlc-spec-driven -> spec docs
  - id: spec-valid
    require:
      - command(validate_spec.py)
    skippable: true
    step: 1. spec.md passes validate_spec.py
  - id: persona
    require:
      - file(.specs/features/*/review/spec-persona.md)
    skippable: true
    step: 1. Persona agent on spec.md, before spec approval
  - pause: spec approval
  - id: tasks-valid
    require:
      - command(validate_tasks.py)
    skippable: true
    step: 1. tlc-spec-driven design + tasks -> validate_tasks.py
  - pause: tasks approval
  - id: spec-review
    require:
      - skill(sd-review-spec)
    step: 3. /sd-review-spec + original request, two rounds
  - id: taskmaster
    require:
      - skill(sd-insert-taskmaster)
    skippable: true
    step: 4. Register in taskmaster? -> /sd-insert-taskmaster
  - id: memory
    require:
      - "skill(ai-memory-durable-pages) | command(ai-memory write-page)
        | mcp(ai-memory/memory_write_page)"
    skippable: true
    step: 6. Durable memory worth saving? -> ai-memory-durable-pages
---
