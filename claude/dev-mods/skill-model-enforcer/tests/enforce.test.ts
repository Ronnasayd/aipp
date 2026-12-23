import { expect, test, type TestBody } from "claude-code/testing";

const SESSION_MODEL = "claude-opus-5-5";
const SESSION_EFFORT = "high";

type Harness = Parameters<TestBody>;

function engine($: Harness[0], on: Harness[1]) {
  const served: string[] = [];
  const efforts: unknown[] = [];
  const files: Record<string, string> = {};
  const asks: string[] = [];
  const dialog = { reply: "Yes" as string | undefined };
  // why: a typed /skill arrives with the engine's own override already on the step
  const applied: { model: string; effort: typeof SESSION_EFFORT | "low" } = {
    model: SESSION_MODEL,
    effort: SESSION_EFFORT
  };
  const stored: { effortLevel?: string } = { effortLevel: SESSION_EFFORT };
  const env: Record<string, string> = {};
  const cost = { usage: null as Record<string, number | string> | null };
  const context: { tokens?: number; estimate?: number } = { tokens: 1000 };
  on("env.get", (_, e) => ({ value: env[e.name] }));
  on("settings.read", () => ({ value: stored }) as never);
  on("tool.call", { tool: "AskUserQuestion" }, (_$, e) => {
    const { question } = e.questions[0]!;
    asks.push(question);
    if (dialog.reply === undefined) return { deny: "dismissed" };
    return {
      result: {
        questions: e.questions,
        answers: { [question]: dialog.reply }
      }
    } as never;
  });
  on("session.id", () => ({ value: "s1" }));
  on("session.model", () => ({ value: SESSION_MODEL }));
  on("session.usage", (_, e) => ({
    value: {
      context: {
        tokens: context.tokens,
        window: 1_000_000,
        ...(e.breakdown &&
          context.estimate !== undefined && {
            breakdown: { totalTokens: context.estimate }
          })
      }
    } as never
  }));
  on("fs.write", (_, e) => ((files[e.path] = e.text), { value: undefined }));
  on("skill.prompt", (_$, e) => ({ text: e.text }));
  on("turn.complete", () => ({ text: "" }));
  on("turn.step", async function* (_$, e) {
    served.push(e.model);
    efforts.push(e.effort);
    return {
      turnId: e.turnId,
      index: e.index,
      answer: "ok",
      toolUses: [],
      stopReason: "end_turn",
      usage: cost.usage
    } as never;
  });
  const skill = (
    frontmatter: Record<string, string | number>,
    name = "probe"
  ) => $.skill.prompt({ skill: name, text: "go", frontmatter });
  // why: the Skill tool expands the prompt inside its own tool.call, the only event that names the calling loop
  let toolFrontmatter: Record<string, string | number> = {};
  on("tool.call", { tool: "Skill" }, async () => {
    await skill(toolFrontmatter);
    return { result: { success: true, commandName: "probe" } } as never;
  });
  const subagentSkill = (
    agentId: string,
    frontmatter: Record<string, string | number>
  ) => {
    toolFrontmatter = frontmatter;
    // why: the typed call overloads hit TS2589 on an input built for no one tool
    const call = $.tool.call as unknown as (input: object) => Promise<unknown>;
    return call({ tool: "Skill", skill: "probe", agentId });
  };
  const step = async (
    index: number,
    agentId?: string,
    effort: typeof applied.effort | number = applied.effort
  ) => {
    const stream = $.turn.step({
      turnId: "t1",
      index,
      model: applied.model,
      effort,
      messageCount: 1,
      ...(agentId ? { agentId } : {})
    });
    for await (const _ of stream) void _;
  };
  const complete = (agentId?: string) =>
    $.turn.complete({
      turnId: "t1",
      answer: "ok",
      durationMs: 1,
      reason: "answer",
      ...(agentId ? { agentId } : {})
    } as never);
  return {
    served,
    efforts,
    files,
    asks,
    dialog,
    applied,
    stored,
    env,
    cost,
    context,
    skill,
    subagentSkill,
    step,
    complete
  };
}

const SERVED_FILE = "/tmp/claude-served-s1.json";

test("the served file follows the main loop's model and effort", async ($, on) => {
  const { files, skill, step, complete } = engine($, on);
  const served = () => JSON.parse(files[SERVED_FILE]!);

  await step(0);
  expect(served()).toEqual({ model: SESSION_MODEL, effort: SESSION_EFFORT });

  await skill({ model: "haiku", effort: "low" });
  await step(1);
  expect(served()).toEqual({ skill: "probe", model: "haiku", effort: "low" });

  await complete();
  expect(served()).toEqual({ model: SESSION_MODEL });
});

const USAGE = {
  input_tokens: 100,
  output_tokens: 20,
  cache_creation_input_tokens: 5,
  cache_read_input_tokens: 9999,
  model: "haiku"
};

test("the served file sums a skill's uncached tokens until its turn completes", async ($, on) => {
  const { files, cost, skill, step, complete } = engine($, on);
  const served = () => JSON.parse(files[SERVED_FILE]!);
  cost.usage = USAGE;

  await step(0);
  expect(served().tokens).toBeUndefined();

  await skill({ model: "haiku", effort: "low" });
  await step(1);
  expect(served().tokens).toBe(125);
  await step(2);
  expect(served()).toEqual({
    skill: "probe",
    model: "haiku",
    effort: "low",
    tokens: 250
  });

  await complete();
  expect(served().tokens).toBeUndefined();
});

test("a step without usage adds no tokens and serves once", async ($, on) => {
  const { files, served, skill, step } = engine($, on);

  await skill({ model: "haiku" });
  await step(0);

  expect(JSON.parse(files[SERVED_FILE]!).tokens).toBeUndefined();
  expect(served).toEqual(["haiku"]);
});

test("a subagent skill completing keeps the main skill's tokens", async ($, on) => {
  const { files, cost, skill, subagentSkill, step, complete } = engine($, on);
  cost.usage = USAGE;

  await skill({ model: "haiku" });
  await step(0);
  cost.usage = null;
  await step(0, "agent-1");
  await subagentSkill("agent-1", { model: "sonnet" });
  await step(1, "agent-1");
  await complete("agent-1");

  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "probe",
    model: "haiku",
    tokens: 125
  });
});

test("the served file sums a forked skill's subagent tokens", async ($, on) => {
  const { files, cost, applied, skill, step } = engine($, on);
  cost.usage = USAGE;

  await skill({ model: "haiku", context: "fork" });
  Object.assign(applied, { model: "haiku" });
  await step(0, "fork-1");
  await step(1, "fork-1");

  expect(JSON.parse(files[SERVED_FILE]!)).toMatchObject({
    skill: "probe",
    fork: true,
    tokens: 250
  });
});

test("a subagent's steps and completion leave the served file alone", async ($, on) => {
  const { files, skill, step, complete } = engine($, on);

  await skill({ model: "haiku", effort: "low" });
  await step(0);
  await step(1, "agent-1");
  await complete("agent-1");

  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "probe",
    model: "haiku",
    effort: "low"
  });
});

test("an inline skill's model serves every later step of its turn", async ($, on) => {
  const { served, skill, step } = engine($, on);

  await step(0);
  await skill({ model: "haiku" });
  await step(1);
  await step(2);

  expect(served).toEqual([SESSION_MODEL, "haiku", "haiku"]);
});

test("the session model resumes after the turn completes", async ($, on) => {
  const { served, skill, step, complete } = engine($, on);

  await skill({ model: "haiku" });
  await step(0);
  await complete();
  await step(0);

  expect(served).toEqual(["haiku", SESSION_MODEL]);
});

test("a subagent finishing mid-turn does not end the override", async ($, on) => {
  const { served, skill, step, complete } = engine($, on);

  await skill({ model: "haiku" });
  await complete("agent-1");
  await step(1);

  expect(served).toEqual(["haiku"]);
});

test("a subagent's own steps keep their model", async ($, on) => {
  const { served, skill, step } = engine($, on);

  await skill({ model: "haiku" });
  await step(0, "agent-1");

  expect(served).toEqual([SESSION_MODEL]);
});

test("a forked skill is left to the engine", async ($, on) => {
  const { served, skill, step } = engine($, on);

  await skill({ model: "haiku", context: "fork" });
  await step(0);

  expect(served).toEqual([SESSION_MODEL]);
});

test("the served file shows a forked skill's subagent until it completes", async ($, on) => {
  const { files, applied, skill, step, complete } = engine($, on);
  const shown = () => JSON.parse(files[SERVED_FILE]!);

  await step(0);
  await skill({ model: "haiku", effort: "low", context: "fork" });
  Object.assign(applied, { model: "haiku", effort: "low" });
  await step(0, "fork-1");
  expect(shown()).toEqual({
    skill: "probe",
    model: "haiku",
    effort: "low",
    fork: true
  });

  await complete("fork-1");
  expect(shown()).toEqual({ model: SESSION_MODEL });
});

test("a forked skill binds only to a subagent that has not stepped yet", async ($, on) => {
  const { files, skill, step } = engine($, on);

  await step(0, "agent-1");
  await skill({ context: "fork" });
  await step(1, "agent-1");
  expect(files[SERVED_FILE]).toBeUndefined();

  await step(0, "fork-1");
  expect(JSON.parse(files[SERVED_FILE]!)).toMatchObject({
    skill: "probe",
    fork: true
  });
});

test("a fork that never started a subagent expires with its caller's turn", async ($, on) => {
  const { files, skill, step, complete } = engine($, on);

  await step(0);
  await skill({ context: "fork" });
  await complete();
  await step(0, "agent-1");

  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({ model: SESSION_MODEL });
});

test("inherit and a skill without model change nothing", async ($, on) => {
  const { served, skill, step } = engine($, on);

  await skill({ model: "inherit" });
  await step(0);
  await skill({});
  await step(1);

  expect(served).toEqual([SESSION_MODEL, SESSION_MODEL]);
});

test("an inline skill's effort serves every later step of its turn", async ($, on) => {
  const { efforts, served, skill, step } = engine($, on);

  await step(0);
  await skill({ effort: "low" });
  await step(1);
  await step(2);

  expect(efforts).toEqual([SESSION_EFFORT, "low", "low"]);
  expect(served).toEqual([SESSION_MODEL, SESSION_MODEL, SESSION_MODEL]);
});

test("a numeric frontmatter effort changes nothing and keeps the model override", async ($, on) => {
  const { efforts, served, skill, step } = engine($, on);

  await skill({ model: "haiku", effort: 42 });
  await step(0);

  expect(efforts).toEqual([SESSION_EFFORT]);
  expect(served).toEqual(["haiku"]);
});

test("a numeric session effort does not cost the model override", async ($, on) => {
  const { efforts, served, skill, step } = engine($, on);

  await skill({ model: "haiku" });
  await step(0, undefined, 42);

  expect(efforts).toEqual([42]);
  expect(served).toEqual(["haiku"]);
});

test("the session effort resumes after the turn completes", async ($, on) => {
  const { efforts, skill, step, complete } = engine($, on);

  await skill({ effort: "low" });
  await step(0);
  await complete();
  await step(0);

  expect(efforts).toEqual(["low", SESSION_EFFORT]);
});

test("a subagent finishing mid-turn does not end the effort override", async ($, on) => {
  const { efforts, skill, step, complete } = engine($, on);

  await skill({ effort: "low" });
  await complete("agent-1");
  await step(1);

  expect(efforts).toEqual(["low"]);
});

test("a subagent's own steps keep their effort", async ($, on) => {
  const { efforts, skill, step } = engine($, on);

  await skill({ effort: "low" });
  await step(0, "agent-1");

  expect(efforts).toEqual([SESSION_EFFORT]);
});

test("a forked skill's effort is left to the engine", async ($, on) => {
  const { efforts, skill, step } = engine($, on);

  await skill({ effort: "low", context: "fork" });
  await step(0);

  expect(efforts).toEqual([SESSION_EFFORT]);
});

test("an unknown effort level changes nothing", async ($, on) => {
  const { efforts, skill, step } = engine($, on);

  await skill({ effort: "inherit" });
  await step(0);

  expect(efforts).toEqual([SESSION_EFFORT]);
});

test("the override asks first and names what it would change", async ($, on) => {
  const { asks, served, efforts, skill, step } = engine($, on);

  await skill({ model: "haiku", effort: "low" });
  await step(0);

  expect(asks).toEqual([
    "Skill probe requests model haiku and effort low. Apply for this turn?"
  ]);
  expect(served).toEqual(["haiku"]);
  expect(efforts).toEqual(["low"]);
});

test("SKILL_MODE_ENFORCE_AUTO applies the override without asking", async ($, on) => {
  const { asks, dialog, env, served, efforts, skill, step } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";

  dialog.reply = "No";
  await skill({ model: "haiku", effort: "low" });
  await step(0);

  expect(asks).toEqual([]);
  expect(served).toEqual(["haiku"]);
  expect(efforts).toEqual(["low"]);
});

test("SKILL_MODE_ENFORCE_AUTO still asks before a model switch over a large context", async ($, on) => {
  const { asks, env, context, served, efforts, skill, step } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  context.tokens = 218_400;

  await skill({ model: "haiku", effort: "low" });
  await step(0);

  expect(asks).toEqual([
    "Skill probe requests model haiku. Switching re-reads ~218k tokens without cache. Apply for this turn?"
  ]);
  expect(served).toEqual(["haiku"]);
  expect(efforts).toEqual(["low"]);
});

test("refusing a costly switch under SKILL_MODE_ENFORCE_AUTO keeps the skill's effort", async ($, on) => {
  const { applied, dialog, env, context, served, efforts, skill, step } =
    engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  context.tokens = 218_400;

  for (const reply of ["No", undefined]) {
    dialog.reply = reply;
    await skill({ model: "haiku", effort: "low" });
    applied.model = "haiku";
    await step(0);
  }

  expect(served).toEqual([SESSION_MODEL, SESSION_MODEL]);
  expect(efforts).toEqual(["low", "low"]);
});

test("SKILL_MODE_ENFORCE_AUTO never asks for an effort change alone", async ($, on) => {
  const { asks, env, context, efforts, skill, step } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  context.tokens = 500_000;

  await skill({ model: "opus", effort: "low" });
  await step(0);

  expect(asks).toEqual([]);
  expect(efforts).toEqual(["low"]);
});

test("SKILL_MODE_ENFORCE_ASK_TOKENS moves the limit and a bad value keeps 100k", async ($, on) => {
  const { asks, env, context, skill, complete } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  const asked = async (tokens: number, limit?: string) => {
    if (limit === undefined) delete env.SKILL_MODE_ENFORCE_ASK_TOKENS;
    else env.SKILL_MODE_ENFORCE_ASK_TOKENS = limit;
    context.tokens = tokens;
    asks.length = 0;
    await skill({ model: "haiku" });
    await complete();
    return asks.length === 1;
  };

  expect(await asked(100_000)).toBe(false);
  expect(await asked(100_001)).toBe(true);
  expect(await asked(5_000, "4000")).toBe(true);
  expect(await asked(150_000, "200000")).toBe(false);
  expect(await asked(1, "0")).toBe(true);
  for (const bad of ["", " ", "abc", "-1", "100k"]) {
    expect(await asked(100_000, bad)).toBe(false);
    expect(await asked(100_001, bad)).toBe(true);
  }
});

test("before the first response the engine's estimate decides", async ($, on) => {
  const { asks, env, context, skill, complete } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  context.tokens = undefined;

  context.estimate = 25_000;
  await skill({ model: "haiku" });
  await complete();
  expect(asks).toEqual([]);

  context.estimate = 150_000;
  await skill({ model: "haiku" });
  await complete();
  expect(asks[0]).toContain("~150k tokens");

  context.estimate = undefined;
  await skill({ model: "haiku" });
  expect(asks[1]).toContain("re-reads the whole conversation without cache");
});

test("a subagent's skill is judged by the subagent's own context", async ($, on) => {
  const { asks, env, cost, context, subagentSkill, step } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "1";
  context.tokens = 500_000;

  cost.usage = USAGE;
  await step(0, "a1");
  await subagentSkill("a1", { model: "haiku" });
  expect(asks).toEqual([]);

  context.tokens = 1000;
  cost.usage = { ...USAGE, cache_read_input_tokens: 120_000 };
  await step(0, "a2");
  await subagentSkill("a2", { model: "haiku" });
  expect(asks[0]).toContain("~120k tokens");
});

test("an empty SKILL_MODE_ENFORCE_AUTO still asks", async ($, on) => {
  const { asks, env, skill, step } = engine($, on);
  env.SKILL_MODE_ENFORCE_AUTO = "";

  await skill({ model: "haiku" });
  await step(0);

  expect(asks).toHaveLength(1);
});

test("a refusal keeps the session's model and effort", async ($, on) => {
  const { dialog, served, efforts, skill, step } = engine($, on);

  dialog.reply = "No";
  await skill({ model: "haiku", effort: "low" });
  await step(0);

  expect(served).toEqual([SESSION_MODEL]);
  expect(efforts).toEqual([SESSION_EFFORT]);
});

test("free text under Other counts as a refusal", async ($, on) => {
  const { dialog, served, skill, step } = engine($, on);

  dialog.reply = "maybe later";
  await skill({ model: "haiku" });
  await step(0);

  expect(served).toEqual([SESSION_MODEL]);
});

test("a dismissed dialog keeps the session's model and still runs the skill", async ($, on) => {
  const { dialog, served, skill, step } = engine($, on);

  dialog.reply = undefined;
  const { text } = await skill({ model: "haiku" });
  await step(0);

  expect(text).toBe("go");
  expect(served).toEqual([SESSION_MODEL]);
});

test("nothing to override asks nothing", async ($, on) => {
  const { asks, skill } = engine($, on);

  await skill({});
  await skill({ model: "inherit", effort: "inherit" });
  await skill({ effort: 42 });
  await skill({ model: "haiku", context: "fork" });

  expect(asks).toEqual([]);
});

test("a refusal undoes the override the engine applied to a typed skill", async ($, on) => {
  const { applied, dialog, served, efforts, files, skill, step } = engine(
    $,
    on
  );

  dialog.reply = "No";
  await skill({ model: "haiku", effort: "low" });
  applied.model = "claude-haiku-5-5";
  applied.effort = "low";
  await step(0);
  await step(1);

  expect(served).toEqual([SESSION_MODEL, SESSION_MODEL]);
  expect(efforts).toEqual([SESSION_EFFORT, SESSION_EFFORT]);
  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    model: SESSION_MODEL,
    effort: SESSION_EFFORT
  });
});

test("a refusal with no stored effort still restores the model", async ($, on) => {
  const { applied, dialog, stored, served, efforts, skill, step } = engine(
    $,
    on
  );

  dialog.reply = "No";
  delete stored.effortLevel;
  await skill({ model: "haiku", effort: "low" });
  applied.model = "claude-haiku-5-5";
  applied.effort = "low";
  await step(0);

  expect(served).toEqual([SESSION_MODEL]);
  expect(efforts).toEqual(["low"]);
});

test("a refusal lasts one turn", async ($, on) => {
  const { applied, dialog, served, skill, step, complete } = engine($, on);

  dialog.reply = "No";
  await skill({ model: "haiku" });
  await step(0);
  await complete();
  applied.model = "claude-sonnet-5-5";
  await step(0);

  expect(served).toEqual([SESSION_MODEL, "claude-sonnet-5-5"]);
});

test("a subagent's skill overrides only that subagent's steps", async ($, on) => {
  const { served, efforts, subagentSkill, step } = engine($, on);

  await subagentSkill("agent-1", { model: "haiku", effort: "low" });
  await step(0);
  await step(1, "agent-1");

  expect(served).toEqual([SESSION_MODEL, "haiku"]);
  expect(efforts).toEqual([SESSION_EFFORT, "low"]);
});

test("the served file shows a subagent's override until it completes", async ($, on) => {
  const { files, subagentSkill, step, complete } = engine($, on);
  const shown = () => JSON.parse(files[SERVED_FILE]!);

  await subagentSkill("agent-1", { model: "haiku", effort: "low" });
  await step(0, "agent-1");
  expect(shown()).toEqual({ skill: "probe", model: "haiku", effort: "low" });

  await complete("agent-1");
  expect(shown()).toEqual({ model: SESSION_MODEL });
});

test("a subagent's end restores the main loop's own override", async ($, on) => {
  const { files, served, skill, subagentSkill, step, complete } = engine($, on);

  await skill({ model: "haiku" });
  await subagentSkill("agent-1", { model: "claude-sonnet-5-5" });
  await step(0);
  await step(0, "agent-1");
  await complete("agent-1");
  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "probe",
    model: "haiku"
  });
  await step(1);

  expect(served).toEqual(["haiku", "claude-sonnet-5-5", "haiku"]);
});

test("one subagent's end shows the main loop, not another subagent", async ($, on) => {
  const { files, skill, subagentSkill, step, complete } = engine($, on);

  await skill({ model: "haiku" });
  await subagentSkill("agent-1", { model: "claude-sonnet-5-5" });
  await subagentSkill("agent-2", { model: "claude-opus-5-5", effort: "low" });
  await step(0);
  await step(0, "agent-1");
  await step(0, "agent-2");
  await complete("agent-2");

  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "probe",
    model: "haiku"
  });
});

test("a skill asking for the session's model and effort only renames", async ($, on) => {
  const { asks, files, skill, step } = engine($, on);

  await skill({ model: SESSION_MODEL, effort: SESSION_EFFORT });
  await skill({ model: "opus", effort: SESSION_EFFORT }, "alias");
  await step(0);

  expect(asks).toEqual([]);
  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "alias",
    model: SESSION_MODEL,
    effort: SESSION_EFFORT
  });
});

test("a nested skill matching the active override only renames", async ($, on) => {
  const { asks, files, served, skill, step } = engine($, on);

  await skill({ model: "haiku", effort: "low" }, "outer");
  await skill({ model: "haiku", effort: "low" }, "inner");
  await step(0);

  expect(asks).toHaveLength(1);
  expect(served).toEqual(["haiku"]);
  expect(JSON.parse(files[SERVED_FILE]!)).toEqual({
    skill: "inner",
    model: "haiku",
    effort: "low"
  });
});

test("a partial match asks only for what differs", async ($, on) => {
  const { asks, skill } = engine($, on);

  await skill({ model: SESSION_MODEL, effort: "low" });

  expect(asks).toEqual([
    "Skill probe requests effort low. Apply for this turn?"
  ]);
});

test("refusing a nested skill keeps the outer skill's override", async ($, on) => {
  const { dialog, served, efforts, skill, step } = engine($, on);

  await skill({ model: "haiku", effort: "low" }, "outer");
  dialog.reply = "No";
  await skill({ model: "claude-sonnet-5-5" }, "inner");
  await step(0);

  expect(served).toEqual(["haiku"]);
  expect(efforts).toEqual(["low"]);
});

test("a subagent skill matching its own model only renames, and pops on completion", async ($, on) => {
  const { asks, files, skill, subagentSkill, step, complete } = engine($, on);
  const shown = () => JSON.parse(files[SERVED_FILE]!);

  await skill({ model: "haiku" }, "outer");
  await step(0);
  await step(0, "agent-1");
  await subagentSkill("agent-1", {
    model: SESSION_MODEL,
    effort: SESSION_EFFORT
  });
  await step(1, "agent-1");

  expect(asks).toHaveLength(1);
  expect(shown()).toEqual({
    skill: "probe",
    model: SESSION_MODEL,
    effort: SESSION_EFFORT
  });

  await complete("agent-1");
  expect(shown()).toEqual({ skill: "outer", model: "haiku" });
});
