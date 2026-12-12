---
rules:
  - id: validate-checks
    require: ["command(validate_checks.py)"]
    step: "Validate feature — checks.md exists, validate_checks.py --execute exits 0"
  - id: implement
    require: ["skill(tlc-implement)"]
    step: "Read lean skill — invoke /tlc-implement"
  - id: proofs
    require: ["command(check_proofs.py)"]
    step: "Verify — check_proofs.py, then Verifier + screens sub-agent"
  - id: gate
    require: ["command(validate_verification.py)"]
    step: "Gate — validate_verification.py exits 0"
  - id: quality
    require: ["skill(ponytail-review)"]
    skippable: true
    step: "Quality review — ponytail-review once, scoped to run commits"
  - id: docs
    require: ["skill(generate-docs)"]
    skippable: true
    step: "Sync docs — generate-docs update mode (skip if nothing doc-worthy)"
  - id: ui-gate
    step: "UI regression gate — Playwright on screens the feature did not set out to change"
  - id: memory
    step: "Save permanent memory — ai-memory-durable-pages, only what the next session cannot rediscover"
---

Checklist for `sd-lean-execute` skill, sequential:

1. **Validate feature** — `checks.md` exists, `validate_checks.py --execute` exits 0. Red → stop.
2. **Read lean skill** — invoke `/tlc-implement`; read `build.md` + `verify.md`, `verify-screens.md` with captures, `memory.md` on resume.
3. **Build** — as documented, up to before `check_proofs.py`. Slice changing schema, persisted data, public API, protocol or config → also `caveman:migration`; skip silently if not installed.
4. **Quality review** — `ponytail-review` once, scoped to run commits. **Must fix** → fix + commit now. **Should fix** / **Nice to have** → user decides. Skip silently if not installed.
5. **Sync docs** — `generate-docs` update mode, committed. Skip if no doc-worthy change.
6. **UI regression gate** — Playwright on screens the feature did not set out to change. Skip for non-UI.
7. **Verify** — `check_proofs.py`, then Verifier + screens sub-agent, unchanged.
8. **Fix findings** — fix in one pass, appended check for a missing obligation, commit, `check_proofs.py`.
9. **Gate** — `validate_verification.py` exits 0.
10. **Summary** — open with the gate's last line; review verdict + open findings; docs outcome. Push/deploy wait for the user.
11. **Save permanent memory** — only what the next session cannot rediscover. Persist via `ai-memory-durable-pages`.

Invariant: nothing outside `.specs/` uncommitted, and no commit, after the last `check_proofs.py`.
