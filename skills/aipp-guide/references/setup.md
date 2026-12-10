# Setup and daily operation

Sources of truth: `install.sh`, `uninstall.sh`, `scripts/claude.install.sh`, `scripts/claude.clean.sh`, `scripts/ignores.sh`, `scripts/aipp_settings.py`, `scripts/doctor.sh`, `.aipp.alias.zshrc`. User-facing overview: `README.md`.

## Install

There are two stages.

1. **Bootstrap, once per machine.** Run `bash install.sh` inside the clone. It installs dependencies and creates the `aipp` command, a symlink at `~/.local/bin/aipp` pointing to `install.sh`. It appends `PATH`, `AI_PROJECT_ROOT_DIR`, `CLAUDE_CONFIG_DIR` and a `source` of `.aipp.alias.zshrc` to `~/.zshrc` and `~/.bashrc` (only when the file exists; each line ends in `# aipp`), installs the rag-rat, caveman and ponytail plugins, runs `tlc harness install`, and turns global harness config files into symlinks into the repo (for example `~/.claude/settings.json`), keeping a regular file that was there as `<path>.bak`.
2. **Link, once per project.** Run `aipp --claude` from the project root. Other flags: `--all`, `--copilot`, `--gemini`, `--codex`, `--antigravity`, `--taskmaster`, `--gitignore`, `--clean`, `--auto` (with `--claude`: sets `AIPP_AUTONOMOUS=1` in `.claude/settings.local.json`; a run without it removes the key), `--doctor` (health check of tools, symlinks, env, plugins and project links, via `scripts/doctor.sh`), `--help`. With no backend flag it installs every backend.

Once the machine is bootstrapped, `bash install.sh` in the clone skips the bootstrap and runs the link flow, like `aipp`.

One run is enough in a new project: `install.sh` runs `sync-catalog` and seeds the project's settings before any backend links or filters (`install.sh:290-299`).

Re-run `aipp --claude` whenever the enabled set or the toolkit changes. To update the toolkit, `git pull` in the clone, then re-run it in each project. It rebuilds the links, so it is safe to repeat, but every run also overwrites `CLAUDE.md` and restarts the background indexers listed below.

What linking does in the project:

- Symlinks skills, commands, agents and hooks into `.claude/`, then removes the disabled ones.
- Overwrites `CLAUDE.md` and rewrites the auto-generated block of `AGENTS.md` from the enabled instructions. `CLAUDE_INSTALL_SKIP_CLAUDE_MD=1` and `CLAUDE_INSTALL_SKIP_AUTO_CONTEXT=1` skip these.
- Links `.mcp.json` and `lefthook.yml`, or merges into them when the project has its own regular file, then runs `lefthook install`. `SKIP_MCP_MERGE=1` leaves an existing `.mcp.json` untouched.
- Writes `.tlc/harness/config.json` and `.claude/settings.local.json`. The latter gets the env keys `CLAUDE_PROJECT_DIR`, `AI_PROJECT_ROOT_DIR`, `PROTECT_FILES_EXTRA_ALLOWED` and, with `--auto`, `AIPP_AUTONOMOUS`.
- Runs `rtk init -g` when `rtk` is on `PATH`.
- Starts rag-rat setup in the background when `rag-rat` is on `PATH` and the project has `rag-rat.toml` (log: `/tmp/rag-rat-setup.log`), and codebase-memory indexing when that tool is installed (log: `/tmp/codebase-memory-mcp-setup.log`).
- Adds the generated paths to `.git/info/exclude`, so they do not appear in `git status`.

Project-local additions go in `<project>/agents/skills/`, `<project>/agents/commands/` and `<project>/agents/agents/`. They get linked too. A local name that collides with a toolkit item prints `ERROR: local <kind> '<name>' collides with an existing <kind>` and stops linking the remaining local items of that kind, but the install itself continues (`scripts/_install-helpers.sh:102-104`).

## Enable or disable items

State lives in `$CLAUDE_CONFIG_DIR/aipp-settings.json`, under `.projects["<absolute project path>"]`, with `skills`, `agents` and `instructions` maps of name to boolean.

| Command | Effect                                                                                           |
| ------- | ------------------------------------------------------------------------------------------------ |
| `mif`   | Interactive checkbox menu for the current project. Changes state only.                           |
| `mia`   | `mif`, then `aipp --claude`, so the change takes effect.                                         |
| `ats`   | List skills for the current project (`✅` marks enabled).                                        |
| `ata`   | List agents.                                                                                     |
| `atr`   | List instructions.                                                                               |
| `ras`   | **Destructive.** Overwrites every project's entry with the catalog defaults, losing all choices. |

Names follow the path under `skills/` with `/` replaced by `:`, for example `tech-leads-club:the-judge`.

Seeding uses `claude/aipp-default-settings.json`. It fills in missing keys for a project and never overrides a value that is already set. Legacy `.skillsignore`, `.agentsignore` and `.rulesignore` files are migrated into the JSON entry once, then deleted.

A skill can be used without enabling it: the skill-loader MCP tools (`src/mcps/skill_loader_mcp.py`) `list_remote_skills`, `get_remote_skill(name)`, `get_remote_skill_file(name, relpath)` and `download_remote_skill(name)` fetch from GitHub through `skills/manifest.json`.

## Aliases

All live in `.aipp.alias.zshrc`. Read that file for the full list, since most aliases have a trailing comment. The ones people need most:

| Group        | Aliases                                                                                                                                     |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Items        | `mif`, `mia`, `ats`, `ata`, `atr`, `ras` (reset all projects, destructive)                                                                  |
| Hook logs    | `lgh` (all), `lght` (tools), `lghac` (additionalContext only), `lghe` (external)                                                            |
| ai-memory    | `aims` (start container), `aimm` / `aimcm` (install MCP, Claude / Codex), `aimh` / `aimch` (install hooks, Claude / Codex), `aimw` (web UI) |
| Repo tools   | `rri` (init rag-rat), `sri` (init serena), `lhi` (install the toolkit's `lefthook.yml`, not the project's)                                  |
| Sandbox      | `aij` (ai-jail), `lca` (Claude in ai-jail), `lcay` (same, no permission prompts)                                                            |
| Claude runs  | `cldyl` (no permission prompts), `cpln` (no Write or Edit tools), `rc` (continue)                                                           |
| Accounts     | `ca`, `cacs` (choose account), `casv` (in a `ccd` shell: save token to original dir)                                                        |
| Caveman mode | `scvm` (off), `acvm` (on)                                                                                                                   |
| Git          | `tagi` (create tag `v0.1.0`, which opts the repo into the post-commit version bump)                                                         |

## Uninstall

- Remove links from one project: `aipp --clean` (all backends) or with a backend flag, such as `aipp --claude --clean`. Besides the symlinks it deletes the skills lock file and the tlc harness folder, and runs `lefthook uninstall`. It does not remove the `.git/info/exclude` entries, although `--help` says it does.
- Remove the toolkit from the machine: `bash uninstall.sh`. It deletes the `aipp` command (and a legacy `/usr/local/bin/aipp`, with `sudo`), deletes `~/.aipp.alias.zshrc`, runs `tlc harness uninstall --purge --yes` when `tlc` is installed, and strips the installer's lines from the shell rc files (backup at `<rc>.bak`). It does not restore `.bak` files: global config paths stay as symlinks into the repo until restored by hand, for example `mv ~/.claude/settings.json.bak ~/.claude/settings.json`.

## Troubleshooting

| Symptom                                          | Cause                                                                                                                                        | Fix                                                                                                                       |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Something is off and the cause is unclear        | Missing tool, broken symlink, env or plugin                                                                                                  | `aipp --doctor`                                                                                                           |
| Skill missing from a project                     | Disabled in `aipp-settings.json`                                                                                                             | `ats` to check, then `mia` to enable it                                                                                   |
| New toolkit skill never shows up in a project    | `sync-catalog` registers new items as `false` for every existing project                                                                     | Enable it with `mia`                                                                                                      |
| Toggled an item in `mif`, nothing changed        | `mif` only writes state                                                                                                                      | Run `aipp --claude`, or use `mia`                                                                                         |
| Skill linked but not listed in the session       | Skills load at session start                                                                                                                 | Restart the session                                                                                                       |
| `aipp: command not found`                        | Bootstrap not run, or shell not reloaded                                                                                                     | Run `bash install.sh` in the clone, then open a new shell                                                                 |
| `ats` prints `no entry found`                    | Project never linked, or run from another directory (the key is the exact `pwd`)                                                             | Run from the project root; run `aipp --claude` if needed                                                                  |
| `ERROR: local ... collides with an existing ...` | A project-local item has the same name as a toolkit item; the remaining local items of that kind are skipped                                 | Rename the local item                                                                                                     |
| Need to see what a hook did                      | Hooks write to `~/.claude/logs/` (hardcoded); the `lgh*` aliases read `$CLAUDE_CONFIG_DIR/logs/`, the same place only when it is `~/.claude` | `lgh` in another terminal. `lght` tails a `hooks-tools-colorized.log` that no hook writes; tail `hooks-tools.log` instead |
