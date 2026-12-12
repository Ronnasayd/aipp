---
name: dependabot-triage
description: Triage and land open Dependabot (or Renovate) pull requests without breaking the app, for any language or package manager - inventory the PRs, prove CI actually tests each manifest directory, test every bump in an isolated worktree against a baseline, review major bumps, land them one by one or as one consolidated PR, then add the CI coverage, grouped dependabot.yml and required checks that keep it safe. Use when user says 'check the dependabot PRs', 'review dependabot pull requests', 'merge dependency updates safely', 'are these dependabot PRs safe', 'clean up dependabot PRs', or 'how do I handle dependabot without breaking the app'.
argument-hint: "[repo] (optional): GitHub owner/name; defaults to the current repo."
---

# Dependabot Triage

Goal: every bump proven by a test that installs that manifest, landed with the fewest rebases. Green check ≠ tested.

Merge, close, push, branch protection, repo settings = outward-facing → need user authorization (a "proceed with everything" counts). Never discard user WIP: stash only named paths, pop at end.

## Steps

1. **Inventory.** List PRs, files, checks, mergeable:

   ```bash
   gh pr list --author "app/dependabot" --limit 100 --json number,title,mergeable,files,statusCheckRollup \
     --jq '.[] | "\(.number) \(.mergeable) [\([.files[].path]|join(" "))] \([.statusCheckRollup[]?|"\(.name)=\(.conclusion)"]|join(","))"'
   ```

   Note: `.github/dependabot.yml` present? (absent = security updates only, ungrouped). Same package in 2 PRs with different dirs = separate manifests, not duplicates.

2. **Map CI coverage.** Read every workflow. Per manifest dir touched by a PR: does some job install that dir's lockfile and run tests or a smoke? No → that PR's green check proves nothing. PR with no/`SKIPPED` checks → opened before current workflow; needs `@dependabot rebase` or local test.

3. **Baseline.** Run the project's test command on a clean default-branch worktree, same place you test PRs. Record failures: these are pre-existing (env, path, flaky), not bump failures.

   ```bash
   git fetch -q origin && git worktree add --detach /tmp/dep-base origin/<default>
   ```

4. **Test each PR isolated.** `scripts/test_pr.sh <pr> '<cmd>'` runs `<cmd>` in a throwaway worktree of the PR. `<cmd>` = frozen install + tests (or import/start smoke if dir has no tests) for the dir the PR touches. Install commands: `references/ecosystems.md`. Never `--frozen` skipped: test the lockfile as committed.

   ```bash
   scripts/test_pr.sh 64 'cd src && uv sync --frozen && uv run python -c "import app"'
   ```

5. **Explain every failure before judging.** Compare with baseline. Extra failure → (a) stale branch: apply the same bump on current default branch (`references/ecosystems.md` single-package upgrade) and retest; (b) flaky: rerun that test 3×. Only a failure reproduced on current base with the bump = real break.

6. **Risk review.** Major bumps, frameworks, crypto/auth, anything the app runs at runtime: read changelog/release notes for removed APIs; grep repo for them. Diff lockfile for transitive bumps the PR title hides; exercise them for real (one real call, not mock).

7. **Land.**
   - ≤3 PRs or different lockfiles: merge one at a time, patch first, major last. After each merge, comment `@dependabot rebase` on PRs now conflicting; wait for CI.
   - Many PRs on same lockfile: one branch applying all bumps (step 5 upgrade cmds), full local test, PR body `Closes #a, #b, ...`, CI green → squash merge. Dependabot closes superseded PRs; close leftovers with comment `Applied in #N`.
   - Real break: leave PR open, comment the failing test and cause, or `@dependabot ignore this major version`.

8. **Prevent.** In the landing PR or a follow-up:
   - CI job per uncovered manifest dir: frozen install + tests/smoke.
   - `.github/dependabot.yml`: one entry per ecosystem, `directories:` list all manifest dirs, `groups` with `update-types: [minor, patch]` (majors stay separate PRs), `schedule.interval: weekly`.
   - Branch protection: required checks = test jobs (names exactly as in workflow); enable `allow_auto_merge`. Then patches: `gh pr merge <N> --auto --squash`. Read existing protection/rulesets first (`gh api .../protection`, `.../rulesets`); never drop existing reviews, restrictions or `enforce_admins`.
     - Branch already protected: only add contexts (404 = status checks off → GET protection, PUT it back unchanged except `required_status_checks`).
     ```bash
     gh api -X POST repos/OWNER/REPO/branches/BRANCH/protection/required_status_checks/contexts -f 'contexts[]=test-job'
     ```
     - Unprotected branch only: full PUT.
     ```bash
     gh api -X PUT repos/OWNER/REPO/branches/BRANCH/protection --input - <<'EOF'
     {"required_status_checks":{"strict":false,"contexts":["test-job"]},"enforce_admins":false,"required_pull_request_reviews":null,"restrictions":null}
     EOF
     ```
     Then: `gh api -X PATCH repos/OWNER/REPO -F allow_auto_merge=true`.

## Report

Table: PR · package old→new · dir · result (PASS / baseline-only fail / real break) · action. Then: what CI now covers, what stays untested (e.g. smoke = import only), pre-existing failures not investigated. Cleanup: `git worktree remove --force /tmp/dep-base`.
