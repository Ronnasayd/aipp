# shellcheck shell=bash
# why: claude, gemini and antigravity installers share these; one copy keeps them from drifting.
# invariant: sourced by the installers, never executed; functions read SOURCE/LOCAL from the caller.

replace_between() {
    local inicio="$1"
    local fim="$2"
    local conteudo="$3"
    local arquivo="$4"
    # why: fresh projects have no AGENTS.md yet; grep/cat would print errors.
    [ -e "$arquivo" ] || : > "$arquivo"

    if grep -Fq "$inicio" "$arquivo"; then
        awk -v ini="$inicio" \
            -v end="$fim" \
            -v content="$conteudo" '
        $0 == ini {
            print
            print content
            inside = 1
            next
        }

        inside && $0 == end {
            inside = 0
            print
            next
        }

        !inside {
            print
        }
        ' "$arquivo" > "${arquivo}.tmp" &&
        mv "${arquivo}.tmp" "$arquivo"
    else
        {
            cat "$arquivo"
            printf "\n%s\n%s\n%s\n" "$inicio" "$conteudo" "$fim"
        } > "${arquivo}.tmp" &&
        mv "${arquivo}.tmp" "$arquivo"
    fi
}

extract_applyto() {
    local file="$1"
    sed -n '/^---$/,/^---$/p' "$file" | grep "^applyTo:" | sed 's/applyTo: *"//' | sed 's/"$//'
}

extract_rule_body() {
    awk '/^---$/ && s<2 {s++; next} s>=2' "$1"
}

# why: claude and codex write the same AGENTS.md block; one copy keeps them from drifting.
# invariant: result goes in INSTRUCTIONS_CONTEXT; rules link under the fixed .claude/instructions so the
# committed AGENTS.md block does not change with whichever installer ran last.
build_instructions_context() {
    local folder=".claude" instructions="" references="" rule rule_file applyto
    reset_dir "$LOCAL/$folder/instructions"
    while read -r rule; do
        rule_file="$SOURCE/instructions/$rule"
        applyto=$(extract_applyto "$rule_file")
        ln -s "$rule_file" "$LOCAL/$folder/instructions/$rule"
        if [[ "$applyto" == "**/*" ]]; then
            instructions+=$'\n'"$(extract_rule_body "$rule_file")"
        else
            references+=$'\n'"- [$(basename "$rule_file" .md)]($folder/instructions/$rule) — applies to: \`$applyto\`"
        fi
    done < <(jq -r --arg local "$LOCAL" '.projects[$local].instructions // {} | to_entries[] | select(.value == true) | .key' "$CLAUDE_CONFIG_DIR/aipp-settings.json")

    if [ -d "$LOCAL/agents/instructions" ]; then
        while IFS= read -r rule_file; do
            rule=$(basename "$rule_file")
            applyto=$(extract_applyto "$rule_file")
            if [[ "$applyto" == "**/*" ]]; then
                instructions+=$'\n'"$(extract_rule_body "$rule_file")"
            else
                ln -sf "$rule_file" "$LOCAL/$folder/instructions/$rule"
                references+=$'\n'"- [$(basename "$rule_file" .md)]($folder/instructions/$rule) — applies to: \`$applyto\`"
            fi
        done < <(find "$LOCAL/agents/instructions" -maxdepth 1 -name "*.md" -type f)
    fi

    if [[ -n "$references" ]]; then
        instructions+=$'\n\n## Context-Specific Rules\n\nThe following rules apply to specific file types:'"$references"
    fi
    # shellcheck disable=SC2034  # why: read by the sourcing installer
    INSTRUCTIONS_CONTEXT="$instructions"
}

# why: project-local items (agents/<kind>) sit beside toolkit links; a name clash must stop the install.
# usage: link_local_items <src dir> <dest dir> <kind> [extra find filters]
link_local_items() {
    local src="$1" dest="$2" kind="$3" item link name
    shift 3
    [ -d "$src" ] || return 0
    mkdir -p "$dest"
    while IFS= read -r link; do
        [[ "$(readlink "$link")" == "$src/"* ]] && rm "$link"
    done < <(find "$dest" -maxdepth 1 -type l)
    while IFS= read -r item; do
        name=$(basename "$item")
        if [ -e "$dest/$name" ]; then
            echo "ERROR: local $kind '$name' collides with an existing $kind in $dest" >&2
            return 1
        fi
        ln -s "$item" "$dest/$name"
    done < <(find "$src" -maxdepth 1 -mindepth 1 "$@")
}

reset_dir() {
    local dir="$1"
    # why: a previous install may have left a symlink here; rm -rf on the link keeps its target intact.
    if [ -L "$dir" ] || [ -d "$dir" ]; then
        rm -rf "$dir"
    fi
    mkdir -p "$dir"
}

link_skills() {
    local dest="$1"
    mkdir -p "$dest"
    # why: only drop links into this toolkit; skills the project linked from elsewhere stay.
    find "$dest" -maxdepth 1 -type l | while read -r link; do
        target=$(readlink "$link")
        if [[ "$target" == "$SOURCE/skills/"* ]]; then
            rm "$link"
        fi
    done
    ln -s "$SOURCE/skills/index.yaml" "$dest/index.yaml"
    find "$SOURCE/skills" -name "SKILL.md" -type f | while read -r skill_file; do
        skill_dir=$(dirname "$skill_file")
        # invariant: name = path under skills/ with "/" as ":", the key aipp-settings and ignores.sh use.
        skill_rel="${skill_dir#"$SOURCE"/skills/}"
        target_link="$dest/${skill_rel//\//:}"
        # why: replaces whatever sits there, e.g. a skill downloaded through MCP.
        if [ -L "$target_link" ] || [ -e "$target_link" ]; then
            rm -rf "$target_link"
        fi
        ln -s "$skill_dir" "$target_link"
    done
}

write_agents_pointer() {
    cat > "$1" << 'EOF_POINTER'
# Instructions

Always Read and follow [`AGENTS.md`](AGENTS.md). This repository keeps a single
canonical agent instruction file for Claude Code, OpenCode, Codex, Cursor,
Gemini CLI, and other AGENTS-aware harnesses.

Do not duplicate project rules here. Update `AGENTS.md` instead.
EOF_POINTER
}
