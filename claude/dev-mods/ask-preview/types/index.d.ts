export type AskOption = { label: string; explanation: string };

export type AskQuestion = {
  header: string;
  question: string;
  isMulti: boolean;
  options: AskOption[];
  /** Indexes of the options picked so far. */
  chosen: number[];
  /** The answer typed by the person, empty when none. */
  free: string;
  /** The row holding the focus. */
  focused: number;
};

export type AskState = {
  questions: AskQuestion[];
  /** The tab shown: a question's index, or their count for the submit tab. */
  tab: number;
  /** The row holding the focus on the submit tab. */
  submitFocused: number;
};

declare module "claude-code" {
  interface PluginState {
    "ask-preview": { ask: Shaped<AskState> };
  }
}
