import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { JARVIS, moduleCards } from "./moduleCards.ts";

const went = (open: string[] | undefined, education: boolean, video = true) => moduleCards(open, education, () => video).map((m) => `${m.title}, ${m.who}: ${m.go}, ${m.state}`);

test("three modules, each with its avatar, and a card promises only what works", () => {
  assert.deepEqual(went(["nancy", JARVIS], true), ["Sales, Nancy: call, Video call", "Education, Eitan: sign-in, Preview", "Training, Jarvis: call, Video call"]);
  assert.deepEqual(went(undefined, false, false), ["Sales, Nancy: call, Voice call", "Education, Eitan: ask, In the making", "Training, Jarvis: avatars, In the making"]);
  assert.deepEqual(went([JARVIS], false).map((x) => x.split(": ")[1]), ["avatars, Closed right now", "ask, In the making", "call, Video call"]);
});

test("the profile with this id is Jarvis, and not the teacher Eitan", () => {
  const profile = JSON.parse(readFileSync(new URL(`../profiles/${JARVIS}.json`, import.meta.url), "utf8"));
  assert.deepEqual([profile.id, profile.name, profile.portrait.url], [JARVIS, "Jarvis", "/local-media/jarvis.jpg"]);
});
