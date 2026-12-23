---
description: Audit durable ai-memory pages of the current project against the code; flags stale pages and pages that only restate the repo; one haiku explorer per page from 3 pages up, user picks which to delete
argument-hint: "[optional path prefix filter, e.g. gotchas/]"
disable-model-invocation: true
---

Goal: find durable ai-memory pages of current project that are no longer true vs code, or not worth keeping. Code = truth; page = claim. Worth keeping = what next session needs and can't rediscover from code, Git, or CLAUDE.md/AGENTS.md: _reason_ behind decision, non-obvious invariant, user preference. Page that only restates repo, or only mattered to one conversation, is redundant.

1. List pages. Run:
   `ai-memory search "rules OR rule OR feedback OR gotcha OR gotchas OR procedure OR procedures OR note OR notes OR decision OR decisions OR preference OR preferences OR bug OR bugs OR concept OR concepts OR reference OR references OR tool OR tools" --json -n 200`
   Keep paths starting with: `rules/ _rules/ gotchas/ procedures/ feedback notes/ decisions/ preferences/ bugs/ concepts/ reference/ tools/`. Dedupe. Skip `sessions/`. If `$ARGUMENTS` non-empty, keep only paths starting with it. Zero pages → say so, stop.

2. Fewer than 3 pages: check them yourself, following the brief below. 3 or more: per page, spawn one `Agent` with `subagent_type: explorer-specialist`, `model: haiku`. All in parallel, one message (batch of max 10 per message if more). Brief:

   ```
   Audit ai-memory page `<path>` against repo <project root>. Read-only.
   Read it: `ai-memory read-page --path <path>`.
   Extract each concrete claim (file, symbol, flag, command, config key, behavior, rationale).
   Verify each vs current code (rg/Read/git log). Missing file/symbol, changed behavior, removed feature = contradicted.
   Then check redundancy: is the page's content already stated in code comments, docs, commit messages (git log --grep), CLAUDE.md or AGENTS.md? Does the page add anything not found there (the why, a non-obvious invariant, a user preference)? Is it only about one past conversation or task?
   Return ONLY:
   PATH: <path>
   VERDICT: VALID | PARTIAL | STALE | REDUNDANT | UNVERIFIABLE
   REASON: <one line>
   EVIDENCE: <path:line or command output per checked claim, max 5>
   ```

   VALID = all claims hold and page adds knowledge not in repo. PARTIAL = some hold, some not (fix candidate). STALE = core claim false or subject gone. REDUNDANT = claims hold but everything is already in code, Git, or CLAUDE.md/AGENTS.md, or page only mattered to one conversation (cite where it already lives). UNVERIFIABLE = claim not checkable in code (preference, rationale, external tool); this is the kind of page the memory rule wants kept, not a failure.

3. Report table to user (Portuguese): path | verdict | reason | evidence. Sort STALE, REDUNDANT, PARTIAL, UNVERIFIABLE, VALID.

4. No STALE/REDUNDANT/PARTIAL → stop. Else `AskUserQuestion` (Portuguese), `multiSelect: true`: one option per STALE/REDUNDANT/PARTIAL page, label = path, description = verdict + reason + evidence. Max 4 options per question, 4 questions per call; more pages → more calls. Question body says deletion permanent from wiki, recoverable only via `ai-memory checkpoints` + `ai-memory restore-page`.

5. Delete ONLY pages user selected: `ai-memory delete-page --path <path>` each. Never delete unselected, VALID or UNVERIFIABLE pages. Report each result verbatim (ok/error). Unselected PARTIAL pages: mention they can be fixed via `ai-memory-durable-pages` skill; do not edit them.
