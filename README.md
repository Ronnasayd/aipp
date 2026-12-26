# AIPP — AI Pair Programming Workspace

A toolkit that gives AI coding agents specialized roles, reusable skills and structured workflows, linked into any project with one command.

![Python](https://img.shields.io/badge/python-%E2%89%A53.11-blue)
![uv](https://img.shields.io/badge/managed%20with-uv-6c47ff)
[![Tests](https://github.com/Ronnasayd/aipp/actions/workflows/tests.yml/badge.svg)](https://github.com/Ronnasayd/aipp/actions/workflows/tests.yml)
[![Semantic version bump](https://github.com/Ronnasayd/aipp/actions/workflows/semantic-version-bump.yml/badge.svg)](https://github.com/Ronnasayd/aipp/actions/workflows/semantic-version-bump.yml)
[![Claude security review](https://github.com/Ronnasayd/aipp/actions/workflows/claude-security-review.yml/badge.svg)](https://github.com/Ronnasayd/aipp/actions/workflows/claude-security-review.yml)

## What's included

- [`agents/`](agents/): role-based agent definitions (developer, explorer, planner, QA, reviewer) with behavioral instructions.
- [`skills/`](skills/): reusable capabilities (workflows, style guides, analysis patterns).
- [`commands/`](commands/): slash-command templates.
- [`instructions/`](instructions/): domain rules and conventions per language, framework or concern (for example HTTP or agent behavior).
- [`hooks/`](hooks/): hook scripts wired into the agent harnesses.
- [`src/`](src/): MCP servers and Python tooling.

## Requirements

- `git`, `curl` and the Claude CLI must already be installed. The bootstrap stops with an error if one of them is missing; `aipp --doctor` checks `uv`, `git`, `claude` and `jq`.
- [`uv`](https://docs.astral.sh/uv/) and Node.js 24 or newer are installed by the bootstrap if they are missing (Node through asdf). If Node is still older than 24, the harness-toolkit step is skipped.
- Tested on Linux x86_64. The lefthook and asdf downloads pick the build for the host OS (Linux or macOS) and CPU (x86_64 or arm64); those builds are not tested.
- Everything else the bootstrap downloads is listed in [External tools](docs/external-tools.md).

> [!WARNING]
> The installer changes files outside this repo.
>
> - It edits your shell startup files (`~/.zshrc` and `~/.bashrc`): `PATH`, `AI_PROJECT_ROOT_DIR`, `CLAUDE_CONFIG_DIR` and a `source` line for the alias file are added. If Node is older than 24, an asdf shims `PATH` line is also added. Each added line ends with `# aipp`, so `uninstall.sh` removes only those lines.
> - It moves `~/.claude.json` to `$CLAUDE_CONFIG_DIR/.claude.json` (default `~/.claude`). A file already there is kept as `.claude.json.bak.<timestamp>`.
> - Global harness config files become symlinks into this repo (`~/.claude/settings.json`, `~/.claude/keybindings.json`, `~/.gemini/settings.json`, `~/.copilot/mcp-config.json`, `~/.copilot/config.json`, `~/.claude/dev-mods/<mod>`, `~/.local/bin/codex-tool-history`). A regular file already at one of these paths is kept beside it as `<path>.bak` (or `<path>.bak.<timestamp>` when a `.bak` already exists, so the first backup is never overwritten); a folder at that path is left untouched and a warning is printed.
> - The Gemini backend also links `~/.gemini/.geminignore`, `~/.gemini/policies` and `~/.gemini/mcp-server-enablement.json` with the same `.bak` rule. The Codex backend links `~/.codex/prompts/*` without a `.bak`, regenerates `~/.codex/agents/*.agent.toml`, and writes project-scoped `.codex/skills/`, `.codex/hooks.json` (from the Claude hooks; needs the Claude backend installed too) and `.codex/config.toml`; Codex loads these only for trusted projects. A legacy `~/.codex/hooks.json` copied from the Claude hooks is moved to `~/.codex/hooks.json.bak.<timestamp>`.

## Quickstart

Installation has two stages.

**1. One-time bootstrap**, run inside the clone. It installs dependencies and tools and creates the `aipp` command:

```sh
git clone https://github.com/Ronnasayd/aipp.git ~/aipp
cd ~/aipp
bash install.sh
```

On the first run (when `~/.local/bin/aipp` does not exist yet), `install.sh` only runs the bootstrap. If you give flags, it prints a warning that they are ignored; run `aipp <flags>` after the bootstrap.

`install.sh` has no `--yes` flag. For each missing tool it asks `[Y/n]` before it installs it; answering `n` stops the whole install. The tools it calls (`serena init`, `rtk init`, `claude plugin install`, `tlc harness install`) can also prompt. To auto-answer `y`, pipe `yes` into it:

```sh
yes | bash install.sh
```

The pipe answers the `[Y/n]` prompts of the installer. The installer does not use `sudo` for the `aipp` link; a package manager (`apt`, `pacman`, `dnf`) can still ask for your password. Prompts from the external tools are not verified.

**2. Per project**, run `aipp` from the project root with a backend flag:

```sh
cd ~/my-project
aipp --claude
```

| Flag            | Effect                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--all`         | Install every backend (default with no flag). Combined with a backend flag, each backend still runs once                                                                                                                                                                                                                                                                                                                                                                                     |
| `--claude`      | Install the Claude backend. Any run that includes Claude (`--claude`, `--all` or no flag) also commits pending `~/.ai-memory/data/wiki` changes in the background and pushes them only when `AI_MEMORY_WIKI_SYNC=1` is set (log: `${TMPDIR:-/tmp}/ai-memory-wiki-sync.log`)                                                                                                                                                                                                                  |
| `--copilot`     | Install the Copilot backend                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `--gemini`      | Install the Gemini backend                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `--codex`       | Install the Codex backend                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `--antigravity` | Install the Antigravity backend                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `--taskmaster`  | Install the taskmaster config                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `--gitignore`   | Add `.sessions/*`, `.agentsignore` and `.skillsignore` to `.git/info/exclude` (not to `.gitignore`)                                                                                                                                                                                                                                                                                                                                                                                          |
| `--auto`        | With `--claude`: set `AIPP_AUTONOMOUS=1` in `.claude/settings.local.json` (without it, the value is removed)                                                                                                                                                                                                                                                                                                                                                                                 |
| `--clean`       | Remove the symlinks created by the install scripts, plus `skills-lock.json` and the project `.tlc/` folder, and run `lefthook uninstall`. Also removes the `.git/info/exclude` entries the install added, and the `--taskmaster` default files that you did not change. With a backend flag, clean only that backend (the shared `.agents/skills/*`, `skills-lock.json`, `.ai-memory.toml`, `.claude/instructions/*` and `GEMINI.md` entries are removed on every clean). Does not reinstall |
| `--doctor`      | Check system health (tools, symlinks, env, plugins, project links). Runs at once; later flags are ignored                                                                                                                                                                                                                                                                                                                                                                                    |
| `--help`, `-h`  | Show the help screen                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |

To run the tests, see [CONTRIBUTING.md](CONTRIBUTING.md).

## How it works

`aipp <flag>` symlinks the agents, skills, commands and instructions into the project's harness folder (for example `.claude/`). The Claude backend also links the hooks, `.mcp.json`, `lefthook.yml` and `context-refs.json`. Which skills, agents and instructions are linked is a per-project toggle stored in `$CLAUDE_CONFIG_DIR/aipp-settings.json` (default `~/.claude`). On every `aipp` run, items missing from that file are added from the repo defaults ([`claude/aipp-default-settings.json`](claude/aipp-default-settings.json)); existing values are not changed. The `mif` alias opens a selection tool that enables or disables items; `mia` runs it and then installs the Claude backend.

## Handy aliases

Defined in [`.aipp.alias.zshrc`](.aipp.alias.zshrc) and sourced from your shell startup files:

| Alias               | What it does                                                                            |
| ------------------- | --------------------------------------------------------------------------------------- |
| `mif`               | Toggle skills, agents and instructions for the current project                          |
| `mia`               | Run `mif`, then `aipp --claude`                                                         |
| `ats`, `ata`, `atr` | Show skills, agents or instructions of the current project; enabled items are marked ✅ |
| `lgh`               | Follow the hooks log                                                                    |
| `aij`               | Run the `ai-jail` sandbox (config: `ai-jail/config.toml`)                               |
| `ras`               | Reset every project in `aipp-settings.json` to the repo defaults (drops your toggles)   |

## Uninstall

```sh
bash uninstall.sh
```

It removes the `aipp` command (an old `/usr/local/bin/aipp` link is removed with `sudo`) and the `~/.aipp.alias.zshrc` link, runs `tlc harness uninstall --purge --yes` (no confirmation, only if `tlc` is installed; this deletes the TLC harness state), and removes from `~/.zshrc` and `~/.bashrc` every line that ends with `# aipp` (`PATH`, `AI_PROJECT_ROOT_DIR`, `CLAUDE_CONFIG_DIR`, the alias `source` line). Each edited file is saved as `<rc>.bak`, overwriting the `.bak` of an earlier run. Lines without the marker are kept, because they can be your own. Exception: for installs made before the marker existed, the old `source .aipp.alias.zshrc` and `AI_PROJECT_ROOT_DIR` lines are also removed; the old `PATH` and `CLAUDE_CONFIG_DIR` lines stay.

It does **not** remove the installed tools, the Claude plugins or the links inside your projects (use `aipp --clean` in each project before you uninstall). It does **not** restore your `.bak` config files; the global config paths stay as symlinks into this repo. To restore one by hand (use the `.bak.<timestamp>` file instead if a `.bak` already existed at install time):

```sh
mv ~/.claude/settings.json.bak ~/.claude/settings.json
```

## Directory structure

- `agents/`, `skills/`, `commands/`, `instructions/`, `hooks/`: the shared catalog described above.
- `src/`: MCP servers and Python tooling.
- `scripts/`: install and clean scripts per harness, shared helpers and their tests.
- `claude/`, `gemini/`, `github-copilot/`, `antigravity/`: harness-specific configs and settings.
- `taskmaster/`: task tracking config.
- `docs/`: reference and supporting documentation.
- `docker/`: Docker compose configs (for example the LiteLLM proxy).
- `legacy/`: archived configs kept for reference.
- `tlc-harness-toolkit/`: TLC harness config and rules.
- `lefthook/`: git hook config and scripts (commit rules).
- `mcp-manager/`: backend list and catalog build script for the external mcp-manager proxy.
- `.github/`: CI workflows.
- `.specs/`: feature specs.
- `install.sh`, `uninstall.sh`: entry-point installer and uninstaller.

## Reference

- [Environment variables](docs/environment.md)
- [External tools](docs/external-tools.md)
- [Contributing](CONTRIBUTING.md)
- [`AGENTS.md`](AGENTS.md): canonical instructions for AI agents working in this repo.
