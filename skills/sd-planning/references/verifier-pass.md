# Step 3 — Verifier pass and depth-driven fix loop

Always-on, author ≠ verifier. Never skip it and never ask whether to run it; only ask what to do with findings.

## 3a. Settle the review depth (done at step 0, before step 1)

| Condition                                             | Action                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `/sd-planning` invoked with `depth=low\|medium\|high` | Use it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| No `depth` argument, or unrecognized value            | Ask once with `AskUserQuestion` before step 1, explaining each level as in `/sd-review-spec`'s Review depth table: `low` = no re-verification after fixes (cheapest); `medium` = 1 opus agent reviews `spec.md` with 3 lenses before its approval, then re-verify High fixes only (recommended); `high` = re-verify High fixes, plus Medium and Inconsistency fixes only while the round has a High, and confirm the first clean round with a full-scope round, and 3 opus personas (one lens each) review `spec.md` before its approval ([spec-personas.md](spec-personas.md)) (most expensive) |

## 3b. Dispatch the verifier

| Rule         | Detail                                                                                                                                                                                                                                                |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agent        | Fresh sub-agent, `model: "opus"`, effort `high` in every round; no inherited context from steps 1-2                                                                                                                                                   |
| Runs         | `/sd-review-spec` in report-only mode against `spec.md`, `design.md`, `tasks.md`, `requirements.md`, cited ADRs                                                                                                                                       |
| Input (only) | Original feature request, verbatim as the user stated it; the feature's spec dir path                                                                                                                                                                 |
| Checks       | Every doc claim vs real code; full set covers what the original request needs: scope, constraints, edge cases, dependencies, every `requirements.md` requirement traced to a task                                                                     |
| Output       | No edits. Writes `<spec-dir>/review/verify-round-<N>.md` (one row per claim, ID `R<N>-<n>`); final message = file path + counts per status and severity only. Main agent reads the file and fills its `Disposition` column (`/sd-review-spec` Step 3) |

## 3c. Fix loop

Round = one verifier run; the first dispatch is round 1, and limits count every run.

```mermaid
flowchart TD
    R["Verifier round N"] --> G{"Gaps?"}
    G -- no --> C{"Depth high and this round
    is not a confirmation round?"}
    C -- no --> Done([Step 4])
    C -- yes --> R3
    G -- yes --> H{"Churn, or High found and round limit hit?
    medium: 3, high: 5"}
    H -- "yes" --> E([STOP before fixing: escalate this round's findings
    BLOCKED / TRIED / NEED — NEED = AskUserQuestion:
    accept / continue past limit / back to drafting])
    H -- no --> F["Show gaps to user; fix per /sd-review-spec steps 4-5, 6-7
    (skip its Step 5.5 — this loop replaces it)"]
    F --> Q{"Depth low?"}
    Q -- yes --> Done
    Q -- no --> Z{"Round had zero High (clean)?"}
    Z -- "yes: medium, or high confirmation round" --> Done
    Z -- "yes: high, scoped round" --> R3["New fresh sub-agent, confirmation round:
    full doc set + original request, given spec-dir/review/settled.md
    (round limit hit → Done, reported not confirmed)"] --> R
    Z -- no --> R2["New fresh sub-agent (never SendMessage to the old one),
    scoped to files/claims touched by this round's fixes
    (medium: High fixes; high: High fixes plus the same round's Medium, Inconsistency fixes),
    given spec-dir/review/settled.md"] --> R
```

| Rule                      | Detail                                                                                                                                                             |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Clean round               | Verifier ran and reported zero High that is not settled; decided before applying that round's fixes                                                                |
| Re-verified severities    | Fixes the next round checks. `low`: none; `medium`: High; `high`: High; Medium, Inconsistency only while the round has a High                                      |
| Outside re-verified       | One fix pass, no re-verification (`low`: every finding, step ends after one fix pass)                                                                              |
| Loop ends                 | `medium`: first clean round. `high`: two clean rounds in a row, the second a full-scope confirmation round. Or round limit (3 at `medium`, 5 at `high`)            |
| Clean round's leftovers   | Its Medium and Inconsistency findings get one fix pass; at `medium` no new round; at `high` the confirmation round follows                                         |
| Limit hit with High left  | STOP before applying that round's fixes; escalate all its findings to the user (BLOCKED / TRIED / NEED)                                                            |
| Churn                     | New finding at the scope of an earlier round's fix, resolved by reverting that fix → STOP and escalate the same way                                                |
| Escalation options        | One `AskUserQuestion`: accept and proceed (open findings recorded) / continue past the limit (one more round per answer) / return to drafting (`/tlc-spec-driven`) |
| Scope of re-verify rounds | Only files/claims touched by the fixes, not the full doc set; the `high` confirmation round is the only full-scope re-run                                          |
| Settled list              | Pass `<spec-dir>/review/settled.md` so contested/declined findings are not reopened                                                                                |

Full loop rules (same vs new, applied ≠ settled): `/sd-review-spec` [verifier-loop.md](../../sd-review-spec/references/verifier-loop.md).
