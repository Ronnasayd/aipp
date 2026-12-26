// why: Claude Code 2.1.355 dropped `preview` from the tool's types, yet a hook
// still receives it, ahead of the validation that refuses the call.
export type SentOption = {
  label: string;
  description: string;
  preview?: string;
};

type SentQuestion = {
  header: string;
  question: string;
  multiSelect?: boolean;
  options: readonly SentOption[];
};

const MAX_HEADER_CHARS = 12;
const MAX_LABEL_WORDS = 5;
// why: a closed list of extensions keeps `db.internal:5432` from passing for a file.
const CODE_REF =
  /(?<![\w@./-])[\w@./-]*\.(?:[cm]?[jt]sx?|py|md|json|ya?ml|toml|sh|go|java|kt|rb|php|rs|c|h|cpp|cs|s?css|html|vue|svelte|sql|swift|prisma|tf):\d+/gi;

function problemsOf(asked: SentQuestion): string[] {
  const { header, question, multiSelect, options } = asked;
  const problems: string[] = [];
  const headerChars = [...header].length;
  if (headerChars > MAX_HEADER_CHARS) {
    problems.push(
      `header "${header}" has ${headerChars} characters (max ${MAX_HEADER_CHARS})`
    );
  }
  for (const { label, preview } of options) {
    const words = label.trim().split(/\s+/).length;
    if (words > MAX_LABEL_WORDS) {
      problems.push(
        `label "${label}" has ${words} words (max ${MAX_LABEL_WORDS})`
      );
    }
    if (!multiSelect && !preview?.trim()) {
      problems.push(`option "${label}" has no preview`);
    }
  }
  const refs = question.match(CODE_REF);
  if (refs) {
    problems.push(
      `the question body cites ${refs.join(", ")}; link it in a preview instead`
    );
  }
  return problems;
}

/**
 * Checks the questions against the format rules of AGENTS.md.
 * @param questions - The questions as Claude sent them.
 * @returns What to fix, for Claude to read, or undefined when all is well.
 */
export function refusalOf(
  questions: readonly SentQuestion[]
): string | undefined {
  const lines = questions.flatMap((asked, index) =>
    problemsOf(asked).map((problem) => `- Question ${index + 1}: ${problem}.`)
  );
  if (lines.length === 0) return undefined;
  return [
    "AskUserQuestion format refused; the user has not seen it.",
    ...lines,
    "Fix every item and ask again."
  ].join("\n");
}
