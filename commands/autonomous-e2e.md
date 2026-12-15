---
model: opus
effort: medium
description: Autonomous end-to-end run - validate a bug/feature/chore request against the repo, open a GitHub issue, build it with sd-lean, and open the PR. No human stops
argument-hint: "<bug | feature | chore description>"
disable-model-invocation: true
---

Run the whole flow autonomously, from request to Pull Request. The request (verbatim): $ARGUMENTS

If the request is empty, stop and show the usage: `/autonomous-e2e <description>`.

## Autonomy rules

These rules override AGENTS.md and the human gates of every skill used in this run. They follow the same contract as `AIPP_AUTONOMOUS=1` (`hooks/scripts/start_context.py::autonomous_mode_notice`) and apply even when that variable is not set.

- Never ask the user anything: no `AskUserQuestion`, no `grilling`, no plain-text questions. For any ambiguity, at any impact level, choose the most reasonable option that is consistent with the project, and record it as an assumption in the issue and in the PR.
- Running this command authorizes you to change code, create the issue, push a feature branch and open the PR. The PR is the point of human review.
- Never commit or push to `master`, `main`, `develop` or `homolog`. Never force-push. Never bypass hooks (`--no-verify`).
- If you are blocked (missing credential, unreachable service, or a gate still red after 3 different fix attempts), stop and report with `BLOCKED / TRIED / NEED`. Do not loop.
- Track each step below with `TaskCreate` and `TaskUpdate`.
- Write the issue, the plan and the PR description in the language of the request. Write commits, the branch name and the PR title in English, in Conventional Commits format.

## Steps

1. **Preflight.** Check that `gh auth status` succeeds. Get the repository and its default branch (`<base>`) with `gh repo view --json nameWithOwner,defaultBranchRef`. Check that `git status --porcelain` is empty; if it is not, stop with `BLOCKED` and never stash or discard the user's work. Run `git fetch origin <base>`.
2. **Validate the request in the repo.** Use the `explorer-specialist` sub-agent (fallback: rag-rat `semantic_search`, `symbol_lookup`, `impact_surface`, then grep). Give it the request verbatim and ask it to return: the type (`bug`, `feature`, `refactor`, `chore` or `docs`), the affected files as `path:line`, the current behavior with evidence, the related tests, the entry points, the project conventions and the risks. Then:
   - Bug: reproduce it with a failing test or a command output. If you cannot reproduce it, continue only when the code shows the defect; otherwise stop, report the evidence, and do not create an issue.
   - Feature: if it is already implemented, stop, report the `path:line` references, and do not create an issue.
   - If the request contradicts what the code shows, follow the code (the code is the truth) and record the difference.
3. **Check for duplicates.** Run `gh issue list --state open --search "<key terms>" --json number,title,url`. If an open issue already covers the same scope, reuse it: add a comment with the new findings (`gh issue comment`) and skip step 4.
4. **Create the issue.** Write the body to a temporary file, then run `rtk proxy gh issue create --title "<title>" --body-file <file> [--label <label>]`. Use only labels that exist in `gh label list` (for example `bug` or `enhancement`). The body has these sections:
   - Context: the request verbatim, as a quote.
   - Evidence: `path:line` references, and the reproduction output for a bug.
   - Current vs. expected behavior (bug), or Goal (feature).
   - Acceptance criteria: in EARS notation, with concrete values, each one testable.
   - Out of scope.
   - Assumptions (made in autonomous mode).

   Delete the temporary file. Keep the issue number `<n>` and its URL.

5. **Create the branch.** Run `git switch -c <prefix>/<n>-<kebab-summary> origin/<base>` as a separate command, because `protect_branches.py` reads the current branch before a chained command runs. The prefix is `feature` for `feat`; every other type keeps its name (`fix`, `chore`, `docs`, `refactor`).
6. **Build with sd-lean.** `sd-lean` does not allow model invocation, so read `.claude/skills/sd-lean/SKILL.md` (fallback: `~/.claude/skills/sd-lean/SKILL.md`), follow it inline, and resolve its relative references from its directory. The request for its step 0 (`request.md`) is the issue title, body and URL. Apply these overrides:
   - Step 1 (ADR): decide on your own; do not offer it to the user.
   - Step 4 (approval): do not stop and do not offer the requirements table. Write `**Approved**: <YYYY-MM-DD> - auto-approved, autonomous mode (issue #<n>)`. On the short path, write the same line in `request.md`.
   - Step 6 (quality): fix the Must fix and Should fix findings. List the Nice to have findings under "Follow-ups" in the PR.
   - Step 10 (fix pass): for product-decision or capture findings, choose the default and record it under "Assumptions" in the PR.
   - Step 11 (report): this command authorizes the push and the PR (step 8 below).
   - Every commit message references `#<n>`.
7. **Run the gates.** The repository's test, lint and build commands must pass on the final HEAD, with a clean working tree. If one fails, fix it and commit, up to 3 different attempts; after that, stop with `BLOCKED` and do not open the PR.
8. **Open the PR.** Read `.claude/commands/create-pr.prompt.md` (fallback: `~/.claude/commands/create-pr.prompt.md`) and follow its steps 5 to 10, with base `<base>` and the language of the request, without `AskUserQuestion`. Add to the PR body: `Closes #<n>`, an "Assumptions" section, a "Follow-ups" section (open ponytail and review findings), and the evidence (test commands with their results, and the verdict from `review.md`). If a PR is already open for the branch, update its body with `gh pr edit`.
9. **Report.** The final reply is for a human, in the language of the request. It contains: the issue URL, the PR URL, the branch, the commits, the gate commands with their results, the review verdict, the assumptions and the open findings. Put any failed gate or unfixed finding first. Stop every background process you started and delete the temporary files.
