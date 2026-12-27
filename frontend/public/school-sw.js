/**
 * Module 9: a page of the school that is loaded again while there is no line comes from this browser itself, so that the student sees his answers waiting and can go on.
 * Only the program is kept: the page, its scripts, styles and fonts. Never a call of the service, never a photo, a voice or a film: they are not even looked at here.
 * The network always comes first, so nobody works with an old page while there is a line. src/school/modules/box/line.ts registers it for school.html only.
 */
const STORE = "uav-school-pages-1", MOST = 1500, PATIENCE = 8000;
let cut = 0; // the page itself came from here a moment ago: then its scripts come from here too, without waiting for each

const isPage = (request) => request.mode === "navigate";
const ours = (request) => {
  const address = new URL(request.url);
  if (request.method !== "GET" || address.origin !== location.origin) return false;
  return isPage(request) ? address.pathname.endsWith("/school.html") : ["script", "style", "font"].includes(request.destination);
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

/** The calls of the service do not pass through here at all: the last word of a page that is being left was lost on this way. (Browsers without addRoutes: the page keeps its name in the tab, line.ts.) */
const PAST = [{ condition: { requestMethod: "POST" }, source: "network" }, { condition: { urlPattern: { pathname: "/school-api/*" } }, source: "network" }];
self.addEventListener("install", (event) => {
  self.skipWaiting();
  if (event.addRoutes) event.waitUntil(event.addRoutes(PAST).catch(() => undefined));
});
self.addEventListener("activate", (event) =>
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name.startsWith("uav-school-pages-") && name !== STORE) await caches.delete(name);
    await self.clients.claim();
  })()));
self.addEventListener("fetch", (event) => ours(event.request) && event.respondWith(answer(event)));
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
