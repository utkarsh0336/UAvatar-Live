import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { useCall } from "./api";
import { dock, MENU, tabOf, type Mod, type Tab } from "./menu";
import { Offered } from "./offers";
import type { Me } from "./pages";
import { go, link } from "./router";
import { Btn, Chips, Count, Face, Ic, initials, Line, Lines, Mark, Sheet } from "./simple";
import { Sees } from "./start";
import { setLanguage, useTexts } from "./texts";
import { LANGUAGES, type Language } from "./texts-core";
import { Button, Messages, Notice } from "./ui";

/** What waits for this person: the steps of the start page (module 17) that carry a number. */
interface Waiting {
  key: string;
  path: string;
  n: number | null;
}

/** The languages of the pages, each in its own letters. */
export function Languages() {
  const { t, language } = useTexts();
  return <Chips<Language> label={t("kit.language")} value={language} options={LANGUAGES.map((l) => ({ value: l.code, label: <span lang={l.code}>{l.name}</span> }))} set={setLanguage} />;
}

/**
 * The frame around every page of a signed-in person, as in the design: the menu of the role at the side, on a phone at the bottom, the bell and the person at the top.
 * The page itself brings its title and its one main button with <Page>.
 */
export function Frame({ me, mod, mods, change, address, title, leave, main, children }: {
  me: Me; mod: Mod; mods: Mod[]; change: (mod: Mod) => void; address: string; title: string; leave: () => Promise<void>; main: RefObject<HTMLElement | null>; children: ReactNode;
}) {
  const { t } = useTexts();
  const [open, setOpen] = useState<"" | "bell" | "me" | "more">("");
  const { data, again: ring } = useCall<{ steps: Waiting[] }>("/home/start");
  // Which pages somebody sees is UMaster's word ("Who sees what", module um). What is not in the menu does not open from its address either.
  const { data: sees, error: away } = useCall<Partial<Record<Mod, string[]>>>("/um/tabs");
  const tabs = sees || away ? MENU[mod].filter((tab) => !sees?.[mod] || sees[mod].includes(tab.key)) : [], [shown, rest] = dock(tabs);
  const mine = sees?.[mod], leads = useCallback((path: string) => { const tab = tabOf(mod, path); return !mine || !tab || mine.includes(tab.key); }, [mod, mine]);
  const waiting = (data?.steps ?? []).filter((s) => s.n && leads(s.path));
  const now = tabOf(mod, address), closed = !!now && !leads(address) && (address === now.path || address.startsWith(`${now.path}/`));
  const buttons = { bell: useRef<HTMLButtonElement>(null), me: useRef<HTMLButtonElement>(null) };
  useEffect(() => setOpen(""), [address, mod]);
  // the bell asks again every three minutes while somebody looks: an app that stays open all day hears of what is new, and what was read leaves the bell
  useEffect(() => {
    const every = window.setInterval(() => document.visibilityState === "visible" && ring(), 180_000);
    return () => window.clearInterval(every);
  }, [ring]);
  const shut = () => {
    if (open === "bell" || open === "me") buttons[open].current?.focus();
    setOpen("");
  };
  // When the dialog of module 8 closes, the panel it came from closes too: the page behind can be pressed at once.
  const panel = useRef<HTMLElement>(null), last = useRef(shut);
  last.current = shut;
  useEffect(() => {
    const box = panel.current, closed = () => last.current();
    box?.addEventListener("close", closed, true); // "close" does not rise, but it can be seen on its way down
    return () => box?.removeEventListener("close", closed, true);
  }, []);
  const name = (tab: Tab) => t(`kit.tab.${mod}.${tab.key}`);
  const count = (tab: Tab) => waiting.filter((s) => s.path === tab.path).reduce((n, s) => n + (s.n ?? 0), 0); // what waits on this page, as in the bell
  const drop = (which: "bell" | "me") => (open === which ? shut() : setOpen(which));
  const role = [t(`kit.role.${mod}`), me.school].filter(Boolean).join(", ");
  return (
    <div className="sf-app">
      <a className="ks-skip" href="#content" onClick={(e) => (e.preventDefault(), main.current?.focus())}>{t("kit.to_content")}</a>
      <aside className="sf-side">
        <a className="sf-side__top" href={link(MENU[mod][0].path)}><Mark /><span><b><bdi>{t(`kit.mod.${mod}`)}</bdi></b><small dir="auto">{me.school || "UAvatar"}</small></span></a>
        <nav aria-label={t("kit.menu")}>
          <ul>{tabs.map((tab) => <li key={tab.key} className={tab.gap ? "is-new" : undefined}><a href={link(tab.path)} aria-current={tab === now ? "page" : undefined}><Ic name={tab.icon} /><span>{name(tab)}</span>{count(tab) > 0 && <Count n={count(tab)} say={t("kit.waits_n", { n: count(tab) })} />}</a></li>)}</ul>
        </nav>
        <div className="sf-side__foot"><Offered name="box.Line" me={me} />{me.practice && <span className="sf-practice">{t("kit.practice_data")}</span>}</div>
      </aside>
      <div className="sf-body">
        {/* who goes on with the Tab key leaves the panel: it closes, so that it never lies over what has the focus (WCAG 2.4.11) */}
        <div className="sf-tools" onKeyDown={(e) => e.key === "Escape" && !(e.target as Element).closest("dialog") && shut()} onBlur={(e) => e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && setOpen((o) => (o === "more" ? o : ""))}>
          {(open === "bell" || open === "me") && <div className="sf-tools__away" onClick={shut} aria-hidden="true" />}
          <button type="button" className="sf-tool" ref={buttons.bell} aria-label={waiting.length ? t("kit.bell_n", { n: waiting.length }) : t("kit.bell")} aria-expanded={open === "bell"} onClick={() => drop("bell")}><Ic name="bell" />{waiting.length > 0 && <Count n={waiting.length} />}</button>
          <button type="button" className="sf-tool sf-tool--me" ref={buttons.me} aria-label={[me.name, initials(me.name), t("kit.account")].filter(Boolean).join(", ")} aria-expanded={open === "me"} onClick={() => drop("me")}>{initials(me.name) || <Ic name="users" />}</button>
          {open === "bell" && (
            <section className="sf-drop" aria-label={t("kit.bell")}>
              <div className="sf-drop__head"><h2 className="sf-h2">{t("kit.bell")}</h2><Btn kind="ghost" icon="close" label={t("kit.close")} onClick={shut} /></div>
              {waiting.length ? <Lines>{waiting.map((s) => <Line key={s.key} icon="bell" name={t(`home.step.${s.key}`, { n: s.n ?? 0 })} href={s.path} />)}</Lines> : <p className="sf-quiet" style={{ paddingBlock: "8px 14px" }}>{t("kit.bell_none")}</p>}
            </section>
          )}
          {/* always there, only not seen: the settings of module 8 are loaded for this person as soon as the page opens */}
          <section className="sf-drop sf-drop--me" aria-label={t("kit.account")} hidden={open !== "me"} ref={panel}>
            <div className="sf-drop__head"><Face name={me.name} size={48} /><h2 className="sf-h2"><bdi>{me.name}</bdi><small dir="auto">{role}</small></h2><Btn kind="ghost" icon="close" label={t("kit.close")} onClick={shut} /></div>
            <Lines>
              <Line icon="users" name={t("kit.account")} href="/people/mine" />
              {(mod === "um" || mod === "sm" || mod === "te") && <Line icon="book" name={t("kit.guide")} href="/acceptance/guides" />}
              <Line icon="info" name={t("kit.help")} href={mod === "um" ? "/um/help" : "/home/help"} />
              {mods.filter((m) => m !== mod).map((m) => <Line key={m} icon="sync" name={t("kit.change_to", { to: t(`kit.mod.${m}`) })} onClick={() => (change(m), go(MENU[m][0].path))} />)}
              <div className="sf-drop__own"><Offered name="access.Button" me={me} /></div>
              <div className="sf-drop__own"><Languages /></div>
              <div className="sf-drop__own"><Offered name="box.SignOut" leave={leave} otherwise={<Button kind="ghost" onClick={leave}>{t("kit.sign_out")}</Button>} /></div>
            </Lines>
          </section>
        </div>
        <main id="content" className="ks-main" aria-label={title} ref={main} tabIndex={-1}>{closed ? <Notice kind="warning" title={t("kit.no_right")}><a className="uav-btn uav-btn--secondary" href={link("/")}>{t("kit.back_home")}</a></Notice> : <Sees.Provider value={leads}>{children}</Sees.Provider>}</main>
      </div>
      <nav className="sf-nav" aria-label={t("kit.menu")}>
        {shown.map((tab) => <a key={tab.key} href={link(tab.path)} aria-current={tab === now ? "page" : undefined}><Ic name={tab.icon} size={22} /><span>{t(`kit.tab.${mod}.${tab.key}.short`)}</span></a>)}
        {rest.length > 0 && <button type="button" data-on={!!now && rest.includes(now)} aria-haspopup="dialog" onClick={() => setOpen("more")}><Ic name="dots" size={22} /><span>{t("kit.menu_more")}</span></button>}
      </nav>
      <Sheet open={open === "more"} title={t(`kit.mod.${mod}`)} sub={me.school} onClose={() => setOpen("")}>
        <nav className="sf-more" aria-label={t("kit.menu_more")}>{rest.map((tab) => <a key={tab.key} href={link(tab.path)} aria-current={tab === now ? "page" : undefined}><Ic name={tab.icon} /><span>{name(tab)}</span></a>)}</nav>
      </Sheet>
      <Messages />
    </div>
  );
}
