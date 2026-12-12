#!/usr/bin/env bash
# Run a command inside a throwaway git worktree of a GitHub pull request.
# usage: test_pr.sh <pr-number> '<command>'   (run from the repo root)
# prints: "<pr> PASS|FAIL" and keeps the command log at $TMPDIR/dep-pr-<pr>.log
set -u
pr=${1:?pr number}; cmd=${2:?command}
tmp=${TMPDIR:-/tmp}; wt="$tmp/dep-pr-$pr"; log="$tmp/dep-pr-$pr.log"
branch="dep-triage-$pr"

# why: a killed earlier run leaves the branch checked out in $wt, and git refuses to fetch into it.
git worktree remove --force "$wt" 2>/dev/null
trap 'git worktree remove --force "$wt" 2>/dev/null; git branch -q -D "$branch" 2>/dev/null' EXIT
git fetch -q -f origin "pull/$pr/head:$branch" || { echo "$pr FETCH_FAIL"; exit 2; }
git worktree add -q "$wt" "$branch" || { echo "$pr WORKTREE_FAIL"; exit 2; }

# why: subshell keeps the cd inside the worktree; bash -c lets cmd use && and pipes.
if (cd "$wt" && bash -c "$cmd") >"$log" 2>&1; then rc=0; echo "$pr PASS"; else rc=1; echo "$pr FAIL (log: $log)"; fi
exit $rc
