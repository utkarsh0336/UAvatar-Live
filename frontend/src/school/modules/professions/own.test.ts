import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { match } from "../../kit/router.ts";

const read = (name: string) => readFileSync(new URL(name, import.meta.url), "utf-8");

test("the link of a profession opens the page of that profession", () => {
  const linked = read("./Own.tsx").match(/href=\{`(\/professions\/talk[^`]*)`\}/)?.[1];
  assert.ok(linked, "the page Professional links to the talk");
  const address = linked.replace("${p.id}", "0192-abc"), paths = [...read("./pages.tsx").matchAll(/path: "([^"]+)"/g)].map((m) => m[1]);
  const found = paths.map((path) => match(path, address)).find(Boolean);
  assert.equal(found?.id, "0192-abc", `${address} gives no id to the page`);
});

test("no effect gives back what a scroll gives back: in a new Chrome that is a promise, and the page falls down", () => {
  const root = new URL("../../", import.meta.url), bad = [];
  for (const file of globSync("**/*.tsx", { cwd: root })) {
    const text = readFileSync(new URL(file.replaceAll("\\", "/"), root), "utf-8");
    for (const [whole] of text.matchAll(/useEffect\(\(\) => (?!void )[^{\n]*\.scroll\w*\(/g)) bad.push(`${file}: ${whole}`);
  }
  assert.deepEqual(bad, []);
});
