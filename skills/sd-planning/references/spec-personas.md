# Step 1 — Persona pass on spec.md

Catch gaps in `spec.md` before `design.md` and `tasks.md` inherit them. Always runs; one agent. Scope (unrequested requirements, unneeded generality) is the verifier's job: `/sd-review-spec` checklist item 11.

## When

`/tlc-spec-driven` wrote `spec.md` and `validate_spec.py` exits clean → run this pass → then `/tlc-spec-driven` presents the spec for approval. Never after approval (a fix that changes a criterion would have to go back to the user). Design/Tasks skipped by auto-sizing → still run it.

## Dispatch

| Rule         | Detail                                                                                                                                                               |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agent        | One fresh sub-agent, `model: "opus"`, effort `high`, both passed explicitly; never `fork`                                                                            |
| Input (only) | Original feature request verbatim; absolute path of `spec.md` (+ cited captures/ADRs); repo root; both lenses below; output path `<spec-dir>/review/spec-persona.md` |
| Never pass   | Conversation summary, author rationale, expected findings                                                                                                            |
| Scope        | `spec.md` only. Code reads only to judge a claim the spec makes; claims vs code at depth is step 3's job                                                             |
| Output       | No edits. One row per finding: ID `P-<lens>-<n>`, quoted text + `spec.md:line`, lens, issue, proposed severity, rationale                                            |
| Final msg    | File path + counts per severity only. Missing/empty file → retry once, then record the agent as not run and tell the user                                            |

## Lenses

| Lens            | Asks                                                                                                                                                                                                                  |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `completeness`  | Every need in the original request covered by a requirement; each acceptance criterion testable with one observable outcome; error paths, empty/limit inputs, permissions, concurrency, state transitions             |
| `comprehension` | Can a reader with no context state what is built, why, for whom, and what done looks like? Every term defined or obvious (not only by a code symbol); no criterion needing knowledge outside the spec and the request |

## Severity and disposition

Severity and dispositions (FIX / KEEP / ESCALATE): `/sd-review-spec` tables. Requirement contradicting the request, request need with no requirement, or untestable criterion = High. A comprehension finding is never KEPT.

## Resolve

1. One `AskUserQuestion` round together with `/tlc-spec-driven`'s open spec questions: ESCALATE first, then fixes to approve per severity.
2. Apply approved fixes to `spec.md`; rerun `validate_spec.py` until clean.
3. KEEP findings and ESCALATE ones confirmed without change → `<spec-dir>/review/settled.md`, so step 3's verifier does not reopen them.
4. No re-run of the persona: step 3 audits `spec.md` again with the rest of the set.
5. `/tlc-spec-driven` presents the corrected spec for approval.
