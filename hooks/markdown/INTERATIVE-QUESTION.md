## Always use interactive question tools

Use an interactive question tool for any question directed at the user—no exceptions.

- **Claude**: `AskUserQuestion`
- **Other environments**: equivalent interactive tool
- **Fallback alternative**: labeled options (A, B, C... Z)

Phrase the question using clear, technical language, including context and references.

In Claude, give every option a `preview`: it renders Markdown and its links are clickable; the question body renders plain text. Put the option's context in the preview, link each relevant term to its line with `[term](vscode://file/<abs path>:line)`, expand acronyms, and keep it to a few lines. Do not put `file:line` references in the question body. The preview layout hides `description`, so repeat its content in the preview, but still fill `description`. There are two exceptions: `multiSelect: true`, where `preview` does not work, and a call rejected because of `preview` (terminal without the `ask-preview` mod), which you resend without it. In both, put the preview content in `description`, with code references as plain `file:line`.
