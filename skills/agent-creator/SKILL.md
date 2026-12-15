---
name: agent-creator
description: Create, rewrite, or modernize subagent definition files (.agent.md) in the lean modern form - a routing description that says when and when not to use the agent, minimal tools and model, a short body that says what the agent delivers and its limits, never how to do the work, and an output section that defers to the response template the harness injects. Use when the user says "create an agent for X", "make a specialist agent", "add a new agent", "improve this agent", "modernize my agents", "this agent needs too much babysitting", "re-audit agents after a model upgrade", or edits any .agent.md file. Do NOT use for skills (SKILL.md) or hooks.
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "3.0.0"
---

# Agent Creator

An agent file says **what** the agent delivers and what it must not do. It never says **how**: current models plan, investigate, test and recover on their own. Claude Code's built-in `general-purpose` agent is the model: one routing line, a few lines of body.

## Shape

```
---
name: <role>-specialist
description: <what it does>. Use when <triggers>. Do not use for <near misses, and which agent handles them>.
tools / disallowedTools: <minimum for the role>
model / effort: <sized to the role's cost>
---

<One paragraph: what the agent delivers, and the limits it keeps
(what it never touches, what it hands back to the caller).>

## Output

Use the injected response format. <`status` mapping, if the role has a verdict.>
After its fields, add:
<role-specific block, if any>
```

Aim for 10-20 body lines.

## What vs. how

| Write (what)                                                                  | Do not write (how)                                                 |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| The result: "leave it working and tested", "a plan a developer can implement" | Steps, phases, methods: "first read, then plan", "use `LIMIT`"     |
| Limits: "databases are read-only to you", "never change a live environment"   | Personas, expertise lists, good practice the model already follows |
| What goes back to the caller: apply commands, open questions, missing tokens  | Tool or skill names to use, verification steps                     |
| The output block and how a verdict maps to `status`                           | Rules already in the injected template or the frontmatter          |

Test each sentence: does it describe the result or a limit? Keep it. Does it describe the path? Cut it.

## What reaches the subagent

The main agent reads only the frontmatter (`description` routes, `tools`/`model` limit). The subagent receives the harness prompt, `CLAUDE.md`, the injected template, the skill list, then the body and the task. Rules every subagent needs (cite evidence, clean up, cannot ask the user, no commit or push unasked, touch only the task's files) live in the template, never in a body.

In this repo the template is `hooks/markdown/SUBAGENT-RESPONSE-TEMPLATE.md`, injected by `hooks/scripts/subagent_guidelines.py` and enforced by `hooks/scripts/subagent_response_format_gate.py` (blocks the stop without `status:`, or without `reason:` on a non-success status). The `AGENTS.md` mandatory rules do not reach subagents (probed 2026-12-15): a rule a role depends on goes in the template or the body.

## Steps

1. **Read** the agents in scope, `agents/index.yaml` and the template. For a new agent, check no existing agent covers the role; an agent with no tool limit, model choice, isolation or hard boundary should be a skill.
2. **Write** with a script that preserves the frontmatter. A changed `description` also changes `agents/index.yaml`.
3. **Register** a new agent: `agents/<role>-specialist.agent.md`, an entry in `agents/index.yaml`, `claude/aipp-default-settings.json` under `agents`, and docs that list agents (`skills/aipp-guide/references/workflows.md`).
4. **Test**:

   ```bash
   uv run --project scripts pytest -q \
     scripts/tests/test_md2toml.py scripts/tests/test_install_new_project.py \
     hooks/scripts/tests/test_subagent_response_format_gate.py
   ```

   For more than cosmetic changes, run the agent on 2-3 real tasks and one near miss, and read the transcript: a wasted step means a line to cut, a wrong action means a missing limit.

5. **Report** what changed, line counts before and after, test result, and what was not verified. Do not commit unless asked.
