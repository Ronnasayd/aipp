---
name: aipp-guide
description: "Explain and troubleshoot the AIPP toolkit (aipp, this repo), checking every answer against its scripts, hooks and configs: install or update it, link it into a project with aipp --claude or another backend flag, enable, disable or list skills, agents and instructions, use its shell aliases, uninstall, diagnose a missing skill or broken setup, explain which hook, lefthook gate or harness rule blocked a commit, push, prompt or tool call, pick a planning workflow, and add skills, agents, hooks or instructions to the toolkit. Replies with the exact command and what it changes, never runs install, clean or reset on its own, and offers to open a GitHub issue when docs and code disagree. Use when user says 'how do I use aipp', 'how do I install aipp', 'why is this skill missing', 'why did this hook block me', 'which workflow should I use', 'how do I add a skill to aipp'."
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.1.0"
---

# AIPP Guide

AIPP is a catalog of skills, agents, commands, instructions and hooks that gets symlinked into each project's harness folder. This skill answers how to operate that toolkit. It routes by intent and loads only the reference needed.

## Steps

1. Match the request to one row below and read only that reference.
2. Before stating a command, flag or default as fact, confirm it in the source listed in the reference. The code is the truth: when a reference disagrees with the code, follow the code, tell the user the reference is stale, and report it (see Reporting errors).
3. Answer with the exact command and what it changes. Say so first when it changes files outside the project or the repo.
4. Answer only. Do not run install, clean, uninstall or reset (`ras`) commands unless the user asks for that.

| The user wants to                                                                                                                                       | Read                                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Install, update the toolkit, link a project, enable, disable or list items, use aliases, uninstall, fix a missing skill, check health (`aipp --doctor`) | [references/setup.md](references/setup.md)                                                                                 |
| Know what each backend flag (`--claude`, `--codex`, `--copilot`, `--gemini`, ...) links                                                                 | `install.sh` and `scripts/<backend>.install.sh`; Claude is detailed in [references/setup.md](references/setup.md)          |
| Configure MCP servers for a project                                                                                                                     | The `.mcp.json` item in [references/setup.md](references/setup.md), then `claude/.mcp.json`, the source it links or merges |
| Choose a workflow, know which agent or command to use, understand a blocked commit or tool call                                                         | [references/workflows.md](references/workflows.md)                                                                         |
| Add or change a skill, agent, instruction, hook or external tool, regenerate indexes, commit here                                                       | [references/extend.md](references/extend.md)                                                                               |

## Finding the toolkit

Paths in the references are relative to the toolkit root, which is `$AI_PROJECT_ROOT_DIR` (set by the installer in `~/.zshrc` and `~/.bashrc`). From another project, read `$AI_PROJECT_ROOT_DIR/<path>`. If the variable is empty, the bootstrap has not run: see the install section of `references/setup.md`.

## Reporting errors

When you find an error in the toolkit (a reference that disagrees with the code, a documented command or flag that fails, a broken script, hook or installer step), tell the user what is wrong and offer to open an issue. Opening one publishes it, so do it only after the user agrees:

1. Search first to avoid duplicates: `gh issue list --repo Ronnasayd/aipp --state open --search "<keywords>"`. If one exists, add a comment with the new evidence instead.
2. Create it: `gh issue create --repo Ronnasayd/aipp --title "<area>: <short symptom>" --body "<body>"`.
3. The body explains the error and its cause:
   - **What happened**: the command, file or reference involved, and the exact error output.
   - **Expected**: what the docs or the user expected.
   - **Cause**: why it happens, with `path:line` of the code or reference at fault. If the cause is unconfirmed, say so.
   - **Fix suggestion**: the change that would solve it, if known.
4. Never put secrets, tokens, or personal data from the user's project in the issue.
5. Give the user the issue URL.

## Hand off instead of answering

| Question                                         | Use                                                                      |
| ------------------------------------------------ | ------------------------------------------------------------------------ |
| Which skill fits this specific task              | `skill-advisor`                                                          |
| Which skills exist for a theme, enabled or not   | `skills-discovery`                                                       |
| How to find and call a tool behind mcp-manager   | `mcp-manager-instructions`                                               |
| How to write a hook script                       | `author-claude-hook`                                                     |
| How ai-memory, rag-rat, caveman or ponytail work | Their own skills (`ai-memory-*`, `rag-rat:*`, `caveman:*`, `ponytail:*`) |

The first four are toolkit skills disabled by default, so they are usually not available locally: fetch them with the skill-loader MCP tool `get_remote_skill(name)` and follow them inline, or enable them (see `references/setup.md`). The last row is not part of this repo: the ai-memory skills come from `ai-memory install-skills`, and rag-rat, caveman and ponytail are Claude Code plugins installed by the bootstrap.

## Examples

User says: "I installed aipp but the sd-planning skill does not show up in this project."
Actions: read `references/setup.md`, go to Troubleshooting, check the project's entry with `ats`.
Result: the cause and the exact command that fixes it.

User says: "I want to plan a feature, which workflow should I use?"
Actions: read `references/workflows.md`, compare the full and lean paths for the size of the change.
Result: one recommended slash command, and the command that follows it.

User says: "My commit was rejected for mentioning a tool name."
Actions: read `references/workflows.md`, find the commit-msg gate.
Result: which check rejected it and how to reword the message. Never suggest `--no-verify` unless the user asks for it.
