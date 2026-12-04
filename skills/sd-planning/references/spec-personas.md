# Step 1a — Persona pass on spec.md (`depth=medium` and `high`)

Catch gaps in `spec.md` before `design.md`, `tasks.md`, `requirements.md` inherit them. `low` skips this step. Idea from EGM's Goldfish swarm; briefs below are this skill's own.

## When

Inside step 1: `/tlc-spec-driven` wrote `spec.md` and `validate_spec.py` exits clean → run this pass → then `/tlc-spec-driven` presents the spec for approval. Never after approval (a fix would void the `**Approved**:` line). Design/Tasks skipped by auto-sizing → still run it on `spec.md`.

## Agents per depth

| Depth    | Agents                                                      | Output file(s)                                     |
| -------- | ----------------------------------------------------------- | -------------------------------------------------- |
| `medium` | 1 agent applying all three lenses below, completeness first | `<spec-dir>/review/spec-persona-combined.md`       |
| `high`   | 3 agents in parallel, one lens each                         | `<spec-dir>/review/spec-persona-<persona>.md` each |

Every agent: fresh sub-agent, `model: "opus"`, effort `high`, both passed explicitly; never `fork`.

## Dispatch

| Rule         | Detail                                                                                                                                                            |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Input (only) | Original feature request verbatim; absolute path of `spec.md` (+ cited captures/ADRs); repo root; persona brief(s) below; output path                             |
| Never pass   | Conversation summary, author rationale, expected findings                                                                                                         |
| Scope        | `spec.md` only. Code reads allowed only to judge a claim the spec makes; claims vs code at depth is step 3's job                                                  |
| Output       | No edits. One row per finding: ID `P-<persona>-<n>` (`medium`: lens name as `<persona>`), quoted text + `spec.md:line`, lens, issue, proposed severity, rationale |
| Final msg    | File path + counts per severity only. Missing/empty file → retry once, then record the agent as not run and tell the user                                         |

## Personas (lenses)

| Persona         | Asks                                                                                                                                                                                                      |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `completeness`  | Every need in the original request covered by a requirement; each acceptance criterion testable with one observable outcome; error paths, empty/limit inputs, permissions, concurrency, state transitions |
| `comprehension` | Can a reader with no context state what is built, why, for whom, and what done looks like? Every term defined or obvious; no criterion needing knowledge outside the spec and the request                 |
| `scope`         | Requirements the request did not ask for; flexibility, options or generality nobody needs; simpler spec that meets the same request; out-of-scope items stated                                            |

## Severity and disposition

Severity: `/sd-review-spec` High / Medium / Inconsistency table. Persona-specific: requirement contradicting the request, or request need with no requirement = High; untestable criterion = High; unrequested requirement = Medium.

Main agent fills a `Disposition` column per `/sd-review-spec` Disposition rules (PROPOSE FIX / CONTEST / ESCALATE / DECLINE). A comprehension finding is never CONTESTed.

## Resolve

1. `high`: merge all persona files; drop duplicates (same text, same issue), keeping the first ID.
2. One `AskUserQuestion` round together with `/tlc-spec-driven`'s open spec questions: ESCALATE first, then fixes to approve per severity.
3. Apply approved fixes to `spec.md`; rerun `validate_spec.py` until clean.
4. Settled findings (CONTEST, DECLINE, ESCALATE confirmed without change) → `<spec-dir>/review/settled.md`, so step 3's verifier does not reopen them.
5. No re-run of the personas: step 3's verifier audits `spec.md` again with the rest of the set.
6. `/tlc-spec-driven` presents the corrected spec for approval.
