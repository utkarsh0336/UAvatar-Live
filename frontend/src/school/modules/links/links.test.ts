// The words of module 11 (node --test): what a reviewer found on its pages in Hebrew and Arabic must not come back.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string): Record<string, string> => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf-8"));
const LANGUAGES = ["en", "he", "ar"] as const;
const own = Object.fromEntries(LANGUAGES.map((l) => [l, read(`./texts/${l}.json`)]));
const kit = Object.fromEntries(LANGUAGES.map((l) => [l, read(`../../kit/texts/${l}.json`)]));

test("the button that ends a key for good never has the word of Cancel beside it", () => {
  for (const l of LANGUAGES) assert.notEqual(own[l]["links.keys.revoke"], kit[l]["kit.cancel"], l);
});

const source = (name: string) => readFileSync(new URL(name, import.meta.url), "utf-8");

test("bringing a list in and taking it out have the words of module 18, not those of signing in", () => {
  const lists = (l: (typeof LANGUAGES)[number]) => Object.entries(own[l]).filter(([k]) => /^links\.(lists|start\.lists|admin\.lists|about|note)/.test(k)).map(([, v]) => v).join("\n");
  assert.doesNotMatch(lists("he"), /כניסה|יציאה|להכניס|מכניס|נכנס/);
  assert.doesNotMatch(lists("ar"), /إدخال|إخراج|الداخلة|دخلت/);
  assert.equal(own.he["links.keys.rights"], "הרשאות");
  assert.doesNotMatch(Object.values(own.he).join("\n"), /זכויות|זכות(?!ון)/);
});

test("every question and every fault that the service can say has its words in all three languages", () => {
  const roster = readFileSync(new URL("../../../../../school/modules/links/roster.py", import.meta.url), "utf-8");
  const whys = [...source("./parts.ts").match(/ {2}why:[^;]+;/)![0].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
  assert.ok(whys.length >= 15);
  for (const why of whys) assert.ok(roster.includes(`"${why}"`), `${why} is not asked any more`);
  const fromService = ["slipped_ids", "slipped_emails", "slipped_names", "names_exchanged", "no_classes", "other_school", "class_id", "id_name", "id_email", "id_stranger", "order", "name", "twice", "email", "new_id"];
  for (const l of LANGUAGES) {
    for (const why of [...whys, ...fromService]) assert.ok(own[l][`links.ask.why_${why}`], `${l}: why_${why}`);
    for (const word of ["rows", "yes", "stay", "leave"]) assert.ok(own[l][`links.ask.pick_${word}`], `${l}: pick_${word}`);
    for (const code of ["other_school", "not_a_student"]) assert.ok(own[l][`links.fault.${code}`], `${l}: ${code}`);
  }
});

test("the page of the lists: a .csv reaches the sentence that helps, the kindergarten has a word of the language", () => {
  const lists = source("./lists.tsx");
  assert.match(lists, /accept=\{\[[^\]]*"\.csv"[^\]]*"\.xls"[^\]]*\]\}/);
  assert.doesNotMatch(lists, /"KG"/);
});

test("times are those of the school, not of the computer that looks at them", () => {
  for (const name of ["./lists.tsx", "./pages.tsx"]) {
    for (const line of source(name).split("\n")) for (const m of line.matchAll(/\bdate\((?!string)[^)]*\)/g)) assert.match(m[0], /timeZone/, `${name}: ${m[0]}`);
  }
});

test("no example shows an address that may be wrong", () => {
  assert.doesNotMatch(source("./pages.tsx"), /127\.0\.0\.1|localhost/);
});

test("in Hebrew and Arabic the dot of .xlsx stands before it, not behind it", () => {
  for (const l of ["he", "ar"] as const) for (const [k, v] of Object.entries(own[l])) assert.doesNotMatch(v, /(?<![\u200e\w])\.(?:xlsx|xls|zip|csv)\b/, `${l}: ${k}`);
});
