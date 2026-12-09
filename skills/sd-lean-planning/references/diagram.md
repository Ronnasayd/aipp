# sd-lean-planning — Flow Diagram

```mermaid
flowchart TD
    Start([Feature request]) --> DP["0. Review depth: depth= argument,
    else ask user (low / medium / high); short path → low"]
    DP --> A{"1. Open architectural bet?"}
    A -- yes --> A2["Settle it in an ADR"]
    A -- no --> B
    A2 --> B["2. /tlc-spec-lean Plan
    validate_plan.py exits 0, not presented yet
    (short path: checks.md Intent only)"]
    B --> SP{"depth medium or high
    and not short path?"}
    SP -- yes --> P["2. opus personas on plan.md
    (medium: 1 agent, 3 lenses; high: 3 agents)
    fixes + validate_plan.py again"]
    SP -- no --> V
    P --> V["3. Verifier (fresh opus/high sub-agent, no inherited context)
    /sd-review-spec report-only vs original request + code"]
    V --> V2{"Gaps found?"}
    V2 -- yes --> VL{"Churn, or High found and round limit hit?
    (medium: 3, high: 5, round 1 included)"}
    VL -- yes --> X([STOP before fixing: BLOCKED / TRIED / NEED
    accept / continue past limit / back to drafting])
    VL -- no --> V3["Show gaps to user,
    apply fixes (/sd-review-spec steps 4-5),
    validate_plan.py again"]
    V3 -- "High remains: new scoped verifier" --> V
    V3 -- "high: clean round not yet confirmed → full-scope confirmation round" --> V
    V3 -- "depth low; medium clean round; high confirmed" --> Ap
    V2 -- "no, high, not yet confirmed: full-scope confirmation round" --> V
    V2 -- "no, depth low or medium, or high already confirmed" --> Ap["4. Present plan
    offer optional requirements table
    STOP for approval"]
    Ap --> K["5. Write checks.md
    fresh opus/high criterion-to-check review
    validate_checks.py exits 0, checks frozen"]
    K --> G["6. Evaluate durable memory
    /ai-memory-durable-pages"]
    G --> End([Planned: next is /sd-lean-execute])
```

Track via `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList` through all steps — status updates keep user informed.
