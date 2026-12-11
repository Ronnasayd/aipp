# sd-lean — Flow Diagram

```mermaid
flowchart TD
    Start([Feature request or feature]) --> R{"0. Feature dir exists?"}
    R -- yes --> RT["memory.md resume table
    jump to the step the files show"]
    R -- no --> Q["0. /tlc-spec-lean
    request.md verbatim"]
    Q --> A{"1. Open architectural bet?"}
    A -- yes --> A2["Settle it in an ADR"]
    A -- no --> B
    A2 --> B["2. plan.md, validate_plan.py exits 0
    (short path: answers in request.md)"]
    B --> SP{"Short path?"}
    SP -- no --> P["opus persona on plan.md
    fixes + validate_plan.py again"]
    SP -- yes --> Ap
    P --> V["3. /sd-review-spec + request.md
    round 1 → fixes → round 2"]
    V --> V2{"High after round 2?"}
    V2 -- yes --> X([BLOCKED / TRIED / NEED])
    V2 -- no --> Ap["4. Present plan
    optional requirements table
    STOP for approval"]
    Ap --> Bd["5. build.md slice by slice, commit each
    Landing door: + caveman:migration"]
    Bd --> H{"More slices?"}
    H -- yes --> Bd
    H -- no --> Pr["6. ponytail-review, Must fix: commit"]
    Pr --> D["7. generate-docs, commit"]
    D --> U["8. UI regression gate, if UI touched"]
    U --> Rv["9. Review: sent at HEAD
    fresh sub-agent → review.md"]
    Rv --> F["10. Fix once, Fix pass line, commit"]
    F --> Rp["11. Report"]
    Rp --> M["12. Durable memory if warranted"]
    M --> End([User decides on push/deploy])

    style X fill:#f66
```

Track via `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList` through all steps.
