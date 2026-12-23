import type {
  EngineInterface,
  Register,
  TurnStepInput,
  TurnUsage
} from "claude-code";

// why: the statusline JSON only carries the session's model and effort, so a skill's override is
// invisible there; scripts/statusline-command.sh reads this file by session_id.
const servedFile = (sid: string) => `/tmp/claude-served-${sid}.json`;

const mirror = async (
  $: EngineInterface,
  model: string,
  effort?: TurnStepInput["effort"],
  skill?: string,
  fork?: true,
  tokens?: number
) =>
  $.fs
    .write(
      servedFile(await $.session.id()),
      JSON.stringify({
        skill,
        model,
        effort,
        fork,
        tokens: tokens || undefined
      })
    )
    .catch(() => {});

// why: every request re-sends the whole context, so cache reads would swamp what the skill itself spent
const spent = (u: TurnUsage) =>
  u.input_tokens + u.output_tokens + u.cache_creation_input_tokens;

const contextOf = (u: TurnUsage) =>
  u.input_tokens + u.cache_creation_input_tokens + u.cache_read_input_tokens;

// why: each model has its own prompt cache, so a switch re-reads the whole context uncached; past this size it asks
const ASK_TOKENS = 100_000;

const readAskTokens = async ($: EngineInterface) => {
  const raw = (await $.env.get("SKILL_MODE_ENFORCE_ASK_TOKENS"))?.trim();
  const limit = raw ? Number(raw) : NaN;
  return limit >= 0 ? limit : ASK_TOKENS;
};

// why: tokens is absent until the first response (fresh, resumed or compacted session); the local estimate covers that gap
const readMainContext = async ($: EngineInterface) =>
  (await $.session.usage()).context.tokens ??
  (await $.session.usage({ breakdown: "summary" })).context.breakdown
    ?.totalTokens;

type Meter = { tokens?: number };

type Level = Exclude<TurnStepInput["effort"], number | undefined>;

const LEVELS: unknown[] = ["low", "medium", "high", "xhigh", "max"];

// hazard: the engine refuses a numeric effort in next() and skips the whole hook, model override included
const isLevel = (v: unknown): v is Level => LEVELS.includes(v);

// why: $.session has no effort getter; the stored level misses a --effort flag or env override
const readSessionEffort = async ($: EngineInterface) => {
  const stored = await $.settings.read({ key: "effortLevel" });
  return isLevel(stored) ? stored : undefined;
};

type Pin = Meter & {
  loop: string;
  model?: string;
  effort?: Level;
  skill?: string;
  refused?: boolean;
};

const MAIN = "";

// hazard: an alias (opus) matches the session's id by family only, so a pinned older version reads as the same
const sameModel = (wanted: string, current?: string) =>
  wanted === current || !!current?.startsWith(`claude-${wanted}-`);

export const register: Register = (on) => {
  // why: a reload dropping these only loses an override for one turn, so they need no $.state contract
  // invariant: each entry names its loop (MAIN for the main loop) so a subagent's skill never leaks into another loop
  // why: the engine has no skill-end event; an inline skill lasts until its loop's turn completes, which pops it
  const stack: Pin[] = [];
  const top = (loop: string) => stack.findLast((p) => p.loop === loop);
  // why: a subagent's model and effort are only visible on its steps; the main loop reads the session instead
  const seen = new Map<
    string,
    { model: string; effort?: Level; context?: number }
  >();
  // hazard: skill.prompt carries no agentId; the Skill tool's tool.call does, and expands the prompt inside next()
  // ponytail: one slot, so two loops calling Skill at the same instant may swap pins; key by tool_use_id if seen
  let caller = MAIN;
  // why: skill.prompt never learns the forked subagent's agentId, so the next loop that has not stepped yet claims it
  // ponytail: one slot, so two forks started together may swap names; read agent.spawn if it proves to fire for them
  // invariant: a pending fork expires with its caller's turn, so a fork that never spawned cannot name a later subagent
  let pendingFork: { skill: string; loop: string } | undefined;
  const forks = new Map<string, Meter & { skill: string }>();

  on("tool.call", { tool: "Skill" }, async ($, e, next) => {
    caller = e.agentId ?? MAIN;
    try {
      return await next(e);
    } finally {
      caller = MAIN;
    }
  });

  on("skill.prompt", async ($, e, next) => {
    const { model, effort, context } = e.frontmatter;
    // invariant: a forked skill's model and effort are applied by the engine to its subagent, never to this loop
    if (context === "fork") {
      pendingFork = { skill: e.skill, loop: caller };
      return next(e);
    }
    const wanted =
      typeof model === "string" && model !== "inherit" ? model : undefined;
    const level = isLevel(effort) ? effort : undefined;
    if (!wanted && !level) return next(e);
    const loop = caller;
    const below = top(loop);
    const current =
      loop === MAIN
        ? {
            model: await $.session.model(),
            effort: await readSessionEffort($)
          }
        : seen.get(loop);
    const nowModel = below?.model ?? current?.model;
    const nowEffort = below?.effort ?? current?.effort;
    const modelChange =
      wanted && !sameModel(wanted, nowModel) && `model ${wanted}`;
    const change = [
      modelChange,
      level && level !== nowEffort && `effort ${level}`
    ]
      .filter(Boolean)
      .join(" and ");
    const inherited = { loop, model: below?.model, effort: below?.effort };
    if (!change) {
      stack.push({ ...inherited, refused: below?.refused, skill: e.skill });
      return next(e);
    }
    const auto = !!(await $.env.get("SKILL_MODE_ENFORCE_AUTO"));
    let warning = "";
    if (modelChange) {
      const context = await (
        loop === MAIN
          ? readMainContext($)
          : Promise.resolve(seen.get(loop)?.context)
      ).catch(() => undefined);
      if (context === undefined || context > (await readAskTokens($))) {
        const size =
          context === undefined
            ? "the whole conversation"
            : `~${Math.round(context / 1000)}k tokens`;
        warning = ` Switching re-reads ${size} without cache.`;
      }
    }
    // why: SKILL_MODE_ENFORCE_AUTO set to any non-empty value opts out of the consent dialog, except for a costly model switch
    // why: ask rejects when dismissed and under -p; with no consent the loop keeps what it was serving
    const answer =
      auto && !warning
        ? "Yes"
        : await $.ui
            .ask(
              `Skill ${e.skill} requests ${auto ? modelChange : change}.${warning} Apply for this turn?`,
              ["Yes", "No"]
            )
            .catch(() => undefined);
    // invariant: under AUTO the dialog covers the model only, so a refusal still applies the effort
    const kept = auto && level ? { effort: level, skill: e.skill } : undefined;
    stack.push(
      answer === "Yes"
        ? {
            loop,
            model: wanted ?? below?.model,
            effort: level ?? below?.effort,
            skill: e.skill
          }
        : { ...inherited, skill: below?.skill, ...kept, refused: true }
    );
    return next(e);
  });

  on("turn.step", async function* ($, e, next) {
    const loop = e.agentId ?? MAIN;
    const pin = top(loop);
    // invariant: the meter is the entry whose skill the served file names, so its tokens match the name shown
    const metered = async function* (
      input: TurnStepInput,
      show?: (tokens?: number) => Promise<unknown>,
      meter?: Meter
    ) {
      await show?.(meter?.tokens);
      const result = yield* next(input);
      if (meter && result.usage) {
        meter.tokens = (meter.tokens ?? 0) + spent(result.usage);
        await show?.(meter.tokens);
      }
      return result;
    };
    if (loop !== MAIN) {
      if (pendingFork && !seen.has(loop) && !forks.has(loop)) {
        forks.set(loop, { skill: pendingFork.skill });
        pendingFork = undefined;
      }
      const model = pin?.model ?? e.model;
      const effort = pin?.effort ?? (isLevel(e.effort) ? e.effort : undefined);
      seen.set(loop, { ...seen.get(loop), model, effort });
      const fork = forks.get(loop);
      const show = fork
        ? (t?: number) =>
            mirror($, model, effort, pin?.skill ?? fork.skill, true, t)
        : pin &&
          ((t?: number) =>
            mirror($, model, pin.effort ?? e.effort, pin.skill, undefined, t));
      const input = pin
        ? { ...e, model, ...(pin.effort && { effort: pin.effort }) }
        : e;
      const result = yield* metered(input, show, pin ?? fork);
      if (result.usage)
        seen.set(loop, { model, effort, context: contextOf(result.usage) });
      return result;
    }
    // hazard: a typed /skill reaches this step with the engine's own override on e, so a refusal must undo it
    const model =
      pin?.model ?? (pin?.refused ? await $.session.model() : e.model);
    const effort =
      pin?.effort ?? (pin?.refused ? await readSessionEffort($) : undefined);
    return yield* metered(
      { ...e, model, ...(effort && { effort }) },
      (t) => mirror($, model, effort ?? e.effort, pin?.skill, undefined, t),
      pin
    );
  });

  on("turn.complete", async ($, e, next) => {
    const loop = e.agentId ?? MAIN;
    if (pendingFork?.loop === loop) pendingFork = undefined;
    const wasFork = forks.delete(loop);
    const had = wasFork || stack.some((p) => p.loop === loop);
    for (let i = stack.length; i--;)
      if (stack[i]!.loop === loop) stack.splice(i, 1);
    if (loop !== MAIN) seen.delete(loop);
    // why: no step runs between turns, so the file would keep showing the popped skill;
    // $.session has no effort getter, so a missing effort means the session's own level
    if (loop === MAIN || had) {
      const shown = top(MAIN);
      await mirror(
        $,
        shown?.model ?? (await $.session.model()),
        shown?.effort,
        shown?.skill,
        undefined,
        shown?.tokens
      );
    }
    return next(e);
  });
};
