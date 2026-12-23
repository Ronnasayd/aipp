# sd-planning — Flow Diagram

```mermaid
flowchart TD
    Start([Feature request]) --> S["1. /tlc-spec-driven
    write spec.md, validate_spec.py"]
    S --> P["1. opus persona on spec.md
    (completeness, comprehension)
    fixes + validate_spec.py again"]
    P --> B["1. spec approval, then design.md, tasks.md"]
    B --> C{"2. Requirements table wanted?"}
    C -- yes --> C2["/spec-to-requirements-table"]
    C -- no --> V
    C2 --> V["3. /sd-review-spec + original request
    round 1 → fixes → round 2 (fresh verifiers)
    validate_spec.py + validate_tasks.py after fixes"]
    V --> V2{"High after round 2?"}
    V2 -- yes --> X([BLOCKED / TRIED / NEED
    accept / one more round / back to drafting])
    V2 -- no --> D{"4. Register in
    taskmaster?"}
    D -- yes --> E["/sd-insert-taskmaster"]
    D -- no --> F
    E --> F["5. Check docs-adr criteria
    offer ADR if met"]
    F --> G["6. Evaluate durable memory
    /ai-memory-durable-pages"]
    G --> End([Plan complete])
```

Track via `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList` through all steps.
