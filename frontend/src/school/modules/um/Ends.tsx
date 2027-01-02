import { useEffect, useState } from "react";
import { call, useCall } from "../../kit/api";
import { Badge, Btn, Chips, Line, Lines, None, Note, Quiet, Say, Sheet, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { printPage } from "../safety/offers";
import { useDo } from "./bits";

/** GET /safety/leavings: school/modules/safety/leaving.py. */
export interface Ending {
  id: string; school: string; school_uid: string; state: "asked" | "waiting" | "stopped" | "done"; asked_at: string; asked_name: string; yes_at: string | null; yes_name: string | null; due_at: string | null;
  stopped_at: string | null; stopped_name: string | null; done_at: string | null; rows: number; files: number; copies_until: string | null; over: boolean; running: boolean; failed: string;
}
const day = { day: "numeric", month: "long", year: "numeric" } as const;
/** What waits for somebody at UAvatar: the second yes, a deletion whose days are over, or one that failed. */
export const waitsForUs = (e: Ending) => e.state === "asked" || (e.state === "waiting" && !e.running && (e.over || !!e.failed));

/** The schools whose contract ends, and the proofs of those that are gone. */
export function Ends({ rows, again, onClose }: { rows: Ending[]; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), [open, setOpen] = useState(rows.length === 1 ? rows[0].id : ""), one = rows.find((r) => r.id === open);
  if (one) return <OneEnd e={one} again={again} onClose={() => (rows.length === 1 ? onClose() : setOpen(""))} />;
  const kind: Record<Ending["state"], Kind> = { asked: "warn", waiting: "wait", stopped: "off", done: "good" };
  const when = (e: Ending) => ({ asked: e.asked_at, waiting: e.due_at, stopped: e.stopped_at, done: e.done_at })[e.state];
  return (
    <Sheet title={t("um.ends")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines label={t("um.ends")}>{rows.slice(0, 20).map((e) => <Line key={e.id} lead={<Badge icon="school" kind={kind[e.state]} />} name={e.school} sub={t(`um.ends.${e.state}`, { day: date(when(e)!, day) })} onClick={() => setOpen(e.id)} />)}</Lines>
    </Sheet>
  );
}

function OneEnd({ e, again, onClose }: { e: Ending; again: () => void; onClose: () => void }) {
  const { t, date, language } = useTexts(), { busy, no, run } = useDo(), [word, setWord] = useState(""), n = new Intl.NumberFormat(language), on = (d: string | null) => (d ? date(d, day) : "");
  // the work is done by the keeper beside the service: ask again until it is over
  useEffect(() => {
    if (!e.running) return;
    const waits = setInterval(again, 4000);
    return () => clearInterval(waits);
  }, [e.running, again]);
  const say = (answer: "yes" | "no" | "now", said: string) => run(() => call("POST", `/safety/leavings/${e.id}/${answer}`, answer === "yes" ? { word: word.trim() } : undefined), t(said)).then((ok) => ok && again());
  const sure = word.trim().toUpperCase() === "DELETE";
  const proof = [t("um.ends.proof.1", { school: e.school, id: e.school_uid }), t("um.ends.proof.2", { name: e.asked_name, day: on(e.asked_at) }), t("um.ends.proof.3", { name: e.yes_name ?? "", day: on(e.yes_at) }), t("um.ends.proof.4", { day: on(e.done_at), rows: n.format(e.rows), files: n.format(e.files) }),
    e.copies_until ? t("um.ends.proof.5", { day: on(e.copies_until) }) : t("um.ends.proof.5_none"), t("um.ends.proof.6")];
  const foot = e.state === "asked" ? <><Btn busy={busy} onClick={() => void say("no", "um.ends.stopped_now")}>{t("um.ends.goes_on")}</Btn>{sure && <Btn kind="danger" busy={busy} onClick={() => void say("yes", "um.ends.agreed")}>{t("um.ends.yes")}</Btn>}</>
    : e.state === "waiting" ? <><Btn busy={busy} disabled={e.running} onClick={() => void say("no", "um.ends.stopped_now")}>{t("um.ends.stop")}</Btn>{e.over && <Btn kind="danger" busy={busy || e.running} onClick={() => void say("now", "um.ends.begun")}>{t("um.ends.now")}</Btn>}</>
      : <>{e.state === "done" && <Btn icon="print" onClick={() => printPage(language, t("um.ends.proof"), proof)}>{t("um.ends.print")}</Btn>}<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>;
  return (
    <Sheet title={e.school} sub={t("um.ends")} onClose={onClose} busy={busy} foot={foot}>
      <Wrong error={no} />
      {e.failed && !e.running && <Note kind="bad" title={t("um.ends.failed")}>{e.failed}</Note>}
      {e.state === "done" ? <Lines>{proof.slice(1).map((p) => <Line key={p} icon="ok" name={p} />)}</Lines> : (
        <Lines>
          <Line icon="ok" name={t("um.ends.first", { name: e.asked_name })} sub={on(e.asked_at)} />
          {e.yes_at && <Line icon="ok" name={t("um.ends.second", { name: e.yes_name ?? "" })} sub={on(e.yes_at)} />}
          {e.state === "waiting" && <Line icon="clock" name={t(e.running ? "um.ends.runs" : e.over ? "um.ends.over" : "um.ends.until", { day: on(e.due_at) })} sub={t("um.ends.both_stop")} />}
          {e.state === "stopped" && <Line icon="undo" name={t("um.ends.stopped_by", { name: e.stopped_name ?? "" })} sub={on(e.stopped_at)} />}
        </Lines>
      )}
      {e.state === "asked" && <><Note kind="bad" title={t("um.ends.what")}>{t("um.ends.what_more")}</Note><TextInput label={t("um.audit.type")} placeholder="DELETE" dir="ltr" autoComplete="off" value={word} onChange={(x) => setWord(x.target.value)} /></>}
    </Sheet>
  );
}

/** GET /safety/looks: school/modules/safety/closer.py. */
export interface Look { id: string; school: string; what: string[]; why: string; until: string }
interface Choice { id: string; name: string; at: string | null }
interface Choices extends Look { classes: Choice[]; lessons: Choice[]; chosen: string[] }
interface TheClass { name: string; named: boolean; people: { who: string; right: number | null; of: number | null }[] }
interface TheLesson { title: string; class_name: string; subject: string; state: string; started_at: string | null; ended_at: string | null; there: number; questions: { text: string; state: string }[] }

/** What a school said yes to, for as long as it said. Each press on a class or a lesson stands in the log of the school. */
export function Looks({ rows, onClose }: { rows: Look[]; onClose: () => void }) {
  const { t, date } = useTexts(), [open, setOpen] = useState(rows.length === 1 ? rows[0].id : "");
  const hour = { hour: "2-digit", minute: "2-digit", hourCycle: "h23", day: "numeric", month: "short" } as const, one = rows.find((r) => r.id === open);
  if (one) return <OneLook look={one} until={date(one.until, hour)} onClose={() => (rows.length === 1 ? onClose() : setOpen(""))} />;
  return (
    <Sheet title={t("um.looks")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines label={t("um.looks")}>{rows.map((r) => <Line key={r.id} icon="eye" name={r.school} sub={`${r.what.map((w) => t(`um.ask.${w}`)).join(comma())} · ${t("um.looks.until", { at: date(r.until, hour) })}`} onClick={() => setOpen(r.id)} />)}</Lines>
    </Sheet>
  );
}

function OneLook({ look, until, onClose }: { look: Look; until: string; onClose: () => void }) {
  const { t } = useTexts(), { data, error } = useCall<Choices>(`/safety/looks/${look.id}`), [at, setAt] = useState("");
  const all = [...(data?.classes ?? []).map((c) => ({ ...c, kind: "class" })), ...(data?.lessons ?? []).map((c) => ({ ...c, kind: "lesson" }))];
  const fixed = all.filter((c) => data?.chosen.includes(c.id)), can = all.filter((c) => !fixed.some((f) => f.kind === c.kind) || data?.chosen.includes(c.id)), now = at || (can.length === 1 ? `${can[0].kind}/${can[0].id}` : ""), [kind, one] = now.split("/");
  return (
    <Sheet title={look.school} sub={t("um.looks.until", { at: until })} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={error} />
      {!data ? !error && <Busy /> : can.length ? (
        <>
          {!now && <Quiet>{t("um.looks.choose")}</Quiet>}
          <Chips label={t("um.looks.choose")} value={now || undefined} set={setAt} options={can.slice(0, 14).map((c) => ({ value: `${c.kind}/${c.id}`, label: c.name }))} />
        </>
      ) : <None icon="eye" title={t("um.looks.nothing")} />}
      {kind === "class" && <Class key={one} path={`/safety/looks/${look.id}/class/${one}`} />}
      {kind === "lesson" && <Lesson key={one} path={`/safety/looks/${look.id}/lesson/${one}`} />}
      <Say kind="off" icon="lock">{t("um.looks.noted")}</Say>
    </Sheet>
  );
}

function Class({ path }: { path: string }) {
  const { t } = useTexts(), { data, error } = useCall<TheClass>(path);
  if (!data) return error ? <Wrong error={error} /> : <Busy />;
  return <Lines label={data.name}>{data.people.map((p) => <Line key={p.who} icon="users" name={data.named ? p.who : t("um.looks.student", { n: p.who })} right={p.of === null ? undefined : p.of ? <b>{t("um.looks.right", { right: p.right ?? 0, of: p.of })}</b> : <Quiet>{t("um.looks.no_marks")}</Quiet>} />)}</Lines>;
}

function Lesson({ path }: { path: string }) {
  const { t, date } = useTexts(), { data: l, error } = useCall<TheLesson>(path), at = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" } as const;
  if (!l) return error ? <Wrong error={error} /> : <Busy />;
  return (
    <Lines label={l.title}>
      <Line icon="book" name={l.title || l.subject} sub={l.class_name} />
      <Line icon="clock" name={[l.started_at && date(l.started_at, { ...at, day: "numeric", month: "short" }), l.ended_at && date(l.ended_at, at)].filter(Boolean).join(" – ")} sub={t("um.looks.there", { n: l.there })} />
      {l.questions.slice(0, 12).map((q, i) => <Line key={i} icon="chat" name={q.text} />)}
    </Lines>
  );
}
