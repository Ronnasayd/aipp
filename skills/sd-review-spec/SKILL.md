---
name: sd-review-spec
description: "Review and correct a feature's spec documents (spec.md, design.md, tasks.md, plan.md, checks.md, requirements.md, context-map.md, ADRs) by verifying every claim against the real code, classifying gaps by severity, and applying fixes. Use when user says 'review this spec', 'audit the spec against the code', 'find gaps in the spec', 'check spec inconsistencies', 'find implicit requirements', 'validate design.md and tasks.md', or 'validate plan.md and checks.md'."
argument-hint: "[report-only] [spec dir] [original request] — report-only stops after Step 3"
model: opus
effort: high
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.0.0"
---

## Guide: Technical Spec Review (gaps, inconsistencies, implicit requirements)

Audit spec docs (spec.md, design.md, tasks.md, or the lean plan.md (tlc-plan or tlc-spec-lean) + tlc-implement's checks.md, plus requirements.md, context-map.md, cited ADRs) against real code and the original request, then fix them. Spec = hypothesis, never truth. Verification runs in a fresh-context subagent, never inline ([verifier-loop.md](references/verifier-loop.md)). Ask the user once per round, before any edit (Step 4).

Fixed flow: two full verifier rounds. Round 2 is not a formality: a fresh verifier samples a large spec differently and finds what round 1 missed. `report-only` → Steps 1-3, one round, no edits.

## Steps

| #   | Step           | Action                                                                                                                                                                                                                                                                                                                           | Output / Gate                                                            |
| --- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| 1   | Gather         | List spec dir; read every file fully + cited ADRs                                                                                                                                                                                                                                                                                | Full picture: problem, goals, criteria, design, tasks                    |
| 2   | Verify round 1 | New fresh verifier ([verifier-loop.md](references/verifier-loop.md)), full doc set, per [verification-checklist.md](references/verification-checklist.md)                                                                                                                                                                        | `review/verify-round-1.md`: wrong or unverifiable claims, plus omissions |
| 3   | Classify       | Severity + one disposition per finding (tables below)                                                                                                                                                                                                                                                                            | Report to user. `report-only` ends here                                  |
| 4   | Confirm        | **One** `AskUserQuestion` round, split over consecutive calls when it has more than 4 questions (the tool's limit per call): (a) ESCALATE findings first → user confirms no change or supplies the fact; (b) severity groups to fix now; (c) design decisions with >1 reasonable solution → options + technical implication each | User answers before any edit                                             |
| 5   | Apply fixes    | Per-file rules: [fix-by-file.md](references/fix-by-file.md)                                                                                                                                                                                                                                                                      | Docs consistent with each other + code                                   |
| 6   | Verify round 2 | New fresh verifier, full doc set + `review/settled.md` ([verifier-loop.md](references/verifier-loop.md)). High left → escalate before fixing. Else its findings get Steps 3-5 once; no round 3                                                                                                                                   | `review/verify-round-2.md`; zero High, or user decision recorded         |
| 7   | Residue check  | Grep every replaced term/snippet (nonexistent command, removed FK, old route, truncation marker) across touched files, skipping `review/`; each hit intentional                                                                                                                                                                  | Zero forgotten leftovers                                                 |
| 8   | Report         | (1) fixes by severity, not repeating the earlier report; (2) decisions that change implementation, highlighted; (3) findings kept or escalated, with reason or user decision. One line: review file paths; "docs only, no build/test run" when true; "not fresh-context" when no subagent was available                          | Direct summary to user                                                   |

## Severity (Step 3)

| Level                           | Examples                                                                                                                                                                                                                                                                                                                                                                                                             |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| High                            | Breaks existing contract (API, CLI output, component props, exported signature, error/exit behavior); cited command/API/flag missing in installed version; corrupted/truncated content in doc; validation rejecting a real system case (e.g. input in format not guaranteed by its producer); missing invariant/constraint that logic assumes; success criterion with no real test; request need with no requirement |
| Medium                          | External dependency (relation, service, file, env var) can be absent on valid path; justification doesn't match cited code; task underestimates blast radius of contract change; accepted consequence unrecorded; unspecified data normalization/format; requirement the request did not ask for                                                                                                                     |
| Inconsistencies / implicit reqs | Docs stale vs each other (one superseded another); declared deps diverge from real tracker; incomplete "files to modify"; broken req ID ↔ task ID traceability (lean: criterion ↔ check); out-of-scope item unrelated to card; type/value specified but unused in any rule                                                                                                                                           |

## Disposition (Step 3)

Exactly one per finding:

| Disposition | When                                                                                                                                                                                  | Effect                                      |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| FIX         | Finding valid                                                                                                                                                                         | Precise edit, applied in Step 5 if approved |
| KEEP        | Finding wrong, with evidence the verifier could read (file + symbol, or a decision recorded in the spec docs); or Inconsistency-level finding not worth fixing (never High or Medium) | No edit; reason recorded; becomes settled   |
| ESCALATE    | Finding looks wrong, but the evidence is outside the repo (team convention, verbal decision)                                                                                          | No edit; user decides in Step 4             |

Rules: "it was intentional" is not evidence — without checkable evidence, ESCALATE or FIX. Never lower a severity; disagree → KEEP + evidence. Add spec text only when a human reader needs it, never just to satisfy the verifier. Never KEEP a comprehension gap: a fresh reader could not follow the doc → doc misses context. Whoever wrote the docs is biased: a wish to keep is not evidence the verifier is wrong.

## Reference files

- [references/verifier-loop.md](references/verifier-loop.md) — verifier spawn/prompt/output rules, round 2, escalation, settled list
- [references/verification-checklist.md](references/verification-checklist.md) — 11-point stack-agnostic list: code areas plus request coverage and scope
- [references/fix-by-file.md](references/fix-by-file.md) — per-file edit rules (spec, design, tasks, plan, checks, requirements, context-map, ADRs)
