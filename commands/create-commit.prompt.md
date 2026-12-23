---
effort: low
disable-model-invocation: true
---

Read the changes and write a commit message for them in the _Conventional Commits_ format. The type is one of: feat, fix, docs, style, refactor, perf, test, chore. No emojis.

If the changes introduce a breaking change (API removed/renamed, behavior change that breaks existing callers, incompatible config/schema change), signal it in combined mode: add `!` right after the type/scope and before the `:`, AND add a `BREAKING CHANGE: <description>` footer explaining what broke and how to migrate. Example:

```
feat(api)!: remove endpoint /v1/users

BREAKING CHANGE: /v1/users removed, use /v2/users instead
```

If the changes do not warrant a commit, respond with "No commit needed." and stop.

Check the current branch with `git branch --show-current`.

- Not one of `master`, `main`, `develop`, `homolog`, and not empty: run `git commit` with the generated message.
- On one of those protected branches, or empty output (detached HEAD): use `AskUserQuestion` (in Portuguese) to ask whether to create a new branch for this commit. Show the proposed branch name in the question.
  - Yes: run `git switch -c <prefix>/<description>`, then `git commit` with the generated message. `<prefix>` comes from the commit type: `feat` → `feature`, every other type keeps its name (`fix`, `chore`, `docs`, `refactor`, `perf`, `test`, `style`). `<description>` is a short kebab-case summary of the change (lowercase, ASCII, max ~5 words), e.g. `feature/add-user-export`.
  - No: do not commit; display the message on the screen so the user can copy it.

Your final response must contain the complete commit message verbatim in a code block, alongside any other fields your final response requires.
