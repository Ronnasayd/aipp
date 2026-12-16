import type { AgentInfo, Register, ThemeKey } from "claude-code";

const ICON = {
  effort: "",
  model: "\u{F06A9}",
  ctx: "\u{F125F}",
  token: "",
  clock: "⏱",
  run: "\u{F0450}",
  ok: "",
  err: "",
  wait: "\u{F04E6}"
};

const SEP = " • ";

type Seg = { text: string; color?: ThemeKey };

const STATUS: Record<AgentInfo["status"], [string, ThemeKey]> = {
  running: [ICON.run, "claude"],
  completed: [ICON.ok, "success"],
  failed: [ICON.err, "error"],
  killed: [ICON.err, "error"],
  pending: [ICON.wait, "subtle"],
  waiting: [ICON.wait, "subtle"],
  idle: [ICON.wait, "subtle"]
};

const EFFORT: Record<string, ThemeKey> = {
  low: "success",
  medium: "warning",
  high: "error",
  xhigh: "error",
  max: "error"
};

export function fmtK(n: number): string {
  return n > 1000 ? `${Math.floor(n / 1000)}k` : `${n}`;
}

export function fmtElapsed(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s >= 3600)
    return `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`;
  if (s >= 60) return `${Math.floor(s / 60)}m${s % 60}s`;
  return `${s}s`;
}

export function shortModel(model: string): string {
  return model
    .replace(/^claude-/, "")
    .replace(/-\d{8}/, "")
    .replace(/\[[^\]]*\]/, "");
}

export function segments(a: AgentInfo, now: number): Seg[] {
  const segs: Seg[] = [];
  const name = a.name || a.type || "agent";
  const label = (a.label || a.description || "").split("\n")[0]?.trim() ?? "";

  segs.push({ text: name, color: "claude" });
  if (a.type && a.type !== name)
    segs.push({ text: ` ${a.type}`, color: "subtle" });
  if (label && label !== name)
    segs.push({ text: `${SEP}${label}`, color: "subtle" });

  const [icon, color] = STATUS[a.status] ?? [ICON.wait, "subtle"];
  segs.push({ text: SEP }, { text: `${icon} ${a.status}`, color });

  if (a.model) {
    segs.push(
      { text: `${SEP}${ICON.model} ` },
      { text: shortModel(a.model), color: "permission" }
    );
  }

  if (a.effort !== undefined) {
    segs.push(
      { text: `${SEP}${ICON.effort} ` },
      { text: `${a.effort}`, color: EFFORT[`${a.effort}`] ?? "subtle" }
    );
  }

  if (a.contextWindowSize && a.contextWindowSize > 0) {
    const pct = Math.min(
      100,
      Math.floor((a.tokenCount * 100) / a.contextWindowSize)
    );
    const filled = Math.floor(pct / 5);
    const cc: ThemeKey =
      pct >= 80 ? "error" : pct >= 50 ? "warning" : "success";
    segs.push(
      { text: `${SEP}${ICON.ctx} ` },
      {
        text: `${"▰".repeat(filled)}${"▱".repeat(20 - filled)} ${pct}%`,
        color: cc
      }
    );
  }

  segs.push({ text: `${SEP}${ICON.token} ${fmtK(a.tokenCount)}` });

  if (a.startTime) {
    segs.push({
      text: `${SEP}${ICON.clock} ${fmtElapsed((now - a.startTime) / 1000)}`
    });
  }

  return segs;
}

export const register: Register = (on) => {
  // why: replaces the engine's row body; elapsed is computed per render because the engine re-asks the row every ~5s and on status change
  on("ui.render", { component: "AgentRow" }, ($, e) => {
    const { Box, Text } = $.ui.resolve(e);
    return (
      <Box>
        {segments(e.props, Date.now()).map((s, i) => (
          <Text key={`s${i}`} color={s.color}>
            {s.text}
          </Text>
        ))}
      </Box>
    );
  });
};
