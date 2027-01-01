import type { Language } from "./texts-core";

/**
 * A name or a lesson in another language than the page: a screen reader has to know it, or it reads Arabic with an English voice (WCAG 3.1.2).
 * Every such text stands in dir="auto" already. Here it gets its `lang` by its letters, on every page, also when it changes. A `lang` that a page sets itself stays.
 */
const LETTERS: [Language, RegExp][] = [["he", /\p{Script=Hebrew}/gu], ["ar", /\p{Script=Arabic}/gu], ["en", /\p{Script=Latin}/gu]];
/** The language of these words when it is another one than that of the page, else "". One letter alone ("x = 5") says nothing. */
export function tongueOf(words: string, page: string): Language | "" {
  let best: Language | "" = "", most = 1;
  for (const [code, letters] of LETTERS) {
    const n = words.match(letters)?.length ?? 0;
    if (n > most) [best, most] = [code, n];
  }
  return best === page ? "" : best;
}

const TEXT = '[dir="auto"], bdi';
/** Watches the page as long as it is open. */
export function watchTongues(): () => void {
  const own = new WeakSet<Element>(), changed = new Set<Node>();
  let timer = 0;
  const mark = (e: Element) => {
    if ((e.hasAttribute("lang") && !own.has(e)) || e.matches("input, textarea")) return;
    const code = tongueOf(e.textContent ?? "", document.documentElement.lang);
    if (code) (own.add(e), e.getAttribute("lang") !== code && e.setAttribute("lang", code));
    else if (own.has(e)) e.removeAttribute("lang");
  };
  const look = () => {
    timer = 0;
    const all = new Set<Element>();
    for (const n of changed) {
      const e = n instanceof Element ? n : n.parentElement;
      if (!e?.isConnected) continue;
      for (let up = e.closest(TEXT); up; up = up.parentElement?.closest(TEXT) ?? null) all.add(up);
      e.querySelectorAll(TEXT).forEach((x) => all.add(x));
    }
    changed.clear();
    all.forEach(mark);
  };
  const later = (n: Node) => (changed.add(n), (timer ||= window.setTimeout(look, 120)));
  const seen = new MutationObserver((list) => list.forEach((m) => (m.type === "childList" ? m.addedNodes.forEach(later) : later(m.target))));
  seen.observe(document.body, { subtree: true, childList: true, characterData: true });
  const page = new MutationObserver(() => later(document.body)); // another language of the page: everything once more
  page.observe(document.documentElement, { attributeFilter: ["lang"] });
  later(document.body);
  return () => (clearTimeout(timer), seen.disconnect(), page.disconnect());
}
