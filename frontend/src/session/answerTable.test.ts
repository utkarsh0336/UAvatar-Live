import assert from "node:assert/strict";
import { test } from "node:test";
import { readTable } from "./answerTable.ts";

const good = { type: "table", title: "Sizes", head: ["Size", "Code"], rows: [["S", "A1"], ["M", "A2"]], turn_id: 3 };

test("a table of the server is read as it is", () => {
  assert.deepEqual(readTable(good), { title: "Sizes", head: ["Size", "Code"], rows: [["S", "A1"], ["M", "A2"]], turnId: 3 });
});

test("the limits are 60 rows and 3 columns", () => {
  const rows = (n: number) => Array.from({ length: n }, () => ["a", "b"]);
  assert.equal(readTable({ ...good, rows: rows(60) })?.rows.length, 60);
  assert.equal(readTable({ ...good, rows: rows(61) }), null);
  assert.ok(readTable({ ...good, head: ["a", "b", "c"], rows: [["1", "2", "3"]] }));
  assert.equal(readTable({ ...good, head: ["a", "b", "c", "d"], rows: [["1", "2", "3", "4"]] }), null);
});

test("anything else than whole rows of texts is no table", () => {
  for (const bad of [{ title: 1 }, { head: "Size" }, { head: [] }, { rows: [] }, { rows: [["S"]] }, { rows: [["S", 2]] }, { rows: ["SA"] }, { rows: null }, { turn_id: "3" }])
    assert.equal(readTable({ ...good, ...bad }), null, JSON.stringify(bad));
});
