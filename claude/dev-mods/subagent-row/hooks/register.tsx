import type {
  AgentInfo,
  EngineInterface,
  Register,
  ThemeKey
} from "claude-code";
import { AVATARS, AVATAR_FPS, type AvatarState } from "./avatars";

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
  return n >= 1000 ? `${Math.floor(n / 1000)}k` : `${n}`;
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

const AVATAR_STATE: Record<AgentInfo["status"], AvatarState> = {
  running: "working",
  completed: "done",
  failed: "blocked",
  killed: "blocked",
  pending: "waiting",
  waiting: "waiting",
  idle: "waiting"
};

type Frames = Record<AvatarState, readonly string[]>;
type Anim = { frames: Frames; state: AvatarState; frame: number };

export function avatarFor(type: string): Frames {
  return AVATARS[type] ?? AVATARS.default!;
}

// why: one timer per mounted row; module variables reset on reload, which drops stale timers with the old copy
const anims = new Map<string, Anim>();

function animate(
  $: EngineInterface,
  requestId: string,
  frames: Frames,
  state: AvatarState
) {
  const cur = anims.get(requestId);
  if (cur) {
    if (cur.state !== state || cur.frames !== frames)
      Object.assign(cur, { frames, state, frame: 0 });
    return;
  }
  // why: a one-frame state has nothing to advance; arming would churn a timer per render
  if (frames[state].length < 2) return;
  const anim: Anim = { frames, state, frame: 0 };
  anims.set(requestId, anim);
  const timer = $.clock.every(Math.round(1000 / AVATAR_FPS), async () => {
    const frames = anim.frames[anim.state];
    const res =
      frames.length < 2
        ? { deny: "still" }
        : await $.ui.blit({
            requestId,
            key: "avatar",
            source: {
              png: frames[(anim.frame = (anim.frame + 1) % frames.length)]!
            }
          });
    // invariant: a still state, a gone row or a row drawing its alt stops the timer; the next render re-arms it
    if ("deny" in res) {
      timer.cancel();
      anims.delete(requestId);
    }
  });
}

export const register: Register = (on) => {
  // why: replaces the engine's row body; elapsed is computed per render because the engine re-asks the row every ~5s and on status change
  on("ui.render", { component: "AgentRow" }, ($, e) => {
    const { Box, Text, Image } = $.ui.resolve(e);
    const state = AVATAR_STATE[e.props.status] ?? "waiting";
    const frames = avatarFor(e.props.type);
    const anim = anims.get(e.requestId);
    if (e.surface === "terminal") animate($, e.requestId, frames, state);
    return (
      <Box>
        {/* why: pictures draw only on the terminal; the desktop row keeps words alone */}
        {e.surface === "terminal" ? (
          <Image
            key="avatar"
            source={{
              png: frames[state][anim?.state === state ? anim.frame : 0]!
            }}
            columns={2}
            rows={1}
            alt="●"
          />
        ) : null}
        {e.surface === "terminal" ? <Text> </Text> : null}
        {segments(e.props, Date.now()).map((s, i) => (
          <Text key={`s${i}`} color={s.color}>
            {s.text}
          </Text>
        ))}
      </Box>
    );
  });
};
