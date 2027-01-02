import { useEffect, useState } from "react";
import { call, useCall } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { MENU, modsOf } from "../../kit/menu";
import type { Me } from "../../kit/pages";
import { Badge, Btn, Chips, Line, Lines, None, Page, Quiet, Say, Sheet, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Select, Wrong } from "../../kit/ui";
import { useDo } from "./bits";

/** /um/help and /um/helps: school/modules/um/help.py. */
interface Ticket { id: string; school: string; role: string; kind: "broken" | "question" | "wish" | "plan"; page: string; state: "open" | "answered" | "closed"; at: string; mine: boolean; new: boolean; said: { ours: boolean; words: string; at: string }[] }
const KINDS: Record<Ticket["kind"], IcName> = { broken: "alert", question: "info", wish: "bulb", plan: "card" };
const STATE: Record<Ticket["state"], Kind> = { open: "warn", answered: "good", closed: "off" };
const MODS: Record<string, string> = { school_admin: "sm", teacher: "te", student: "st", guardian: "fa" };
const day = { day: "numeric", month: "long" } as const;

/** Every role of a school: what does not work is told to UAvatar here, and the answer stands here too. */
export function HelpPage({ me }: { me: Me }) {
  const { t } = useTexts(), list = useCall<Ticket[]>("/um/help"), [open, setOpen] = useState(""), one = list.data?.find((x) => x.id === open);
  const add = <Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("um.help.new")}</Btn>;
  if (list.error && !list.data) return <Wrong error={list.error} again={list.again} />;
  return (
    <Page title={t("um.help.title")} act={add}>
      {!list.data ? <Busy /> : list.data.length ? <div className="sf-card um-list"><Tickets rows={list.data} open={setOpen} /></div> : <None icon="info" title={t("um.help.none")}>{t("um.help.none_sub")}</None>}
      {open === "new" && <Report me={me} onClose={() => setOpen("")} done={() => (list.again(), setOpen(""))} />}
      {one && <Talk key={one.id} one={one} again={list.again} onClose={() => setOpen("")} />}
    </Page>
  );
}

function Tickets({ rows, open }: { rows: Ticket[]; open: (id: string) => void }) {
  const { t, date } = useTexts();
  return (
    <Lines label={t("um.help.title")}>
      {rows.map((x) => <Line key={x.id} lead={<Badge icon={KINDS[x.kind]} kind={x.state === "closed" ? "off" : "acc"} />} name={x.said[0]?.words.slice(0, 90)}
        sub={[x.school, x.school || !x.mine ? t(`kit.role.${MODS[x.role]}`) : "", date(x.at, day)].filter(Boolean).join(" · ")} right={<Say kind={STATE[x.state]}>{t(x.new ? "um.help.new_answer" : `um.help.${x.state}`)}</Say>} onClick={() => open(x.id)} />)}
    </Lines>
  );
}

function Report({ me, onClose, done }: { me: Me; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), asked = new URLSearchParams(location.hash.split("?")[1] ?? location.search).get("kind") === "plan";
  const [kind, setKind] = useState<string | undefined>(asked ? "plan" : undefined), [page, setPage] = useState(""), [words, setWords] = useState(""), pages = modsOf(me).flatMap((mod) => MENU[mod].map((tab) => `${mod}.${tab.key}`));
  const kinds = Object.keys(KINDS).filter((k) => k !== "plan" || me.roles.includes("school_admin"));
  return (
    <Sheet title={t("um.help.new")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!kind || !words.trim()} onClick={() => void run(() => call("POST", "/um/help", { kind, page, words }), t("um.help.sent")).then((ok) => ok && done())}>{t("um.help.send")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Chips label={t("um.help.what")} value={kind} set={setKind} options={kinds.map((k) => ({ value: k, label: t(`um.help.kind.${k}`) }))} />
      {kind === "broken" && <Select label={t("um.help.where")} optional value={page} onChange={(e) => setPage(e.target.value)} options={[{ value: "", label: t("um.help.anywhere") }, ...pages.map((p) => ({ value: p, label: t(`kit.tab.${p}`) }))]} />}
      <Words label={t("um.help.words")} value={words} set={setWords} />
      <Say kind="off" icon="lock">{t("um.help.no_names")}</Say>
    </Sheet>
  );
}

function Words({ label, value, set }: { label: string; value: string; set: (v: string) => void }) {
  return <label className="um-words"><b>{label}</b><textarea className="uav-input" rows={4} maxLength={2000} value={value} dir="auto" onChange={(e) => set(e.target.value)} /></label>;
}

/** What was said, in its order. The person of the school writes on or says that it is settled; the office reads the reports of the others. */
function Talk({ one, again, onClose }: { one: Ticket; again: () => void; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [words, setWords] = useState(""), live = one.mine && one.state !== "closed";
  const done = (ok: boolean) => { if (ok) { setWords(""); again(); } };
  useEffect(() => { if (one.new) void call("POST", `/um/help/${one.id}/seen`).then(again, () => undefined); }, [one.id, one.new, again]);
  return (
    <Sheet title={t(`um.help.kind.${one.kind}`)} sub={one.page && t(`kit.tab.${one.page}`)} onClose={onClose} busy={busy}
      foot={live ? <><Btn busy={busy} onClick={() => void run(() => call("POST", `/um/help/${one.id}/close`), t("um.help.settled_done")).then((ok) => (done(ok), ok && onClose()))}>{t("um.help.settled")}</Btn><Btn kind="primary" busy={busy} disabled={!words.trim()} onClick={() => void run(() => call("POST", `/um/help/${one.id}/words`, { words }), t("um.help.sent")).then(done)}>{t("um.help.send")}</Btn></> : <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      {no && <Wrong error={no} />}
      <Sayings one={one} />
      {live ? <Words label={t("um.help.more")} value={words} set={setWords} /> : <Quiet>{t(one.state === "closed" ? "um.help.is_closed" : "um.help.of_other")}</Quiet>}
    </Sheet>
  );
}
function Sayings({ one, them = "um.help.school" }: { one: Ticket; them?: string }) {
  const { t, date } = useTexts();
  return <ul className="um-talk">{one.said.map((w, i) => <li key={i} data-ours={w.ours || undefined}><small><bdi>{w.ours ? "UAvatar" : one.mine ? t("um.help.you") : t(them)}</bdi> · {date(w.at, { ...day, hour: "2-digit", minute: "2-digit" })}</small><p dir="auto">{w.words}</p></li>)}</ul>;
}

/** UMaster: the reports of all schools, what waits first. It reads the school and the role, never who wrote. */
export function Helps() {
  const { t } = useTexts(), list = useCall<Ticket[]>("/um/helps"), [open, setOpen] = useState(""), one = list.data?.find((x) => x.id === open);
  if (list.error && !list.data) return <Wrong error={list.error} again={list.again} />;
  return (
    <Page title={t("um.help.title")}>
      {!list.data ? <Busy /> : list.data.length ? <div className="sf-card um-list"><Tickets rows={list.data} open={setOpen} /></div> : <None icon="ok" title={t("um.help.none_waits")} />}
      {one && <Answer key={one.id} one={one} done={list.again} onClose={() => setOpen("")} />}
    </Page>
  );
}
function Answer({ one, done, onClose }: { one: Ticket; done: () => void; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [words, setWords] = useState("");
  const send = (close: boolean) => void run(() => call("POST", `/um/helps/${one.id}/answer`, { words, close }), t("um.help.answer_sent")).then((ok) => ok && (done(), onClose()));
  return (
    <Sheet title={one.school} sub={[t(`kit.role.${MODS[one.role]}`), t(`um.help.kind.${one.kind}`), one.page && t(`kit.tab.${one.page}`)].filter(Boolean).join(" · ")} onClose={onClose} busy={busy}
      foot={<><Btn busy={busy} disabled={!words.trim()} onClick={() => send(true)}>{t("um.help.answer_close")}</Btn><Btn kind="primary" busy={busy} disabled={!words.trim()} onClick={() => send(false)}>{t("um.help.answer")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Sayings one={one} />
      <Words label={t("um.help.your_answer")} value={words} set={setWords} />
    </Sheet>
  );
}
