import assert from "node:assert/strict";
import { test } from "node:test";
import { choose, fits, some, was, type Line } from "./find.ts";
import { blocks, parts } from "./read.ts";

const line = (more: Partial<Line>): Line => ({ no: 1, section: "2.1", wanted: "", before: "Open", tasks: [], modules: [], plan: "", state: "open", said: "open", evidence: "", ...more });

test("the search finds every word that stands in a line", () => {
  const l = line({ no: 48, section: "13, A1.3", wanted: "Up 99.5 % of the time", tasks: ["14.2", "5.1"], modules: [14, 5], evidence: "see M20, branch of M4, 83 lines" });
  for (const w of ["99.5", "M05", "m5", "M14", "M20", "M4", "A1", "a1.3", "13", "14.2", "48", "83", "branch", "open", " time ", ""]) assert.ok(fits(l, w), w);
});

test("a number is found as a whole", () => {
  const l = line({ no: 48, section: "14.2", tasks: ["14.2"], modules: [14], wanted: "99.5 %, 1.300 students, x25" });
  for (const w of ["4.2", "4", "14.25", "5", "99", "300", "25", "M4", "M1", "A1"]) assert.ok(!fits(l, w), w);
  assert.ok(fits(l, "14"), "a section with its parts");
  assert.ok(!fits(line({ section: "A10.1" }), "A1"), "A1 is not A10");
});

test("a state and a word together", () => {
  const lines = [line({ no: 1, state: "works", wanted: "classes" }), line({ no: 2, wanted: "classes" }), line({ no: 3, wanted: "reports" })];
  assert.deepEqual(choose(lines, "open", "classes").map((l) => l.no), [2]);
  assert.deepEqual(choose(lines, "all", "").length, 3);
});

test("the words of 26 December have a text; another word stays as it is", () => {
  assert.equal(was("Partly"), "partly");
  assert.equal(was(" Not planned "), "not_planned");
  assert.equal(was("waits for a lawyer"), null);
});

test("a long list of numbers is cut short and says so", () => {
  assert.equal(some([7, 12], String), "7, 12");
  assert.equal(some(Array.from({ length: 13 }, (_, i) => i + 1), String), "1, 2, 3, 4, 5, 6, 7, 8, 9, 10 … (+3)");
});

test("the little Markdown of a guide", () => {
  assert.deepEqual(blocks("# A\n\nText.\n\n1. One\n2. Two\n\n- Point\n"), [
    { kind: "h2", text: "A" }, { kind: "p", text: "Text." }, { kind: "ol", items: ["One", "Two"] }, { kind: "ul", items: ["Point"] },
  ]);
  assert.deepEqual(parts("Open [Classroom](#/classroom) with `python -m school`."), [
    "Open ", { name: "Classroom", path: "/classroom" }, " with ", { code: "python -m school" }, ".",
  ]);
});
