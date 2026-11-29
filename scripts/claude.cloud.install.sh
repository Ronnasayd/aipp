#!/usr/bin/env bash

WORKDIR="$(pwd)/$(ls -d */)"

git clone https://github.com/Ronnasayd/mcp-manager.git "$HOME/mcp-manager"

git clone https://github.com/Ronnasayd/aipp.git "$HOME/aipp"
cd "$HOME/aipp" && bash install.sh < <(yes)

export AI_PROJECT_ROOT_DIR="$HOME/aipp"
export CLAUDE_CONFIG_DIR="$HOME/.claude"
export PATH="$HOME/.local/bin:$PATH"

cd $WORKDIR
"$HOME/aipp/install.sh" --claude "$@" < <(yes)
"$HOME/aipp/install.sh" --doctor
