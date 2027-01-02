import type { EngineInterface } from "claude-code";

export const AVATAR_FPS = 8;
// invariant: matches LOOP in scripts/gen-avatars.mjs, which draws the packs in assets/
export const AVATAR_LOOP = 12;

export type AvatarState = "working" | "waiting" | "blocked" | "done";

/** The PNG frames (base64) of each state: one loop of AVATAR_LOOP frames per expression. */
export type Frames = Record<AvatarState, readonly string[]>;

// why: a fixed list, so an agent type never becomes part of a path
const PACKS = new Set([
  "data-specialist",
  "default",
  "design-specialist",
  "developer-specialist",
  "devops-specialist",
  "explorer-specialist",
  "planner-specialist",
  "pmo-specialist",
  "qa-specialist",
  "reviewer-specialist"
]);

const loaded = new Map<string, Promise<Frames | undefined>>();

/** The avatar of an agent type, read from its pack on first use; undefined when the pack cannot be read. */
export function avatarFor(
  $: EngineInterface,
  type: string
): Promise<Frames | undefined> {
  const name = PACKS.has(type) ? type : "default";
  let frames = loaded.get(name);
  if (!frames) {
    frames = $.fs
      .read(`${$.plugin.root}/assets/${name}.json`)
      .then((text) => JSON.parse(text) as Frames)
      .catch((error) => {
        $.ui.log(`avatar ${name}: ${error}`, { to: "debug" });
        return undefined;
      });
    loaded.set(name, frames);
  }
  return frames;
}
