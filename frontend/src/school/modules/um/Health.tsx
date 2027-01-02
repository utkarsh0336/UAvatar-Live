import { useEffect, useState, type ReactNode } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Fold, Line, Lines, Need, Note, Page, Quiet, Say, Sheet, type IcName, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { useDo } from "./bits";

interface Thing { what: string; group: string; state: "works" | "slow" | "down" | "off" | "not_set_up" | "not_checked"; practice: boolean; numbers: Record<string, unknown> }
interface State { checked_at: string; things: Thing[]; availability: { what: string; checks: number; good: number; days: number; share: number }[]; alarms: { open: number }; answers: { n: number; middle: number; slow: number; most: number } }
interface School { id: string; name: string; rooms: number; rooms_here: number }
interface Copies {
  keeper: boolean; last: { at: string; seconds: number; bytes: number } | null; proof: { at: string; until_back: number } | null; days: number; night: string;
  place: "other_disk" | "same_disk" | "away" | "unknown"; running: { what: "copy" | "proof" } | null; failed: string; state: "good" | "look" | "bad";
}
interface Update { began: string; ended: string | null; before: string; version: string; result: "running" | "done" | "went_back" | "failed"; step: string }
/** What was promised (docs/school/papers/TARGETS.md): it stands beside what was measured. */
const TARGET = { pages_ms: 300, share: 0.995 };
const KIND: Record<Thing["state"], Kind> = { works: "good", slow: "warn", down: "bad", off: "off", not_set_up: "off", not_checked: "off" };

/** Canvas "UmHealth": is everything all right? Only what this computer has really measured; what nobody measures yet is called so. */
export function Health() {
  const { t, language, date } = useTexts(), state = useCall<State>("/machines/state"), schools = useCall<School[]>("/um/schools"), list = useCall<{ total: number; counts: { works: number } }>("/acceptance/lines"), copies = useCall<Copies>("/safety/copies"), [open, setOpen] = useState(""), { busy, no, run } = useDo();
  const error = [state, schools].find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!state.data || !schools.data) return <Busy />;
  const s = state.data, pages = s.things.find((x) => x.what === "pages"), ms = typeof pages?.numbers.ms === "number" ? pages.numbers.ms : null;
  const ours = s.things.filter((x) => x.group === "school" || x.group === "pc"), broken = ours.filter((x) => x.state === "down" || x.state === "slow"), off = schools.data.reduce((n, x) => n + x.rooms - x.rooms_here, 0);
  // the Arabic percent carries a mark that turns its whole line from left to right
  const share = s.availability.length ? Math.min(...s.availability.map((a) => a.share)) : null, percent = (x: number) => new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 2 }).format(x).replace(/\u200e/g, ""), days = Math.max(0, ...s.availability.map((a) => a.days));
  const check = () => run(() => call("POST", "/machines/check", {}), t("um.health.checked")).then((ok) => ok && (state.again(), schools.again()));
  const close = <Btn kind="primary" onClick={() => setOpen("")}>{t("kit.close")}</Btn>;
  const say = (kind: Kind, key: string) => <Say kind={kind}>{t(`um.health.${key}`)}</Say>;
  return (
    <Page title={t("kit.tab.um.health")} act={<Btn icon="sync" busy={busy} onClick={check}>{t("um.health.check")}</Btn>}>
      <Wrong error={no} />
      {s.alarms.open ? <Note kind="bad" title={t("um.health.alarms", { n: s.alarms.open })} act={<Btn kind="primary" small href="/machines">{t("um.health.look")}</Btn>} />
        : broken.length ? <Note kind={broken.some((x) => x.state === "down") ? "bad" : "warn"} title={t("um.health.broken", { what: broken.map((x) => t(`machines.what.${x.what}`)).join(comma()) })} act={<Btn kind="primary" small onClick={() => setOpen("pcs")}>{t("um.health.look")}</Btn>} />
          : off ? <Note kind="warn" title={t("um.health.only_rooms", { n: off })} act={<Btn kind="primary" small onClick={() => setOpen("pcs")}>{t("um.health.look")}</Btn>} />
            : <Note kind="good" title={t("um.health.all_well")} />}
      <Doors n={2} least={168} label={t("kit.tab.um.health")} doors={[
        { key: "fast", icon: "speed", name: t("um.health.answers"), sub: ms === null ? t("um.health.not_measured") : t("um.health.pages_after", { n: ms }), foot: ms === null ? say("off", "unknown") : say(ms < 1000 ? "good" : "warn", ms < 1000 ? "fast" : "slow"), open: () => setOpen("fast") },
        { key: "up", icon: "pulse", name: t("um.health.up"), sub: share === null ? t("um.health.not_measured") : t("um.health.up_share", { share: percent(share) }), foot: share === null ? say("off", "unknown") : say(share >= 0.99 ? "good" : "warn", share >= 0.99 ? "good" : "look"), open: () => setOpen("up") },
        { key: "pcs", icon: "server", kind: off || broken.length ? "warn" : "acc", name: t("um.health.pcs"), sub: off ? t("um.health.rooms_off", { n: off }) : t("um.health.all_on"), foot: say(off || broken.length ? "warn" : "good", off || broken.length ? "look" : "good"), open: () => setOpen("pcs") },
        { key: "copy", icon: "shield", kind: copies.data?.state === "good" ? "acc" : "warn", name: t("um.health.copy"),
          sub: !copies.data ? "…" : copies.data.last ? t("um.copies.at", { at: date(copies.data.last.at, WHEN) }) : t("um.copies.none"),
          foot: !copies.data ? say("off", "unknown") : copies.data.running ? <Say kind="wait">{t("um.copies.working")}</Say> : copies.data.state === "good" ? <Say>{t("um.copies.safe")}</Say>
            : !copies.data.last ? say("warn", "missing") : <Say kind={copies.data.state === "bad" ? "bad" : "warn"}>{t(copies.data.state === "look" && copies.data.place === "same_disk" ? "um.copies.same" : "um.copies.late")}</Say>,
          open: () => setOpen("copy") },
      ]} />
      {!!list.data?.total && <Need icon="target" kind="acc" text={t("um.health.list", { n: list.data.counts.works, of: list.data.total })} act={t("um.health.look")} href="/acceptance" />}
      <Need icon="cam" kind="acc" text={t("online.title")} act={t("um.health.look")} href="/online" />
      {open === "fast" && (
        <Sheet title={t("um.health.answers")} sub={t("um.health.answers_sub")} onClose={() => setOpen("")} foot={close}>
          <Lines label={t("um.health.answers")}>
            {ours.filter((x) => typeof x.numbers.ms === "number").map((x) => <Line key={x.what} icon={x.state === "slow" || (x.what === "pages" && (x.numbers.ms as number) > TARGET.pages_ms) ? "alert" : "ok"} name={t(`machines.what.${x.what}`)} sub={x.what === "pages" ? t("um.health.target_ms", { n: TARGET.pages_ms }) : undefined} right={<b className="sf-big">{t("um.health.ms", { n: x.numbers.ms as number })}</b>} />)}
            <Line icon="face" name={t("um.health.ai_answer")} sub={<>{s.answers.n ? t("um.health.ai_answer_of", { n: s.answers.n, slow: (s.answers.slow / 1000).toFixed(1) }) : t("um.health.ai_answer_why")} · {t("um.health.target_answer")}</>}
              right={s.answers.n ? <b className="sf-big" style={{ whiteSpace: "nowrap" }}>{s.answers.middle < 100 ? t("um.health.under_second") : t("um.health.seconds", { n: (s.answers.middle / 1000).toFixed(1) })}</b> : <Say kind="off">{t("um.health.not_measured")}</Say>} />
            {s.things.filter((x) => x.group === "module1").map((x) => <Line key={x.what} icon="chip" name={t(`machines.what.${x.what}`)} right={<Say kind={KIND[x.state]}>{t(`um.health.state.${x.state}`)}</Say>} />)}
          </Lines>
        </Sheet>
      )}
      {open === "up" && (
        <Sheet title={t("um.health.up")} sub={t("um.health.up_days", { n: days })} onClose={() => setOpen("")} foot={<><Btn href="/um/audit/incidents">{t("um.health.incidents")}</Btn>{close}</>}>
          {s.availability.length ? <Lines label={t("um.health.up")}>{s.availability.map((a) => <Line key={a.what} icon={a.share === 1 ? "ok" : "alert"} name={t(`machines.what.${a.what}`)} sub={t("um.health.checks", { n: a.good, of: a.checks })} right={<b className="sf-big">{percent(a.share)}</b>} />)}</Lines> : <Quiet>{t("um.health.not_measured")}</Quiet>}
          <Quiet>{t("um.health.target_share", { share: percent(TARGET.share) })} {t("um.health.only_running")}</Quiet>
        </Sheet>
      )}
      {open === "pcs" && <Computers schools={schools.data} things={s.things} at={date(s.checked_at, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })} close={close} onClose={() => setOpen("")} />}
      {open === "copy" && <Backup copies={copies} close={close} onClose={() => setOpen("")} />}
    </Page>
  );
}

const WHEN = { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" } as const;
/** The sealed copies for an emergency: the last one, whether it came back when it was tried, and where it lies. The work is done by the keeper beside the service, so the page asks again until it is done. */
function Backup({ copies, close, onClose }: { copies: ReturnType<typeof useCall<Copies>>; close: ReactNode; onClose: () => void }) {
  const { t, date, language } = useTexts(), { busy, no, run } = useDo(), c = copies.data, going = c?.running, again = copies.again;
  useEffect(() => {
    if (!going) return;
    const clock = setInterval(again, 2000);
    return () => clearInterval(clock);
  }, [going, again]);
  const size = (bytes: number) => new Intl.NumberFormat(language, { style: "unit", unit: bytes < 1e9 ? "megabyte" : "gigabyte", maximumFractionDigits: 1 }).format(bytes / (bytes < 1e9 ? 1e6 : 1e9));
  const time = (s: number) => (s < 90 ? t("um.copies.seconds", { n: Math.max(1, Math.round(s)) }) : t("um.copies.minutes", { n: Math.round(s / 60) }));
  const ask = (what: "copy" | "proof") => run(() => call("POST", "/safety/copies", { what }), t("um.copies.asked")).then(again);
  return (
    <Sheet title={t("um.health.copy")} sub={t("um.copies.sub")} onClose={onClose}
      foot={<>{close}{c?.last && <Btn busy={busy || going?.what === "proof"} onClick={() => ask("proof")}>{t("um.copies.try")}</Btn>}<Btn icon="shield" busy={busy || going?.what === "copy"} onClick={() => ask("copy")}>{t("um.copies.now")}</Btn></>}>
      <Wrong error={no ?? copies.error} />
      {!c ? <Busy /> : (
        <>
          {c.failed ? <Note kind="bad" title={t(c.last ? "um.copies.failed" : "um.copies.failed_none")}><span dir="auto">{c.failed}</span></Note> : !c.keeper && <Note kind="warn" title={t("um.copies.no_keeper")} />}
          <Lines label={t("um.health.copy")}>
            <Line icon={c.last ? "ok" : "alert"} name={t("um.copies.last")} sub={c.last ? t("um.copies.what", { size: size(c.last.bytes), time: time(c.last.seconds) }) : undefined} right={going?.what === "copy" ? <Say kind="wait">{t("um.copies.working")}</Say> : <b>{c.last ? date(c.last.at, WHEN) : t("um.copies.none")}</b>} />
            <Line icon={c.proof ? "ok" : "alert"} name={t("um.copies.proof")} sub={c.proof ? t("um.copies.proof_yes", { time: time(c.proof.until_back), at: date(c.proof.at, WHEN) }) : t("um.copies.proof_no")} right={going?.what === "proof" ? <Say kind="wait">{t("um.copies.working")}</Say> : undefined} />
            <Line icon={c.place === "other_disk" ? "ok" : "alert"} name={t("um.copies.place")} sub={t(`um.copies.place.${c.place}`)} />
            <Line icon="calendar" name={t("um.copies.night")} sub={c.night ? t("um.copies.night_at", { at: c.night, n: c.days }) : t("um.copies.night_no")} />
          </Lines>
        </>
      )}
    </Sheet>
  );
}

const PC: Record<string, IcName> = { school: "server", database: "folder", memory: "chip", processor: "speed", disk: "folder", graphics: "chip" };
/** Canvas "UmPcs". The page only looks: nothing is restarted or added from here. */
function Computers({ schools, things, at, close, onClose }: { schools: School[]; things: Thing[]; at: string; close: ReactNode; onClose: () => void }) {
  const { t, language } = useTexts(), n = new Intl.NumberFormat(language, { maximumFractionDigits: 0 });
  const rooms = schools.reduce((x, s) => x + s.rooms, 0), here = schools.reduce((x, s) => x + s.rooms_here, 0);
  const sub = (x: Thing) => (typeof x.numbers.free_gb === "number" ? t("um.health.free", { n: n.format(x.numbers.free_gb), of: n.format(x.numbers.total_gb as number) }) : typeof x.numbers.percent === "number" ? t("um.health.busy", { n: n.format(x.numbers.percent) }) : undefined);
  return (
    <Sheet title={t("um.health.pcs")} sub={t("um.health.looked", { at })} onClose={onClose} foot={<><Btn href="/machines">{t("um.health.details")}</Btn>{close}</>}>
      <Lines label={t("um.health.pcs")}>
        <Fold icon={rooms > here ? "alert" : "ok"} label={t("um.health.rooms")} value={t("um.health.rooms_now", { off: rooms - here, on: here })}>
          <Lines>{schools.filter((s) => s.rooms > s.rooms_here).map((s) => <Line key={s.id} name={s.name} right={<span className="sf-quiet">{t("um.health.off_of", { n: s.rooms - s.rooms_here, of: s.rooms })}</span>} />)}</Lines>
        </Fold>
        <Updates />
        {things.filter((x) => x.what in PC).map((x) => <Line key={x.what} icon={PC[x.what]} name={t(`machines.what.${x.what}`)} sub={sub(x)} right={<Say kind={KIND[x.state]}>{t(`um.health.state.${x.state}`)}</Say>} />)}
      </Lines>
      <Quiet>{t("um.health.no_restart")}</Quiet>
    </Sheet>
  );
}

const LONG = 3 * 3600e3; // an update takes minutes, and its copy before it at most some hours: one that still "runs" after that was broken off with the server itself
/** The updates of the server, as it wrote them down itself: the last one on the line, the ones before it under it. Nothing is started from here. */
function Updates() {
  const { t, date } = useTexts(), { data, error } = useCall<{ there: boolean; updates: Update[] }>("/machines/updates"), all = data?.updates.slice(0, 5) ?? [];
  const what = (u: Update) => (u.result === "running" && Date.now() - Date.parse(u.began) > LONG ? "broke_off" : u.result), how = (u: Update) => t(`um.updates.${what(u)}`), at = (u: Update) => date(u.ended ?? u.began, WHEN);
  const where = (u: Update) => !["done", "running"].includes(what(u)) && u.step && t("um.updates.stopped_at", { step: t(`um.updates.step.${u.step.replace(/ /g, "_")}`) });
  return (
    <Fold icon={all[0] && !["done", "running"].includes(what(all[0])) ? "alert" : "sync"} label={t("um.updates.title")}
      value={error ? t("um.health.unknown") : !data ? "…" : all[0] ? t("um.updates.last", { at: at(all[0]), how: how(all[0]) }) : t(data.there ? "um.updates.none" : "um.updates.no_server")}>
      {all.length > 0 && <Lines label={t("um.updates.title")}>{all.map((u) => <Line key={u.began} name={t("um.updates.version", { v: u.version })} sub={where(u) || at(u)} right={<Say kind={({ done: "good", running: "wait", went_back: "warn", broke_off: "warn", failed: "bad" } as const)[what(u)]}>{how(u)}</Say>} />)}</Lines>}
    </Fold>
  );
}
