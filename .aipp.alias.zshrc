# Read a value from ~/.secrets/claude.env, stripping surrounding quotes. Handles '=' in the value.
_aim_secret() { grep -E "^$1=" ~/.secrets/claude.env | head -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'; }
cfie(){
  code $(git rev-parse --path-format=absolute --git-common-dir)/info/exclude
}
alias ica="aipp --claude > /dev/null 2>&1 &&"
alias aims='docker rm -f ai-memory 2>/dev/null; docker run -d --name ai-memory \
    --restart unless-stopped \
    -p 127.0.0.1:49374:49374 \
    -v $HOME/.ai-memory/data:/data \
    -e AI_MEMORY_AUTO_SCOPE_MODE=repo_root \
    -e AI_MEMORY_AUTO_IMPROVE__REQUIRE_APPROVAL=true \
    akitaonrails/ai-memory:latest' # Start AI Memory container: ai-memory-start
alias aimsllm='docker rm -f ai-memory 2>/dev/null; docker run -d --name ai-memory \
    --restart unless-stopped \
    -p 127.0.0.1:49374:49374 \
    -v $HOME/.ai-memory/data:/data \
    -e AI_MEMORY_AUTO_SCOPE_MODE=repo_root \
    -e AI_MEMORY_AUTO_IMPROVE__REQUIRE_APPROVAL=true \
    -e AI_MEMORY_LLM_MODEL=claude-haiku-4-5 \
    -e AI_MEMORY_LLM_PROVIDER=anthropic-oauth \
    -e AI_MEMORY_AUTH_TOKEN="$(_aim_secret AI_MEMORY_AUTH_TOKEN)" \
    -e CLAUDE_CODE_OAUTH_TOKEN="$(_aim_secret CLAUDE_CODE_OAUTH_TOKEN)" \
    akitaonrails/ai-memory:latest' # Start AI Memory container using LLM-backed mode: ai-memory-start-llm
alias aimm='ai-memory install-mcp --client claude-code --apply --server-url "http://127.0.0.1:49374/mcp"' # Install AI Memory MCP into Claude Code: ai-memory-mcp
alias aimh='ai-memory install-hooks --agent claude-code --apply --server-url "http://127.0.0.1:49374" --project-strategy repo-root --capture-mode allowlist' # Install AI Memory hooks into Claude Code: ai-memory-hooks
alias aimmllm='ai-memory install-mcp --client claude-code --apply --server-url "http://127.0.0.1:49374/mcp" --auth-token "$(_aim_secret AI_MEMORY_AUTH_TOKEN)"' # Install AI Memory MCP with auth token (LLM-backed mode): ai-memory-mcp-llm
alias aimhllm='ai-memory install-hooks --agent claude-code --apply --server-url "http://127.0.0.1:49374" --auth-token "$(_aim_secret AI_MEMORY_AUTH_TOKEN)" --project-strategy repo-root --capture-mode allowlist' # Install AI Memory hooks with auth token (LLM-backed mode): ai-memory-hooks-llm
alias aimcm='ai-memory install-mcp --client codex --apply --server-url "http://127.0.0.1:49374/mcp"' # Install AI Memory MCP into Codex: ai-memory-codex-mcp
alias aimch='ai-memory install-hooks --agent codex --apply --server-url "http://127.0.0.1:49374" --project-strategy repo-root --capture-mode allowlist' # Install AI Memory hooks into Codex: ai-memory-codex-hooks
alias aimcmllm='ai-memory install-mcp --client codex --apply --server-url "http://127.0.0.1:49374/mcp" --auth-token "$(_aim_secret AI_MEMORY_AUTH_TOKEN)"' # Install AI Memory MCP into Codex with auth token (LLM-backed mode): ai-memory-codex-mcp-llm
alias aimchllm='ai-memory install-hooks --agent codex --apply --server-url "http://127.0.0.1:49374" --auth-token "$(_aim_secret AI_MEMORY_AUTH_TOKEN)" --project-strategy repo-root --capture-mode allowlist' # Install AI Memory hooks into Codex with auth token (LLM-backed mode): ai-memory-codex-hooks-llm
alias aimup='claude setup-token' # Generate a long-lived (1yr) OAuth token -> paste into ~/.secrets/claude.env as CLAUDE_CODE_OAUTH_TOKEN, then rerun aimsllm: ai-memory-oauth-refresh
alias aimw="if command -v xdg-open &>/dev/null; then xdg-open http://localhost:49374/web; else open http://localhost:49374/web; fi" # Open AI Memory web: ai-memory-web
alias cldyl="claude --permission-mode=bypassPermissions" # Claude with no permission prompts: yolo
_aipp_show_status() { jq -r --arg local "$(pwd)" --arg cat "$1" '.projects[$local][$cat] // {} | if length == 0 then "no entry found" else to_entries[] | (if .value then "✅ " else "" end) + .key end' "$CLAUDE_CONFIG_DIR/aipp-settings.json" 2>/dev/null || echo "no entry found"; }
alias ats="_aipp_show_status skills" # Show skills: show-skills
alias atr="_aipp_show_status instructions" # Show rules: show-rules
alias ata="_aipp_show_status agents" # Show agents: show-agents
alias clc="claude --model haiku -p 'Thoroughly analyze the changes and create a clear and concise commit message in conventional commit format. Don't start the commit message with any words other than: feat, fix, docs, style, refactor, perf, test, or chore. Don't include any emojis. Ensure the message accurately reflects the changes made.'" # Commit message generator: commit-create
_aipp_logs="$HOME/.cache/claude/logs" # invariant: same dir as utils.HOOK_LOGS_DIR (issue #137)
alias lgh="mkdir -p $_aipp_logs && touch $_aipp_logs/hooks.log && tail -f $_aipp_logs/hooks.log | bat --paging=never -l log" # Live git hooks log: live-git-hooks
alias lght="mkdir -p $_aipp_logs && touch $_aipp_logs/hooks-tools-colorized.log && tail -f $_aipp_logs/hooks-tools-colorized.log | bat --paging=never -l log" # Live git hooks log: live-git-hooks
alias lghac="mkdir -p $_aipp_logs && touch $_aipp_logs/hooks.log && tail -f $_aipp_logs/hooks.log | grep -e '\[additionalContext\]' | bat --paging=never -l log" # Show additionalContext hook log lines
alias lghe="mkdir -p $_aipp_logs && touch $_aipp_logs/external.log && tail -f $_aipp_logs/external.log | bat --paging=never -l log" # Live git hooks log: live-git-hooks
alias mia="mif && aipp --claude" # Run mif then launch aipp with Claude backend: mif-aipp-claude
alias lintfix='uv run --with claude-agent-sdk $AI_PROJECT_ROOT_DIR/src/sdk/lint_fix_agent.py' # Run AI lint-fix agent script: lint-fix
alias codeburn="npx codeburn" # Run codeburn CLI via npx: codeburn
alias tksgi="echo '.tokensave/*' >> .git/info/exclude" # Ignore tokensave artifacts locally: tokensave-gitignore
alias slt="bash $AI_PROJECT_ROOT_DIR/docker/litellm/start-litellm.sh" # Start local LiteLLM proxy: start-litellm
alias 9cl="ANTHROPIC_MODEL=omnirouter-low claude" # Run Claude via 9router low-cost model tier: 9router-claude-low
alias 9ch="ANTHROPIC_MODEL=omnirouter-high claude" # Run Claude via 9router high-cost model tier: 9router-claude-high
alias dms="$AI_PROJECT_ROOT_DIR/scripts/disable-mcps-default.py" # Disable default MCP servers: disable-mcps
# why: fzf picker in shell, keeps the python script free of subprocess calls
tmcp() { local s="$AI_PROJECT_ROOT_DIR/scripts/toggle-mcps.py"; (( $# )) && { "$s" "$@"; return; }; local -a p=("${(@f)$("$s" | fzf -m --prompt="toggle> " | cut -c5-)}"); [[ -n "$p" ]] && "$s" "${p[@]}"; } # Toggle user-scope MCP servers in .claude.json (fzf picker, names, or --all): toggle-mcps
alias tmcpa="tmcp --all" # Toggle all user-scope MCP servers in .claude.json: toggle-mcps-all
alias rri="rag-rat init --yes --no-hooks && rag-rat index --full" # Init rag-rat (no git hooks; lefthook.yml runs rag-rat maintenance instead): rag-rat-init
alias sri="serena init" # Init serena in current project: serena-init
alias osd="xdg-open http://localhost:24282/dashboard/" # Open serena dashboard
alias afa="npx agent-flow-app" # Run agent-flow-app via npx: agent-flow-appl
alias ca="bash $AI_PROJECT_ROOT_DIR/scripts/claude.accounts.sh"
alias cacs="bash $AI_PROJECT_ROOT_DIR/scripts/claude.accounts.sh choose"
# why: config.toml cannot expand env vars, so PROTECT_FILES_EXTRA_ALLOWED dirs (; or , separated) become --rw-map flags at launch; falls back to the project's .claude/settings.local.json env
# why: --clean skips ai-jail 3.9's per-project onboarding TUI and its saved ~/.config/ai-jail/projects/*.toml, so only the global config.toml (from ai-jail/config.toml) applies
_aij_extra_maps() {
  local v="${PROTECT_FILES_EXTRA_ALLOWED:-$(jq -r '.env.PROTECT_FILES_EXTRA_ALLOWED // empty' .claude/settings.local.json 2>/dev/null)}" p
  for p in ${(s:;:)v//,/;}; do [[ -e $p ]] && print -l -- --rw-map "$p"; done
}
alias aij='ica $HOME/.cargo/bin/ai-jail --clean --terminal-passthrough --exec --claude-dir "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" ${(f)"$(_aij_extra_maps)"}' # Run ai-jail sandbox: ai-jai
alias lca='ica $HOME/.cargo/bin/ai-jail --clean --terminal-passthrough --exec --claude-dir "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" ${(f)"$(_aij_extra_maps)"} claude' # Run Claude in ai-jail sandbox
alias omniroute="ASDF_NODEJS_VERSION=24.16.0 npx omniroute"
alias cchr="claude --chrome" # Run Claude with chrome browser integration enabled: claude-chrome
alias cpln="claude --disallowedTools=Write,Edit,NotebookEdit" # Run Claude with some tools disabled: claude-no-write-edit
alias aimat="ai-memory generate-auth-token" # Generate AI Memory auth token: ai-memory-auth-token
alias aimpl="ai-memory pending-writes list" # List AI Memory pending writes: ai-memory-pending-writes
alias rc="exec $SHELL -c \"claude --continue;exec $SHELL\""
alias lhi="LEFTHOOK_CONFIG=$AI_PROJECT_ROOT_DIR/lefthook/lefthook.yml lefthook install" # Install lefthook hooks: lefthook-install
alias scvm="export CAVEMAN_DEFAULT_MODE=off && echo 'off' > $CLAUDE_CONFIG_DIR/.caveman-active" # stop caveman
alias acvm="export CAVEMAN_DEFAULT_MODE=ultracave && echo 'ultracave' > $CLAUDE_CONFIG_DIR/.caveman-active" # activate  caveman
alias mif="uv run --project "$AI_PROJECT_ROOT_DIR" python3 $AI_PROJECT_ROOT_DIR/scripts/manage-ignore-files.py"
# why: unalias first, an old ccd alias would expand inside `ccd()` on re-source and break parsing
unalias ccd 2>/dev/null
# why: unique dir per run (mktemp) lets several sessions run in parallel without wiping each other
# hazard: everything except .claude.json/.credentials.json is a symlink, so settings/plugins edits in a ccd shell hit $src
ccd() {
  local src="${CLAUDE_CONFIG_DIR_ORIG:-$CLAUDE_CONFIG_DIR}"
  local dir
  dir=$(mktemp -d /tmp/.claude-XXXXXX) || return 1
  # why: link everything back to $src so sessions/history stay resumable; only the account files are isolated
  local p
  for p in "$src"/*(DN); do
    case ${p:t} in
      .claude.json|.credentials.json) cp -p "$p" "$dir/" || return 1 ;;
      *) ln -s "$p" "$dir/" || return 1 ;;
    esac
  done
  export CLAUDE_CONFIG_DIR_ORIG="$src" CLAUDE_CONFIG_DIR="$dir"
  echo "CLAUDE_CONFIG_DIR set to $dir for this shell session"
}
alias casv='bash $AI_PROJECT_ROOT_DIR/scripts/claude.accounts.sh save "${CLAUDE_CONFIG_DIR_ORIG:?run ccd first}"' # Save live account token of this ccd session back into the original config dir accounts: claude-accounts-save
alias tagi="git tag -a v0.1.0 -m 'Release v0.1.0'" # Create initial semantic-version tag to opt-in the post-commit bump hook: tag-init
alias msks="$AI_PROJECT_ROOT_DIR/scripts/mask-secrets" # Run mask-secrets script: mask-secrets
alias ras="$AI_PROJECT_ROOT_DIR/scripts/aipp_settings.py reset $AI_PROJECT_ROOT_DIR"
alias ocxc="ica ANTHROPIC_DEFAULT_FABLE_MODEL='ocx-claude-native--gpt-6.2-astra' ANTHROPIC_DEFAULT_OPUS_MODEL='ocx-claude-native--gpt-6.2-sol' ANTHROPIC_DEFAULT_SONNET_MODEL='ocx-claude-native--gpt-6.2-sol' ANTHROPIC_DEFAULT_HAIKU_MODEL='ocx-claude-native--gpt-6-luna' ocx claude" # Run opencodex with claude
