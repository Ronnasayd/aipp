#!/usr/bin/env bash
set -euo pipefail

WORKDIR="$(pwd)/$(ls)"

git clone https://github.com/Ronnasayd/mcp-manager.git "$HOME/mcp-manager"

git clone https://github.com/Ronnasayd/aipp.git "$HOME/aipp"
cd "$HOME/aipp" && yes | bash install.sh

export AI_PROJECT_ROOT_DIR="$HOME/aipp"
export CLAUDE_CONFIG_DIR="$HOME/.claude"
export PATH="$HOME/.local/bin:$PATH"

cd $WORKDIR
yes | "$HOME/aipp/install.sh" --claude "$@"
"$HOME/aipp/install.sh" --doctor
