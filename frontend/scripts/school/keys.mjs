/**
 * The school platform with the keyboard alone: Tab, Shift+Tab, Enter, Space, the arrows and Esc, and no click. Each way goes as a person would go it, and at every stop
 * the program looks: does it have a name, can the focus be seen (a line of 3:1), is it free of everything that lies over the page, is it 24 x 24 px large, does the order
 * follow the page, does a window take the focus, close with Esc and give the focus back, and is the focus still somewhere after every press.
 *
 *   node scripts/school/keys.mjs                      all ways, English
 *   node scripts/school/keys.mjs class teach --ar     only these, in Arabic (--he Hebrew, --phone 390 px)
 *
 * It needs the pages and the service with the practice data (docs/school/START.md). The class of the ways "class" and "teach" is a practice lesson that it begins and ends
 * itself. The way "quiz" leaves one closed practice quiz behind, as access.mjs does. "add" shows the whole way, but the service is not asked: nobody is added.
 */
import { BASE, COMPUTER, PHONE, calm, faults, open, start, tabs, visit } from "./a11y.mjs";

const SERVICE = process.env.API_URL ?? "http://127.0.0.1:8950";
const asked = process.argv.slice(2).filter((x) => !x.startsWith("--")), flag = (x) => process.argv.includes(`--${x}`);
const language = flag("he") ? "he" : flag("ar") ? "ar" : "en", rtl = language !== "en", viewport = flag("phone") ? PHONE : COMPUTER;
/** The words of the pages in this language, as a pattern of the whole name or of its beginning. */
const texts = Object.assign({}, ...(await Promise.all(["kit", "modules/st", "modules/te", "modules/sm", "modules/um", "modules/people", "modules/access", "modules/learning"].map(async (m) => (await import(`../../src/school/${m}/texts/${language}.json`, { with: { type: "json" } })).default))));
const safe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const say = (key) => { const s = texts[key]; if (s === undefined) throw new Error(`no text ${key}`); return new RegExp(`^${s.split(/\{\w+\}/).map(safe).join(".*")}`); };
const ask = async (who, method, path, body) => {
  const r = await fetch(SERVICE + path, { method, headers: { "X-Stand-In": who, "content-type": "application/json" }, body: body && JSON.stringify(body) });
  const text = await r.text();
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${text.slice(0, 200)}`);
  return text ? JSON.parse(text) : undefined;
};

let wrong = 0, looked = 0;
const call = (s) => (s ? `"${s.name.slice(0, 60)}" (${s.path.split(" > ").pop()})` : "nothing");
/** One way: `go` gets a hand that has only keys. */
async function way(browser, name, who, path, go) {
  const t = Date.now(), { page, context, bad } = await open(browser, who, path, { language, viewport, touch: flag("phone") }), had = new Set(), openers = [];
  let steps = 0;
  const no = (x) => { const s = String(x); if (had.has(s)) return; had.add(s); wrong++; console.log(`   x ${s}`); };
  const now = () => page.evaluate(() => window.a11y.stop());
  const look = (stops, back) => { looked += stops.length; faults(back ? [...stops].reverse() : stops, { rtl }).forEach(no); };
  const hand = {
    page, no, who,
    /** With Tab to the thing of this name. What stands under the focus already is not left. */
    async to(what, { back = false, most = 90, again = false } = {}) {
      const want = what instanceof RegExp ? what : say(what), key = back ? "Shift+Tab" : "Tab", stops = [];
      let s = again ? null : await now(), first;
      if (s && want.test(s.name)) return s;
      for (let i = 0, empty = 0; i < most; i++) {
        await page.keyboard.press(key);
        s = await now();
        if (!s) { if (++empty > 3) break; continue; }
        if (s.id === first) break;
        first ??= s.id;
        stops.push(s);
        if (want.test(s.name)) return look(stops, back), s;
      }
      look(stops, back);
      throw new Error(`not reached with ${key}: ${want} among ${stops.map((x) => `"${x.name.slice(0, 30)}"`).join(", ").slice(0, 900)}`);
    },
    /** A press, and a moment for what it does. The focus must be somewhere afterwards. */
    async press(key = "Enter", wait = 500) {
      const before = await now(), windows = await page.locator("dialog[open]").count();
      steps++;
      await page.keyboard.press(key);
      await page.waitForTimeout(wait);
      await page.waitForFunction(() => !document.querySelector(".ks-busy"), undefined, { timeout: 12_000 }).catch(() => undefined);
      const after = await now();
      if (!after) no(`after ${key} on ${call(before)} nothing has the focus`);
      const open = await page.locator("dialog[open]").count();
      if (open > windows) openers.push(before);
      if (open && !(await page.evaluate(() => document.activeElement?.closest("dialog[open]")))) no(`a window is open and the focus is behind it, after ${key} on ${call(before)}`);
      return after;
    },
    /** To it, and a press. */
    async on(what, key = "Enter", wait) { await hand.to(what); return hand.press(key, wait); },
    async type(words) { await page.keyboard.type(words, { delay: 12 }); },
    /** The next one of a list field whose words fit. */
    async choose(field, want) {
      await hand.to(field);
      for (let i = 0; i < 40; i++) { if (want.test(await page.evaluate(() => document.activeElement.selectedOptions?.[0]?.textContent ?? ""))) return; await page.keyboard.press("ArrowDown"); }
      throw new Error(`no ${want} in the field ${field}`);
    },
    /** Esc closes the window on top, and the focus is back at what opened it. */
    async esc() {
      const n = await page.locator("dialog[open]").count(), from = openers.pop();
      steps++;
      await page.keyboard.press("Escape");
      await page.waitForTimeout(450);
      if ((await page.locator("dialog[open]").count()) >= n) return no("Esc does not close the window");
      const s = await now();
      if (!s) no(`after Esc nothing has the focus (it was opened by ${call(from)})`);
      else if (from && s.id !== from.id && s.name !== from.name) no(`after Esc the focus is at ${call(s)} and not at ${call(from)}`);
    },
    /** The whole page or window once round: nothing is out of reach, nothing holds the focus, nothing is for the mouse only. */
    async round() {
      const want = await page.evaluate(() => window.a11y.wanted()), only = await page.evaluate(() => window.a11y.mouseOnly()), stops = await tabs(page), got = new Set(stops.map((s) => s.id));
      const radios = new Set(await page.evaluate((ids) => ids.map((i) => window.a11y.radio(i)), stops.filter((s) => s.type === "radio").map((s) => s.id)));
      look(stops);
      want.filter((w) => !got.has(w.id) && !(w.radio && radios.has(w.radio))).forEach((w) => no(`out of reach of the Tab key: ${w.path} "${w.name.slice(0, 50)}"`));
      only.forEach((x) => no(`only for the mouse: ${x}`));
      if (stops.length && !stops.again) no("the Tab key does not come round");
      return stops;
    },
    /** These words are on the page, shown or for a screen reader. */
    async there(what, wait = 8000) {
      const want = what instanceof RegExp ? what : say(what), source = want.source.replace(/^\^/, "");
      await page.waitForFunction((s) => new RegExp(s).test((document.querySelector("dialog[open]") ?? document.body).textContent.replace(/\s+/g, " ")) || new RegExp(s).test(document.body.innerText.replace(/\s+/g, " ")), source, { timeout: wait }).catch(() => no(`not there: ${want}`));
    },
    async visit(p) { await visit(page, p); openers.length = 0; },
  };
  const before = wrong;
  try { await go(hand); } catch (e) { no(`the way ends here: ${e.message.slice(0, 1100)}`); }
  bad.forEach(no);
  await context.close();
  console.log(`${wrong === before ? "ok" : "--"} ${name}: ${steps} presses${wrong === before ? "" : `, ${wrong - before} wrong`}, ${Math.round((Date.now() - t) / 1000)} s`);
}

/** A practice lesson of Haifa that runs, for the ways in a class. */
async function aClass() {
  const T = "teacher@haifa", today = await ask(T, "GET", "/classroom/today"), group = today.classes.find((k) => k.name === "8A");
  const session = await ask(T, "POST", "/classroom/sessions", { class_id: group.id, lesson_id: today.lessons[0].id, avatar_id: today.avatars[0]?.id });
  await ask(T, "POST", `/classroom/sessions/${session.id}/do`, { what: "start" });
  return { id: session.id, group, end: () => ask(T, "POST", `/classroom/sessions/${session.id}/do`, { what: "end" }).catch(() => undefined) };
}

const WAYS = {
  async door(b) {
    await way(b, "sign in", "", "/", async (h) => {
      await h.round();
      await h.to("people.login");
      await h.type("nobody@example.org");
      await h.to("people.password");
      await h.type("not the password");
      await h.press("Enter", 1200);
      const said = await h.page.evaluate(() => [...document.querySelectorAll("[role=alert], [aria-live=assertive]")].map((e) => e.textContent.trim()).filter(Boolean).join(" "));
      if (!said) h.no("a wrong password is not said aloud");
      await h.on("people.forgot");
      await h.on("people.way_card");
      await h.to("people.start_code");
      await h.on("people.way_password");
      await h.on("people.practice_all");
      await h.round();
      await h.esc();
      await h.on(say("kit.mod.st"), "Space", 1500);
      await h.there("st.home.join");
    });
  },
  async student(b) {
    await way(b, "student: home, a code, quizzes, settings", "student1@cedar", "/st", async (h) => {
      await h.on("st.home.code");
      await h.round();
      await h.esc();
      await h.to("kit.to_content", { back: true });
      await h.press();
      await h.on(say("kit.tab.st.quiz"), "Enter", 900);
      await h.visit("/st/settings");
      await h.round();
      await h.on(new RegExp(safe(texts["kit.account"])), "Space");
      await h.press("Escape");
    });
  },
  async class(b) {
    const c = await aClass();
    try {
      await way(b, "student: in the class", "student3@haifa", `/st/class/${c.id}`, async (h) => {
        const { page } = h;
        await page.waitForTimeout(800);
        if (await page.getByRole("button", { name: say("st.home.join") }).count()) await h.on("st.home.join", "Enter", 2500);
        await page.locator(".st-call__bar").waitFor();
        await h.to("st.call.ask");
        await h.to("st.call.hand");
        await h.press("Space");
        await h.to("st.call.hand_up");
        await h.press("Space");
        await h.to("st.people.title", { back: true });
        await h.press();
        await h.press("Escape");
        await h.on("st.call.more");
        await h.press("Escape");
        if (!say("st.call.more").test((await page.evaluate(() => window.a11y.stop()))?.name ?? "")) h.no("Esc in the menu More does not give the focus back");
        for (const key of ["st.more.steps", "st.more.mine", "st.more.text", "st.more.cards", "st.more.captions"]) {
          if (texts[key] === undefined) continue;
          await h.on("st.call.more");
          await h.to(key);
          await h.press("Enter", 900);
          const inside = await page.evaluate(() => !!document.activeElement?.closest(".st-side, dialog"));
          if (!inside) h.no(`"${texts[key]}" opens, and the focus does not go there`);
          await h.press("Escape");
          if (!say("st.call.more").test((await page.evaluate(() => window.a11y.stop()))?.name ?? "")) h.no(`Esc in "${texts[key]}" does not give the focus back to "${texts["st.call.more"]}"`);
        }
        await h.on("st.call.more");
        await h.to("st.more.type").catch(() => h.to("st.more.cards"));
        await h.press("Enter", 700);
        await h.to("st.type.label").catch(async () => { await h.to("st.type.title"); await h.press(); await h.to("st.type.label"); });
        await h.type("Why do we take three away?");
        await h.on("st.send", "Enter", 1200);
        await h.round();
        await h.on("st.call.leave", "Enter", 1200);
        await h.there("st.left.title");
        await h.round();
      });
    } finally { await c.end(); }
  },
  async teach(b) {
    const c = await aClass();
    try {
      await ask("student4@haifa", "POST", `/classroom/sessions/${c.id}/enter`);
      await way(b, "teacher: the class that runs", "teacher@haifa", `/te/live?id=${c.id}`, async (h) => {
        const { page } = h;
        await page.waitForTimeout(1200);
        await h.round();
        await h.on("te.live.pause", "Space", 1200);
        await h.on("te.live.go_on", "Enter", 1200);
        await ask("student4@haifa", "POST", `/classroom/sessions/${c.id}/hand`, { up: true });
        await h.there(/has a hand up|הצביע|יד|يد/);
        for (const key of ["te.live.questions", "te.live.students", "te.live.tell", "te.live.language"]) { await h.on(key); await h.round(); await h.esc(); }
        await h.on("te.live.take", "Enter", 1300);
        await h.round();
        await h.on("te.live.type");
        await h.type("3x = 15");
        await h.on("te.live.type_put");
        if (!(await page.locator(".te-slate__lines").innerText()).includes("3x = 15")) h.no("what the teacher types does not stand on the board");
        await h.on(say("te.live.give_back"), "Enter", 1500);
        await h.on("te.live.end");
        await h.esc();
        await h.on("te.live.end");
        await h.to(say("te.live.end"));
        await h.press("Enter", 1500);
        await h.there("te.live.over");
      });
    } finally { await c.end(); }
  },
  async setup(b) {
    await way(b, "teacher: a lesson planned, and taken back", "teacher@haifa", "/te/setup", async (h) => {
      await h.round();
      await h.on(/^8A/);
      await h.on(/^Find the value of x/);
      await h.to("te.setup.rest").catch(() => undefined);
      await h.to("te.setup.another");
      await h.press();
      await h.round();
      await h.esc();
    });
  },
  async make(b) {
    await way(b, "teacher: a quiz made, kept and taken back", "teacher@haifa", "/te/quizzes", async (h) => {
      await h.on("te.quiz.new");
      await h.round();
      await h.on("te.quiz.home");
      const topic = await h.page.evaluate(() => [...document.querySelectorAll("dialog[open] .te-field button")][0]?.innerText.trim());
      await h.on(new RegExp(`^${safe(topic)}`));
      await h.on("te.quiz.to_questions");
      await h.on("te.quiz.take");
      await h.to("te.quiz.enough").then(() => h.press(), () => undefined);
      await h.on(/^8A/);
      await h.round();
      await h.on("te.quiz.keep", "Enter", 1500);
      await h.there("te.quiz.is_kept");
      await h.on(new RegExp(`^${safe(topic)}.*8A, `));
      await h.round();
      await h.on("te.take_back", "Enter", 1500);
      await h.there("te.taken_back");
    });
  },
  async quiz(b) {
    const T = "teacher@haifa", S = "student5@haifa", today = await ask(T, "GET", "/learning/choices"), bank = await ask(T, "GET", "/learning/questions?language=en&state=approved"), kinds = ["one", "many", "number", "text"];
    const two = kinds.map((k) => bank.find((q) => q.kind === k)).filter(Boolean), q = await ask(T, "POST", "/learning/quizzes", { class_id: today.classes.find((k) => k.name === "8A").id, title: "Keys, tried", place: "home", question_ids: two.map((x) => x.id) });
    await ask(T, "POST", `/learning/quizzes/${q.id}/do`, { what: "open" });
    try {
      await way(b, `student: a quiz answered and handed in (${two.map((x) => x.kind).join(", ")})`, S, "/st/quizzes", async (h) => {
        const { page } = h;
        await h.on(/Keys, tried/, "Enter", 1200);
        await h.on("st.play.help");
        await h.round();
        await h.esc();
        for (let i = 0; i < two.length; i++) {
          await page.waitForTimeout(300);
          const field = await page.locator(".st-field input, .st-field textarea").count();
          if (field) { await h.to("st.play.yours"); await h.type("5"); } else {
            const first = await page.locator(".st-option").first().evaluate((e) => e.innerText.trim().split("\n")[0]);
            await h.on(new RegExp(safe(first).slice(0, 40)), "Space", 300);
            if (!(await page.evaluate(() => document.activeElement.getAttribute("aria-pressed") === "true"))) h.no("the chosen answer does not say that it is chosen");
          }
          await h.on("st.send", "Enter", 1300);
        }
        await h.on("st.play.hand_in", "Enter", 1500);
        await h.there("st.play.in");
        await h.round();
      });
    } finally { await ask(T, "POST", `/learning/quizzes/${q.id}/do`, { what: "close" }).catch(() => undefined); }
  },
  async add(b) {
    await way(b, "School Master: a student added (the service is not asked)", "admin@cedar", "/sm/students", async (h) => {
      const ID = "00000000-0000-4000-8000-000000000001";
      await h.page.route("**/masters/people/students", (r) => (r.request().method() === "POST" ? r.fulfill({ status: 201, json: { id: ID } }) : r.continue()));
      await h.page.route(`**/people/accounts/${ID}/start`, (r) => r.fulfill({ status: 200, json: { name: "Practice Person", login: "S-KEYS-TEST", code: "AAAA-BBBB-CCCC", until: new Date(Date.now() + 6e8).toISOString() } }));
      await h.round();
      await h.on("sm.stu.add");
      await h.round();
      await h.on("sm.stu.one");
      await h.to("sm.name");
      await h.type("Practice Person");
      await h.choose("sm.stu.class", /8A/);
      await h.on("sm.stu.new", "Enter", 1200);
      await h.there("sm.acc.first");
      await h.to("sm.acc.done");
      await h.press("Enter", 700);
    });
  },
  async move(b) {
    await way(b, "School Master: a lesson moved and put back, privacy", "admin@cedar", "/sm/plan", async (h) => {
      const { page } = h;
      await h.on("sm.plan.after", "Enter", 1200);
      const name = (one) => one.evaluate((e) => (e.innerText || e.textContent).replace(/\s+/g, " ").trim()), plain = new RegExp(`^${safe(await name(page.locator(".sm-plan__one:not(.sm-plan__add):not(.is-off)").first()))}`);
      await h.on(plain, "Enter", 1000);
      await h.round();
      await h.on("sm.les.move", "Enter", 1500);
      await h.round();
      const free = await page.locator("dialog[open] .sf-chips").nth(1).locator("button").first().innerText();
      await h.on(new RegExp(`^${safe(free.trim())}`), "Space");
      await h.on("sm.les.move", "Enter", 1800);
      await h.there("sm.les.moved");
      await h.on(new RegExp(`${plain.source}.+`), "Enter", 1000); // the place that it left says that it was moved
      await h.on("sm.les.back", "Enter", 1800);
      await h.there("sm.les.back_done");
      await h.visit("/sm/privacy");
      for (const name of await page.locator("#content button.sf-tile, #content .sf-tile button, #content button").evaluateAll((all) => all.slice(0, 8).map((e) => e.innerText.trim().split("\n")[0]))) { await h.on(new RegExp(`^${safe(name)}`), "Enter", 900); if (await page.locator("dialog[open]").count()) { await h.round(); await h.esc(); } else await h.visit("/sm/privacy"); }
    });
  },
  async master(b) {
    await way(b, "UMaster: schools, one school, help", "platform@uavatar", "/um/schools", async (h) => {
      await h.round();
      await h.on("um.s.add").catch((e) => h.no(e.message));
      await h.round();
      await h.esc();
      await h.on(/^Cedar Hill/, "Enter", 1500);
      await h.round();
      await h.visit("/um/help");
      await h.round();
    });
  },
};

const names = asked.length ? asked : Object.keys(WAYS), browser = await start();
for (const n of names) { if (!WAYS[n]) { console.log(`no way "${n}": ${Object.keys(WAYS).join(", ")}`); wrong++; continue; } await WAYS[n](browser).catch((e) => { wrong++; console.log(`-- ${n}: ${e.message.slice(0, 300)}`); }); }
await browser.close();
console.log(`\n${looked} stops looked at, ${wrong} wrong (${language}, ${viewport.width} px, ${BASE})`);
process.exit(wrong ? 1 : 0);
