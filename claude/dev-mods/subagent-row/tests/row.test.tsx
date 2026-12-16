import { expect, test } from "claude-code/testing";
import { AVATARS } from "../hooks/avatars";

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
