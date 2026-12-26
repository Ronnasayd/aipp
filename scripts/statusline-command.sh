#!/bin/bash

# Claude Code Status Line Script
# Displays project info, context usage, and environment details
#
# Rate limit usage (5-hour session and 7-day weekly) is available
# via rate_limits.five_hour.used_percentage and rate_limits.seven_day.used_percentage
# Only populated for Pro/Max subscribers after the first API response.

# Nerd Font icons: set NERD_FONT=1 to enable glyphs, anything else disables them
NERD_FONT="${NERD_FONT:-1}"

if [ "$NERD_FONT" = "1" ]; then
    ICON_PYTHON=$'\xee\x9c\xbc'
    ICON_GO=$'\xee\x98\xa7'
    ICON_EFFORT=$'\xee\xba\x9c'
    ICON_EMAIL=$'\xef\x90\xaf'
    ICON_TOOLS=$'\xef\x80\x93'
    ICON_WRENCH=$'\xef\x82\xad'
    ICON_MEMORY=$'\xef\x83\x87'
    ICON_COST=$'\xf3\xb0\xb3\xb4'
    ICON_WEEK=$'\xf3\xb0\x83\xad'
    ICON_FOLDER=$'\xef\x81\xbb'
    ICON_BRANCH=$'\xee\x9c\x82'
    ICON_MODEL=$'\xf3\xb0\x9a\xa9'
    ICON_CTX=$'\xf3\xb1\x89\x9f'
    ICON_CACHE=$'\xef\x92\x9b'
    ICON_TOKEN=$'\xee\xad\xbe'
    ICON_5H=$'\xe2\x8f\xb1'
    ICON_DURATION=$'\xf3\xb0\xa5\x94'
    ICON_SESSION=$'\xe2\x96\xb2'
    ICON_MEAN=$'\xce\xbc'
    ICON_MAX=$'\xe2\x8a\xa4'
    ICON_READONLY=$'\xef\x80\xa3'
    ICON_AUTONOMOUS=$'\xef\x84\xb5'
    ICON_JAIL=$'\xf3\xb0\x8c\xbe'
    ICON_TASK=$'\xef\x82\xae'
    ICON_DISABLED=$'\xf0\x9f\x9b\x87'
    ICON_FORK=$'\xef\x90\x82'
    ICON_FAST=$'\xef\x83\xa7'
    ICON_STYLE=$'\xef\x87\xbc'
    ICON_DIRS=$'\xef\x81\xbc'
else
    ICON_FAST="⚡" ICON_STYLE="🎨" ICON_DIRS="📂"
    ICON_TASK="📋"
    ICON_DISABLED="🛇"
    ICON_FORK="🍴"
    ICON_READONLY="🔏"
    ICON_AUTONOMOUS="🚀"
    ICON_JAIL="🔒"
    ICON_PYTHON="🐍" ICON_GO="🐹" ICON_EFFORT="🧠" ICON_TOOLS="⚙" ICON_WRENCH="🔧"
    ICON_EMAIL="📧" ICON_MEMORY="💾" ICON_COST="💰"
    ICON_WEEK="📅" ICON_FOLDER="📁" ICON_BRANCH="🌿" ICON_MODEL="🤖" ICON_CTX="📚"
    ICON_CACHE="📦" ICON_TOKEN="🎟" ICON_5H="⏱" ICON_DURATION="⌛" ICON_SESSION="👤" ICON_MEAN="📚" ICON_MAX="⊤"
fi

# Read JSON input from stdin
input=$(cat)

mkdir -p "$HOME/.cache/claude/logs"
echo "$input" > "$HOME/.cache/claude/logs/claude_statusline.json"

# why: health probes are network calls; start them now so they overlap with the rest of the render
memory_web="http://localhost:49374/web"
CBM_PORT="${CBM_PORT:-9749}"
cbm_web="http://localhost:${CBM_PORT}"
curl -s --max-time 1 -o /dev/null "$memory_web" & memory_pid=$!
curl -s --max-time 1 -o /dev/null "$cbm_web" & cbm_pid=$!

# why: one jq pass instead of one process per field; read assigns plain values, so payload text is never executed
# invariant: \x1f is not whitespace, so empty fields keep their slot; newlines and \x1f inside values are blanked
IFS=$'\x1f' read -r payload_project_dir added_dirs repo_host repo_owner repo_name model model_id cc_version output_style fast_mode thinking_enabled effort_level session_id transcript_path ctx_pct ctx_size input_tokens cache_read cache_creation call_out cache_warm cache_expires_at cache_ttl cache_hit_ratio cache_recache duration_ms api_duration_ms cost five_h five_resets_at seven_d seven_resets_at < <(echo "$input" | jq -r '[
    (.workspace.project_dir // .workspace.current_dir // ""),
    (.workspace.added_dirs // [] | length),
    (.workspace.repo.host // ""),
    (.workspace.repo.owner // ""),
    (.workspace.repo.name // ""),
    (.model.display_name // ""),
    (.model.id // ""),
    (.version // ""),
    (.output_style.name // "default"),
    (.fast_mode // false),
    (.thinking.enabled != false),
    (.effort.level // ""),
    (.session_id // ""),
    (.transcript_path // ""),
    (.context_window.used_percentage // 0),
    (.context_window.context_window_size // 0),
    (.context_window.current_usage.input_tokens // 0),
    (.context_window.current_usage.cache_read_input_tokens // 0),
    (.context_window.current_usage.cache_creation_input_tokens // 0),
    (.context_window.current_usage.output_tokens // 0),
    (.prompt_cache.warm // false),
    (.prompt_cache.expires_at // ""),
    (.prompt_cache.ttl // ""),
    (.prompt_cache.hit_ratio // ""),
    (.prompt_cache.recache_tokens_if_cold // 0),
    (.cost.total_duration_ms // ""),
    (.cost.total_api_duration_ms // 0),
    (.cost.total_cost_usd // ""),
    (.rate_limits.five_hour.used_percentage // ""),
    (.rate_limits.five_hour.resets_at // ""),
    (.rate_limits.seven_day.used_percentage // ""),
    (.rate_limits.seven_day.resets_at // "")
] | map(tostring | gsub("[\n\u001f]"; " ")) | join("\u001f")')

# why: cwd drifts into subdirs during a session; the project root is the stable folder to show and link
project_dir="${CLAUDE_PROJECT_DIR:-$payload_project_dir}"
folder=$(basename "$project_dir")
# why: .claude.json, the PR marker and ai-memory key projects by the path Claude Code was opened in, the payload's project_dir
project_name=$(basename "$payload_project_dir")
# OSC 8 hyperlink: clicking the folder segment opens it in VS Code (terminal must support OSC 8)
vscode_open=$(printf '\e]8;;vscode://file%s\a' "${project_dir// /%20}")
vscode_close=$(printf '\e]8;;\a')
# why: without CLAUDE_CONFIG_DIR Claude Code keeps .claude.json in $HOME, not in ~/.claude
claude_json="${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json"
config_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

# Context window usage (📚 = library/context)
ctx_pct_int=${ctx_pct%.*}
# why: used_percentage is a rounded integer; the token sum is the exact context size
ctx_usage=$(( input_tokens + cache_read + cache_creation ))
source "$(dirname "${BASH_SOURCE[0]}")/statusline-theme.sh"

# Field separator
SEP=" • "

# Context bar (20 segments, 5% each) + k-formatted tokens
render_bar() {
    local filled=$1 total=$2 bar="" i
    for i in $(seq 1 "$total"); do
        if [ "$i" -le "$filled" ]; then
            bar="${bar}▰"
        else
            bar="${bar}▱"
        fi
    done
    echo "$bar"
}
ctx_filled=$(( ctx_pct_int / 5 ))
[ "$ctx_filled" -gt 20 ] && ctx_filled=20
[ "$ctx_filled" -lt 0 ] && ctx_filled=0
ctx_bar=$(render_bar "$ctx_filled" 20)
ctx_usage_k=$(( ctx_usage / 1000 ))
ctx_size_k=$(( ctx_size / 1000 ))

# Format a token count: k-suffixed when > 1000, raw otherwise
fmt_k() {
    if [ "$1" -gt 1000 ] 2>/dev/null; then
        echo "$(( $1 / 1000 ))k"
    else
        echo "$1"
    fi
}

# Cache TTL countdown (mm:ss until prompt_cache.expires_at, empty if cold/absent)
cache_ttl_info=""
if [ "$cache_warm" = "true" ] && [ -n "$cache_expires_at" ]; then
    now_ts=$(date +%s)
    ttl_secs=$(( cache_expires_at - now_ts ))
    if [ "$ttl_secs" -gt 0 ]; then
        ttl_info=$(printf "%d:%02d" $(( ttl_secs / 60 )) $(( ttl_secs % 60 )))
        cache_ttl_info="${C_YELLOW}${ICON_CACHE} ${ttl_info}${cache_ttl:+/${cache_ttl}}${RESET}"
    fi
fi
if [ -n "$cache_hit_ratio" ]; then
    hit_pct=$(LC_NUMERIC=C awk -v r="$cache_hit_ratio" 'BEGIN{printf "%.0f", r*100}')
    hit_color="$C_GREEN"
    [ "$hit_pct" -lt 50 ] && hit_color="$C_RED"
    # why: recache size is what the next call re-writes if the TTL lapses, the cost of letting the cache go cold
    cache_hit_info="${hit_color}hit ${hit_pct}%${RESET} ${C_SUBTEXT}↻$(fmt_k "$cache_recache")${RESET}"
    cache_ttl_info="${cache_ttl_info:+${cache_ttl_info} }${cache_hit_info}"
fi

# Detect project type and language info
lang_info=""

# Check for Python project (venv exists or Python files present)
if [ -n "$VIRTUAL_ENV" ]; then
    # venv_raw=$(echo "${VIRTUAL_ENV##*/}" | sed 's/-[0-9].*//')
    # if [ "$venv_raw" = ".venv" ] || [ "$venv_raw" = "venv" ]; then
    #     venv="($folder)"
    # else
    #     venv="($venv_raw)"
    # fi
    pyver=$(python3 --version 2>/dev/null | cut -d' ' -f2 || echo 'N/A')
    lang_info="${SEP}${ICON_PYTHON} $pyver(venv)"
elif [ -f "requirements.txt" ] || [ -f "setup.py" ] || [ -f "pyproject.toml" ] || [ -f "Pipfile" ]; then
    pyver=$(python3 --version 2>/dev/null | cut -d' ' -f2 || echo 'N/A')
    lang_info="${SEP}${ICON_PYTHON} $pyver"
elif [ -f "go.mod" ] || [ -f "go.sum" ] || ls ./*.go >/dev/null 2>&1; then
    gover=$(go version 2>/dev/null | grep -oE 'go[0-9]+\.[0-9]+(\.[0-9]+)?' | sed 's/go//' || echo 'N/A')
    if [ "$gover" != "N/A" ]; then
        lang_info="${SEP}${ICON_GO} $gover"
    fi
fi

# Git branch + p10k-style working tree status
branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
git_info=""
branch_open=""
branch_close=""
if [ -n "$branch" ]; then
    # why: OSC 8 link to the branch page; the payload already resolved origin to host/owner/name
    remote_web=""
    [ -n "$repo_host" ] && [ -n "$repo_owner" ] && [ -n "$repo_name" ] && remote_web="https://${repo_host}/${repo_owner}/${repo_name}"
    # hazard: remote URL lands inside an escape sequence; reject anything with spaces or control chars
    if [ "$branch" != "HEAD" ] && [[ "$remote_web" =~ ^https?://[^[:space:][:cntrl:]]+$ ]]; then
        branch_open="\e]8;;${remote_web}/tree/${branch}\e\\\\"
        branch_close="\e]8;;\e\\\\"
    fi
    if [ "${#branch}" -gt 20 ]; then
        branch="${branch:0:19}…"
    fi

    porcelain=$(git status --porcelain=v2 --branch 2>/dev/null)
    ahead=$(echo "$porcelain" | grep '^# branch.ab' | awk '{print $3}' | tr -d '+')
    behind=$(echo "$porcelain" | grep '^# branch.ab' | awk '{print $4}' | tr -d '-')
    staged=$(echo "$porcelain" | grep -c '^[12] [MADRC]')
    unstaged=$(echo "$porcelain" | grep -c '^[12] .[MADRC]')
    untracked=$(echo "$porcelain" | grep -c '^?')
    conflicts=$(echo "$porcelain" | grep -c '^u')
    stashes=$(git rev-list --walk-reflogs --count refs/stash 2>/dev/null)

    git_flags=""
    [ "$staged" -gt 0 ] 2>/dev/null && git_flags="${git_flags}+${staged}"
    [ "$unstaged" -gt 0 ] 2>/dev/null && git_flags="${git_flags}!${unstaged}"
    [ "$conflicts" -gt 0 ] 2>/dev/null && git_flags="${git_flags}~${conflicts}"
    [ "$untracked" -gt 0 ] 2>/dev/null && git_flags="${git_flags}?${untracked}"
    [ -n "$stashes" ] && [ "$stashes" -gt 0 ] 2>/dev/null && git_flags="${git_flags}\$${stashes}"

    [ -n "$ahead" ] && [ "$ahead" -gt 0 ] 2>/dev/null && git_flags="${git_flags}⇡${ahead}"
    [ -n "$behind" ] && [ "$behind" -gt 0 ] 2>/dev/null && git_flags="${git_flags}⇣${behind}"

    if [ -n "$git_flags" ]; then
        branch_color="$C_YELLOW"
        git_info=" ${C_RED}${git_flags}${RESET}"
    else
        branch_color="$C_GREEN"
    fi
else
    branch="N/A"
    branch_color="$C_MAUVE"
fi

# PR review badge: marker written by hooks/scripts/pr_review_context.py at SessionStart,
# keyed by the project dir name; absent marker means no review to report.
pr_review_info=""
pr_marker="/tmp/pr-review-${project_name}.md"
if [ -f "$pr_marker" ]; then
    pr_number=$(grep -oE 'PR #[0-9]+' "$pr_marker" | head -1)
    pr_url=$(grep -oE 'https://github\.com/[^ ]+/pull/[0-9]+' "$pr_marker" | head -1)
    pr_review_info="${SEP}\e]8;;${pr_url}\e\\\\${C_RED}${pr_number} review${RESET}\e]8;;\e\\\\"
fi

# ai-memory pending badge: count of staged auto-improvement proposals, linked to a how-to report.
memory_pending_info=""
# why: fixed /tmp names let another user plant a symlink; reuse only our own 0700 mktemp dir.
memory_tmp="${TMPDIR:-/tmp}"
memory_dir=$(find "$memory_tmp" -maxdepth 1 -type d -name 'ai-memory-pending.*' -user "$(id -u)" -perm 700 2>/dev/null | head -1)
[ -n "$memory_dir" ] || memory_dir=$(mktemp -d "${memory_tmp%/}/ai-memory-pending.XXXXXX" 2>/dev/null)
memory_report="${memory_dir}/${project_name}.md"
memory_root="$payload_project_dir"
# why: the CLI resolves the project from cwd; fall back to the statusline cwd when project_dir is gone
pending_json=$(cd "$memory_root" 2>/dev/null || true; timeout 2 ai-memory pending-writes list --status pending --json 2>/dev/null)
pending_count=$(echo "$pending_json" | jq -r 'if type == "array" then length else empty end' 2>/dev/null)
if [ -n "$memory_dir" ] && [ -n "$pending_count" ] && [ "$pending_count" -gt 0 ] 2>/dev/null; then
    {
        echo "# ai-memory: ${pending_count} pending proposal(s) for ${project_name}"
        echo
        echo "Generated $(date '+%Y-%m-%d %H:%M:%S'). Run the commands from \`${memory_root}\`."
        echo
        echo "| id | op | kind | target | title | confidence |"
        echo "|---|---|---|---|---|---|"
        echo "$pending_json" | jq -r '.[] | "| `\(.id)` | \(.operation) | \(.kind) | `\(.target_path)` | \(.title | gsub("\\|"; "\\|")) | \(.confidence | tonumber? // . | tostring | .[0:4]) |"'
        echo
        echo "## Review"
        echo
        echo '```bash'
        echo "ai-memory pending-writes show <id>   # full proposed page"
        echo "ai-memory pending-writes diff <id>   # diff against the current page"
        echo '```'
        echo
        echo "## Decide"
        echo
        echo '```bash'
        echo "ai-memory pending-writes approve <id>"
        echo "ai-memory pending-writes reject <id> --reason \"<why>\""
        echo '```'
    } > "$memory_report"
    memory_pending_info="${SEP}\e]8;;file://${memory_report}\e\\\\${C_YELLOW}${ICON_MEMORY} mem(${pending_count})${RESET}\e]8;;\e\\\\"
else
    [ -z "$memory_dir" ] || rm -f "$memory_report"
fi


# Thinking effort level (🧠 = thinking). Absent if model doesn't support it.
effort_badge() {
    local color filled
    case "$1" in
        low)    color="$C_GREEN";  filled=1 ;;
        medium) color="$C_YELLOW"; filled=2 ;;
        high)   color="$C_RED";    filled=3 ;;
        xhigh)  color="$C_RED";    filled=4 ;;
        max)    color="$C_RED";    filled=5 ;;
        *)      color="";          filled=0 ;;
    esac
    printf '%s' "${color}${ICON_EFFORT} $(render_bar "$filled" 5) $1${RESET}"
}
effort_info=""
[ -n "$effort_level" ] && effort_info="${SEP}$(effort_badge "$effort_level")"

# email proxy status
email_info=""
email_color="$C_MAUVE"
email_info="${ICON_EMAIL} $(jq -r '.oauthAccount.emailAddress' "$claude_json")"

# Session transcript link (first 8 chars of session_id)
transcript_link=""
if [ -n "$session_id" ] && [ -n "$transcript_path" ]; then
    session_id_short="${session_id:0:8}"
    transcript_link="${SEP}\e]8;;file://${transcript_path}\e\\\\${C_SUBTEXT}${session_id_short}${RESET}\e]8;;\e\\\\"
fi

# Tool status group: single collapsed indicator for serena/ai-memory/rag-rat/caveman.
# Detailed breakdown written to TOOLS_LOG; group link (OSC 8) points there.
TOOLS_LOG="$HOME/.cache/claude/logs/tools.log"
serena_dash="http://localhost:24282/dashboard/"

if pgrep -f "serena" > /dev/null; then
    serena_up=1; serena_dot="${C_GREEN}●${RESET}"
else
    serena_up=0; serena_dot=""
fi

if wait "$memory_pid"; then
    memory_up=1; memory_dot="${C_GREEN}●${RESET}"
else
    memory_up=0; memory_dot="${C_RED}●${RESET}"
fi

if [ -f "$project_dir/rag-rat.toml" ] && [ ! -L "$project_dir/rag-rat.toml" ]; then
    ragrat_up=1; ragrat_dot="${C_GREEN}●${RESET}"
else
    ragrat_up=0; ragrat_dot="${C_RED}●${RESET}"
fi

# why: ccd symlinks every config entry back to the original dir; accept a link only when it lands there
# hazard: a link pointing anywhere else is still refused, so the flag cannot read an arbitrary file
config_flag_ok() {
    [ -f "$1" ] || return 1
    [ -L "$1" ] || return 0
    [ "$(dirname "$(realpath "$1")")" = "$(realpath "${CLAUDE_CONFIG_DIR_ORIG:-$config_dir}")" ]
}

caveman_up=0
CAVEMAN_FLAG="${config_dir}/.caveman-active"
caveman_mode_detail="off"
if config_flag_ok "$CAVEMAN_FLAG"; then
    CAVEMAN_MODE=$(head -c 64 "$CAVEMAN_FLAG" 2>/dev/null | tr -d '\n\r' | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-')
    if [ -n "$CAVEMAN_MODE" ] && [ "$CAVEMAN_MODE" != "off" ]; then
        caveman_up=1
        caveman_mode_detail="$CAVEMAN_MODE"
    fi
fi
if [ "$caveman_up" -eq 1 ]; then
    caveman_dot="${C_GREEN}●${RESET}"
else
    caveman_dot="${C_RED}●${RESET}"
fi

ponytail_up=0
PONYTAIL_FLAG="${config_dir}/.ponytail-active"
ponytail_mode_detail="off"
if config_flag_ok "$PONYTAIL_FLAG"; then
    PONYTAIL_MODE=$(head -c 64 "$PONYTAIL_FLAG" 2>/dev/null | tr -d '\n\r' | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-')
    if [ -n "$PONYTAIL_MODE" ] && [ "$PONYTAIL_MODE" != "off" ]; then
        ponytail_up=1
        ponytail_mode_detail="$PONYTAIL_MODE"
    fi
fi
if [ "$ponytail_up" -eq 1 ]; then
    ponytail_dot="${C_GREEN}●${RESET}"
else
    ponytail_dot="${C_RED}●${RESET}"
fi

RTK_FILE="${config_dir}/RTK.md"
if [ -f "$RTK_FILE" ]; then
    rtk_up=1; rtk_dot="${C_GREEN}●${RESET}"
else
    rtk_up=0; rtk_dot="${C_RED}●${RESET}"
fi

TLC_FILE="$project_dir/.tlc/harness/config.json"
if [ -f "$TLC_FILE" ]; then
    tlc_up=1; tlc_dot="${C_GREEN}●${RESET}"
else
    tlc_up=0; tlc_dot="${C_RED}●${RESET}"
fi

if wait "$cbm_pid"; then
    cbm_up=1; cbm_dot="${C_GREEN}●${RESET}"
else
    cbm_up=0; cbm_dot=""
fi

{
    echo "tools status @ $(date '+%Y-%m-%d %H:%M:%S')"
    echo "serena     : $([ "$serena_up" -eq 1 ] && echo ON || echo OFF)  (dashboard: $serena_dash)"
    echo "ai-memory  : $([ "$memory_up" -eq 1 ] && echo ON || echo OFF)  (web: $memory_web)"
    echo "rag-rat    : $([ "$ragrat_up" -eq 1 ] && echo ON || echo OFF)  (config: $project_dir/rag-rat.toml)"
    echo "caveman    : $([ "$caveman_up" -eq 1 ] && echo ON || echo OFF)  (mode: $caveman_mode_detail)"
    echo "ponytail   : $([ "$ponytail_up" -eq 1 ] && echo ON || echo OFF)  (mode: $ponytail_mode_detail)"
    echo "rtk        : $([ "$rtk_up" -eq 1 ] && echo ON || echo OFF)  (file: $RTK_FILE)"
    echo "tlc        : $([ "$tlc_up" -eq 1 ] && echo ON || echo OFF)  (config: $TLC_FILE)"
    echo "cbm        : $([ "$cbm_up" -eq 1 ] && echo ON || echo OFF)  (web: $cbm_web)"
} > "$TOOLS_LOG"

# why: same flag path the /readonly PreToolUse hook checks before blocking writes
readonly_info=""
[ -f "$project_dir/.claude/readonly" ] && readonly_info="${SEP}${C_RED}${ICON_READONLY} readonly${RESET}"

# why: same exactly-"1" rule as hooks/scripts/utils.py autonomous_mode(); any other value is interactive
autonomous_info=""
[ "$AIPP_AUTONOMOUS" = "1" ] && autonomous_info="${SEP}${C_RED}${ICON_AUTONOMOUS} autonomous${RESET}"

# why: AI_JAIL comes from env_pass in ai-jail/config.toml, only set inside the sandbox
jail_info=""
[ -n "$AI_JAIL" ] && jail_info="${SEP}${C_RED}${ICON_JAIL} jail${RESET}"

tools_dots=""
for d in "$serena_dot" "$memory_dot" "$ragrat_dot" "$caveman_dot" "$ponytail_dot" "$rtk_dot" "$tlc_dot" "$cbm_dot"; do
    [ -z "$d" ] && continue
    if [ -z "$tools_dots" ]; then
        tools_dots="$d"
    else
        tools_dots="${tools_dots}/${d}"
    fi
done
tools_status="${SEP}${ICON_TOOLS} \e]8;;file://${TOOLS_LOG}\e\\\\tools(${tools_dots})\e]8;;\e\\\\"

# why: .claude.json keys projects by the path Claude Code was opened in, which is project_dir, not a subdir cwd
disabled_mcps=$(jq -r --arg p "$payload_project_dir" '.projects[$p].disabledMcpServers // [] | select(length > 0) | length' "$claude_json" 2>/dev/null)
disabled_mcp_info=""
[ -n "$disabled_mcps" ] && disabled_mcp_info="${SEP}${C_YELLOW}${ICON_DISABLED} mcp(${disabled_mcps})${RESET}"

# Session duration (wall clock)
dur_info=""
if [ -n "$duration_ms" ] && [ "$duration_ms" -gt 0 ] 2>/dev/null; then
    dur_s=$(( duration_ms / 1000 ))
    dur_h=$(( dur_s / 3600 ))
    dur_m=$(( (dur_s % 3600) / 60 ))
    dur_sec=$(( dur_s % 60 ))
    if [ "$dur_h" -gt 0 ]; then
        dur_fmt=$(printf "%02d:%02d:%02d" "$dur_h" "$dur_m" "$dur_sec")
    else
        dur_fmt=$(printf "%02d:%02d" "$dur_m" "$dur_sec")
    fi
    # why: API share of wall time separates waiting on the model from idle or tool time
    api_pct=$(( api_duration_ms * 100 / duration_ms ))
    dur_info="${SEP}${C_TEAL}${ICON_DURATION} ${dur_fmt} (api ${api_pct}%)${RESET}"
fi

# why: these settings change cost or output only when off their defaults, so stay silent otherwise
mode_info=""
[ "$fast_mode" = "true" ] && mode_info="${mode_info}${SEP}${C_YELLOW}${ICON_FAST} fast${RESET}"
[ "$thinking_enabled" = "false" ] && mode_info="${mode_info}${SEP}${C_SUBTEXT}no-think${RESET}"
[ "$output_style" != "default" ] && mode_info="${mode_info}${SEP}${C_MAUVE}${ICON_STYLE} ${output_style}${RESET}"
[ "$added_dirs" -gt 0 ] && mode_info="${mode_info}${SEP}${ICON_DIRS} +${added_dirs} dirs"

# Session cost
cost_info=""
if [ -n "$cost" ]; then
    # why: statusline re-renders without new API calls; keep last two distinct costs so delta = last request's cost
    cost_state="/tmp/claude-statusline-cost-${session_id:-default}"
    read -r last_cost prev_cost req_count max_delta 2>/dev/null < "$cost_state"
    # why: no state yet means baseline cost 0, so a 0 first render is not counted as a request
    last_cost="${last_cost:-0}"
    if [ "$cost" != "$last_cost" ]; then
        prev_cost="${last_cost:-$cost}"
        req_count=$(( ${req_count:-0} + 1 ))
        max_delta=$(LC_NUMERIC=C awk -v a="$cost" -v b="$prev_cost" -v m="${max_delta:-0}" 'BEGIN{d=a-b; print (d>m ? d : m)}')
        echo "$cost $prev_cost $req_count $max_delta" > "$cost_state"
    fi
    cost_delta=$(LC_NUMERIC=C awk -v a="$cost" -v b="${prev_cost:-$cost}" 'BEGIN{printf "%.3f", a-b}')
    cost_avg=$(LC_NUMERIC=C awk -v a="$cost" -v n="${req_count:-1}" 'BEGIN{printf "%.3f", (n>0 ? a/n : a)}')
    cost_max=$(LC_NUMERIC=C printf "%.3f" "${max_delta:-0}")
    cost=$(LC_NUMERIC=C printf "%.3f" "$cost")
    cost_color="$C_GREEN"
    cost_info="${SEP}${cost_color}${ICON_COST} (\$${cost} / +\$${cost_delta} / ${ICON_MEAN}\$${cost_avg} / ${ICON_MAX}\$${cost_max} / ↓${req_count:-0})${RESET}"

fi

# why: cache reads re-send the whole history every call, so they are left out (same rule as skill-model-enforcer's meter)
call_in=$(( input_tokens + cache_creation ))
call_total=$(( call_in + call_out ))
# why: statusline re-renders without new API calls; the usage tuple identifies one call so it is summed once
tok_state="/tmp/claude-statusline-tok-${session_id:-default}"
read -r tok_sig tok_count tok_sum tok_max 2>/dev/null < "$tok_state"
tok_now="${input_tokens}:${cache_creation}:${cache_read}:${call_out}"
if [ "$call_total" -gt 0 ] && [ "$tok_now" != "$tok_sig" ]; then
    tok_count=$(( ${tok_count:-0} + 1 ))
    tok_sum=$(( ${tok_sum:-0} + call_total ))
    [ "$call_total" -gt "${tok_max:-0}" ] && tok_max=$call_total
    echo "$tok_now $tok_count $tok_sum ${tok_max:-0}" > "$tok_state"
fi
tok_avg=0
[ "${tok_count:-0}" -gt 0 ] && tok_avg=$(( tok_sum / tok_count ))
tok_info="${ICON_TOKEN} tok(↓$(fmt_k "$call_in") ↑$(fmt_k "$call_out") / ${ICON_MEAN}$(fmt_k "$tok_avg") / ${ICON_MAX}$(fmt_k "${tok_max:-0}"))"

# Rate limit usage (session = 5-hour window, week = 7-day window)

rate_info=""
if [ -n "$five_h" ] || [ -n "$seven_d" ]; then
    five_int=${five_h%.*}
    seven_int=${seven_d%.*}
    [ -z "$five_int" ] && five_int=0
    [ -z "$seven_int" ] && seven_int=0

    if [ "$five_int" -ge 80 ] 2>/dev/null; then
        five_color="$C_RED"
    elif [ "$five_int" -ge 50 ] 2>/dev/null; then
        five_color="$C_YELLOW"
    else
        five_color="$C_GREEN"
    fi

    if [ "$seven_int" -ge 80 ] 2>/dev/null; then
        seven_color="$C_RED"
    elif [ "$seven_int" -ge 50 ] 2>/dev/null; then
        seven_color="$C_YELLOW"
    else
        seven_color="$C_GREEN"
    fi

    # Calculate time remaining in 5-hour session from resets_at timestamp
    if [ -n "$five_resets_at" ]; then
        now_epoch=$(date +%s)
        remaining_seconds=$(( five_resets_at - now_epoch ))
        if [ "$remaining_seconds" -lt 0 ]; then
            remaining_seconds=0
        fi
        remaining_h=$((remaining_seconds / 3600))
        remaining_m=$(( (remaining_seconds % 3600) / 60 ))
        time_left=$(printf "%d:%02d" "$remaining_h" "$remaining_m")

        # Pace: real % vs. % expected from elapsed time (linear, 100%/300min = 0.3333%/min)
        elapsed_seconds=$(( 18000 - remaining_seconds ))
        [ "$elapsed_seconds" -lt 0 ] && elapsed_seconds=0
        elapsed_min=$(( elapsed_seconds / 60 ))
        estimated_x1000=$(( elapsed_min * 3333 / 10 ))   # % * 1000, since 0.3333%/min = 3333/10000
        five_x1000=$(( five_int * 1000 ))
        pace_diff_x1000=$(( five_x1000 - estimated_x1000 ))
        pace_sign="+"
        [ "$pace_diff_x1000" -lt 0 ] && pace_sign="-" && pace_diff_x1000=$(( -pace_diff_x1000 ))
        pace_diff=$(LC_NUMERIC=C printf "%d.%01d" $(( pace_diff_x1000 / 1000 )) $(( (pace_diff_x1000 / 100) % 10 )))
        if [ "$pace_sign" = "+" ]; then
            pace_color="$C_RED"
        else
            pace_color="$C_GREEN"
        fi
        # why: 5h window = 300min for 100%, so 1% of pace equals 3 minutes
        pace_min=$(( five_int * 3 - elapsed_min ))
        [ "$pace_min" -lt 0 ] && pace_min=$(( -pace_min ))
        pace_time=$(printf "%02d:%02d" $(( pace_min / 60 )) $(( pace_min % 60 )))
        pace_info="${pace_color}${pace_sign}${pace_diff}% - ${pace_time}${RESET}"
    else
        time_left="--:--"
        pace_info=""
    fi

    # Calculate next weekly reset day from resets_at timestamp
    if [ -n "$seven_resets_at" ]; then
        reset_label=$(date -d "@$seven_resets_at" "+%d/%m - %H:%M")
    else
        # Fallback: next Sunday
        dow=$(date +%u)
        days_until_sun=$(( (7 - dow) % 7 ))
        [ "$days_until_sun" -eq 0 ] && days_until_sun=7
        reset_label=$(date -d "+${days_until_sun} days" "+%d/%m")
    fi
    # why: same linear-pace idea as the 5h window; 7d = 604800s, so expected% = elapsed/6048
    seven_pace_info=""
    if [ -n "$seven_resets_at" ]; then
        seven_pace=$(LC_NUMERIC=C awk -v p="$seven_int" -v r="$seven_resets_at" -v now="$(date +%s)" 'BEGIN{e=604800-(r-now); if(e<0)e=0; d=p-e/6048; printf "%s%.1f", (d>=0?"+":"-"), (d<0?-d:d)}')
        seven_pace_color="$C_GREEN"
        [ "${seven_pace:0:1}" = "+" ] && seven_pace_color="$C_RED"
        seven_pace_info=" / ${seven_pace_color}${seven_pace}%${RESET}"
    fi

    # why: rate_limits is account-wide; baseline at first sighting per session isolates this session's share
    five_state="/tmp/claude-statusline-5h-${session_id:-default}"
    read -r five_base 2>/dev/null < "$five_state"
    # invariant: current < baseline means the 5h window reset; rebase to 0 so session usage stays >= 0
    if [ -z "$five_base" ] || [ "$five_int" -lt "$five_base" ] 2>/dev/null; then
        [ -z "$five_base" ] && five_base="$five_int" || five_base=0
        echo "$five_base" > "$five_state"
    fi
    five_sess=$(( five_int - five_base ))

    # why: 1% of the 5h window = 3min, same conversion the pace segment uses
    sess_min=$(( five_sess * 3 ))
    sess_time=$(printf "%02d:%02d" $(( sess_min / 60 )) $(( sess_min % 60 )))

    # why: render_bar's loop already saturates out-of-range fills, so no clamp needed.
    five_filled=$(( five_int / 5 ))
    [ "$five_filled" -gt 20 ] && five_filled=20
    # why: ceil so any session usage shows at least one cell; capped so it never paints past the filled part
    sess_cells=$(( (five_sess + 4) / 5 ))
    [ "$sess_cells" -gt "$five_filled" ] && sess_cells=$five_filled
    # why: pace gap drawn in its own color: over-pace eats filled cells before the session part, under-pace lights the empty cells up to the expected mark
    # hazard: remaining empty cells use C_SUBTEXT so green slack stays visible on a green (<50%) bar
    pace_cells=$(( (${pace_diff_x1000:-0} + 4999) / 5000 ))
    over_cells=0; slack_cells=0
    if [ "${pace_sign:-}" = "+" ]; then
        over_cells=$(( five_filled - sess_cells ))
        [ "$pace_cells" -lt "$over_cells" ] && over_cells=$pace_cells
    elif [ "${pace_sign:-}" = "-" ]; then
        slack_cells=$(( 20 - five_filled ))
        [ "$pace_cells" -lt "$slack_cells" ] && slack_cells=$pace_cells
    fi
    prior_cells=$(( five_filled - sess_cells - over_cells ))
    # hazard: at >=80% the whole bar is already red, so over-pace switches to yellow to stay visible
    over_color="$C_RED"
    [ "$five_color" = "$C_RED" ] && over_color="$C_YELLOW"
    five_bar="$(render_bar "$prior_cells" "$prior_cells")${over_color}$(render_bar "$over_cells" "$over_cells")${C_MAUVE}$(render_bar "$sess_cells" "$sess_cells")${C_GREEN}$(render_bar 0 "$slack_cells")${C_SUBTEXT}$(render_bar 0 $(( 20 - five_filled - slack_cells )))${five_color}"
    seven_bar=$(render_bar $(( seven_int / 5 )) 20)
    rate_info="(${ICON_5H} 5h ${five_color}${five_bar} ${five_int}% -${time_left}${RESET} / ${C_MAUVE}${ICON_SESSION}+${five_sess}% - ${sess_time}${RESET} / ${pace_info})${SEP}(${ICON_WEEK} 7d ${seven_color}${seven_bar} ${seven_int}%${RESET} ${reset_label}${seven_pace_info})"
fi

# Output the complete status line
cc_ver_info=""
# OSC 8 hyperlink: v<version> -> release notes (degrades to plain text on terminals without support)
[ -n "$cc_version" ] && cc_ver_info="${SEP}\e]8;;https://github.com/anthropics/claude-code/releases\e\\\\${C_SUBTEXT}v${cc_version}${RESET}\e]8;;\e\\\\"
echo -e "${email_color}${email_info}${RESET}${transcript_link}${dur_info}${cache_ttl_info:+${SEP}${cache_ttl_info}}${autonomous_info}"
echo -e "${C_TEAL}${vscode_open}${ICON_FOLDER} $folder${vscode_close}${lang_info}${RESET}${SEP}${branch_open}${branch_color}${ICON_BRANCH} $branch${RESET}${branch_close}${git_info}${pr_review_info}${memory_pending_info}${SEP}${C_LAVENDER}${ICON_MODEL} $model${RESET}${effort_info}${mode_info}${readonly_info}${jail_info}${tools_status}${disabled_mcp_info}${cc_ver_info}"
echo -e "${C_BLUE}${ICON_CTX} ctx ${ctx_bar} ${ctx_pct_int}% (${ctx_usage_k}k/${ctx_size_k}k)${RESET}${SEP}${C_LAVENDER}${tok_info}${RESET}${SEP}${cost_info#"${SEP}"}"
echo -e "${rate_info}"

# why: ls-remote hits the network on every render otherwise; cache it 1h and refresh in background so the line never blocks
aipp_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# why: a fixed name in shared /tmp lets another user plant the cache; the config dir is ours alone
tag_cache="$config_dir/aipp-remote-tag"
if [ -z "$(find "$tag_cache" -mmin -60 2>/dev/null)" ]; then
    # why: touching first stops concurrent renders from each spawning a refresh
    touch "$tag_cache"
    (GIT_TERMINAL_PROMPT=0 timeout 10 git -C "$aipp_root" ls-remote --tags --refs origin 2>/dev/null |
        sed 's#.*refs/tags/##' | sort -V | tail -1 >"$tag_cache.tmp" && mv "$tag_cache.tmp" "$tag_cache") >/dev/null 2>&1 &
fi
remote_tag=$(cat "$tag_cache" 2>/dev/null)
# hazard: the tag is remote data; anything but a version string could carry terminal escapes
[[ "$remote_tag" =~ ^v?[0-9][0-9A-Za-z.+-]*$ ]] || remote_tag=""
local_tag=$(git -C "$aipp_root" describe --tags --abbrev=0 2>/dev/null)
if [ -n "$local_tag" ] && [ -n "$remote_tag" ] && [ "$remote_tag" != "$local_tag" ] &&
    [ "$(printf '%s\n%s\n' "$local_tag" "$remote_tag" | sort -V | tail -1)" = "$remote_tag" ]; then
    echo -en "${C_YELLOW}"
    printf '⬆ aipp update available: %s → %s' "$local_tag" "$remote_tag"
    echo -e "${RESET}"
fi

# why: same per-tag "first pending" rule as hooks/scripts/session_resume.py
TASKS_FILE="$project_dir/.taskmaster/tasks/tasks.json"
if [ -f "$TASKS_FILE" ]; then
    next_tasks=$(jq -r 'to_entries[] | .key as $t | (.value.tasks // []) as $all | ($all | map(select(.status == "pending")) | first) // empty | "\($t)(\($all | length)): #\(.id) \(.title)"' "$TASKS_FILE" 2>/dev/null)
    while IFS= read -r t; do
        [ -n "$t" ] && echo -e "${C_TEAL}${ICON_TASK} ${t}${RESET}"
    done <<< "$next_tasks"
fi

# why: same unfinished-spec hints as the SessionStart hook; the hook owns the phase rules
if [ -d "$project_dir/.specs/features" ]; then
    next_specs=$(timeout 2 python3 "$aipp_root/hooks/scripts/session_resume.py" --specs "$project_dir" 2>/dev/null)
    while IFS= read -r s; do
        # hazard: feature dir names are repo data; printf %s keeps escapes in them inert
        [ -n "$s" ] && printf '%b%s %s%b\n' "$C_TEAL" "$ICON_TASK" "$s" "$RESET"
    done <<< "$next_specs"
fi

# why: tool-stats mod mirrors per-session counts here; its $.ui.status could only draw first in the footer
tool_stats_file="/tmp/claude-tool-stats-${session_id}.txt"
# why: /clear switches session_id without session.start, so the new id has no file until its first tool call
if [ -n "$session_id" ]; then
    tool_stats=$(cat "$tool_stats_file" 2>/dev/null || echo "Bash 0 · Read 0 · Write 0 · Search 0 · Web 0 · MCP 0 · Skill 0 · Tasks 0 · Others 0 · Total 0")
    echo -e "${C_SUBTEXT}${ICON_WRENCH} ${tool_stats}${RESET}"
    # why: skill-model-enforcer mirrors what was actually served; the payload only has the session's
    served_file="/tmp/claude-served-${session_id}.json"
    served_model=$(jq -r '.model // empty' "$served_file" 2>/dev/null)
    served_effort=$(jq -r '.effort // empty' "$served_file" 2>/dev/null)
    served_skill=$(jq -r '.skill // empty' "$served_file" 2>/dev/null)
    served_fork=$(jq -r '.fork // empty' "$served_file" 2>/dev/null)
    # why: the file holds the engine's id while $model is the display name, so both must be compared
    # why: a forked skill is shown even on the session's model, so the user sees the fork itself
    if [ -n "$served_fork" ] ||
        { [ -n "$served_model" ] && [ "$served_model" != "$model" ] && [ "$served_model" != "$model_id" ]; } ||
        { [ -n "$served_effort" ] && [ "$served_effort" != "$effort_level" ]; }; then
        served_effort_info=""
        [ -n "$served_effort" ] && served_effort_info="${SEP}$(effort_badge "$served_effort")"
        served_line="${C_LAVENDER}${ICON_MODEL} ${served_model}${RESET}${served_effort_info}"
        if [ -n "$served_skill" ]; then
            served_effort_info=""
            [ -n "$served_effort" ] && served_effort_info=" $(effort_badge "$served_effort")"
            served_icon="$ICON_MODEL"
            [ -n "$served_fork" ] && served_icon="$ICON_FORK"
            served_line="${C_LAVENDER}${served_icon} ${served_skill}(${served_model}${RESET}${served_effort_info}${C_LAVENDER})${RESET}"
            served_tokens=$(jq -r '.tokens // empty' "$served_file" 2>/dev/null)
            [ -n "$served_tokens" ] && served_line="${served_line}${C_LAVENDER} · $(fmt_k "$served_tokens") tok${RESET}"
        fi
        echo -e "$served_line"
    fi
fi
