# Steps 2 and 6 — Fresh-context verifier

Whoever drafted or discussed the spec shares its blind spots, so verification runs in a subagent that has never seen this conversation.

## Spawning the verifier

| Rule        | Detail                                                                                                                                                                                                                                                                                             |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Tool        | `Agent` tool, `general-purpose`, `model: "opus"`, effort `high`, both passed explicitly (else it inherits the parent's)                                                                                                                                                                            |
| Fresh agent | Never `subagent_type: "fork"`. Each round = **new** agent; never `SendMessage` an earlier verifier                                                                                                                                                                                                 |
| Prompt      | Only: repo root, absolute paths of spec files + cited ADRs, original request verbatim (when given), path of [verification-checklist.md](verification-checklist.md), output path; round 2 also `review/settled.md` path                                                                             |
| Never pass  | Conversation summary, author rationale, own suspicions, expected findings                                                                                                                                                                                                                          |
| Output file | No edits to code or docs. Writes, in English, `<spec-dir>/review/verify-round-<N>.md`: one row per **false or unverifiable** claim — ID `R<N>-<n>`, quoted claim + doc `path:line`, status, evidence (`path:line` or command output), proposed severity. Confirmed claims: one count line, no rows |
| Final msg   | File path + counts per status and severity only. Missing/empty file → retry once, then stop and tell the user                                                                                                                                                                                      |
| Disposition | Main agent fills a `Disposition` column in that file (Step 3); no finding dropped. Round 2 finding matching a round 1 one → cite its ID (`same as R1-3`)                                                                                                                                           |
| No subagent | Harness lacks a subagent tool → verify inline; Step 8 says "not fresh-context"                                                                                                                                                                                                                     |

## Round 2 (Step 6)

| Rule              | Detail                                                                                                                                                                      |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Scope             | Full doc set, not only touched files                                                                                                                                        |
| High left         | STOP before fixing. One `AskUserQuestion` (NEED in BLOCKED / TRIED / NEED): accept and proceed (open findings in the report) / one more round / return the spec to drafting |
| No High           | Its Medium and Inconsistency findings get one Steps 3-5 pass; review ends                                                                                                   |
| Settled list      | `<spec-dir>/review/settled.md`: KEEP findings and ESCALATE ones the user confirmed without change, by ID. Verifier re-raising one (same scope, same issue) → not reopened   |
| Applied ≠ settled | An applied fix never settles a finding. Round 2 raises the same issue at the same scope → fix failed → reopen                                                               |
