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
        ln -s "$skill_dir" "$dest/$(basename "$skill_dir")"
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
