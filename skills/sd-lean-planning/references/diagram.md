# sd-lean-planning — Flow Diagram

```mermaid
flowchart TD
    Start([Feature request]) --> A{"1. Open architectural bet?"}
    A -- yes --> A2["Settle it in an ADR"]
    A -- no --> B
    A2 --> B["2. /tlc-plan
    validate_plan.py exits 0, not presented yet
    (short path: checks.md Intent only)"]
    B --> SP{"Short path?"}
    SP -- no --> P["2. opus persona on plan.md
    (completeness, comprehension)
    fixes + validate_plan.py again"]
    SP -- yes --> V
    P --> V["3. /sd-review-spec + original request
    round 1 → fixes → round 2 (fresh verifiers)
    validate_plan.py after fixes"]
    V --> V2{"High after round 2?"}
    V2 -- yes --> X([BLOCKED / TRIED / NEED
    accept / one more round / back to drafting])
    V2 -- no --> Ap["4. Present plan
    offer optional requirements table
    STOP for approval"]
    Ap --> K["5. /tlc-implement: write checks.md
    /sd-review-spec report-only: criterion-to-check (not short path)
    validate_checks.py exits 0, checks frozen"]
    K --> G["6. Evaluate durable memory
    /ai-memory-durable-pages"]
    G --> End([Planned: next is /sd-lean-execute])
```

Track via `TaskCreate`/`TaskUpdate`/`TaskGet`/`TaskList` through all steps.
