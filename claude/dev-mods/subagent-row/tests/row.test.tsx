import { expect, mock, test } from "claude-code/testing";
import { AVATAR_FPS, AVATAR_LOOP } from "../hooks/avatars";
import { fmtK } from "../hooks/register";

// why: the kit has no file system beneath the mod; a 1x1 PNG with the frame's name after it stands for each picture (scripts/gen-avatars.test.mjs checks the real ones)
const DOT = atob(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg=="
);
const LOOPS = { working: 6, waiting: 3, blocked: 4, done: 3 };
const pack = (type: string) =>
  Object.fromEntries(
    Object.entries(LOOPS).map(([state, loops]) => [
      state,
      Array.from({ length: loops * AVATAR_LOOP }, (_, f) =>
        btoa(`${DOT}${type}/${state}/${f}`)
      )
    ])
  ) as Record<keyof typeof LOOPS, string[]>;
const EXPLORER = pack("explorer-specialist");

function packs(on: any): string[] {
  const reads: string[] = [];
  on("fs.read", (_: any, e: any) => {
    const type = e.path.split("/").pop().replace(".json", "");
    reads.push(type);
    return { value: JSON.stringify(pack(type)) };
  });
  return reads;
}

const base = {
  id: "a1",
  name: "explorer",
  type: "Explore",
  description: "mapear hooks",
  label: "lendo arquivos\nsegunda linha",
  status: "running",
  kind: "local_agent",
  taskStatus: "running",
  cwd: "/tmp",
  model: "claude-opus-5-5-20260101[1m]",
  effort: "high",
  contextWindowSize: 200000,
  tokenCount: 100000,
  tokenSamples: [100000],
  hasRow: true,
  rowIds: ["a1"],
  isHidden: false
};

type Seg = { text: string; color?: string };

async function texts(
  $: any,
  surface: "terminal" | "desktop",
  props: object
): Promise<Seg[]> {
  const ui = await $.ui.mount({
    plugin: "subagent-row",
    surface,
    component: "AgentRow",
    requestId: "a1",
    props: { ...base, startTime: Date.now() - 65_000, ...props }
  });
  const found = await ui.findAll({ type: "Text" });
  await ui.unmount();
  return found.map((t: { text?: string; props?: { color?: string } }) => ({
    text: t.text ?? "",
    color: t.props?.color
  }));
}

for (const surface of ["terminal", "desktop"] as const) {
  test(`row shows name, label, status, model, bar, tokens, elapsed (${surface})`, async ($) => {
    const row = await texts($, surface, {});
    const line = row.map((t) => t.text).join("");
    expect(line).toContain("explorer Explore • lendo arquivos •");
    expect(line).not.toContain("segunda linha");
    expect(line).toContain("running");
    expect(line).toContain("opus-5-5");
    expect(line).not.toContain("[1m]");
    expect(line).toContain("▰".repeat(10) + "▱".repeat(10) + " 50%");
    expect(line).toContain("100k");
    expect(line).toMatch(/1m\d+s/);
    expect(row.find((t) => t.text.includes("50%"))?.color).toBe("warning");
    expect(row.find((t) => t.text === "high")?.color).toBe("error");
  });

  test(`failed agent near full context is red (${surface})`, async ($) => {
    const row = await texts($, surface, {
      status: "failed",
      tokenCount: 190000
    });
    expect(row.find((t) => t.text.includes("failed"))?.color).toBe("error");
    expect(row.find((t) => t.text.includes("95%"))?.color).toBe("error");
  });
}

async function images(
  $: any,
  surface: "terminal" | "desktop",
  status: string,
  type = "explorer-specialist"
) {
  const ui = await $.ui.mount({
    plugin: "subagent-row",
    surface,
    component: "AgentRow",
    requestId: "a1",
    props: { ...base, status, type }
  });
  const found = await ui.findAll({ type: "Image" });
  await ui.unmount();
  return found;
}

test("terminal row leads with the avatar of the agent's type and state", async ($, on) => {
  const reads = packs(on);
  const [running] = await images($, "terminal", "running");
  expect(running?.props?.source?.png).toBe(EXPLORER.working[0]);
  const [failed] = await images($, "terminal", "failed");
  expect(failed?.props?.source?.png).toBe(EXPLORER.blocked[0]);
  expect(await images($, "desktop", "running")).toHaveLength(0);
  for (const type of [
    "Explore",
    "",
    "../../secret",
    "__proto__",
    "QA-Specialist"
  ]) {
    const [other] = await images($, "terminal", "running", type);
    expect(other?.props?.source?.png).toBe(pack("default").working[0]);
  }
  // why: each pack is read once and only when a row needs it
  expect(reads).toEqual(["explorer-specialist", "default"]);
});

test("an unreadable pack leaves the words of the row in place", async ($, on) => {
  on("fs.read", () => {
    throw new Error("gone");
  });
  expect(await images($, "terminal", "running")).toHaveLength(0);
  const row = await texts($, "terminal", { type: "explorer-specialist" });
  expect(row.map((t) => t.text).join("")).toContain("● explorer");
});

test("fmtK switches to k at exactly 1000", () => {
  expect(fmtK(999)).toBe("999");
  expect(fmtK(1000)).toBe("1k");
});

async function animated($: any, on: any) {
  packs(on);
  const clock = mock.clock(on);
  const blits: string[] = [];
  const row = { isMounted: true };
  // why: the kit has no surface beneath blit; answer as the engine does, denying once the row is gone
  on("ui.blit", (_: any, e: any) => {
    blits.push(e.source.png);
    return { value: row.isMounted ? {} : { deny: "gone" } } as never;
  });
  const ui = await $.ui.mount({
    plugin: "subagent-row",
    surface: "terminal",
    component: "AgentRow",
    requestId: "anim",
    props: { ...base, status: "running", type: "explorer-specialist" }
  });
  return { clock, blits, row, ui, tick: 1000 / AVATAR_FPS };
}

test("running avatar advances frames until the row unmounts", async ($, on) => {
  const { clock, blits, row, ui, tick } = await animated($, on);
  await clock.advance(tick * 2);
  const frames = EXPLORER.working;
  expect(blits).toEqual([frames[1], frames[2 % frames.length]]);
  await ui.unmount();
  row.isMounted = false;
  await clock.advance(tick);
  const after = blits.length;
  await clock.advance(tick * 8);
  expect(blits.length).toBe(after);
});

test("each expression lasts 3 s, then the next one starts, and the last wraps to the first", async ($, on) => {
  const { clock, blits, ui, tick } = await animated($, on);
  const frames = EXPLORER.working;
  const shown = 3 * AVATAR_FPS;
  await clock.advance(tick * frames.length * 2);
  // why: blits start at tick 1, so tick t is blits[t - 1]
  expect(blits[AVATAR_LOOP - 1]).toBe(frames[0]);
  expect(blits[shown - 2]).toBe(frames[AVATAR_LOOP - 1]);
  expect(blits[shown - 1]).toBe(frames[AVATAR_LOOP]);
  expect(blits[frames.length * 2 - 1]).toBe(frames[0]);
  expect(new Set(blits).size).toBe(frames.length);
  await ui.unmount();
});

test("a status change restarts the loop in the new state", async ($, on) => {
  const { clock, blits, ui, tick } = await animated($, on);
  await clock.advance(tick);
  await ui.redraw({
    ...base,
    status: "completed",
    type: "explorer-specialist"
  });
  await clock.advance(tick);
  expect(blits).toEqual([EXPLORER.working[1], EXPLORER.done[1]]);
  await ui.unmount();
});
