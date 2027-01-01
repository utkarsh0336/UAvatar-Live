/**
 * Module 9: a page of the school that is loaded again while there is no line comes from this browser itself, so that the student sees his answers waiting and can go on.
 * Kept are the program (the page, its scripts, styles, fonts and drawings) and one lesson that was open (its script, the clock, the voice and the pictures of the AI teacher:
 * src/school/modules/box/lesson.ts says what, for whom, and when it goes), and what a student loaded before for at home (ahead.ts). Never another call of the service, never anything
 * of another student.
 * The network always comes first, so nobody works with an old page while there is a line. src/school/modules/box/line.ts registers it for school.html only.
 */
const STORE = "uav-school-pages-1", LESSON = "uav-school-class-1", AT = "x-uav-at", MOST = 1500, PATIENCE = 8000;
let cut = 0; // the page itself came from here a moment ago: then its scripts come from here too, without waiting for each

const isPage = (request) => request.mode === "navigate";
/** One lesson: the session, its script, a file of the AI teacher, and the question of the quiz on the screens now. */
const CLASS = /^\/school-api\/(classroom\/sessions\/[0-9a-f-]{36}(\/script|\/teacher\/.+)?|learning\/lessons\/[0-9a-f-]{36}\/now)$/;
/** What a student may load before: his quizzes, the questions of an open one, his lessons in writing. Only what the page has put there once is answered from here. */
const AHEAD = /^\/school-api\/(learning\/quizzes(\/[0-9a-f-]{36}\/play)?|st\/things|classroom\/mine)$/;
const isClass = (request) => request.method === "GET" && new URL(request.url).origin === location.origin && (CLASS.test(new URL(request.url).pathname) || AHEAD.test(new URL(request.url).pathname));
const ours = (request) => {
  const address = new URL(request.url);
  if (request.method !== "GET" || address.origin !== location.origin) return false;
  return isPage(request) ? address.pathname.endsWith("/school.html") : ["script", "style", "font"].includes(request.destination) || (request.destination === "image" && !address.pathname.startsWith("/school-api/"));
};
/** The page is one page, whatever stands behind its name. */
const nameOf = (request) => (isPage(request) ? new URL(request.url).pathname : request.url);
const right = (answer) => answer.status === 200 && answer.type === "basic";

async function keep(name, answer) {
  try {
    await (await caches.open(STORE)).put(name, answer);
  } catch {
    // the disk is full: then a reload without a line shows the page of the browser, and the answers are safe all the same
  }
}
const kept = async (name) => (await caches.open(STORE)).match(name, { ignoreVary: true });

async function answer(event) {
  const { request } = event, name = nameOf(request);
  if (Date.now() - cut < 20_000 && !isPage(request)) {
    const there = await kept(name);
    if (there) return there;
  }
  const asked = fetch(request).then((said) => {
    if (right(said)) event.waitUntil(keep(name, said.clone()));
    return said;
  });
  const late = isPage(request) && new Promise((_, no) => setTimeout(() => no(new Error("no answer")), PATIENCE));
  try {
    const said = await (late ? Promise.race([asked, late]) : asked);
    if (said.status < 500) return isPage(request) && (cut = 0), said;
    return (await kept(name)) ?? said; // a proxy whose service is away
  } catch (no) {
    const there = await kept(name);
    if (!there) return asked.catch(() => Promise.reject(no));
    if (isPage(request)) cut = Date.now();
    return there;
  }
}

/** A lesson: the service first. Without it what lies here, and the clock of the lesson has gone on since. */
async function lesson(event) {
  const { request } = event, path = new URL(request.url).pathname, as = request.headers.get("X-Stand-In") ?? "", key = `${path}${as ? `?as=${encodeURIComponent(as)}` : ""}`;
  const mine = async () => (await caches.open(LESSON)).match(key).catch(() => undefined);
  const put = async (said) => {
    try {
      await (await caches.open(LESSON)).put(key, new Response(await said.blob(), { headers: { "content-type": said.headers.get("content-type") ?? "", [AT]: String(Date.now()) } }));
    } catch {
      // the disk is full: the class goes on as long as the page is open
    }
  };
  let said;
  try {
    said = await Promise.race([fetch(request), new Promise((_, no) => setTimeout(() => no(new Error("no answer")), PATIENCE))]);
    if (said.status < 500) {
      if (right(said) && !path.includes("/teacher/") && (!AHEAD.test(path) || (await mine()))) event.waitUntil(put(said.clone())); // his files are put there by the page, in the right order
      return said;
    }
  } catch (no) {
    said = undefined;
    if (!(await mine())) return fetch(request);
  }
  const there = await mine();
  if (!there) return said;
  if (path.endsWith("/play")) { // the clock of the school has gone on since. A quiz for home without a time limit can be begun here: the school hears of it with the first answer
    const paper = await there.json(), begun = paper.quiz.started || (paper.quiz.place === "home" && !paper.quiz.minutes);
    return new Response(JSON.stringify({ ...paper, quiz: { ...paper.quiz, started: begun }, now: new Date(Date.parse(paper.now) + Date.now() - Number(there.headers.get(AT))).toISOString(), kept: true }), { headers: { "content-type": "application/json" } });
  }
  if (!/sessions\/[0-9a-f-]{36}$/.test(path)) return there;
  const session = await there.json(), gone = Math.max(0, (Date.now() - Number(there.headers.get(AT))) / 1000), c = session.clock;
  if (session.state === "running" && c?.playing) session.clock = { ...c, t: c.t + Math.max(0, gone - c.wait), wait: Math.max(0, c.wait - gone) };
  return new Response(JSON.stringify({ ...session, kept: true }), { headers: { "content-type": "application/json" } });
}

/** The other calls of the service do not pass through here at all: the last word of a page that is being left was lost on this way. (Browsers without addRoutes: the page keeps its name in the tab, line.ts.) */
const PAST = [
  { condition: { requestMethod: "POST" }, source: "network" },
  { condition: { requestMethod: "GET", urlPattern: { pathname: "/school-api/classroom/sessions/*" } }, source: "fetch-event" },
  ...["learning/lessons/*", "learning/quizzes", "learning/quizzes/*", "st/things", "classroom/mine"].map((p) => ({ condition: { requestMethod: "GET", urlPattern: { pathname: `/school-api/${p}` } }, source: "fetch-event" })),
  { condition: { urlPattern: { pathname: "/school-api/*" } }, source: "network" },
];
self.addEventListener("install", (event) => {
  self.skipWaiting();
  if (event.addRoutes) event.waitUntil(event.addRoutes(PAST).catch(() => undefined));
});
self.addEventListener("activate", (event) =>
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if ((name.startsWith("uav-school-pages-") && name !== STORE) || (name.startsWith("uav-school-class-") && name !== LESSON)) await caches.delete(name);
    await self.clients.claim();
  })()));
self.addEventListener("fetch", (event) => (isClass(event.request) ? event.respondWith(lesson(event)) : ours(event.request) && event.respondWith(answer(event))));
/** What the page loaded before this program was there; and what has not been used for longest goes. */
self.addEventListener("message", (event) => {
  if (!Array.isArray(event.data?.keep)) return;
  event.waitUntil((async () => {
    const store = await caches.open(STORE);
    const missing = [...event.data.keep];
    const one = async () => {
      for (let address = missing.shift(); address; address = missing.shift()) {
        if (new URL(address, location.href).origin !== location.origin || (await store.match(address, { ignoreVary: true }))) continue;
        const said = await fetch(address).catch(() => undefined);
        if (said && right(said)) await keep(address, said);
      }
    };
    await Promise.all(Array.from({ length: 8 }, one));
    const all = await store.keys();
    for (const old of all.slice(0, Math.max(0, all.length - MOST))) await store.delete(old);
  })());
});
