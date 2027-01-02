// why: runs under `node --test scripts/gen-avatars.test.mjs` (needs ImageMagick 7), since the mod test sandbox cannot decode a PNG
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

const PX = 32;
// why: brighter than any eye pixel that matters, darker than the soft edge of the darkest body
const EYE_LIGHT = 110;
const LOOP = 12;
// why: the last frame is closed, so the next loop opens the eyes on a new expression
const BLINKS = [9, 11];
const EXPRESSIONS = { working: 6, waiting: 3, blocked: 4, done: 3 };

const assets = new URL("../assets/", import.meta.url);
const avatars = readdirSync(assets).map((file) => [
  file.replace(".json", ""),
  JSON.parse(readFileSync(new URL(file, assets), "utf8"))
]);

// why: the eyes are the only near-black opaque pixels, so their darkness collapses when the lids close
function eyeInk(loop) {
  // why: one process per loop, its frames stacked in a column
  const size = PX * PX * 4;
  const rgba = execFileSync(
    "magick",
    [
      ...loop.map((png) => `inline:data:image/png;base64,${png}`),
      "-append",
      "-depth",
      "8",
      "rgba:-"
    ],
    { maxBuffer: 2 * size * LOOP }
  );
  assert.equal(rgba.length, size * loop.length);
  return loop.map((_, f) => {
    const frame = rgba.subarray(f * size, (f + 1) * size);
    const alpha = (i) => frame[i + 3] ?? 0;
    let ink = 0;
    for (let i = 0; i < size; i += 4) {
      const light = Math.max(...frame.subarray(i, i + 3));
      if (alpha(i) <= 200 || light >= EYE_LIGHT) continue;
      ink += EYE_LIGHT - light;
      for (const step of [-4 * PX, -4, 4, 4 * PX])
        assert.ok(
          alpha(i + step) > 100,
          `an eye leaves the body in frame ${f} at pixel ${i / 4}`
        );
    }
    return ink;
  });
}

test("the mod expects exactly the packs on disk", () => {
  const source = readFileSync(
    new URL("../hooks/avatars.ts", import.meta.url),
    "utf8"
  );
  assert.match(source, new RegExp(`AVATAR_LOOP = ${LOOP};`));
  const listed = source.match(/PACKS = new Set\(\[([^\]]+)\]/)[1];
  assert.deepEqual(
    [...listed.matchAll(/"([^"]+)"/g)].map((m) => m[1]).sort(),
    avatars.map(([type]) => type).sort()
  );
});

for (const [type, states] of avatars)
  for (const [state, expressions] of Object.entries(EXPRESSIONS))
    test(`${type} blinks through ${expressions} expressions while ${state}`, () => {
      const frames = states[state];
      assert.equal(frames.length, expressions * LOOP);
      const loops = Array.from({ length: expressions }, (_, i) =>
        frames.slice(i * LOOP, (i + 1) * LOOP)
      );
      assert.equal(new Set(loops.map((l) => l[0])).size, expressions);
      for (const [i, loop] of loops.entries()) {
        const ink = eyeInk(loop);
        for (const f of BLINKS)
          assert.ok(
            ink[f] < ink[f - 1] && ink[f] < ink[(f + 1) % LOOP],
            `expression ${i}, eye ink per frame: ${ink}`
          );
      }
    });
