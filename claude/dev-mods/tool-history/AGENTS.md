# tool-history

## Card spacing

- Cards in the pane (tool calls and agent messages) sit flush: the `list` Box
  in `hooks/register.tsx` uses `gap={0}`. No blank line between cards — the
  round border already separates them.
- Do not add `gap`, `marginY`, `marginTop` or `marginBottom` to the `list` Box
  or to individual cards. `tests/collapse.test.tsx` asserts `gap` is `0`.
- Why: when cards were grouped per agent, `gap={1}` only separated groups.
  After the groups were flattened (each card names its agent), the same
  `gap={1}` landed between every card and the pane got sparse.

## Border colors

- Yellow border = subagent, and only in the messages tab (agent message cards).
- Tool call cards (Bash, Read, etc.) never use yellow, even when a subagent
  made the call: `danger` on error, `subtle` when done, `claude` while running.
  `tests/subagent-border.test.tsx` asserts this.

## Agent tool calls in the messages tab

- Each `Agent` tool call also adds a `kind: "agent"` card to the messages tab
  (key `agent-call-<tool_use_id>`): `subagent_type`, `description` and the
  full `prompt`. Border follows the caller (yellow only if a subagent spawned
  it). `tests/agent-call-message.test.tsx` asserts this.

## All tab (🔀)

- Third tab mixes messages and tool calls in one list, sorted by each
  record's `at` (ms when it entered). Cards reuse the same renderers as the
  other tabs. `tests/all-tab.test.tsx` asserts the interleaved order.
- Text/thinking get `at` from their first streamed chunk, not step end:
  tools run mid-stream, so an end stamp sorts text after its own calls.

## Band redraw after each press

- Every band Button (`expand`, tabs, `collapse`, `to-end`) goes through
  `onBand`, which asks `$.ui.invalidate("ui.render")` 100ms after the press.
  `tests/band-redraw.test.tsx` asserts this.
- Why: router (alexei-led/claude-router) wraps AbovePrompt; two band renders
  settled out of order and the terminal kept stale handles
  (`ui.press: no Button of tool-history is held under handle …`). Nothing
  redraws the band mid-turn, so clicks died until the turn ended.

## Minimized during a question

- `AskUserQuestion` call starts with the pane up → pane collapses; reopens
  when the last pending question ends (answered, refused or interrupted).
  `tests/ask-minimize.test.tsx` asserts this.
- Any toggle meanwhile (button, command, `/clear`) cancels the reopen.
- Reopen is unasked: below the engine's width floor (110 columns once opened
  by the person, else 144) the pane stays collapsed with the expand button.
- Needs `tool-history` before `ask-preview` in `CLAUDE_CODE_PLUGIN_DIRS`:
  `ask-preview` answers without `next`, hiding the call from later mods.

## Errors tab (🚨)

- Fourth tab lists only tool calls whose result has `isError`; no messages.
  Empty text: "No failed tool calls." `tests/errors-tab.test.tsx` asserts it.
- In tests, `isError`/`text` sit at the top of the `tool.call` answer, not
  inside `result` (`{ result: {}, text, isError: true }`).

## Duration per call

- `durationMs` = `$.clock.now()` after `next(e)` minus before; shown in the
  card header as `40ms` / `2.3s`. Uses `$.clock`, not `Date.now()`, so tests
  drive it with `mock.clock`. `tests/duration.test.tsx` asserts it.
- `setupHooks` mocks the clock for every test (nothing else answers
  `clock.now`) and returns it; don't call `mock.clock` again in a test.

## Result size per call

- `sizeBytes` = UTF-8 byte length of the raw result text (before trimming),
  shown after the duration as `512B` / `2.0KB` / `3.0MB` (1024-based).
  Absent when the call returned no text. `tests/size.test.tsx` asserts it.
- Why: to measure what context-mode saves — the size the tool actually
  returned to the model.

## Diff tab (📝)

- Fifth tab shows `git diff` of the files this session edited (`Edit`,
  `Write`, `MultiEdit`, `NotebookEdit` calls that did not fail), kept in the
  `editedFiles` atom, not the 200-capped `calls` list.
- Plus the session directory's repo changes (`git diff HEAD --name-only`)
  and untracked unignored files (`git ls-files --others --exclude-standard`),
  so Bash edits show too. Deduped, capped at 50 files (`MAX_DIFF_FILES`).
- No diff text in the pane: each file is one row, a `↗ <path>` Button
  (key `vscode-<path>` with the full path) plus `git diff --numstat` counts:
  `+N` green, `−M` red, zero sides omitted. Untracked = `(novo)`, tracked
  but gone = `(removido)`, numstat `-` = `(binário)`. Files with no
  changes are hidden.
- The label is the path relative to the session repo root (absolute outside
  it), cut to parent dir + name (`…/dir/name`) when it has more than two
  segments. Same-named files in sibling dirs share a label.
- Untracked or out-of-repo files count against `/dev/null` (`--no-index`).
  An untracked file that no longer exists shows a red `<path> --- Removed`
  line with no Button (git has no old content).
- Why no diff text: difft output in the pane was slow and hit the ~100k-char
  `ui.render` limit; VS Code shows the diff better.
- The Button runs `openDiffInVscode`: writes `git show HEAD:<path>` to
  `/tmp/tool-history/HEAD<path with / as _>` and runs `code --diff <that>
  <file>`. Untracked = empty left side; deleted = empty right side.
- Git runs on every pane render while the tab is open (no cache).
  `tests/diff-tab.test.tsx` asserts it.

## Dock width

- The pane opens with `columns: 1000` (`DOCK_MAX_COLUMNS`): the engine clamps
  the dock to 45% of the terminal, so this asks for the widest dock allowed.
  A width the person dragged the dock to still wins.
  `tests/collapse.test.tsx` asserts it.
- Pane draw is capped at `PANE_CHARS_BUDGET` (80k) total chars: newest cards
  fill it, older ones collapse into "… N older items hidden". Message text is
  cut at `MESSAGE_CHARS_SHOWN` (20k). Engine truncates past 100k chars per
  draw. `tests/pane-budget.test.tsx` asserts it.
