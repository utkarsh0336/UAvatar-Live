import { useState } from "react";
import { useCall } from "../../kit/api";
import { Btn, Cards, Go, Link, Need, None, Page, Part, Quiet, Stage, Tile, type IcName, type Kind } from "../../kit/simple";
import { useStart } from "../../kit/start";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { clockNow, type Script } from "../classroom/offers";
import { runs, SlotSheet, useDay, type Ahead, type Slot, type Today } from "./parts";

/** What waits for the teacher: the steps of /home/start that carry a number, in the order of the service. */
const NEEDS: Record<string, [IcName, Kind]> = { hands: ["hand", "warn"], mark: ["quiz", "warn"], ideas: ["bulb", "acc"], approve: ["book", "acc"] };
const HOUR = 36e5;

/** Canvas "Te": the lesson that runs or comes next, what needs the teacher, and the three lessons after it. */
export function Classes() {
  const { t, date } = useTexts(), day = useDay();
  const start = useStart(), now = useCall<Today>("/classroom/today"), ahead = useCall<Ahead>("/classroom/ahead");
  const [open, setOpen] = useState<Slot>();
  // the lesson that runs; else one whose hour has come and that nobody has begun yet
  const live = now.data?.sessions.find(runs) ?? now.data?.sessions.find((s) => s.state === "planned" && Math.abs(Date.now() - Date.parse(s.planned_at ?? "")) < HOUR);
  const script = useCall<Script>(live && runs(live) ? `/classroom/sessions/${live.id}/script` : "").data;
  const error = start.error ?? now.error ?? ahead.error;
  if (error && !start.data) return <Wrong error={error} again={() => (start.again(), now.again(), ahead.again())} />;
  if (!start.data || !now.data || !ahead.data) return <Busy />;
  const page = start.data, slots = ahead.data.slots, next = live ? undefined : slots[0], after = slots.filter((s) => s !== next && s.session_id !== live?.id).slice(0, 3);
  const needs = page.steps.filter((s) => s.n && NEEDS[s.key]).slice(0, 3), when = (s: Slot) => `${day(s.day, page.today)}, ${s.at}`;
  const at = live && script ? clockNow(live.clock, performance.now(), script.length).t : 0;
  const written = (script?.steps ?? []).filter((s) => s.start <= at).map((s) => s.parts.map((p) => p.write).join("").trim()).filter(Boolean).slice(-3);
  const lines = live ? (written.length ? written.map((w, i) => (i === written.length - 1 ? { gold: w } : w)) : [live.lesson_title]) : next ? [next.lesson_title || subjectName(t, next.subject), { gold: next.at }] : [];
  return (
    <Page title={t("te.classes")} sub={date(`${page.today}T12:00:00`, { weekday: "long", day: "numeric", month: "long" })}>
      <div className="te-two">
        {live || next ? (
          <Tile none label={t(live ? "te.now" : "te.next")} className="te-now">
            <Stage pose={live ? "points" : "explains"} lines={lines} live={live && runs(live) ? t("te.live_tag") : undefined} size={1.35} x={40} fill />
            <div className="te-now__bar">
              <b className="te-class" dir="auto">{live?.class_name ?? next!.class_name}</b>
              <span className="te-now__t"><b dir="auto">{live?.lesson_title ?? (next!.lesson_title || subjectName(t, next!.subject))}</b><Quiet>{live ? (runs(live) ? t("te.here_of", { n: live.present, of: live.students }) : t("te.not_begun")) : when(next!)}</Quiet></span>
              {live ? <Btn kind="primary" icon="live" href={`/te/live?id=${live.id}`}>{t("te.open_lesson")}</Btn>
                : next!.session_id ? <Btn kind="primary" icon="live" onClick={() => setOpen(next)}>{t("te.open_lesson")}</Btn>
                : <Btn kind="primary" icon="steps" href={`/te/setup?class=${next!.class_id}&day=${next!.day}&at=${next!.at}`}>{t("te.prepare")}</Btn>}
            </div>
          </Tile>
        ) : <Tile><None icon="calendar" title={t("te.no_lessons")} act={<Btn kind="primary" icon="steps" href="/te/setup">{t("te.prepare")}</Btn>} /></Tile>}
        <Part title={t("te.needs")} grow>
          {needs.length > 0 && <Cards n={1} gap={12} grow={needs.length === 3}>{needs.map((s) => <Need key={s.key} icon={NEEDS[s.key][0]} kind={NEEDS[s.key][1]} text={t(`te.need.${s.key}`, { n: s.n! })} act={t(`te.act.${s.key}`)} href={s.path} />)}</Cards>}
          {needs.length < 3 && <div className="te-fill"><None icon="ok" title={t(needs.length ? "te.needs_done" : "te.needs_none")} /></div>}
        </Part>
      </div>
      {after.length > 0 && (
        <Part title={t("te.next_lessons")} right={<Link href="/classroom">{t("te.all_lessons")}</Link>}>
          <Cards n={3}>
            {after.map((s) => (
              <Tile key={s.day + s.at + s.class_id} onClick={() => setOpen(s)} className="te-next">
                <b className="te-class" dir="auto">{s.class_name}</b><span className="te-now__t"><b dir="auto">{s.lesson_title || subjectName(t, s.subject)}</b><small>{when(s)}</small></span><Go />
              </Tile>
            ))}
          </Cards>
        </Part>
      )}
      <SlotSheet slot={open} today={page.today} students={now.data.classes.find((k) => k.id === open?.class_id)?.students} onClose={() => setOpen(undefined)} changed={() => (now.again(), ahead.again())} />
    </Page>
  );
}
