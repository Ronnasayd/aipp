// why: the mod has no DOM or rasterizer, so the bloub SVGs are turned into PNGs once, offline, and kept in assets/, one pack per avatar
// Usage (needs ImageMagick 7 `magick` on PATH; bloub is not on npm, so its engine is bundled from a pinned clone):
//   git clone https://github.com/jeremy-prt/bloub /tmp/bloub && git -C /tmp/bloub checkout b4bb3c1b5f93c7b87a2e8d620f667c4093d97749
//   npm i --prefix /tmp/bloub-build esbuild@0.25.0
//   echo 'export * from "./engine"; export * from "./expressions"; export * from "./skins"' | (cd /tmp/bloub/src/bot && /tmp/bloub-build/node_modules/.bin/esbuild --bundle --format=esm --alias:@=/tmp/bloub/src --outfile=/tmp/bloub-build/bloub.mjs)
//   BLOUB=/tmp/bloub-build/bloub.mjs node scripts/gen-avatars.mjs
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const { BotEngine, EXPRESSION_BY_ID, SHAPE_BY_ID } = await import(
  pathToFileURL(process.env.BLOUB ?? "/tmp/bloub-build/bloub.mjs").href
);

// why: colors follow the `color:` frontmatter of agents/*.agent.md (Catppuccin Latte hues)
// why: bloub's `goutte` shape is left out because the eyes do not fit its narrow body
const AVATARS = {
  "explorer-specialist": ["galet", "#40a02b"],
  "developer-specialist": ["squircle", "#1e66f5"],
  "planner-specialist": ["nuage", "#df8e1d"],
  "reviewer-specialist": ["hexagone", "#8839ef"],
  "qa-specialist": ["triangle", "#d20f39"],
  "devops-specialist": ["capsule", "#fe640b"],
  "design-specialist": ["galet", "#ea76cb"],
  "data-specialist": ["cercle", "#04a5e5"],
  "pmo-specialist": ["squircle", "#dce0e8"],
  default: ["cercle", "#d97757"]
};
const STATES = {
  working: ["neutre", "attentif", "curieux", "excite", "mefiant", "colere"],
  waiting: ["blase", "somnolent", "timide"],
  blocked: ["surpris", "triste", "effraye", "confus"],
  done: ["heureux", "hilare", "fier"]
};
const INK = "#151515";
const PX = 32;
// invariant: LOOP matches AVATAR_LOOP in hooks/avatars.ts
// why: frames of one expression; the body and gaze repeat on it, so the mod can replay or chain loops without a jump
const LOOP = 12;
// why: the last frame is closed, so the change to the next expression is hidden behind the lids
const BLINK_FRAMES = new Set([9, LOOP - 1]);
// why: bloub's own margin leaves room for rings that are never drawn here
const HALF_VIEW = 122;
// why: eyes grow to stay readable at 32 px, up to the size where the pair would touch
const EYE_SCALE = 1.25;
const MAX_EYE = { w: 0.44, h: 0.6 };
// why: bloub looks so far aside that a swept eye would cross the outline
const GAZE_SCALE = 0.6;
const SWEEP = { yaw: 7, pitch: 4 };
const BOB = 4;
// invariant: the engine is always sampled at this instant (no blink of its own), so motion comes only from `phase`
const STILL_TIME = 1;

const dir = mkdtempSync(join(tmpdir(), "avatar-"));

function expressionAt(id, phase) {
  const base = EXPRESSION_BY_ID.get(id);
  const a = (2 * Math.PI * phase) / LOOP;
  return {
    ...base,
    gaze: {
      ...base.gaze,
      yaw: GAZE_SCALE * base.gaze.yaw + SWEEP.yaw * Math.cos(a),
      pitch: GAZE_SCALE * base.gaze.pitch + SWEEP.pitch * Math.sin(2 * a)
    },
    eyes: base.eyes.map((eye) => ({
      ...eye,
      w: Math.min(eye.w * EYE_SCALE, MAX_EYE.w),
      h: Math.min(eye.h * EYE_SCALE, MAX_EYE.h),
      open: BLINK_FRAMES.has(phase) ? 0 : eye.open
    }))
  };
}

function frame(shape, color, ids, f) {
  const svg = join(dir, "frame.svg");
  const phase = f % LOOP;
  const id = ids[Math.floor(f / LOOP)];
  const { bodyPath, eyes } = new BotEngine(
    100,
    "idle",
    SHAPE_BY_ID.get(shape).radii,
    expressionAt(id, phase)
  ).sample(STILL_TIME);
  const top = -HALF_VIEW + BOB * Math.sin((2 * Math.PI * phase) / LOOP);
  writeFileSync(
    svg,
    `<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="${-HALF_VIEW} ${top} ${2 * HALF_VIEW} ${2 * HALF_VIEW}"><path d="${bodyPath}" fill="${color}"/>${eyes
      .map((e) => `<path d="${e.d}" transform="${e.matrix}" fill="${INK}"/>`)
      .join("")}</svg>`
  );
  return execFileSync("magick", [
    "-background",
    "none",
    svg,
    "-resize",
    `${PX}x${PX}`,
    "-strip",
    // why: a flat body, its eyes and their soft edges need few colors, and a palette halves the packs
    "+dither",
    "-colors",
    "32",
    "-depth",
    "8",
    "-define",
    "png:compression-level=9",
    "-define",
    "png:exclude-chunks=bKGD,cHRM,gAMA,date,tIME",
    "png:-"
  ]).toString("base64");
}

const assets = new URL("../assets/", import.meta.url);
mkdirSync(assets, { recursive: true });
for (const [type, [shape, color]] of Object.entries(AVATARS)) {
  const pack = {};
  for (const [state, ids] of Object.entries(STATES))
    pack[state] = Array.from({ length: ids.length * LOOP }, (_, f) =>
      frame(shape, color, ids, f)
    );
  writeFileSync(
    new URL(`${type}.json`, assets),
    `${JSON.stringify(pack, null, 1)}\n`
  );
}
rmSync(dir, { recursive: true });
