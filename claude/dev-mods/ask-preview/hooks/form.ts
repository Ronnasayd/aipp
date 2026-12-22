import type { AskQuestion, AskState } from "../types";

export type Outcome = "submit" | "cancel";
export type Step = { form: AskState; outcome?: Outcome; tookDraft?: boolean };

const SUBMIT_ROWS = 2;

/** The question on screen, or undefined on the submit tab. */
export const currentQuestion = (form: AskState): AskQuestion | undefined =>
  form.questions[form.tab];

/** The row holding the focus on the tab shown. */
export const focusedRow = (form: AskState): number =>
  currentQuestion(form)?.focused ?? form.submitFocused;

/** Whether the focus is on the row that takes a typed answer. */
export function isOnFreeRow(form: AskState): boolean {
  const question = currentQuestion(form);
  return question !== undefined && question.focused === question.options.length;
}

/** Whether a question has an answer, picked or typed. */
export const isAnswered = ({ chosen, free }: AskQuestion): boolean =>
  chosen.length > 0 || free !== "";

// why: the native dialog joins the answers of a multi-select with ", ".
export const answerOf = ({ options, chosen, free }: AskQuestion): string =>
  [...chosen.map((index) => options[index]!.label), free]
    .filter(Boolean)
    .join(", ");

/**
 * Collects the answers as the tool returns them.
 * @param form - The form being submitted.
 * @returns Each answered question's text and answer; the others are left out.
 */
export const answersOf = (form: AskState): Record<string, string> =>
  Object.fromEntries(
    form.questions
      .filter(isAnswered)
      .map((question) => [question.question, answerOf(question)])
  );

// invariant: a question's rows are its options, the typed answer and, when
// several picks are allowed, the row that moves on.
const rowCount = (form: AskState): number => {
  const question = currentQuestion(form);
  if (!question) return SUBMIT_ROWS;
  return question.options.length + (question.isMulti ? 2 : 1);
};

function edit(form: AskState, change: Partial<AskQuestion>): AskState {
  const questions = form.questions.map((question, index) =>
    index === form.tab ? { ...question, ...change } : question
  );
  return { ...form, questions };
}

/** Puts the focus on a row; past either end it wraps to the other one. */
export function focusRow(form: AskState, row: number): AskState {
  const count = rowCount(form);
  const target = (row + count) % count;
  return currentQuestion(form)
    ? edit(form, { focused: target })
    : { ...form, submitFocused: target };
}

/** Moves to another tab; a lone question has no submit tab. */
export function goToTab(form: AskState, tab: number): AskState {
  const last = form.questions.length > 1 ? form.questions.length : 0;
  return { ...form, tab: Math.max(0, Math.min(tab, last)) };
}

/** What follows an answer: the next tab, or the end of a lone question. */
const moveOn = (form: AskState): Step =>
  form.questions.length > 1
    ? { form: goToTab(form, form.tab + 1) }
    : { form, outcome: "submit" };

/**
 * Presses a row, as Enter, a digit or a click does.
 * @param before - The form as it stands.
 * @param row - The row pressed.
 * @param draft - The text in the prompt box, taken by the typed-answer row.
 * @returns The form after it, and how the dialog ends if it does.
 */
export function pressRow(before: AskState, row: number, draft = ""): Step {
  const form = focusRow(before, row);
  const question = currentQuestion(form);
  if (!question) return { form, outcome: row === 0 ? "submit" : "cancel" };

  const { options, chosen, isMulti, free } = question;
  if (row < options.length) {
    if (!isMulti) return moveOn(edit(form, { chosen: [row], free: "" }));
    const toggled = chosen.includes(row)
      ? chosen.filter((index) => index !== row)
      : [...chosen, row].sort((a, b) => a - b);
    return { form: edit(form, { chosen: toggled }) };
  }
  if (row === options.length) {
    const typed = draft.trim();
    if (typed === "") {
      if (free === "") return { form };
      return isMulti ? { form: edit(form, { free: "" }) } : moveOn(form);
    }
    if (isMulti) {
      const answered = edit(form, { free: typed, focused: row + 1 });
      return { form: answered, tookDraft: true };
    }
    const answered = edit(form, { chosen: [], free: typed });
    return { ...moveOn(answered), tookDraft: true };
  }
  if (form.questions.length === 1 && !isAnswered(question)) return { form };
  return moveOn(form);
}
