import { expect, test } from "claude-code/testing";

import { parseAnsi, splitIcons } from "../hooks/register";

const FOLDER = "";

test("parseAnsi keeps colors and OSC 8 links per segment", () => {
  const out =
    "\x1b[38;2;195;232;141m\x1b]8;;file:///tmp/a\x07ab\x1b]8;;\x07\x1b[0m cd\n";
  expect(parseAnsi(out)).toEqual([
    [{ text: "ab", color: "#c3e88d", href: "file:///tmp/a" }, { text: " cd" }]
  ]);
});

test("splitIcons cuts Nerd Font glyphs out of the text", () => {
  expect(splitIcons(`${FOLDER} aipp`)).toEqual([
    { icon: FOLDER },
    { text: " aipp" }
  ]);
  expect(splitIcons("plain")).toEqual([{ text: "plain" }]);
});
