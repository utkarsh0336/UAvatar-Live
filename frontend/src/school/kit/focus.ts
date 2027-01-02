/** A window that is taken off the page gives the keyboard back to the button it came from: the browser does that only for a window that is closed. When the button is gone too, the page has it. */
export function giveBack(from: Element | null) {
  setTimeout(() => {
    if (!from || document.activeElement !== document.body || topWindow()) return;
    const main = document.getElementById("content"), to = from instanceof HTMLElement && from.isConnected && from.checkVisibility() && from !== document.body ? from : main;
    to?.focus({ preventScroll: to === main });
    if (to && main && to !== main) hold(to, main); // what the window did may take this button away a moment later
  });
}
/** The window that lies over everything now, if there is one. What stands outside of it is neither seen whole nor read aloud. */
export const topWindow = () => [...document.querySelectorAll("dialog[open]")].filter((d) => d.matches(":modal")).pop();

const STOP = "a[href], button, input, select, textarea, summary, [tabindex]";
/** Everything in here that the Tab key reaches, in its order. */
const stops = (root: Element) => [...root.querySelectorAll<HTMLElement>(STOP)].filter((e) => e.tabIndex >= 0 && !e.matches(":disabled") && e.checkVisibility());
const words = (e: Element | null) => e?.textContent ?? "";
/**
 * `ref={scrollStop}`: a part that scrolls and has nothing in it to press is a stop of the Tab key itself as long as it does not fit, or its end is out of reach without a mouse (WCAG 2.1.1).
 * Chrome does that by itself, Safari does not.
 */
export const scrollStop = (box: HTMLElement | null) => {
  if (!box) return;
  const look = () => {
    const needed = box.scrollHeight > box.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(box).overflowY) && !stops(box).length;
    if (needed !== (box.tabIndex === 0)) needed ? (box.tabIndex = 0) : box.removeAttribute("tabindex");
  };
  const sizes = new ResizeObserver(look), parts = () => [box, ...box.children].forEach((x) => sizes.observe(x)), more = new MutationObserver(() => (parts(), look()));
  parts();
  more.observe(box, { childList: true, subtree: true });
  return () => (sizes.disconnect(), more.disconnect());
};
/**
 * `ref={cards}` on a table: on a phone, and wherever it is wider than its place (large letters, letters further apart), each row stands as a card (kit.css, `data-cards`).
 * It is measured and not guessed from the width of the screen: with text of 150 % on a computer the page was up to 525 px too wide.
 */
export const cards = (table: HTMLTableElement | null) => {
  const place = table?.parentElement;
  if (!table || !place) return;
  const look = () => {
    table.removeAttribute("data-cards");
    const s = getComputedStyle(place), room = place.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
    table.toggleAttribute("data-cards", window.innerWidth <= 820 || table.offsetWidth > room + 1);
  };
  const sizes = new ResizeObserver(look);
  look();
  sizes.observe(place);
  sizes.observe(table);
  return () => sizes.disconnect();
};
let timer = 0;
/** For three seconds: when this one goes, the focus goes to the new heading if the window or the page has one now (the next step, the next question), else to what stands at its place. */
function hold(it: HTMLElement, root: Element) {
  const at = stops(root).indexOf(it), page = location.hash, name = words(it), head = () => root.querySelector<HTMLElement>(root.matches("dialog") ? "h2" : "h1"), title = words(head());
  clearInterval(timer);
  if (at < 0) return;
  let left = 30; // some rows go only when the service has answered
  timer = window.setInterval(() => {
    const now = document.activeElement, over = topWindow();
    if (--left < 0 || location.hash !== page || !root.isConnected || (over && over !== root) || (now !== document.body && now !== it)) return clearInterval(timer);
    const off = it.matches(":disabled"), other = off && words(it) !== name && it.getAttribute("aria-busy") !== "true"; // the place of the button has another one now, that cannot be pressed yet
    if (!other && it.isConnected && it.checkVisibility() && !(off && !left)) return;
    clearInterval(timer);
    const there = stops(root), new_ = head();
    if (new_ && words(new_) !== title) return (new_.tabIndex = -1), new_.focus();
    there[Math.min(at, there.length - 1)]?.focus();
  }, 100);
}
/**
 * A button that takes itself away ("Show all", the row that is deleted, the answer to a question) leaves the keyboard and the screen reader with nothing. Then what stands at its place now gets
 * the focus: the first of the new lines, the next row. A page that gives the focus to something itself is left alone.
 */
export function keepFocus(): () => void {
  const pressed = (e: Event) => {
    const it = e.target instanceof Element ? e.target.closest<HTMLElement>(STOP) : null, root = topWindow() ?? document.querySelector("main");
    clearInterval(timer);
    if (it && root) hold(it, root);
  };
  document.addEventListener("click", pressed, true);
  return () => (clearInterval(timer), document.removeEventListener("click", pressed, true));
}
