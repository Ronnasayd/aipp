import { expect, mock, test } from "claude-code/testing";
import { AVATARS, AVATAR_FPS } from "../hooks/avatars";
import { fmtK } from "../hooks/register";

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

test("terminal row leads with the avatar of the agent's type and state", async ($) => {
  const [running] = await images($, "terminal", "running");
  expect(running?.props?.source?.png).toBe(
    AVATARS["explorer-specialist"]!.working[0]
  );
  const [failed] = await images($, "terminal", "failed");
  expect(failed?.props?.source?.png).toBe(
    AVATARS["explorer-specialist"]!.blocked[0]
  );
  expect(await images($, "desktop", "running")).toHaveLength(0);
  const [other] = await images($, "terminal", "running", "Explore");
  expect(other?.props?.source?.png).toBe(AVATARS.default!.working[0]);
});

test("fmtK switches to k at exactly 1000", () => {
  expect(fmtK(999)).toBe("999");
  expect(fmtK(1000)).toBe("1k");
});

async function animated($: any, on: any) {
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
  const frames = AVATARS["explorer-specialist"]!.working;
  expect(blits).toEqual([frames[1], frames[2 % frames.length]]);
  await ui.unmount();
  row.isMounted = false;
  await clock.advance(tick);
  const after = blits.length;
  await clock.advance(tick * 8);
  expect(blits.length).toBe(after);
});

test("completed row stops blitting its one-frame avatar", async ($, on) => {
  const { clock, blits, ui, tick } = await animated($, on);
  await clock.advance(tick);
  expect(blits).toHaveLength(1);
  await ui.redraw({
    ...base,
    status: "completed",
    type: "explorer-specialist"
  });
  await clock.advance(tick * 8);
  expect(blits).toHaveLength(1);
  await ui.unmount();
});
