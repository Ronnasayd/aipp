---
description: Audit durable ai-memory pages of the current project against the code; one haiku explorer per page, user picks which stale pages to delete
argument-hint: "[optional path prefix filter, e.g. gotchas/]"
disable-model-invocation: true
---

Goal: find durable ai-memory pages of current project no longer true vs code. Code = truth; page = claim.

1. List pages. Run:
   `ai-memory search "rules OR rule OR feedback OR gotcha OR gotchas OR procedure OR procedures OR note OR notes OR decision OR decisions OR preference OR preferences OR bug OR bugs OR concept OR concepts OR reference OR references OR tool OR tools" --json -n 200`
   Keep paths starting with: `rules/ _rules/ gotchas/ procedures/ feedback notes/ decisions/ preferences/ bugs/ concepts/ reference/ tools/`. Dedupe. Skip `sessions/`. If `$ARGUMENTS` non-empty, keep only paths starting with it. Zero pages → say so, stop.

2. Per page, spawn one `Agent` with `subagent_type: explorer-specialist`, `model: haiku`. All in parallel, one message (batch of max 10 per message if more). Brief:

   ```
   Audit ai-memory page `<path>` against repo <project root>. Read-only.
   Read it: `ai-memory read-page --path <path>`.
   Extract each concrete claim (file, symbol, flag, command, config key, behavior, rationale).
   Verify each vs current code (rg/Read/git log). Missing file/symbol, changed behavior, removed feature = contradicted.
   Return ONLY:
   PATH: <path>
   VERDICT: VALID | PARTIAL | STALE | UNVERIFIABLE
   REASON: <one line>
   EVIDENCE: <path:line or command output per checked claim, max 5>
   ```

   VALID = all claims hold. PARTIAL = some hold, some not (fix candidate). STALE = core claim false or subject gone. UNVERIFIABLE = claim not checkable in code (preference, external tool).

3. Report table to user (Portuguese): path | verdict | reason | evidence. Sort STALE, PARTIAL, UNVERIFIABLE, VALID.

4. No STALE/PARTIAL → stop. Else `AskUserQuestion` (Portuguese), `multiSelect: true`: one option per STALE/PARTIAL page, label = path, description = reason + evidence. Max 4 options per question, 4 questions per call; more pages → more calls. Question body says deletion permanent from wiki, recoverable only via `ai-memory checkpoints` + `ai-memory restore-page`.

5. Delete ONLY pages user selected: `ai-memory delete-page --path <path>` each. Never delete unselected or VALID pages. Report each result verbatim (ok/error). Unselected PARTIAL pages: mention they can be fixed via `ai-memory-durable-pages` skill; do not edit them.
