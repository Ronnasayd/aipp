#!/usr/bin/env bash
export ASDF_NODEJS_VERSION=24.16.0
export NODE_VERSION=24.16.0
SCRIPT_FILE="${BASH_SOURCE[0]}"


if [ -L "$SCRIPT_FILE" ]; then
  echo "Script already installed: $SCRIPT_FILE"
  echo "Building"
  SCRIPT_FILE="$(readlink -f "$SCRIPT_FILE")"
else
  if [ ! -L "$HOME/.local/bin/aipp" ]; then
    echo "Running install script: $SCRIPT_FILE"
    # why: the bootstrap exits before option parsing, so options would vanish silently
    if [ $# -gt 0 ]; then
      echo "Warning: options '$*' are ignored on first install; run 'aipp $*' after it finishes." >&2
    fi
    missing_cmd=false
    for cmd in git curl claude; do
      if ! command -v "$cmd" > /dev/null 2>&1; then
        echo "Error: missing required command: $cmd" >&2
        missing_cmd=true
      fi
    done
    [ "$missing_cmd" = false ] || exit 1
    SOURCE="$(pwd)"
    source "$SOURCE/scripts/installs/_generic.install.sh"
    install_tool "uv" "uv --version" "curl -LsSf https://astral.sh/uv/install.sh | sh"
    uv sync --project "$SOURCE" > /dev/null && echo "sync [ok]"
    uv run --project "$SOURCE" python3 -m spacy download pt_core_news_sm > /dev/null && echo "spacy pt model [ok]"
    uv run --project "$SOURCE" python3 -m spacy download en_core_web_sm > /dev/null && echo "spacy en model [ok]"
    # bash "$(pwd)/scripts/update-external-tools.sh"
    uv run --project "$SOURCE" python3 "$SOURCE/scripts/list_skills_agents.py" > /dev/null && echo "list skills [ok]"
    uv run --project "$SOURCE" python3 "$SOURCE/scripts/build-skill-index.py" > /dev/null && echo "build skills [ok]"

    mkdir -p ~/.local/bin

    # why: sourcing ~/.zshrc from bash breaks on zsh-only syntax; export for this run instead
    if ! echo "$PATH" | tr ':' '\n' | grep -qx "$HOME/.local/bin"; then
      export PATH="$HOME/.local/bin:$PATH"
      for rc in ~/.bashrc ~/.zshrc; do
        if [ -f "$rc" ] && ! grep -qF "export PATH=\"\$HOME/.local/bin:\$PATH\"" "$rc"; then
          echo "export PATH=\"\$HOME/.local/bin:\$PATH\" # aipp" >> "$rc" && echo "$HOME/.local/bin add at $rc [ok]"
        fi
      done
    fi

    ln -s "$SOURCE/$SCRIPT_FILE" "$HOME/.local/bin/aipp"

    if [ -f ~/.bashrc ] && ! grep -q "export AI_PROJECT_ROOT_DIR=\"$SOURCE\"" ~/.bashrc; then
      echo "export AI_PROJECT_ROOT_DIR=\"$SOURCE\" # aipp" >> ~/.bashrc && echo "AI_PROJECT_ROOT_DIR add at .bashrc [ok]"
    fi
    if [ -f ~/.bashrc ] && ! grep -q "export CLAUDE_CONFIG_DIR=\"$HOME/.claude\"" ~/.bashrc; then
      echo "export CLAUDE_CONFIG_DIR=\"$HOME/.claude\" # aipp" >> ~/.bashrc && echo "CLAUDE_CONFIG_DIR add at .bashrc [ok]"
    fi
    if [ -f ~/.bashrc ] && ! grep -q "source $SOURCE/.aipp.alias.zshrc" ~/.bashrc; then
      ln -sfn "$SOURCE/.aipp.alias.zshrc" "$HOME/.aipp.alias.zshrc"
      echo "source $SOURCE/.aipp.alias.zshrc # aipp" >> ~/.bashrc && echo ".aipp.alias.zshrc add at .bashrc [ok]"
    fi



    if [ -f ~/.zshrc ] && ! grep -q "export AI_PROJECT_ROOT_DIR=\"$SOURCE\"" ~/.zshrc; then
      echo "export AI_PROJECT_ROOT_DIR=\"$SOURCE\" # aipp" >> ~/.zshrc && echo "AI_PROJECT_ROOT_DIR add at .zshrc [ok]"
    fi
    if [ -f ~/.zshrc ] && ! grep -q "export CLAUDE_CONFIG_DIR=\"$HOME/.claude\"" ~/.zshrc; then
      echo "export CLAUDE_CONFIG_DIR=\"$HOME/.claude\" # aipp" >> ~/.zshrc && echo "CLAUDE_CONFIG_DIR add at .zshrc [ok]"
    fi
    if [ -f ~/.zshrc ] && ! grep -q "source $SOURCE/.aipp.alias.zshrc" ~/.zshrc; then
      ln -sfn "$SOURCE/.aipp.alias.zshrc" "$HOME/.aipp.alias.zshrc"
      echo "source $SOURCE/.aipp.alias.zshrc # aipp" >> ~/.zshrc && echo ".aipp.alias.zshrc add at .zshrc [ok]"
    fi


    if [ -f ~/.claude.json ]; then
      claude_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
      mkdir -p "$claude_dir"
      if [ -e "$claude_dir/.claude.json" ]; then
        claude_bak="$claude_dir/.claude.json.bak.$(date +%Y%m%d%H%M%S)"
        mv "$claude_dir/.claude.json" "$claude_bak" && echo "backup: $claude_dir/.claude.json -> $claude_bak"
      fi
      mv ~/.claude.json "$claude_dir/.claude.json" && echo "moved ~/.claude.json to $claude_dir/.claude.json [ok]"
    fi

    claude plugin marketplace add cq27-dev/rag-rat
    claude plugin install rag-rat@rag-rat

    claude plugin marketplace add JuliusBrussee/caveman
    claude plugin install caveman@caveman

    claude plugin marketplace add DietrichGebert/ponytail
    claude plugin install ponytail@ponytail


    install_tool "serena" "serena --version" "uv tool install serena-agent" "serena init"
    install_tool "rtk" "rtk --version" "curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/refs/heads/master/install.sh | sh" "rtk init"
    install_tool "rag-rat" "rag-rat --version" "bash $SOURCE/scripts/installs/rag-rat-installer.sh"
    install_tool "codebase-memory-mcp" "codebase-memory-mcp --version" "curl -fsSL https://raw.githubusercontent.com/DeusData/codebase-memory-mcp/main/install.sh | bash -s -- --skip-config"
    install_tool "bat" "bat --version" "pkg_install bat"
    install_tool "jq" "jq --version" "pkg_install jq"
    install_tool "fzf" "fzf --version" "pkg_install fzf"
    install_tool "shellcheck" "shellcheck --version" "pkg_install shellcheck"
    read -r HOST_OS HOST_ARCH < <(host_platform)
    LEFTHOOK_OS="Linux"; [ "$HOST_OS" = darwin ] && LEFTHOOK_OS="MacOS"
    LEFTHOOK_ARCH="x86_64"; [ "$HOST_ARCH" = arm64 ] && LEFTHOOK_ARCH="arm64"
    install_tool "lefthook" "lefthook --version" "curl -L https://github.com/evilmartians/lefthook/releases/download/v2.1.14/lefthook_2.1.14_${LEFTHOOK_OS}_${LEFTHOOK_ARCH} --output ~/.local/bin/lefthook && chmod +x ~/.local/bin/lefthook"
    install_tool "ai-memory" "ai-memory --version" "mkdir -p ~/.local/bin && curl -fsSL https://raw.githubusercontent.com/akitaonrails/ai-memory/main/bin/ai-memory -o ~/.local/bin/ai-memory && chmod +x ~/.local/bin/ai-memory"

    install_tool "asdf" "asdf --version" "curl -fsSL https://github.com/asdf-vm/asdf/releases/download/v0.18.0/asdf-v0.18.0-${HOST_OS}-${HOST_ARCH}.tar.gz | tar -xz -C ~/.local/bin asdf"
    node_major() { node -v 2>/dev/null | sed 's/^v//' | cut -d. -f1; }
    # why: skip asdf node setup when a usable node exists, so shims never shadow it.
    if ! [ "$(node_major)" -ge 24 ] 2>/dev/null; then
      # why: asdf >= 0.16 resolves node via shims; they must be on PATH for this run and future shells.
      export PATH="${ASDF_DATA_DIR:-$HOME/.asdf}/shims:$PATH"
      for rc in ~/.bashrc ~/.zshrc; do
        if [ -f "$rc" ] && ! grep -q "ASDF_DATA_DIR:-\$HOME/.asdf}/shims" "$rc"; then
          echo "export PATH=\"\${ASDF_DATA_DIR:-\$HOME/.asdf}/shims:\$PATH\" # aipp" >> "$rc" && echo "asdf shims add at $rc [ok]"
        fi
      done
      asdf plugin list 2>/dev/null | grep -qx nodejs || asdf plugin add nodejs && echo "asdf nodejs plugin [ok]"
      asdf install nodejs "$NODE_VERSION" && echo "nodejs $NODE_VERSION [ok]"
    fi

    NODE_MAJOR="$(node_major)"
    if [ -n "$NODE_MAJOR" ] && [ "$NODE_MAJOR" -ge 24 ]; then
      npm i -g @tech-leads-club/harness-toolkit && CLAUDE_CONFIG_DIR=/tmp/fake-claude tlc harness install
    else
      echo "Skip harness-toolkit install: node >= 24 required (found: $(node -v 2>/dev/null || echo 'none'))"
    fi


    echo "Use the command: aipp --help"
    exit 0
  fi
fi

SOURCE="$(dirname "$SCRIPT_FILE")"
LOCAL="$(pwd)"
export SOURCE LOCAL
# why: first run appends CLAUDE_CONFIG_DIR to ~/.bashrc/~/.zshrc, but this shell has not sourced it yet
export CLAUDE_CONFIG_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
# echo $SOURCE
# echo $LOCAL

# Shared git_exclude / git_path helpers (resolve real .git dir, handle subdirs).
source "$SOURCE/scripts/_git-exclude.sh"
chmod -R +x "$SOURCE/hooks/scripts"


# Function to display help
show_help() {
  cat << EOF
Usage: $0 [OPTIONS]

Options:
  --all          Execute all install scripts
  --copilot      Execute copilot install script
  --claude       Execute claude install script
  --gemini       Execute gemini install script
  --codex        Execute codex install script
  --antigravity  Execute antigravity install script
  --taskmaster   Execute taskmaster install script
  --gitignore    Execute gitignore install script
  --auto         With --claude: set AIPP_AUTONOMOUS=1 in .claude/settings.local.json (omit to remove it)
  --clean        Undo the install scripts: remove their symlinks and exclude
                 entries, skills-lock.json and .tlc/, run lefthook uninstall.
                 Does not reinstall
  --doctor       Check system health (tools, symlinks, env, plugins, project links)
  --help, -h     Display this help message

Examples:
  $0 --all                    # Install all backends
  $0 --copilot --claude       # Install only copilot and claude
  $0 --gemini                 # Install only gemini
  $0 --clean                  # Clean all symlinks
  $0 --clean --copilot        # Clean copilot only

If no options are specified, --all is used by default.
EOF
}

# Function to execute install script
run_install() {
  local script=$1
  if [ -f "$SOURCE/scripts/${script}.install.sh" ]; then
    echo "Running ${script} install..."
    "$SOURCE/scripts/${script}.install.sh"
  else
    echo "Warning: Script not found: $SOURCE/scripts/${script}.install.sh"
  fi
}

# Function to execute clean script
run_clean() {
  local script=$1
  if [ -f "$SOURCE/scripts/${script}.clean.sh" ]; then
    echo "Running ${script} clean..."
    "$SOURCE/scripts/${script}.clean.sh"
  else
    echo "Warning: Clean script not found: $SOURCE/scripts/${script}.clean.sh"
  fi
}

# Parse arguments
BACKENDS=()
CLEAN_MODE=false

if [ $# -eq 0 ]; then
  # No arguments provided, run all by default
  BACKENDS=("copilot" "claude" "gemini" "codex" "antigravity" "taskmaster" "gitignore")
else
  while [[ $# -gt 0 ]]; do
    case $1 in
      --all)
        BACKENDS=("copilot" "claude" "gemini" "codex" "antigravity" "taskmaster" "gitignore")
        shift
        ;;
      --copilot)
        BACKENDS+=("copilot")
        shift
        ;;
      --claude)
        BACKENDS+=("claude")
        shift
        ;;
      --gemini)
        BACKENDS+=("gemini")
        shift
        ;;
      --codex)
        BACKENDS+=("codex")
        shift
        ;;
      --antigravity)
        BACKENDS+=("antigravity")
        shift
        ;;
      --taskmaster)
        BACKENDS+=("taskmaster")
        shift
        ;;
      --gitignore)
        BACKENDS+=("gitignore")
        shift
        ;;
      --auto)
        export AIPP_AUTO=1
        shift
        ;;
      --clean)
        CLEAN_MODE=true
        shift
        ;;
      --doctor)
        exec bash "$SOURCE/scripts/doctor.sh" "$SOURCE"
        ;;
      --help|-h)
        show_help
        exit 0
        ;;
      *)
        echo "Unknown option: $1"
        show_help
        exit 1
        ;;
    esac
  done
fi

# why: --all plus a backend flag would otherwise list that backend twice
UNIQUE_BACKENDS=()
for backend in "${BACKENDS[@]}"; do
  [[ " ${UNIQUE_BACKENDS[*]} " == *" $backend "* ]] || UNIQUE_BACKENDS+=("$backend")
done
BACKENDS=("${UNIQUE_BACKENDS[@]}")

# If clean mode and no backends specified, clean all
if [ "$CLEAN_MODE" = true ] && [ ${#BACKENDS[@]} -eq 0 ]; then
  BACKENDS=("copilot" "claude" "gemini" "codex" "antigravity" "taskmaster" "gitignore")
fi

# Execute clean scripts if clean mode is active
if [ "$CLEAN_MODE" = true ]; then
  rm -rf "$LOCAL/skills-lock.json"
  # why: several installs exclude these (claude+codex, gemini+antigravity); a single-backend clean must not expose another backend's files.
  git_unexclude ".agents/skills/*" "skills-lock.json" ".ai-memory.toml" ".claude/instructions/*" "GEMINI.md"
  for backend in "${BACKENDS[@]}"; do
    run_clean "$backend"
  done
  exit 0
fi

# why: backend installers read $CLAUDE_CONFIG_DIR/aipp-settings.json, so it must be seeded for $LOCAL first
uv run --project "$SOURCE" --directory "$SOURCE" python3 "$SOURCE/scripts/list_skills_agents.py" > /dev/null && echo "list skills [ok]"
uv run --project "$SOURCE" python3 "$SOURCE/scripts/aipp_settings.py" sync-catalog "$SOURCE"
uv run --project "$SOURCE" python3 "$SOURCE/scripts/aipp_settings.py" ensure-migrated "$LOCAL" "$SOURCE"

# Execute selected install scripts
for backend in "${BACKENDS[@]}"; do
  run_install "$backend"
done

ai-memory install-skills > /dev/null 2>&1 && echo "ai-memory install-skills [ok]"

if [[ " ${BACKENDS[*]} " == *" claude "* ]]; then
  wiki_sync_log="${TMPDIR:-/tmp}/ai-memory-wiki-sync.log"
  nohup bash "$SOURCE/scripts/ai-memory-wiki-sync.sh" > "$wiki_sync_log" 2>&1 < /dev/null &
  echo "ai-memory wiki sync running in background (log: $wiki_sync_log) [ok]"
fi

# why: ai-memory hooks run in allowlist mode; only folders with this marker are captured.
[ -e "$LOCAL/.ai-memory.toml" ] || touch "$LOCAL/.ai-memory.toml"

git_exclude ".agents/skills/*" "skills-lock.json" ".ai-memory.toml"

echo "Done!"


###########################################################################################




