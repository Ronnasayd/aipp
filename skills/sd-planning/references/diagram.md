# sd-planning — Flow Diagram

```mermaid
flowchart TD
    Start([Feature request / spec input]) --> DP["0. Review depth: depth= argument,
    else ask user (low / medium / high)"]
    DP --> S["1. /tlc-spec-driven
    write spec.md, validate_spec.py"]
    S --> SP{"depth medium or high?"}
    SP -- yes --> P["1a. opus personas on spec.md
    (medium: 1 agent, 3 lenses; high: 3 agents)
    (comprehension, completeness, scope)
    fixes + validate_spec.py again"]
    SP -- no --> B
    P --> B["1. spec approval, then design.md, tasks.md"]
    B --> C["2. /spec-to-requirements-table
    generate requirements.md"]
    C --> V["3. Verifier (fresh sub-agent, no inherited context)
    /sd-review-spec report-only vs original request + code"]
    V --> V2{"Gaps found?"}
    V2 -- yes --> VL{"Churn, or High found and round limit hit?
    (medium: 3, high: 5, round 1 included)"}
    VL -- yes --> X([STOP before fixing: BLOCKED / TRIED / NEED
    accept / continue past limit / back to drafting])
    VL -- no --> V3["Show gaps to user,
    apply fixes (/sd-review-spec steps 4-5, 6-7)"]
    V3 -- "High remains: new scoped verifier" --> V
    V3 -- "high: clean round not yet confirmed → full-scope confirmation round" --> V
    V3 -- "depth low; medium clean round; high confirmed (two clean rounds in a row)" --> D
    V2 -- "no, high, not yet confirmed: full-scope confirmation round" --> V
    V2 -- "no, depth low or medium, or high already confirmed" --> D{"Register in
    taskmaster?"}
    D -- yes --> E["/sd-insert-taskmaster"]
    D -- no --> F
    E --> F["5. Check docs-adr criteria
    offer ADR if met"]
    F --> G["6. Evaluate durable memory
    (reason/invariant/preference only)
    /ai-memory-durable-pages"]
    G --> End([Plan complete])
```

Track via `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList` through all steps — status updates keep user informed.
