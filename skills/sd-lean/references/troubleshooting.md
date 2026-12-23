# Troubleshooting

| Symptom                                                | Cause                                                                           | Fix                                                                                                |
| ------------------------------------------------------ | ------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Feature has `checks.md` / `proofs.md`                  | Planned with `/sd-lean-planning` (tlc-plan + tlc-implement), not tlc-spec-lean  | Continue with `/sd-lean-execute`; do not mix flows                                                 |
| `validate_plan.py` red after a `/sd-review-spec` fix   | Fix broke the plan template                                                     | Run it again, apply its messages, before round 2                                                   |
| Reviewer did not see the docs or `ponytail-review` fix | Commit landed after `**Review:** sent at <hash>`                                | Keep steps 6-8 before step 9; if already sent, say so in the report, do not send a second review   |
| `check_commit.py` lists untracked files                | Browser/test tool output (snapshots, traces, reports)                           | Delete or ignore the way the repo does; never commit it                                            |
| Repo test/build/lint red before any change             | Repo already red                                                                | Not yours to fix: tell the user, say so in the report                                              |
| Migration slice with no rollback path in its commit    | `caveman:migration` not applied (not installed, or door missing from `Landing`) | Append the door to `Landing`, add the rollback; if the skill is missing, also say so in the report |
| New session, unsure where the feature stopped          | Chat lost; files hold the run                                                   | SKILL.md step 0 (upstream resume table plus its exceptions), against `git log`                     |
