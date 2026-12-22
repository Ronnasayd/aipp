---
name: sd-judge
description: Judge the complexity of a problem definition or a finished grilling session and route it to SIMPLE (implement now), MEDIUM (/sd-lean or /sd-lean-planning) or COMPLEX (/sd-planning). Use when user says 'judge this problem', 'is this simple or does it need a spec', 'how complex is this', 'should I spec this', 'sd-judge', 'julgue a complexidade', or 'precisa de spec?'.
argument-hint: "[problem definition] — empty: judge the problem settled in this conversation (e.g. after /sd-grilling)"
model: opus
effort: medium
disable-model-invocation: true
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.1.0"
---

# sd-judge

Runs inline (needs conversation; grilling output = input). Track steps with `TaskCreate`/`TaskUpdate`.

## Steps

1. **Input.** `$ARGUMENTS` = problem. Empty → problem + decisions settled in conversation. Neither → ask via `AskUserQuestion`, then continue with the answer; no answer → stop.
2. **Ground in code.** Codebase = truth. Locate files/modules/callers the change reaches (rag-rat `impact_surface`/`find_callers`, grep). Count files, components, new dependencies. Never guess counts; cite `path:line`.
3. **Classify.** Criteria = `tlc-spec-driven` Auto-Sizing table + implicit-requirement dimensions ([SKILL.md](../tech-leads-club/tlc-spec-driven/SKILL.md) "Auto-Sizing"). Read there, never copy here.

   | tlc scope      | Verdict | Next                                     |
   | -------------- | ------- | ---------------------------------------- |
   | Small          | SIMPLE  | implement now (step 5)                   |
   | Medium         | MEDIUM  | path below                               |
   | Large, Complex | COMPLEX | `/sd-planning <feature>` → `/sd-execute` |

   MEDIUM path:
   - No floor hit → `/sd-lean <feature>`: plan → build → one review, one stop (plan approval), no checks.
   - Floor hit (implicit requirement or one-way door) → `/sd-lean-planning <feature>` → `/sd-lean-execute`: proof-backed checks, Verifier, `validate_verification.py` gate.

   Floors (raise, never lower):
   - Change adds or alters behavior in any implicit-requirement dimension (persistence/state, external calls, auth, payments, concurrency, state transitions) → ≥ MEDIUM. Editing code near one without changing that behavior is not a hit.
   - One-way door (schema, persisted data, public API, protocol, config contract, data migration) → ≥ MEDIUM.
   - Open ambiguity or new domain → COMPLEX. Ambiguity that would change the verdict and was not grilled → recommend `/sd-grilling` first, stop.
   - Between two levels → higher.

4. **Report.** Verdict, tlc scope, each reason with evidence (`path:line` or user answer), floors hit, next command with suggested `<feature>` kebab-case tag. MEDIUM/COMPLEX → stop: `sd-*` skills are user-only (`disable-model-invocation`), never start them.
5. **SIMPLE only.** Confirm via `AskUserQuestion` (implement now / take MEDIUM path instead). Yes → implement inline: smallest complete change, callers/tests/fixtures it breaks, tests + lint pass, UI touched → Playwright. No commit unless user asks. Scope grows past Small mid-work (new file count, floor hit) → stop, re-judge from step 3.
