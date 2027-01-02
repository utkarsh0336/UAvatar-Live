import { useEffect, useMemo, useState } from "react";
import { Brand } from "../../src/components/Brand";
import { Icon } from "./kit/icons";
import { A, Ask, Blank, Btn, Face, Man, Mini, NoAccess, Page, Pop, Sheet, St, type PageProps } from "./kit/kit";
import { go, useKit, useLook, type Preview } from "./kit/state";
import { me, MOD_NAME, nextStep, PANEL_NAME, PEOPLE, type Mod, type PanelId } from "./model";
import { PANELS, pagesOf } from "./nav";
import { ADMIN } from "./pages/admin";
import { DEV } from "./pages/dev";
import { LIVE } from "./pages/live";
import { QUALITY } from "./pages/quality";

const PAGES: Record<PanelId, Record<string, () => React.ReactNode>> = { admin: ADMIN, dev: DEV, quality: QUALITY, live: LIVE };
const isPanel = (x: string): x is PanelId => PANELS.some((p) => p.id === x);
const allowed = (panel: PanelId, page: string, person: { pages?: string[] }) => !person.pages || person.pages.includes(page) || (panel === "admin" && page === "account");

export function App({ place }: { place: { panel: string; page: string } }) {
  const { s } = useKit();
  if (!isPanel(place.panel)) return <Door />;
  if (!s.me[place.panel]) return <SignIn panel={place.panel} />;
  return <Frame key={place.panel} panel={place.panel} page={place.page || "dashboard"} />;
}

/** One door for everybody who was sent the link: four panels, and the way that leads through all of them. */
function Door() {
  const { s, act } = useKit(), step = nextStep(s), r = s.releases.find((x) => x.demo);
  useEffect(() => { document.title = "UAvatar — Management Panels"; }, []);
  const open = () => { act({ t: "guide", on: true }); if (s.me[step.panel] !== PEOPLE[step.panel][0]!.id) act({ t: "sign", panel: step.panel, person: PEOPLE[step.panel][0]!.id }); go(step.to); };
  return <main className="door"><div className="door__in">
    <div className="row between wrap"><span className="row"><Brand tone="dark" /><b style={{ fontSize: 14 }}>UAvatar</b></span><span className="row"><span className="sub">Design prototype, 2 January 2027. All names, numbers and results are made up.</span><Look /></span></div>
    <header><h1>Management panels</h1><p className="mut" style={{ marginTop: 4, maxWidth: "70ch" }}>Four panels with their own people and rights. They meet in one thing: the exact version of an avatar that goes from development to live calls.</p></header>
    <nav className="door__p" aria-label="Panels">{PANELS.map((p) => <a key={p.id} href={`#${p.id}`}><Icon name={p.icon} size={22} /><h2>{p.name} Panel</h2><p>{p.does}</p><span><small style={{ display: "block" }}>{p.not} · {pagesOf(p.id).length} pages</small><span className="link row" style={{ gap: 4 }}>{s.me[p.id] ? `Continue as ${me(s, p.id).name}` : "Sign in"}<Icon name="arrowRight" size={14} /></span></span></a>)}</nav>
    <section className="box"><div className="box__h"><div><h2>Follow one release through all four panels</h2><p>Nancy gets a new voice. Eight steps, about five minutes; each opens the right panel with the right person.</p></div><div className="row wrap"><Btn v="main" icon="play" onClick={open}>{step.n === 1 && !r ? "Start the walkthrough" : `Go on with step ${step.n}`}</Btn></div></div>
      <div className="way">{([["dev", [["Create the version", 1], ["Freeze and submit it", 2]]], ["quality", [["Start the review", 3], ["Run the tests, judge by ear and eye", 4], ["Certify exactly this version", 5]]], ["admin", [["Approve the release", 6]]], ["live", [["Publish: staging, 10, 50, 100 %", 7], ["Watch it, and roll back if needed", 8]]]] as [PanelId, [string, number][]][]).map(([panel, list]) => <div key={panel}><h3 className="row">{PANEL_NAME[panel]}<Icon name="arrowRight" size={14} /></h3><ol>{list.map(([text, n]) => <li key={n}><St v={n < step.n ? "Done" : n === step.n ? "Running" : "Planned"} text={`${n}`} /><span style={{ fontWeight: n === step.n ? 600 : 400 }}>{text}</span></li>)}</ol></div>)}</div></section>
  </div></main>;
}

function Look() { const [dark, turn] = useLook(); return <Btn v="quiet" icon={dark ? "sun" : "moon"} label={dark ? "Change to the light look" : "Change to the dark look"} onClick={turn} />; }
function SignIn({ panel }: { panel: PanelId }) {
  const { act } = useKit(), def = PANELS.find((p) => p.id === panel)!, [who, setWho] = useState(PEOPLE[panel][0]!.id);
  useEffect(() => { document.title = `Sign in · ${def.name} · UAvatar`; }, [panel]);
  return <main className="door"><div className="gate"><div>
    <div className="row between"><A to="" className="row mut"><Icon name="arrowLeft" size={14} />All panels</A><Look /></div>
    <header className="row top"><Brand tone="dark" /><div><h1 style={{ fontSize: 20 }}>{def.name} Panel</h1><p className="mut">{def.does}</p></div></header>
    <form className="col" onSubmit={(e) => { e.preventDefault(); act({ t: "sign", panel, person: who }); if (!location.hash.includes(`${panel}-`)) go(`${panel}-dashboard`); }}>
      <fieldset className="field"><legend style={{ marginBottom: 6 }}>Sign in as</legend><div className="pick">{PEOPLE[panel].map((p) => <label key={p.id}><input type="radio" name="who" checked={who === p.id} onChange={() => setWho(p.id)} /><Man name={p.name} /><span><b>{p.name}</b><small>{p.role}. {p.note}.</small></span></label>)}</div></fieldset>
      <Btn v="main" type="submit">Sign in</Btn><p className="sub">Simulated sign-in: no password is asked or kept. Choose another person to see what their role can open.</p>
    </form></div></div></main>;
}

function Menu({ panel, page, close }: { panel: PanelId; page: string; close?: () => void }) {
  const { s, args } = useKit(), def = PANELS.find((p) => p.id === panel)!, person = me(s, panel);
  return <nav aria-label={`${def.name} Panel`} onClick={(e) => (e.target as HTMLElement).closest("a") && close?.()}>{def.groups.map(([name, list]) => <div key={name}>{name && <h2>{name}</h2>}<ul>{list.map((x) => { const n = x.count?.(s), ok = allowed(panel, x.id, person); return <li key={x.id}><A to={`${panel}-${x.id}`} title={x.name} {...(page === x.id ? { "aria-current": "page" } : {})}><Icon name={x.icon} /><span>{x.name}</span>{!ok ? <span><Icon name="lock" size={12} /><span className="sr">closed for your role</span></span> : n ? <span className="count">{n}</span> : null}</A>{x.subs && page === x.id && ok && <ul>{x.subs.map(([id, t]) => <li key={id}><A to={`${panel}-${x.id}--${id}`} {...(args[0] === id ? { "aria-current": "page" } : {})}><span>{t}</span></A></li>)}</ul>}</li>; })}</ul></div>)}</nav>;
}

function Frame({ panel, page }: { panel: PanelId; page: string }) {
  const { s, act, mod, setMod, preview, setPreview, who } = useKit(), def = PANELS.find((p) => p.id === panel)!, [slim, setSlim] = useState(false), [menu, setMenu] = useState(false), [find, setFind] = useState(false), [reset, setReset] = useState(false), [dark, turn] = useLook();
  const Body = PAGES[panel][page], ok = allowed(panel, page, who), news = s.rows.audit!.length - s.seen;
  useEffect(() => { const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setFind(true); } }; addEventListener("keydown", key); return () => removeEventListener("keydown", key); }, []);
  const top = <div className="side__top"><Brand tone="dark" /><b>UAvatar</b></div>;
  const foot = <div className="side__foot"><A to="" title="All panels"><Icon name="out" /><span>All panels</span></A></div>;
  return <div className="app" data-slim={slim || undefined}>
    <aside className="side" aria-label="Panel"><a className="sr skip" href="#main" onClick={(e) => { e.preventDefault(); document.querySelector<HTMLElement>(".main h1")?.focus(); }}>Skip to the page</a>{top}<Menu panel={panel} page={page} />{foot}</aside>
    <div className="body">
      <header className="bar">
        <span className="burger"><Btn v="quiet" icon="menu" label="Open the menu" onClick={() => setMenu(true)} /></span><span className="hide-m"><Btn v="quiet" icon="side" label={slim ? "Unfold the menu" : "Fold the menu"} onClick={() => setSlim(!slim)} /></span>
        <span className="bar__name">{def.name}<span className="hide-s"> Panel</span></span>
        <Pop left label="Module" button={(p) => <button type="button" className="btn quiet sm" {...p}>{mod === "all" ? <span>All<span className="hide-s"> modules</span></span> : MOD_NAME[mod]}<Icon name="chevronDown" size={14} /></button>}>{(close) => <div className="menu" role="group">{(["all", "sales", "education", "training"] as const).map((m) => <button key={m} type="button" role="menuitemradio" aria-checked={mod === m} onClick={() => { setMod(m); close(); }}>{mod === m ? <Icon name="check" size={14} /> : <span style={{ width: 14 }} />}{m === "all" ? "All modules" : MOD_NAME[m as Mod]}</button>)}<hr />{["Healthcare", "Consultancy"].map((m) => <button key={m} type="button" disabled><Icon name="lock" size={14} />{m}<small style={{ marginInlineStart: "auto" }}>Planned</small></button>)}</div>}</Pop>
        <button type="button" className="bar__find" onClick={() => setFind(true)} aria-label="Search pages, avatars, versions Ctrl K"><Icon name="search" size={15} /><span>Search pages, avatars, versions</span>{" "}<kbd>Ctrl K</kbd></button>
        <Pop label="About this demo" button={(p) => <button type="button" className="demo" {...p}>Demo<span className="hide-s"> data</span></button>}>{(close) => <><div className="in1 col s"><b>Everything here is made up</b><p className="sub">Companies, people, numbers and test results are fictional. Actions change only this page in your browser. Nothing is a measurement of UAvatar.</p><label className="field"><span>Show every page as</span><select className="in" value={preview} onChange={(e) => { setPreview(e.target.value as Preview); close(); }}>{[["normal", "With demo data"], ["loading", "Loading"], ["empty", "Empty"], ["error", "Error"], ["denied", "No access"]].map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label></div><div className="menu" style={{ borderTop: "1px solid var(--seam)" }}><button type="button" onClick={() => { act({ t: "guide", on: !s.guide }); close(); }}><Icon name="play" />{s.guide ? "Hide the walkthrough" : "Show the walkthrough"}</button><button type="button" onClick={() => { setReset(true); close(); }}><Icon name="undo" />Set the demo back</button></div></>}</Pop>
        <span className="hide-m"><Look /></span>
        <Pop label="Notifications" button={(p) => <button type="button" className={`btn quiet icon${news ? " dot" : ""}`} aria-label={`Notifications${news ? `, ${news} new` : ""}`} {...p}><Icon name="bell" /></button>}>{(close) => <><div className="in1 row between"><b>Notifications</b><Btn small v="quiet" onClick={() => act({ t: "seen" })}>Mark as read</Btn></div><ul className="list" style={{ borderTop: "1px solid var(--seam)" }}>{s.rows.audit!.slice(0, 7).map((x, i) => <li key={x.id}><Man name={x.who} /><span className="grow"><b>{x.what}</b><small>{x.text}. {x.at}</small></span>{i < news && <span className="sr">new</span>}{i < news && <span style={{ width: 7, height: 7, borderRadius: 4, background: "var(--stage)" }} />}</li>)}</ul><div className="in1"><A to={`${panel}-account`} className="link"><span onClick={close}>All activity</span></A></div></>}</Pop>
        <Pop label="Account" button={(p) => <button type="button" className="btn quiet icon" aria-label={`Account of ${who.name}`} {...p}><Man name={who.name} /></button>}>{(close) => <><div className="in1 row"><Man name={who.name} /><span><b>{who.name}</b><small style={{ display: "block" }}>{who.role}</small></span></div><div className="menu" style={{ borderTop: "1px solid var(--seam)" }}><a href={`#${panel}-account`} onClick={close}><Icon name="people" />Account and activity</a><button type="button" onClick={() => { turn(); close(); }}><Icon name={dark ? "sun" : "moon"} />{dark ? "Light look" : "Dark look"}</button><button type="button" onClick={() => act({ t: "sign", panel })}><Icon name="back" />Sign in as somebody else</button><a href="#"><Icon name="out" />All panels</a></div></>}</Pop>
      </header>
      <main className="main"><div className="main__in">
        <Guide />
        {page === "account" ? <Account /> : !Body ? <Page title="Not found"><div className="box"><Blank icon="search" title="This page does not exist" action={<Btn v="main" to={`${panel}-dashboard`}>To the dashboard</Btn>} /></div></Page> : ok ? <Body key={page} /> : <><header className="head"><h1 tabIndex={-1}>{pagesOf(panel).find((x) => x.id === page)?.name}</h1></header><NoAccess title={pagesOf(panel).find((x) => x.id === page)?.name ?? "This page"} role={who.role} /></>}
      </div></main>
    </div>
    <Sheet kind="nav" open={menu} close={() => setMenu(false)} title="Menu"><div style={{ margin: "0 -16px -16px" }}><div className="side"><Menu panel={panel} page={page} close={() => setMenu(false)} />{foot}</div></div></Sheet>
    <Finder open={find} close={() => setFind(false)} panel={panel} />
    <Ask open={reset} close={() => setReset(false)} title="Set the demo back?" yes="Set back" run={() => act({ t: "reset" })}><p>Everything that you changed in this browser goes back to the beginning. Other people do not notice it.</p></Ask>
    <Toast />
  </div>;
}

/** The next step of the release that goes through all four panels. */
function Guide() {
  const { s, act, panel, path } = useKit(), n = nextStep(s);
  if (!s.guide) return null;
  const here = path === n.to;
  return <div className="guide" role="note"><span className="guide__n" aria-hidden="true">{Array.from({ length: 8 }, (_, i) => <i key={i} className={i < n.n ? "on" : ""} />)}</span><span className="grow"><b>Walkthrough {n.n} of 8.</b> {PANEL_NAME[n.panel]}: {n.text}.</span>{!here && <Btn small onClick={() => { act({ t: "sign", panel: n.panel, person: PEOPLE[n.panel][0]!.id }); go(n.to); }}>{n.panel === panel ? "Open" : `Open in ${PANEL_NAME[n.panel]}`}<Icon name="arrowRight" size={14} /></Btn>}<Btn small v="quiet" icon="close" label="Hide the walkthrough" onClick={() => act({ t: "guide", on: false })} /></div>;
}
function Toast() {
  const { s } = useKit(), [gone, setGone] = useState(0), say = s.say;
  useEffect(() => { if (!say) return; const t = setTimeout(() => setGone(say.n), 5200); return () => clearTimeout(t); }, [say?.n]);
  return <div role="status" aria-live="polite">{say && gone !== say.n && <div className="say" key={say.n}><Icon name={say.kind === "ok" ? "check" : say.kind === "bad" ? "alert" : "info"} /><span>{say.text}</span><button type="button" aria-label="Close the message" onClick={() => setGone(say.n)}><Icon name="close" size={14} /></button></div>}</div>;
}
/** Search over the pages of this panel and everything in the registries; arrow keys and Enter. */
function Finder({ open, close, panel }: { open: boolean; close: () => void; panel: PanelId }) {
  const { s } = useKit(), [q, setQ] = useState(""), [i, setI] = useState(0);
  useEffect(() => { if (open) { setQ(""); setI(0); } }, [open]);
  const all = useMemo(() => {
    const at: Record<PanelId, { r: string; a: string }> = { admin: { r: "admin-approvals", a: "admin-avatars" }, dev: { r: "dev-versions", a: "dev-studio" }, quality: { r: "quality-queue", a: "quality-visual" }, live: { r: "live-deployments", a: "live-avatars" } };
    return [...pagesOf(panel).map((p) => ({ k: p.id, name: p.name, kind: "Page", to: `${panel}-${p.id}`, el: <Icon name={p.icon} /> })), ...s.rows.avatars!.map((a) => ({ k: a.id, name: a.name, kind: "Avatar", to: `${at[panel].a}--${a.id}`, el: <Face name={a.name} /> })), ...s.releases.map((r) => ({ k: r.id, name: r.title, kind: r.status, to: `${at[panel].r}--${r.id}`, el: <Mini r={r} /> })), ...(panel === "admin" ? s.rows.orgs!.map((o) => ({ k: o.id, name: o.name, kind: o.kind, to: `admin-organizations--${o.id}`, el: <Icon name="org" /> })) : [])];
  }, [s, panel]);
  const list = all.filter((x) => `${x.name} ${x.kind}`.toLowerCase().includes(q.toLowerCase())).slice(0, 30), cur = Math.min(i, list.length - 1), open1 = (to: string) => { close(); go(to); };
  return <Sheet kind="finder" open={open} close={close} title="Search"><input data-first className="in" role="combobox" aria-expanded="true" aria-controls="found" aria-activedescendant={list[cur] ? `f-${cur}` : undefined} aria-label="Search pages, avatars, versions" placeholder="Type a name or a status" value={q} onChange={(e) => { setQ(e.target.value); setI(0); }} onKeyDown={(e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); const n = (cur + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length; setI(n); document.getElementById(`f-${n}`)?.scrollIntoView({ block: "nearest" }); } if (e.key === "Enter" && list[cur]) { e.preventDefault(); open1(list[cur].to); } }} />
    <div className="found" role="listbox" id="found" aria-label="Results">{list.map((x, n) => <div key={x.kind + x.k} id={`f-${n}`} role="option" aria-selected={n === cur} onClick={() => open1(x.to)} onPointerMove={() => n !== cur && setI(n)}>{x.el}<span>{x.name}</span><small>{x.kind}</small></div>)}{!list.length && <Blank icon="search" title="Nothing found">Try a part of the name.</Blank>}</div></Sheet>;
}
/** The person, what they may do, and what they did: in every panel the same page. */
function Account() {
  const { s, act, panel, who } = useKit(), mine = s.rows.audit!.filter((x) => x.panel === panel), props: PageProps = { title: "Account and activity", up: [[`${PANEL_NAME[panel]} Panel`, `${panel}-dashboard`]], children: null };
  return <Page {...props} say="Who you are here, what your role can do, and what happened in this panel." actions={<Btn icon="back" onClick={() => act({ t: "sign", panel })}>Sign in as somebody else</Btn>}><div className="g12">
    <section className="box"><div className="box__b col"><div className="row"><Man name={who.name} /><div><b>{who.name}</b><p className="sub">{who.role}</p></div></div><p className="mut">{who.note}.</p><div><h2 style={{ marginBottom: 4 }}>What you can open</h2><ul className="col xs">{pagesOf(panel).map((p) => <li key={p.id} className="row between"><span>{p.name}</span><St v={allowed(panel, p.id, who) ? "On" : "Off"} text={allowed(panel, p.id, who) ? "Open" : "Closed"} /></li>)}</ul></div></div></section>
    <section className="box"><div className="box__h"><h2>Activity in this panel</h2></div><ul className="list" style={{ borderTop: "1px solid var(--seam)" }}>{mine.map((x) => <li key={x.id}><Man name={x.who} /><span className="grow"><b>{x.what}</b><small>{x.text}</small></span><span className="sub nw">{x.at}</span></li>)}{!mine.length && <li className="mut">Nothing yet.</li>}</ul></section></div></Page>;
}

