/**
 * node --test: everybody can use the pages, also without hearing, without a mouse and without a steady hand. Read from the code of every page, so a new page is caught on the
 * day it is written; the walks `scripts/school/keys.mjs`, `access.mjs` and `reads.mjs` try the same in a browser.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";

const school = join(import.meta.dirname, "..");
const files = (readdirSync(school, { recursive: true }) as string[]).map((f) => f.replaceAll("\\", "/")).filter((f) => !/\.test\.ts$/.test(f));
const read = (file: string) => readFileSync(join(school, file), "utf8");
const bare = (code: string) => code.replace(/\/\*[^]*?\*\//g, ""); // without the remarks
const pages = files.filter((f) => /\.tsx?$/.test(f)).map((file) => ({ file, code: bare(read(file)) })), sheets = files.filter((f) => f.endsWith(".css")).map((file) => ({ file, code: bare(read(file)) }));
const has = (what: RegExp) => pages.filter((p) => what.test(p.code)).map((p) => p.file).sort();

test("no alert is only heard: the pages have no signal tone, and the voice of a class has its words and a sign beside it", () => {
  assert.ok(pages.length > 100 && sheets.length > 10, "the pages were not found");
  assert.deepEqual(has(/createOscillator|navigator\.vibrate|["'`/][\w-]+\.(mp3|wav|ogg)["'`]/), [], "a tone of the page itself: it needs a sign on the screen, and then a line in this test");
  const stage = read("modules/classroom/Lesson.tsx").split("export function Stage(")[1].split("\nexport ")[0];
  assert.match(stage, /\{caption && <Offered name="access\.Captions"/, "who does not hear the voice of a class reads it on the stage");
  assert.ok(has(/<Stage lesson=/).some((f) => f.startsWith("modules/st/")) && has(/<Stage lesson=/).some((f) => f.startsWith("modules/classroom/")), "the same stage on the big screen and on the device of a student");
  assert.match(read("modules/access/offers.tsx"), /c\.sounds && \(\s*<span className="ac-caption__sign"[^]{0,200}<Icon name="voice"/, "the sign that somebody speaks");
  assert.match(read("modules/access/help.ts"), /captions: \{ on: true,[^}]*sounds: true/, "captions and the sign are on from the start");
  assert.match(read("kit/ui.tsx"), /role=\{kind === "bad" \? "alert" : "status"\}/, "what a page says stands on the screen, and a screen reader says it too");
});

test("whoever uses a screen reader finds the way: a menu with a name, the place where one is, a jump to the content, a name for every picture that is a button", () => {
  const frame = read("kit/Frame.tsx"), menus = frame.match(/<nav\b[^>]*>/g) ?? [];
  assert.ok(menus.length >= 2 && menus.every((m) => m.includes("aria-label=")), menus.join());
  assert.ok((frame.match(/aria-current=\{tab === now \? "page" : undefined\}/g) ?? []).length >= 2);
  assert.match(frame, /className="ks-skip" href="#content"/);
  assert.match(frame, /<main id="content"[^>]*aria-label=\{title\}/);
  for (const { file, code } of pages) for (const [tag] of code.matchAll(/<img\b(?:[^<>]|=>)*>/g)) assert.match(tag, /\balt=|\{\.\.\./, `${file}: a picture without words: ${tag.slice(0, 120)}`);
});

test("everything works with the keyboard: no click on a thing that is no button, no order of its own, and the ring is always seen", () => {
  for (const { file, code } of pages) {
    for (const [tag] of code.matchAll(/<(?:div|span|li|tr|td|p|img|section|article|svg|g|rect|path)\b(?:[^<>]|=>)*?\bonClick=(?:[^<>]|=>)*>/g))
      assert.ok(/aria-hidden="true"/.test(tag) || (/role=/.test(tag) && /tabIndex=/.test(tag) && /onKey/.test(tag)), `${file}: only a mouse can press this: ${tag.slice(0, 140)}`);
    assert.doesNotMatch(code, /tabIndex=(?:\{|")[1-9]/, `${file}: an order of its own for the keyboard`);
  }
  // a place to stand for the keyboard after a step (a heading, the page) needs no ring; the big round button of a class has it on the circle inside
  const PLACE = /main|h2|\.box-held__now|\.sy-log|\.st-round:focus-visible/;
  for (const { file, code } of sheets) for (const [, who, what] of code.matchAll(/([^{}]+)\{([^{}]*outline: ?(?:none|0)\b[^{}]*)\}/g))
    for (const one of who.split(/,(?![^(]*\))/)) assert.ok(PLACE.test(one) || /box-shadow: var\(--uav-focus-ring/.test(what), `${file}: ${one.trim()} hides the ring of the keyboard`);
});

test("no steady hand is needed: no double or right click, whatever is dragged, drawn or held has a button or a key too, and buttons are large", () => {
  assert.deepEqual(has(/onDoubleClick|onContextMenu|onAuxClick/), [], "a double or a right click is no way for everybody");
  const other: Record<string, RegExp> = {
    "kit/ui-more.tsx": /type="file"/,
    "modules/knowledge/pages.tsx": /type="file"/,
    "modules/studio/Fresh.tsx": /type="file"/,
    "modules/library/Books.tsx": /<MoveWindow/, // dragged into a folder, or "Move" in the window of the thing
    "modules/te/Live.tsx": /te\.live\.type_line/, // drawn on the board, or typed
    "modules/classroom/Room.tsx": /onKeyDown:[^]*onKeyUp:[^]*onClick:/, // held, or pressed once, or a key
  };
  const moved = has(/\b(onDrop|onDragOver|onDragStart|draggable|onPointerDown|onPointerMove|onTouchStart|onTouchMove|onMouseDown|onWheel)\b/);
  for (const file of moved) assert.ok(other[file]?.test(read(file)), `${file}: dragged, drawn or held, and no other way is named in this test`);
  const touch = Number(/--uav-touch: (\d+)px/.exec(readFileSync(join(school, "../theme.css"), "utf8"))![1]), own = readFileSync(join(school, "../styles.css"), "utf8"), kit = read("kit/kit.css");
  const high = (sheet: string, rule: string) => {
    const at = sheet.indexOf(`${rule} {`), [, px] = /min-height: (var\(--uav-touch\)|\d+px)/.exec(sheet.slice(at, sheet.indexOf("}", at))) ?? [];
    return at < 0 || !px ? 0 : px.startsWith("var") ? touch : parseInt(px);
  };
  assert.ok(high(own, ".uav-btn") >= 44, `a button is ${high(own, ".uav-btn")} high`);
  for (const rule of [".ks-btn--small", ".ks-tab", ".ks-check"]) assert.ok(high(kit, rule) >= 40, `${rule} is ${high(kit, rule)} high`);
});

test("whoever signs out, by whichever button, leaves nothing on the device: the drafts, the key and the lesson go only with the mark of kit/leave.ts", () => {
  for (const { file, code } of pages) {
    if (code.includes('"/people/sign-out-everywhere"')) assert.match(code, /sign-out-everywhere"\)[^\n]{0,40}signOut\(/, `${file}: after "on all devices" this one is cleared too`);
    for (const line of code.split("\n").filter((l) => /people\/sign-out"/.test(l))) assert.ok(/new Leaving\(/.test(line) || /removeItem\(COMES\)/.test(line), `${file}: signs out past kit/leave.ts: ${line.trim().slice(0, 120)}`); // COMES: a sign-in that was not finished
  }
});
