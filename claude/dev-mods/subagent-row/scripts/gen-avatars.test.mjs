// why: runs under `node --test scripts/gen-avatars.test.mjs` (needs ImageMagick 7), since the mod test sandbox cannot decode a PNG
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const source = readFileSync(
  new URL("../hooks/avatars.ts", import.meta.url),
  "utf8"
);
const working = [
  ...source.matchAll(/^ {2}"?([\w-]+)"?: \{\n {4}working: \[\n([^\]]+)\]/gm)
].map(([, type, frames]) => [type, JSON.parse(`[${frames}]`)]);

// why: the eyes are the only near-black opaque pixels, so their count collapses when the lids close
function eyePixels(png) {
  const rgba = execFileSync("magick", ["png:-", "-depth", "8", "rgba:-"], {
    input: Buffer.from(png, "base64")
  });
  let count = 0;
  for (let i = 0; i < rgba.length; i += 4)
    if (rgba[i + 3] > 200 && Math.max(...rgba.subarray(i, i + 3)) < 70) count++;
  return count;
}

test("every avatar is covered", () => assert.equal(working.length, 10));

for (const [type, frames] of working)
  test(`${type} blinks twice per working loop`, () => {
    const eyes = frames.map(eyePixels);
    const open = Math.max(...eyes);
    const closed = eyes.flatMap((n, f) => (n < open / 2 ? [f] : []));
    assert.deepEqual(closed, [9, 11], `eye pixels per frame: ${eyes}`);
  });
