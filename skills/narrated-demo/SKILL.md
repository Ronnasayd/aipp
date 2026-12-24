---
name: narrated-demo
description: "Record a narrated tutorial video of a feature or fix just made in a web app: reads the diff, writes a step-by-step script, generates natural speech locally (Kokoro, pt-BR by default), drives the browser with Playwright and outputs an mp4 with voice, step titles and captions. No Docker, no paid API. Use when user says 'gravar vídeo narrado', 'vídeo tutorial dessa feature', 'vídeo explicando a correção', 'demo com narração', 'narrated demo', 'tutorial video with voiceover', or 'walkthrough video of this feature'. Do NOT use for a silent recording of a real desktop with telemetry (demo), or for browser tests that need no video (playwright-skill)."
argument-hint: "[feature, fix, branch or existing demo name]"
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.0.0"
---

# Narrated demo

Output: `.demos/<name>/video.mp4` + `captions.srt`, from `.demos/<name>/demo.py`. Needs `uv`, `ffmpeg`, Chrome or Playwright Chromium.

`$ARGUMENTS` names existing `.demos/<name>/` → skip to step 4, re-record as is.

1. Scope. Read diff (uncommitted, else branch vs base) or the feature named. Extract: what user can do now, where, visible result. No user-visible change → say so, stop.
2. App. Find URL and start command in project docs; start it if down, stop it at end. Test account from docs or seed only, never guess. Credentials via `os.environ`, never literal in `demo.py`. Never record against production.
3. Write `.demos/<name>/demo.py` (kebab-case name of the flow). Copy the shape of `${CLAUDE_SKILL_DIR}/assets/example/demo.py`. Make sure git ignores that folder.
4. Record:

   ```bash
   uv run --script "${CLAUDE_SKILL_DIR}/scripts/narrated_demo.py" .demos/<name>/demo.py
   ```

   First run downloads ~350 MB of voice model. Speech is cached per line: only changed lines regenerate. Recording runs in real time.
   Fails → last `recording step` line names the step (none → `setup`), `failed.png` shows the page, previous video is kept. Fix `demo.py`, rerun. App itself is broken → report the bug, do not script around it.

5. Verify. Output lists the start second of each step. Extract one frame near the end of each step and look at it: right screen, result visible, no secret or personal data.

   ```bash
   ffmpeg -loglevel error -y -ss <second> -i .demos/<name>/video.mp4 -frames:v 1 /tmp/<name>-<n>.png
   ```

6. Report video path, length, steps. Say voice was not listened to: user checks pronunciation.

## demo.py

- `setup(page)`: off camera. Login, seed state, open the page where the story starts, wait until loaded.
- `STEPS`: list of `(title, narration, action)`. `action(page)` = sync Playwright, or `None` to only talk. Step lasts at least its narration; action starts 0.6 s after the voice.
- Optional: `VOICE` (`pf_dora` female, `pm_alex` / `pm_santa` male), `LANG` (`pt-br`), `SPEED` (1.0), `VIEWPORT` ((1600, 900)), `CONTEXT` (dict for `browser.new_context`: `storage_state`, `color_scheme`...). Other language → change `LANG` and `VOICE` together (`en-us` + `af_heart`).

Actions:

- `press_sequentially(text, delay=110)`, not `fill`: typing must be seen.
- End each action waiting for its visible result (`get_by_text(...).wait_for()`).
- Scroll: `locator.evaluate("e => e.scrollIntoView({behavior: 'smooth', block: 'center'})")`.
- `hover()` points the cursor at what the voice mentions.
- Only the first tab is recorded; no native dialogs.

## Narration

- Feature: what is new and where → how to use it → result. Fix: problem in one sentence → same flow, now working. Never claim to show the old behavior.
- 3 to 7 steps, 1 to 2 short sentences each, one idea per step. Say why and result, not "click the blue button".
- User's words, no code names, in the user's language with full accents.
- Voice misreads foreign words, acronyms, symbols. Write numbers in words; force a sound with `{caption|sound}`: `{checkout|tchecáut}`.
