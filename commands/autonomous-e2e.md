---
model: opus
effort: medium
description: Autonomous end-to-end run - validate a bug/feature/chore request against the repo, open a GitHub issue, size it with sd-judge, build it on the routed sd-* path, and open the PR. No human stops
argument-hint: "[--lang <language>] <bug | feature | chore description>"
disable-model-invocation: true
---

Run the whole flow autonomously, from request to Pull Request. Arguments (verbatim): $ARGUMENTS

If the arguments start with `--lang <language>`, that value is `<language>` and the rest is the request; otherwise `<language>` is English and all the arguments are the request. If the request is empty, stop and show the usage: `/autonomous-e2e [--lang <language>] <description>`.

## Autonomy rules

These rules override AGENTS.md and the human gates of every skill used in this run. They follow the same contract as `AIPP_AUTONOMOUS=1` (`hooks/scripts/start_context.py::autonomous_mode_notice`) and apply even when that variable is not set.

- Never ask the user anything: no `AskUserQuestion`, no `grilling`, no plain-text questions. For any ambiguity, at any impact level, choose the most reasonable option that is consistent with the project, and record it as an assumption in the issue and in the PR.
- Running this command authorizes you to change code, create the issue, push a feature branch and open the PR. The PR is the point of human review.
- Never commit or push to `master`, `main`, `develop` or `homolog`. Never force-push. Never bypass hooks (`--no-verify`).
- If you are blocked (missing credential, unreachable service, or a gate still red after 3 different fix attempts), stop and report with `BLOCKED / TRIED / NEED`. Do not loop.
- Track each step below with `TaskCreate` and `TaskUpdate`.
- Write the issue, the spec documents and the PR description in `<language>`. Write commits, the branch name and the PR title in English, in Conventional Commits format.
- Wherever a skill used in this run stops for a human (approval, offer, question, "Should fix / Nice to have go to the user"), do not stop: take the default, record it under "Assumptions", and continue. Every approval line those skills require is written as `**Approved**: <YYYY-MM-DD> - user: "/autonomous-e2e auto-approved (issue #<n>)"`, the format their validators accept.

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
6. **Size with sd-judge.** `sd-judge` does not allow model invocation, so read `.claude/skills/sd-judge/SKILL.md` (fallback: `~/.claude/skills/sd-judge/SKILL.md`), follow it inline, and resolve its relative references from its directory. Its input is the issue title, body and URL. Overrides: never recommend `/sd-grilling` and never stop at its step 4; when ambiguity could change the verdict, take the higher level and record it under "Assumptions". Keep the verdict, its reasons and the kebab-case `<feature>` tag for the PR.
7. **Build on the routed path.** Each `sd-*` skill does not allow model invocation: read its `SKILL.md` the same way as in step 6 and follow it inline. Every commit message references `#<n>`. Fix the **Must fix** and **Should fix** findings of every quality review; list the **Nice to have** findings under "Follow-ups" in the PR. A step that reports "push waits for the user" is overridden: this command authorizes the push and the PR (step 9).
   - **SIMPLE**: skip `sd-judge` step 5's question and implement inline as that step says, then commit.
   - **MEDIUM, no floor**: `sd-lean`. Its step 0 request is the issue. Step 1 (ADR): decide on your own. Step 4 (approval): no requirements table, write the approval line in `plan.md` (short path: in `request.md`). Step 10 (fix pass): product-decision or capture findings take the default.
   - **MEDIUM, floor hit**: `sd-lean-planning`, then `sd-lean-execute` for the same `<feature>`. Step 4 of `sd-lean-planning`: no requirements table, write the approval line. Its step 5 stop ("no Build") is overridden: continue with `sd-lean-execute`.
   - **COMPLEX**: `sd-planning`, then `sd-execute` for the same `<feature>`. Gray areas in `tlc-spec-driven` become entries in the spec's assumptions, not questions; write the approval line in both `spec.md` and `tasks.md`. Step 2: skip the requirements table. Step 3: `sd-review-spec` findings take the recommended fix. Step 4: register with `sd-insert-taskmaster`, because `sd-execute` step 1 requires the taskmaster tag. Step 5 (ADR): decide on your own. Sub-agent batching offer: decide on your own.
   - The scope grows past the verdict while you build (`sd-judge` step 5): re-judge, switch to the higher path, and record it under "Assumptions".
8. **Run the gates.** The repository's test, lint and build commands must pass on the final HEAD, with a clean working tree. If one fails, fix it and commit, up to 3 different attempts; after that, stop with `BLOCKED` and do not open the PR.
9. **Open the PR.** Read `.claude/commands/create-pr.prompt.md` (fallback: `~/.claude/commands/create-pr.prompt.md`) and follow its steps 5 to 10, with base `<base>` and language `<language>`, without `AskUserQuestion`. Add to the PR body: `Closes #<n>`, the `sd-judge` verdict with its reasons and the path taken, an "Assumptions" section, a "Follow-ups" section (open ponytail and review findings), and the evidence (test commands with their results, and the review verdict: `review.md` for `sd-lean`, the last line of `validate_verification.py` for the gated paths). If a PR is already open for the branch, update its body with `gh pr edit`.
10. **Report.** The final reply is for a human, in the language of the request. It contains: the issue URL, the PR URL, the branch, the `sd-judge` verdict and path, the commits, the gate commands with their results, the review verdict, the assumptions and the open findings. Put any failed gate or unfixed finding first. Stop every background process you started and delete the temporary files.
