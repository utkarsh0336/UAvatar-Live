import { useState } from "react";
import { useCall } from "../../kit/api";
import { Bars, Cards, Ic, Line, Lines, Link, Need, None, Num, Page, Part, Quiet, Sheet, Btn, Say, Stage, Tile, useCompact } from "../../kit/simple";
import { figure, useStart } from "../../kit/start";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { endOf, invite, Invitation, Thing, useDo, type Card, type Overview, type School } from "./bits";

interface Lesson { school_id: string; school: string; class_name: string; subject: string; topic: string; since: string; paused: boolean }
interface Today { running: Lesson[]; learnt: { school_id: string; school: string; lessons: number; right: number | null }[] }
interface Machines { things: { group: string; state: string }[] }

/** Canvas "Um": three figures, what waits for UMaster, what runs now, and two ways further. */
export function Dash() {
  const { t, date, language } = useTexts(), phone = useCompact(), n = (v: number) => new Intl.NumberFormat(language).format(v);
  const { data, error, again } = useStart(), today = useCall<Today>("/um/today"), schools = useCall<School[]>("/um/schools"), money = useCall<Overview>("/licences/overview"), state = useCall<Machines>("/machines/state");
  const [open, setOpen] = useState<"lessons" | "learn" | "all" | Lesson>(), [card, setCard] = useState<Card>(), { no, run } = useDo();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const day = (d: string) => date(`${d}T12:00:00`, { day: "numeric", month: "long" }), alarms = data.steps.find((s) => s.key === "alarms")?.n ?? 0;
  const helps = data.steps.find((s) => s.key === "helps")?.n ?? 0;
  const needs = [
    ...(helps ? [<Need key="h" icon="info" kind="warn" text={t("home.step.helps", { n: helps })} act={t("um.help.answer")} href="/um/help" />] : []),
    ...(money.data?.schools ?? []).filter((s) => s.licence?.state === "ending" || s.licence?.state === "ended").map((s) => (
      <Need key={`l${s.id}`} icon="card" kind={s.licence!.state === "ended" ? "bad" : "warn"} text={t(`um.need.${s.licence!.state}`, { school: s.name, day: day(endOf(s.licence!)) })} act={t("um.act.renew")} href={`/um/plans/${s.id}`} />)),
    ...(schools.data ?? []).flatMap((s) => s.admins.filter((a) => a.until).map((a) => (
      <Need key={a.id} icon="school" kind="off" text={t("um.need.invited", { school: s.name })} act={t("um.act.again")} onClick={() => void run(async () => setCard(await invite(s.id, a.id)))} />))),
    ...(alarms ? [<Need key="a" icon="alert" kind="bad" text={t("um.need.alarms", { n: alarms })} act={t("um.act.look")} href="/um/health" />] : []),
  ];
  const running = today.data?.running ?? [], learnt = today.data?.learnt ?? [], ours = (state.data?.things ?? []).filter((x) => x.group === "school"), bad = ours.filter((x) => x.state !== "works").length;
  const close = () => setOpen(undefined), board = (l: Lesson) => (l.topic ? [l.subject, { gold: l.topic }] : [l.subject]), beside = running.length > 0 && running.length < 3;
  const health = ours.length ? t(bad ? "um.state_bad" : "um.state_good", { n: bad }) : t("um.state"), learn = () => setOpen("learn");
  return (
    <Page title={t("um.dash")} sub={date(`${data.today}T12:00:00`, { weekday: "long", day: "numeric", month: "long" })}>
      <Cards n={3} phone={3}>
        <Num value={figure(data, "schools")} text={t("um.n.schools")} icon="school" href="/um/schools" />
        <Num value={figure(data, "students")} text={t("um.n.students")} icon="users" href="/um/schools" />
        <Num value={figure(data, "lessons_3w")} text={t("um.n.lessons")} icon="live" onClick={() => setOpen("lessons")} />
      </Cards>
      <Part title={t("um.needs")}>
        {no && <Wrong error={no} />}
        {needs.length ? <Cards n={Math.min(2, needs.length)} gap={12}>{needs.slice(0, 4)}</Cards> : <None icon="ok" title={t("um.needs_none")} />}
      </Part>
      <Part title={t("um.running")} grow right={running.length > 3 && <Link onClick={() => setOpen("all")}>{t("um.running_all", { n: running.length })}</Link>}>
        {running.length ? (
          <Cards n={3} grow>
            {running.slice(0, 3).map((l, i) => (
              <Tile key={`${l.school_id}${l.class_name}${i}`} none onClick={() => setOpen(l)}>
                <span className="um-pic"><Stage alt="" fill pose={(["points", "explains", "writes"] as const)[i]} lines={board(l)} live={l.paused ? undefined : t("um.live")} size={1.4} x={46} y={16} /></span>
                <span className="um-run"><b dir="auto">{l.class_name}</b><span dir="auto">{l.school}<small>{l.subject}</small></span></span>
              </Tile>
            ))}
            {beside && <div className="um-rest" data-from={running.length + 1}><Thing icon={bad ? "alert" : "ok"} kind={bad ? "warn" : "good"} name={health} href="/um/health" /><Thing icon="chart" name={t("um.learn")} onClick={learn} /></div>}
          </Cards>
        ) : today.error ? <Wrong error={today.error} again={today.again} /> : today.data && <None icon="live" title={t("um.running_none")} />}
      </Part>
      {!beside && (
        <Cards n={2} gap={12}>
          <Tile className="um-foot" href="/um/health"><Ic name={bad ? "alert" : "ok"} className={bad ? "um-warn" : "um-good"} /><b>{health}</b><Ic name="next" className="sf-go" /></Tile>
          <Tile className="um-foot" onClick={learn}><Ic name="chart" /><b>{t("um.learn")}</b><Ic name="next" className="sf-go" /></Tile>
        </Cards>
      )}

      <Sheet open={open === "lessons"} title={t("um.lessons")} sub={t("um.lessons_sub")} onClose={close} foot={<Btn kind="primary" onClick={close}>{t("kit.close")}</Btn>}>
        <Bars wide={phone ? "7em" : "11em"} label={t("um.lessons")} most={Math.max(1, ...learnt.map((s) => s.lessons))} rows={[...learnt].sort((a, b) => b.lessons - a.lessons).map((s) => ({ name: s.school, value: s.lessons, text: n(s.lessons) }))} />
      </Sheet>
      <Sheet open={open === "learn"} title={t("um.learn")} sub={t("um.learn_sub")} onClose={close} foot={<Btn kind="primary" onClick={close}>{t("kit.close")}</Btn>}>
        <Bars wide={phone ? "7em" : "11em"} label={t("um.learn")} rows={learnt.filter((s) => s.right !== null).map((s) => ({ name: s.school, value: s.right!, text: `${n(s.right!)} %` }))} />
        {!learnt.some((s) => s.right !== null) && <Quiet>{t("um.learn_none")}</Quiet>}
        <Say kind="info" icon="lock">{t("um.learn_total")}</Say>
      </Sheet>
      <Sheet open={open === "all"} title={t("um.running")} onClose={close} foot={<Btn kind="primary" onClick={close}>{t("kit.close")}</Btn>}>
        <Lines>{running.map((l, i) => <Line key={`${l.school_id}${l.class_name}${i}`} icon="live" name={`${l.class_name}${comma()}${l.school}`} sub={l.subject} />)}</Lines>
      </Sheet>
      {typeof open === "object" && (
        <Sheet title={`${open.class_name}${comma()}${open.school}`} sub={open.subject} onClose={close} width={620} foot={<Btn kind="primary" onClick={close}>{t("kit.close")}</Btn>}>
          <Stage pose="points" lines={board(open)} live={open.paused ? undefined : t("um.live")} />
          <Quiet>{t("um.running_since", { at: date(open.since, { hour: "2-digit", minute: "2-digit" }) })} {t("um.running_rule")}</Quiet>
        </Sheet>
      )}
      {card && <Invitation card={card} onClose={() => (setCard(undefined), schools.again())} />}
    </Page>
  );
}
