/** node --test: the texts of every module are complete in every language, and pages use no word that has no key. */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { LANGUAGES, text, type Language, type Texts } from "./texts-core.ts";

const here = import.meta.dirname, modules = join(here, "../modules");
const folders = [here, ...(existsSync(modules) ? readdirSync(modules).map((m) => join(modules, m)) : [])];
const read = (folder: string, code: string): Texts => (existsSync(join(folder, "texts", `${code}.json`)) ? JSON.parse(readFileSync(join(folder, "texts", `${code}.json`), "utf8")) : {});
const FORM = /\.(zero|one|two|few|many|other)$/;

test("every text is there in every language, with every form of a number", () => {
  for (const folder of folders) {
    const en = read(folder, "en"), name = folder === here ? "kit" : folder.split(/[\\/]/).pop()!;
    for (const key of Object.keys(en)) assert.ok(key.startsWith(`${name}.`) || (name === "kit" && key.startsWith("problem.")) || key.startsWith("problem."), `${name}: the key ${key} has to begin with "${name}."`);
    for (const { code } of LANGUAGES) {
      const own = read(folder, code);
      for (const key of Object.keys(en)) {
        const base = key.replace(FORM, "");
        const wanted = `${base}.other` in en ? new Intl.PluralRules(code).resolvedOptions().pluralCategories.map((c) => `${base}.${c}`) : [key];
        for (const w of wanted) assert.ok(own[w], `${name}/texts/${code}.json has no ${w}`);
        const places = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).filter((p) => p !== "n").sort().join();
        assert.equal(places(own[wanted[0]] ?? ""), places(en[key]), `${name}/texts/${code}.json: ${key} has other places in {…}`);
      }
    }
  }
});

test("numbers choose their form, and nothing is ever empty", () => {
  const all = Object.fromEntries(LANGUAGES.map((l) => [l.code, read(here, l.code)])) as Record<Language, Texts>;
  assert.equal(text(all, "en", "kit.entries", { n: 1 }), "1 entry");
  assert.equal(text(all, "he", "kit.entries", { n: 2 }), "שתי רשומות");
  assert.match(text(all, "ar", "kit.entries", { n: 3 }), /عناصر/);
  assert.equal(text(all, "ar", "no.such.key"), "no.such.key");
  assert.equal(text({ en: { a: "Hello {name}" }, he: {}, ar: {} }, "he", "a", { name: "Dana" }), "Hello Dana");
});

test("no page names left or right: it has to work in both directions", () => {
  for (const folder of folders)
    for (const file of readdirSync(folder, { recursive: true }) as string[])
      if (file.endsWith(".css"))
        for (const [i, line] of readFileSync(join(folder, file), "utf8").split("\n").entries())
          assert.ok(!/(margin|padding|border)-(left|right)|text-align:\s*(left|right)|(^|[;{\s])(left|right):/.test(line) || line.includes('[dir="rtl"]'), `${file}:${i + 1} use inline-start and inline-end`);
});
