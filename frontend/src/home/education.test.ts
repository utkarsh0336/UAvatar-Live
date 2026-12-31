import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { educationAddress, SHOW } from "./education.ts";

test("the sign-in for the education module leads to the program on this PC, and online only to an address that was set", () => {
  for (const host of ["127.0.0.1", "localhost", "[::1]"]) assert.equal(educationAddress(undefined, host), SHOW);
  assert.equal(educationAddress(undefined, "example.com"), "");
  assert.equal(educationAddress("", "example.com"), "");
  assert.equal(educationAddress("javascript:alert(1)", "example.com"), "");
  assert.equal(educationAddress("https://school.example.com/", "example.com"), "https://school.example.com/");
  assert.equal(educationAddress("https://school.example.com/", "localhost"), "https://school.example.com/");
});

test("the address on this PC is the one of school/show.py", () => {
  const show = readFileSync(new URL("../../../school/show.py", import.meta.url), "utf8");
  const port = /^SERVICE, PAGE, TRAINER = \d+, (\d+), \d+/m.exec(show)?.[1];
  assert.equal(SHOW, `http://127.0.0.1:${port}/school.html`);
});
