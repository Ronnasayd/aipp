---
name: agent-creator
description: Create, rewrite, or modernize subagent definition files (.agent.md) in the lean modern form - a routing description that says when and when not to use the agent, minimal tools and model, a short body with the agent's situation, the few invariants the model would not follow on its own, and an output section that defers to the response template the harness injects. Use when the user says "create an agent for X", "make a specialist agent", "add a new agent", "improve this agent", "modernize my agents", "this agent needs too much babysitting", "re-audit agents after a model upgrade", or edits any .agent.md file. Do NOT use for skills (SKILL.md) or hooks.
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "2.1.0"
---

# Agent Creator

Current models plan, investigate, test and recover on their own. An agent file earns its place by what the model would **not** do unaided: where it is used, what it may touch, which invariants hold, and what it must hand back. Everything else is babysitting: it costs context and does not change the result.

## Target shape

```
---
name: <role>-specialist
description: <what it does>. Use when <triggers>. Do not use for <near misses, and which agent handles them>.
tools / disallowedTools: <minimum for the role>
model / effort: <sized to the role's cost>
---

<Situation, 1-2 sentences: the role, and what it may and may not change
beyond what `tools` already limits.>

- <invariant 1>
- <invariant 2-5>

## Output

Use the injected response format. After its fields, add:
<role-specific block, if any>
```

Aim for 15-30 body lines. Longer means something from the cut list survived.

## Keep vs. cut

| Keep                                                                                                                                               | Cut                                                                                                     |
| -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `description` with triggers **and** "do not use for" near misses                                                                                   | Numbered workflows (understand, plan, implement, test)                                                  |
| Tool restriction (`tools`, `disallowedTools`), `model`, `effort`                                                                                   | Personas ("You are a senior...")                                                                        |
| Situation: what it may change beyond what `tools` already limits                                                                                   | Generic good practice (AAA tests, test naming, "reuse code")                                            |
| Role invariants the injected template does not carry: never GO with an open blocker, never edit existing source (QA), never pick a design decision | Rules already in the injected template, `AGENTS.md` or `CLAUDE.md`                                      |
| Role-specific output: verdict, findings, modes, plan sections                                                                                      | Lists of skill names (the harness lists enabled skills; names in the body may not be enabled)           |
| Mapping from the role's result to `status`                                                                                                         | Wrappers with no function (`<instructions>`)                                                            |
|                                                                                                                                                    | Explicit verification steps ("verify at the end", "use a subagent to check"): modern models over-verify |

Test for each line: would a capable model, given only the task, do this anyway? If yes, cut it. If skipping it would cause wrong behavior, data loss, wasted retries, or an unusable report, keep it.

## Steps

### 1. Scope

Agree on which files are in scope. Do not drift into hooks or global rules unless asked. If the user only asked a question, answer it; edit only when asked to.

### 2. Inventory

```bash
ls agents/; wc -l agents/*.agent.md
cat -n agents/*.agent.md agents/index.yaml
```

For each agent note: frontmatter, body length, output contract. For a new agent, read 1-2 existing ones to match the house shape, and check that no existing agent already covers the role.

### 3. Find the harness contract

Before writing an `Output` section, look for what the harness already injects or enforces on subagents:

```bash
grep -rln "RESPONSE-TEMPLATE\|SubagentStart\|SubagentStop" --exclude-dir={.git,node_modules} .
```

Read both the template and the gate that validates it (required fields, block conditions). In this repo: `hooks/markdown/SUBAGENT-RESPONSE-TEMPLATE.md`, injected by `hooks/scripts/subagent_guidelines.py`, enforced by `hooks/scripts/subagent_response_format_gate.py` (blocks the stop when `status:` is missing, or `reason:` is missing on a non-success status).

An agent-specific format that drops required fields makes the gate block the stop and force retries.

List every rule the template carries. The body never repeats one; a rule every subagent needs goes into the template, not into each agent.

### 4. Check consumers before changing structure

```bash
grep -rln "agent.md\|<instructions>" scripts/ hooks/ --exclude="*.pyc"
```

Confirm installers, converters (`scripts/md2toml.py` for Codex/OpenCode `.toml`) and tests do not parse the body or the wrapper. Check every skill or file the body names actually exists before keeping a reference to it.

### 5. Write

- Keep the frontmatter unless the description is weak. A changed description must also change `agents/index.yaml`, which repeats it.
- Body: situation, invariants, optional modes or focuses, output.
- Output: "Use the injected response format", then only the role-specific block. State how the role's result maps to `status`: a finished review or QA run is `success` even with a negative verdict; `partial` only when the work could not be completed.
- When rewriting several files, script it so the frontmatter is read and preserved, not retyped.

### 6. Register (new agents)

- `agents/<name>.agent.md`, named `<role>-specialist.agent.md`.
- Add an entry to `agents/index.yaml` with the same description.
- Add the file to `claude/aipp-default-settings.json` under `agents`.
- Update docs that list agents (e.g. `skills/aipp-guide/references/workflows.md`).

### 7. Verify

```bash
uv run --project scripts pytest -q \
  scripts/tests/test_md2toml.py scripts/tests/test_install_new_project.py \
  hooks/scripts/tests/test_subagent_response_format_gate.py
git diff --stat agents/
```

Then, when the change is more than cosmetic, run the agent on 2-3 realistic tasks (concrete, multi-step, in its scope) and one near miss that should route elsewhere. Read the transcript, not only the report: a wasted step points to a line to remove; a wrong action points to a missing invariant. Change one thing at a time. On a model change, rerun the same tasks and cut lines the new model no longer needs.

### 8. Report

State what changed, the line counts before and after, and the test result. Name what was not verified: real-task quality before and after, whether other harnesses (the `.toml` targets) receive the injected template, whether a live subagent passes the gate. Do not commit unless asked.

## Checklist

- [ ] Description has triggers and "do not use for" near misses
- [ ] Minimum tools; model and effort fit the role
- [ ] No workflow, persona, generic practice, skill-name lists, verification steps, or rules duplicated from the injected template / `AGENTS.md`
- [ ] Only invariants the model would not follow unaided
- [ ] Output defers to the injected template and adds only the role-specific block
- [ ] Result-to-`status` mapping stated where the role has a verdict
- [ ] `agents/index.yaml`, settings and docs updated for new or renamed agents
- [ ] Tests pass; unverified points named in the report
