## Always use interactive question tools

Use an interactive question tool for any question directed at the user—no exceptions.

- **Claude**: `AskUserQuestion`
- **Other environments**: equivalent interactive tool
- **Fallback alternative**: labeled options (A, B, C... Z)

Phrase the question using clear, technical language, including context and references.

When an option cites a file, acronym or domain term, explain it in the option's `preview` (Claude, single-select only): link each relevant term to its line with `[term](vscode://file/<abs path>:line)`, expand acronyms, and keep it to a few lines. The preview layout hides `description`, so repeat its content in the preview, but still fill `description`. With `multiSelect: true`, use plain `file:line` in `description`.
