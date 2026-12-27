import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { Brand } from "../../components/Brand";
import { Icon } from "../../components/Icon";
import { call, leaving as lastSaved, Refused, standIn } from "./api";
import { Leaving, MINE, nextAsk, WISH } from "./leave";
import { Offered } from "./offers";
import { allowed, inMenu, PAGES, VISITOR, type Me } from "./pages";
import { go, link, match, useAddress } from "./router";
import { setLanguage, useTexts } from "./texts";
import { LANGUAGES, type Language } from "./texts-core";
import { Button, Busy, Card, Empty, Messages, Notice, Wrong } from "./ui";
import { clean, OUT } from "./leave";

const leaving = new Leaving(() => localStorage, () => fetch("/school-api/people/sign-out", { method: "POST", credentials: "same-origin", signal: AbortSignal.timeout(5000) }).then((r) => r.status));
/** A practice stand-in has no session at the service: a sign-out in another tab of this browser is not his. */
const hasLeft = () => leaving.wished && !standIn.get();
/** Is anything here of somebody who has signed out, in this tab or in another one? Then it goes. */
const cleaned = () => !standIn.get() && clean(() => sessionStorage, () => localStorage);
cleaned(); // before the first page is shown
const LEFT = "uav-school-left", toStart = () => (window.location.href = "school.html");

/** Signs out: what was just chosen is saved (module 8, at most three seconds), then first on this device, then at the service. Without a line the sign-in page is shown and the service hears of it as soon as the line is back. */
async function leave() {
  await lastSaved();
  leaving.wish();
  standIn.set("");
  cleaned();
  window.dispatchEvent(new Event(LEFT));
  if (await leaving.tell()) toStart();
}

/** Who is signed in. The answer is remembered in this tab: a page that is opened again while the line is gone still knows whose it is (the service checks every call). */
function useMe(turn: number, left: boolean) {
  const [state, setState] = useState<{ me?: Me; error?: Refused }>({});
  useEffect(() => {
    if (left) return;
    const KEPT = `${MINE}me`, as = standIn.get();
    let here = true, timer = 0;
    const show = (me: Me) => setState((s) => (s.me && !s.error && JSON.stringify(s.me) === JSON.stringify(me) ? s : { me }));
    const ask = (tries: number) =>
      call<Me>("GET", `/me?${turn}`, undefined, { seconds: 8 }).then(
        (me) => {
          if (!here || hasLeft()) return;
          sessionStorage.setItem(KEPT, JSON.stringify({ as, me }));
          show(me);
        },
        (error: Refused) => {
          if (!here) return;
          if (error.status && error.status < 500) return (sessionStorage.removeItem(KEPT), setState({ error }));
          cleaned(); // without a line a tab knows nobody who has signed out since
          const kept = JSON.parse(sessionStorage.getItem(KEPT) ?? "null") as { as: string; me: Me } | null;
          if (kept?.as === as) show(kept.me);
          else setState({ error });
          timer = window.setTimeout(() => void ask(tries + 1), nextAsk(tries)); // no line, or the service is just starting
        },
      );
    void ask(0);
    return () => ((here = false), clearTimeout(timer));
  }, [turn, left]);
  return state;
}

/** Finds the page for the address. Header, menu and languages are here; everything else belongs to the modules. */
export function SchoolApp() {
  const { t } = useTexts();
  const address = useAddress();
  const [turn, setTurn] = useState(0);
  const [left, setLeft] = useState(hasLeft);
  const { me, error } = useMe(turn, left);
  const main = useRef<HTMLElement>(null);
  const found = PAGES.map((page) => ({ page, params: match(page.path, address) })).find((f) => f.params);
  const own = me ? PAGES.filter((p) => allowed(p, me)) : [];
  const title = found ? t(found.page.title) : t("kit.title");

  useEffect(() => {
    document.title = `${title} · UAvatar`;
    main.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [address, title, me?.uid]); // also when somebody signs in further down on the same address

  // another tab of this browser signs out: this one too, in the same moment
  useEffect(() => {
    const look = (e?: Event) => {
      if (e instanceof StorageEvent && ![null, WISH, OUT].includes(e.key)) return;
      const other = cleaned();
      if (hasLeft()) setLeft(true);
      else if (other || (e instanceof StorageEvent && e.key === WISH && e.oldValue && !standIn.get())) toStart(); // the session has ended
    };
    window.addEventListener("storage", look);
    window.addEventListener(LEFT, look);
    window.addEventListener("pageshow", look); // "back" brings an old page as it was
    look();
    return () => (window.removeEventListener("storage", look), window.removeEventListener(LEFT, look), window.removeEventListener("pageshow", look));
  }, []);

  if (left) return <SignedOut />;
  if (error?.status === 401 && found?.page.open) return <Visitor page={found.page} params={found.params!} main={main} />;
  if (error?.status === 401) return <SignIn done={() => setTurn((n) => n + 1)} />;
  if (error) return ( // the service is away: the page still says whose it is and which one
    <div className="ks-app ks-app--plain">
      <Head out />
      <main className="ks-main ks-main--narrow" ref={main} tabIndex={-1}><div className="ks-head"><h1>{title}</h1></div><Wrong error={error} again={() => setTurn((n) => n + 1)} /></main>
    </div>
  );
  if (!me) return <main className="ks-main"><Busy /></main>;

  let content = <Start pages={own.filter((p) => inMenu(p, me))} me={me} />;
  if (found && !own.includes(found.page)) content = (
      <Notice kind="warning" title={t("kit.no_right")}>
        <a className="uav-btn uav-btn--secondary" href={link("/")}>{t("kit.back_home")}</a>
      </Notice>
    );
  else if (found) content = <found.page.view params={found.params!} me={me} />;
  else if (address !== "/") content = <Empty title={t("kit.not_found")} />;
  // The one button of module 8 for captions, text size, contrast, more time and simple mode: in the header of every page, in a corner of the big screen.
  if (found?.page.bare && own.includes(found.page)) return <><main ref={main} tabIndex={-1}>{content}</main><Offered name="access.Button" me={me} floating /><Messages /></>;

  return (
    <div className="ks-app">
      <a className="ks-skip" href="#content" onClick={(e) => (e.preventDefault(), main.current?.focus())}>{t("kit.to_content")}</a>
      <Head me={me} />
      <Menu pages={own.filter((p) => inMenu(p, me))} address={address} />
      <main id="content" className="ks-main" ref={main} tabIndex={-1}>{content}</main>
      <Messages />
    </div>
  );
}

/** The open pages that lead to each other in the header of a visitor. The first one with a place in the menu is where the logo leads. */
const OPEN = PAGES.filter((p) => p.open && !p.path.includes(":"));
const FIRST = OPEN.filter((p) => p.menu).sort((a, b) => a.menu!.order - b.menu!.order)[0];

/** An open page for a visitor who is not signed in: the header of the website with the other open pages, a way to sign in, and the page in the middle of the screen. */
function Visitor({ page, params, main }: { page: (typeof PAGES)[number]; params: Record<string, string>; main: RefObject<HTMLElement | null> }) {
  const { t, language } = useTexts();
  return (
    <div className="ks-app ks-app--plain ks-app--visitor">
      <a className="ks-skip" href="#content" onClick={(e) => (e.preventDefault(), main.current?.focus())}>{t("kit.to_content")}</a>
      <Head visitor={page} />
      <main id="content" className="ks-main" ref={main} tabIndex={-1}><page.view params={params} me={{ ...VISITOR, language }} /></main>
      <Messages />
    </div>
  );
}

/** `visitor`: the open page he is on. `out`: the sign-in page. In both the logo leads to the first open page, as on a website. */
function Head({ me, visitor, out }: { me?: Me; visitor?: (typeof PAGES)[number]; out?: boolean }) {
  const { t, language } = useTexts();
  return (
    <header className="ks-header">
      <a className="ks-logo" href={link((visitor || out) && FIRST ? FIRST.path : "/")}><Brand tone="dark" /></a>
      {visitor && (
        <nav className="ks-visitor-nav" aria-label={t("kit.menu")}>
          {OPEN.filter((p) => p !== FIRST).map((p) => <a key={p.path} href={link(p.path)} aria-current={p === visitor ? "page" : undefined}>{t(p.title)}</a>)}
        </nav>
      )}
      <div className="ks-header__end">
        <Offered name="box.Line" me={me} />
        <Offered name="access.Button" me={me} />
        <select className="ks-language" aria-label={t("kit.language")} value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
          {LANGUAGES.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>)}
        </select>
        {visitor && <a className="uav-btn uav-btn--secondary ks-btn--small" href={link("/")}>{t("kit.sign_in")}</a>}
        {me && <span className="ks-me">{me.name}</span>}
        {me && <Offered name="box.SignOut" leave={leave} otherwise={<Button kind="ghost" small onClick={leave}>{t("kit.sign_out")}</Button>} />}
      </div>
    </header>
  );
}

function Menu({ pages, address }: { pages: typeof PAGES; address: string }) {
  const { t, simple } = useTexts();
  const [more, setMore] = useState(false);
  const shown = pages.filter((p) => p.menu).sort((a, b) => a.menu!.order - b.menu!.order);
  // only the item with the longest path that the address begins with is current: /reports/day is not also /reports
  const current = shown.filter((p) => address.startsWith(p.path)).sort((a, b) => b.path.length - a.path.length)[0]?.path;
  const strip = useRef<HTMLElement>(null);
  useEffect(() => { // on a phone the menu is a strip that scrolls sideways: bring the current item into it
    if (strip.current && strip.current.scrollWidth > strip.current.clientWidth) strip.current.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [current]);
  // simple mode (module 8): only what is needed every day; the rest is one click away, below it, so that nothing jumps
  const rare = simple ? shown.filter((p) => p.menu!.rare && p.path !== current) : [];
  const entry = (p: (typeof PAGES)[number]) => (
    <li key={p.path}>
      <a href={link(p.path)} aria-current={p.path === current ? "page" : undefined}>
        <Icon name={p.menu!.icon} size={20} />
        {t(p.title)}
      </a>
    </li>
  );
  return (
    <nav className="ks-menu" aria-label={t("kit.menu")} ref={strip}>
      <ul>
        {shown.filter((p) => !rare.includes(p)).map(entry)}
        {rare.length > 0 && (
          <li>
            <button type="button" className="ks-menu__more" aria-expanded={more} onClick={() => setMore((m) => !m)}>
              <Icon name={more ? "close" : "layout"} size={20} />
              {t(more ? "kit.menu_less" : "kit.menu_more")}
            </button>
          </li>
        )}
        {more && rare.map(entry)}
      </ul>
    </nav>
  );
}

function Start({ pages, me }: { pages: typeof PAGES; me: Me }) {
  const { t } = useTexts();
  return (
    <>
      <div className="ks-head"><h1>{t("kit.hello", { name: me.name })}</h1></div>
      <div className="ks-cards">
        {pages.map((p) => (
          <a key={p.path} className="ks-card ks-card--link" href={link(p.path)}>
            <Icon name={p.menu!.icon} size={26} />
            <b>{t(p.title)}</b>
          </a>
        ))}
      </div>
    </>
  );
}

/** Signed out on this device, and the service does not know it yet: nobody can sign in or go on before it does. It asks by itself until the line is back. */
function SignedOut() {
  const { t } = useTexts();
  const [waits, setWaits] = useState(false);
  const ask = useCallback(async () => {
    const out = await leaving.tell();
    if (out) toStart();
    else setWaits(true);
    return out;
  }, []);
  useEffect(() => {
    let timer = 0, tries = 0, here = true;
    const again = () => (timer = window.setTimeout(async () => void ((await ask()) || (here && again())), nextAsk(tries++)));
    const back = () => ((tries = 0), clearTimeout(timer), void ask().then((out) => out || (here && again())));
    again();
    window.addEventListener("online", back);
    return () => ((here = false), clearTimeout(timer), window.removeEventListener("online", back));
  }, [ask]);
  return (
    <div className="ks-app ks-app--plain">
      <Head out />
      <main id="content" className="ks-main ks-main--narrow">
        <div className="ks-head"><h1>{t("kit.sign_in")}</h1></div>
        <Notice kind="good" title={t("kit.signed_out")}>{waits && <p>{t("kit.signed_out_waits")}</p>}</Notice>
        <Offered name="box.Left" />
      </main>
    </div>
  );
}

const PRACTICE = ["admin", "principal", "teacher", "teacher2", "student1", "student2", "parent", "trustee"];
/** The real sign-in of module 3 (people.SignIn). The practice list below stays only on a PC: the sign-in shows it when the service says it is in practice mode. */
function SignIn({ done }: { done: () => void }) {
  const { t } = useTexts();
  const as = (name: string) => (standIn.set(name), go("/"), done());
  // right under the title: who only looks finds the open pages at once, on a phone too
  const visit = FIRST && <p className="ks-visit">{t("kit.visit")} <a href={link(FIRST.path)}>{t(FIRST.title)}<Icon name="arrowRight" size={16} /></a></p>;
  const practice = (
    <>
      {["haifa", "bergen"].map((school) => (
        <Card key={school} title={school}>
          <div className="ks-row">{PRACTICE.map((who) => <Button key={who} small onClick={() => as(`${who}@${school}`)}>{who}</Button>)}</div>
        </Card>
      ))}
      <Card title="uavatar"><div className="ks-row"><Button small onClick={() => as("platform@uavatar")}>platform</Button></div></Card>
    </>
  );
  return (
    <div className="ks-app ks-app--plain">
      <Head out />
      <main id="content" className="ks-main ks-main--narrow">
        <Offered name="box.Left" />
        <Offered name="people.SignIn" done={done} practice={practice} visit={visit} otherwise={<><div className="ks-head"><h1>{t("kit.sign_in")}</h1></div>{visit}<Notice kind="warning" title={t("kit.practice")} />{practice}</>} />
      </main>
    </div>
  );
}
