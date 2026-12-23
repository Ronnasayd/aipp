---
description: Review pending ai-memory write proposals of the current project against the code and the memory rule; one haiku explorer per proposal from 3 proposals up, user picks approve, correct or reject
argument-hint: "[optional target path prefix filter, e.g. gotchas/]"
disable-model-invocation: true
---

Goal: decide each pending ai-memory proposal (staged auto-improvement page) of current project before it enters the wiki. Code = truth; proposal = claim. Worth saving = what next session needs and can't rediscover from code, Git, or CLAUDE.md/AGENTS.md: _reason_ behind decision, non-obvious invariant, user preference. Already in repo, or only relevant to one conversation, → don't save.

1. List proposals. Run from project root:
   `ai-memory pending-writes list --status pending --json --limit 200`
   If `$ARGUMENTS` non-empty, keep only entries whose `target_path` starts with it. Zero entries → say so, stop.

2. Fewer than 3 proposals: check them yourself, following the brief below. 3 or more: per proposal, spawn one `Agent` with `subagent_type: explorer-specialist`, `model: haiku`. All in parallel, one message (batch of max 10 per message if more). Brief:

   ```
   Review pending ai-memory proposal <id> (target `<target_path>`, operation <operation>) against repo <project root>. Read-only: never run approve, reject, write-page or delete-page.
   Read it: `ai-memory pending-writes show <id>`. If operation is not create, also run `ai-memory pending-writes diff <id>`.
   Extract each concrete claim (file, symbol, flag, command, config key, behavior, rationale).
   Verify each vs current code (rg/Read/git log). Missing file/symbol, changed behavior, removed feature = contradicted.
   Check duplicates: `ai-memory search "<2-4 key terms>" --json -n 10`; an existing durable page already saying the same = duplicate (cite its path).
   Check worth: is the content already stated in code comments, docs, commit messages (git log --grep), CLAUDE.md or AGENTS.md? Does it add anything not found there (the why, a non-obvious invariant, a user preference)? Is it only about one past conversation or task?
   Return ONLY:
   ID: <id>
   PATH: <target_path>
   VERDICT: CORRECT | NEEDS_FIX | WRONG | REDUNDANT | DUPLICATE
   REASON: <one line>
   FIX: <for NEEDS_FIX only: each wrong claim and its corrected text, else "-">
   EVIDENCE: <path:line or command output per checked claim, max 5>
   ```

   CORRECT = claims hold (or are rationale/preference not checkable in code) and page adds knowledge not in repo. NEEDS_FIX = worth saving, but some claims wrong, outdated or vague. WRONG = core claim false or subject gone. REDUNDANT = everything already in code, Git, or CLAUDE.md/AGENTS.md, or only mattered to one conversation (cite where it lives). DUPLICATE = existing wiki page covers it (cite path).

3. Report table to user (Portuguese): path | verdict | reason | evidence. Sort WRONG, REDUNDANT, DUPLICATE, NEEDS_FIX, CORRECT.

4. Ask decision with `AskUserQuestion` (Portuguese), one single-select question per proposal, max 4 questions per call; more proposals → more calls. Question body: target path, verdict, reason. Options, each with `preview` (verdict, reason, evidence, and FIX for NEEDS_FIX); recommended option first, matching the verdict:
   - `Aprovar` — `ai-memory pending-writes approve <id>`; page enters wiki as proposed.
   - `Corrigir` — reject the proposal, then write the corrected page to the same target path via `ai-memory-durable-pages` skill, applying FIX.
   - `Rejeitar` — `ai-memory pending-writes reject <id> --reason "<verdict>: <reason>"`; nothing saved.
     CORRECT → recommend Aprovar. NEEDS_FIX → Corrigir. WRONG/REDUNDANT/DUPLICATE → Rejeitar.

5. Apply ONLY what user picked. Corrigir: `ai-memory pending-writes reject <id> --reason "corrected: <reason>"`, then invoke `ai-memory-durable-pages` skill to write the proposal body with FIX applied (same path, kind, title unless the fix changes it). Never approve, reject or write a proposal the user did not decide. Report each command result verbatim (ok/error).
