import { useEffect, useRef, useState, type RefObject } from "react";
import { Brand } from "../../components/Brand";
import { Icon } from "../../components/Icon";
import { call, standIn, useCall } from "./api";
import { Offered } from "./offers";
import { allowed, PAGES, VISITOR, type Me } from "./pages";
import { go, link, match, useAddress } from "./router";
import { setLanguage, useTexts } from "./texts";
import { LANGUAGES, type Language } from "./texts-core";
import { Button, Busy, Card, Empty, Messages, Notice, Wrong } from "./ui";

/** Finds the page for the address. Header, menu and languages are here; everything else belongs to the modules. */
export function SchoolApp() {
  const { t } = useTexts();
  const address = useAddress();
  const [turn, setTurn] = useState(0);
  const { data: me, error } = useCall<Me>(`/me?${turn}`);
  const main = useRef<HTMLElement>(null);
  const found = PAGES.map((page) => ({ page, params: match(page.path, address) })).find((f) => f.params);
  const own = me ? PAGES.filter((p) => allowed(p, me)) : [];
  const title = found ? t(found.page.title) : t("kit.title");

  useEffect(() => {
    document.title = `${title} · UAvatar`;
    main.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [address, title]);

  if (error?.status === 401 && found?.page.open) return <Visitor page={found.page} params={found.params!} main={main} />;
  if (error?.status === 401) return <SignIn done={() => setTurn((n) => n + 1)} />;
  if (error) return <main className="ks-main"><Wrong error={error} again={() => setTurn((n) => n + 1)} /></main>;
  if (!me) return <main className="ks-main"><Busy /></main>;

  let content = <Start pages={own.filter((p) => p.menu)} me={me} />;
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
      <Menu pages={own} address={address} />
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

function Head({ me, visitor }: { me?: Me; visitor?: (typeof PAGES)[number] }) {
  const { t, language } = useTexts();
  return (
    <header className="ks-header">
      <a className="ks-logo" href={link(visitor && FIRST ? FIRST.path : "/")}><Brand tone="dark" /></a>
      {visitor && (
        <nav className="ks-visitor-nav" aria-label={t("kit.menu")}>
          {OPEN.filter((p) => p !== FIRST).map((p) => <a key={p.path} href={link(p.path)} aria-current={p === visitor ? "page" : undefined}>{t(p.title)}</a>)}
        </nav>
      )}
      <div className="ks-header__end">
        <Offered name="access.Button" me={me} />
        <select className="ks-language" aria-label={t("kit.language")} value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
          {LANGUAGES.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>)}
        </select>
        {visitor && <a className="uav-btn uav-btn--secondary ks-btn--small" href={link("/")}>{t("kit.sign_in")}</a>}
        {me && <span className="ks-me">{me.name}</span>}
        {me && <Button kind="ghost" small onClick={() => { standIn.set(""); call("POST", "/people/sign-out").catch(() => undefined).finally(() => (window.location.href = "school.html")); }}>{t("kit.sign_out")}</Button>}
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

const PRACTICE = ["admin", "principal", "teacher", "teacher2", "student1", "student2", "parent", "trustee"];
/** The real sign-in of module 3 (people.SignIn). The practice list below stays only on a PC: the sign-in shows it when the service says it is in practice mode. */
function SignIn({ done }: { done: () => void }) {
  const { t } = useTexts();
  const as = (name: string) => (standIn.set(name), go("/"), done());
  const visit = PAGES.find((p) => p.open && p.menu);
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
      <Head />
      <main id="content" className="ks-main ks-main--narrow">
        <Offered name="people.SignIn" done={done} practice={practice} otherwise={<><div className="ks-head"><h1>{t("kit.sign_in")}</h1></div><Notice kind="warning" title={t("kit.practice")} />{practice}</>} />
        {visit && <p className="ks-visit">{t("kit.visit")} <a href={link(visit.path)}>{t(visit.title)}</a></p>}
      </main>
    </div>
  );
}
