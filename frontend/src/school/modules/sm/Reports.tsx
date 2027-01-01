import { useEffect, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Bars, Btn, Cards, Chips, Columns, Line, Lines, None, Note, Num, Page, Part, Quiet, Say, Sheet, Tile, Views, colourOf } from "../../kit/simple";
import { Offered } from "../../kit/offers";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong, tell } from "../../kit/ui";
import { fetchFile } from "../safety/offers";
import { useDo } from "./office";

interface Totals { share: number | null; held: number; present: number; expected: number }
interface School { totals: Totals; classes: (Totals & { id: string; name: string })[] }
interface ClassReport { totals: Totals; topics: { name: string; subject: string; right: number; wrong: number; share: number | null; explain_again: boolean }[] }
interface Mine { licence: { seats: number | null } | null; students: number; minutes: number }

const DAY = 86_400_000;
const back = (days: number) => new Date(Date.now() - days * DAY).toLocaleDateString("sv");
/** The time that is looked at: the last 30 days, or the term of today when the school has written its terms (module 18). */
interface Time { since: string; of: "days" | "term"; term?: string; set: (of: "days" | "term") => void }
function useTime(): Time {
  const years = useCall<{ years: { terms: { name: string; starts_on: string; ends_on: string }[] }[] }>("/masters/calendar").data?.years ?? [], [of, set] = useState<"days" | "term">("days");
  const now = back(0), term = years.flatMap((y) => y.terms).find((x) => x.starts_on <= now && now <= x.ends_on);
  return of === "term" && term ? { since: term.starts_on, of, term: term.name, set } : { since: back(29), of: "days", term: term?.name, set };
}
function When({ time }: { time: Time }) {
  const { t } = useTexts();
  return <Chips label={t("sm.reports.when")} value={time.of} set={time.set} options={[{ value: "days", label: t("sm.reports.last_30") }, { value: "term", label: time.term! }]} />;
}
const month = () => `${new Date().toLocaleDateString("sv").slice(0, 8)}01`;

/** Canvas "SmReports": how well the classes learn, and how much the AI teacher is used. One chart on each view. */
export function Reports() {
  const { t } = useTexts(), [view, setView] = useState<"learn" | "use">("learn"), [get, setGet] = useState(false), time = useTime();
  return (
    <Page title={t("kit.tab.sm.reports")} act={<><Views label={t("kit.tab.sm.reports")} value={view} set={setView} options={[{ value: "learn", label: t("sm.reports.learn") }, { value: "use", label: t("sm.reports.use") }]} /><Btn icon="download" onClick={() => setGet(true)}>{t("sm.care.download")}</Btn></>}>
      {view === "learn" ? <Learning time={time} /> : <Use />}
      {get && <Download time={time} onClose={() => setGet(false)} />}
    </Page>
  );
}

function usePercent() {
  const { language } = useTexts(), form = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 0 });
  return (share: number | null) => (share === null ? "–" : form.format(share));
}

function Learning({ time }: { time: Time }) {
  const { t } = useTexts(), percent = usePercent(), { data, error, again } = useCall<School>(`/reports/school?since=${time.since}`), [open, setOpen] = useState<School["classes"][number]>();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const title = t(time.of === "term" ? "sm.reports.right_term" : "sm.reports.right_30");
  if (!data.classes.length) return <None icon="chart" title={t("sm.reports.none")} act={<Btn kind="primary" href="/sm/students">{t("sm.reports.to_classes")}</Btn>} />;
  return (
    <Tile className="sm-care-fill">
      <Part title={title} right={time.term ? <When time={time} /> : <Quiet>{t("sm.reports.press")}</Quiet>} grow>
        <Bars label={title} rows={data.classes.map((k) => ({ name: k.name, value: (k.share ?? 0) * 100, text: percent(k.share), onClick: () => setOpen(k) }))} />
        <Offered name="reports.Signs" />
      </Part>
      {open && <OneClass klass={open} time={time} onClose={() => setOpen(undefined)} />}
    </Tile>
  );
}

/** Canvas "SmReportsClass". */
function OneClass({ klass, time, onClose }: { klass: { id: string; name: string }; time: Time; onClose: () => void }) {
  const { t, language } = useTexts(), percent = usePercent(), { since } = time, { busy, wrong, run } = useDo();
  const { data, error, again } = useCall<ClassReport>(`/reports/class/${klass.id}?since=${since}&language=${language}`);
  const subjects = [...new Set(data?.topics.map((x) => x.subject))].map((s) => {
    const of = data!.topics.filter((x) => x.subject === s), right = of.reduce((n, x) => n + x.right, 0), all = right + of.reduce((n, x) => n + x.wrong, 0);
    return { s, share: all ? right / all : null };
  });
  const hard = data?.topics.filter((x) => x.explain_again).sort((a, b) => (a.share ?? 1) - (b.share ?? 1))[0];
  const save = () => run(() => fetchFile(`/reports/excel/class?id=${klass.id}&since=${since}&language=${language}`)).then((ok) => ok && tell(t("sm.care.got")));
  const figures = data && [[percent(data.totals.share), t("sm.reports.right")], [percent(data.totals.expected ? data.totals.present / data.totals.expected : null), t("sm.reports.there")], [data.totals.held, t("sm.reports.lessons", { n: data.totals.held })]];
  return (
    <Sheet title={t("sm.class", { name: klass.name })} sub={time.of === "term" ? time.term : t("sm.reports.last_30")} onClose={onClose} foot={<><Btn icon="download" busy={busy} onClick={save}>{t("sm.care.download")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      <Wrong error={error ?? wrong} again={error && again} />
      {!data && !error && <Busy />}
      {data && (
        <>
          <div className="sm-care-figures">{figures!.map(([n, text]) => <span key={text} className="sm-care-figure"><b>{n}</b>{text}</span>)}</div>
          {subjects.length > 0 && <Bars label={t("sm.reports.right")} wide="7.5rem" rows={subjects.map(({ s, share }) => ({ name: subjectName(t, s), value: (share ?? 0) * 100, text: percent(share), colour: colourOf(s) }))} />}
          {hard ? <Note icon="target" title={t("sm.reports.hard")}>{hard.name}</Note> : <Quiet>{t("sm.reports.no_hard")}</Quiet>}
          <Lines><Line icon="chart" name={t("sm.reports.full")} href={`/reports/class/${klass.id}`} /></Lines>
        </>
      )}
    </Sheet>
  );
}

const WEEKS = [4, 3, 2, 1, 0];
/** Canvas "SmReportsUse". The lessons of five weeks are five questions to the same call. */
function Use() {
  const { t, date } = useTexts(), mine = useCall<Mine>("/licences/mine"), school = useCall<School>(`/reports/school?since=${month()}`), [weeks, setWeeks] = useState<number[]>(), [wrong, setWrong] = useState<Refused>(), [turn, setTurn] = useState(0);
  useEffect(() => {
    let here = true;
    Promise.all(WEEKS.map((w) => call<School>("GET", `/reports/school?since=${back(w * 7 + 6)}&until=${back(w * 7)}`))).then((all) => here && (setWrong(undefined), setWeeks(all.map((s) => s.totals.held))), (e: Refused) => here && setWrong(e));
    return () => void (here = false);
  }, [turn]);
  const again = () => (mine.again(), school.again(), setTurn((n) => n + 1)), error = mine.error ?? school.error ?? wrong;
  if (error) return <Wrong error={error} again={again} />;
  if (!mine.data || !school.data || !weeks) return <Busy />;
  const seats = mine.data.licence?.seats;
  return (
    <>
      <Cards n={3} phone={3}>
        <Num value={school.data.totals.held} text={t("sm.reports.lessons_month", { n: school.data.totals.held })} icon="live" />
        <Num value={mine.data.minutes} text={t("sm.reports.minutes_month")} icon="clock" />
        <Num value={mine.data.students} text={seats ? t("sm.reports.places", { n: seats }) : t("sm.reports.students")} icon="users" />
      </Cards>
      <Tile className="sm-care-fill">
        <Part title={t("sm.reports.weeks")} grow>
          <Columns label={t("sm.reports.weeks")} rows={WEEKS.map((w, i) => ({ name: w ? date(`${back(w * 7 + 6)}T12:00:00`, { day: "numeric", month: "short" }) : t("sm.reports.now"), value: weeks[i] }))} />
        </Part>
      </Tile>
    </>
  );
}

/** The question before a download: what is in it. Only the file of one class holds names, and it says so. */
function Download({ time, onClose }: { time: Time; onClose: () => void }) {
  const { t, language } = useTexts(), { data, error, again } = useCall<School>(`/reports/school?since=${time.since}`), [what, setWhat] = useState("all"), { busy, wrong, run } = useDo();
  const save = () => run(() => fetchFile(`/reports/excel/${what === "all" ? "school" : "class"}?${what === "all" ? "" : `id=${what}&`}since=${time.since}&language=${language}`)).then((ok) => ok && (tell(t("sm.care.got")), onClose()));
  return (
    <Sheet title={t("sm.reports.get")} sub={time.of === "term" ? time.term : t("sm.reports.last_30")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="download" busy={busy} onClick={save}>{t("sm.reports.excel")}</Btn></>}>
      <Wrong error={error ?? wrong} again={error && again} />
      <Chips label={t("sm.reports.what")} value={what} set={setWhat} options={[{ value: "all", label: t("sm.reports.whole") }, ...(data?.classes ?? []).map((k) => ({ value: k.id, label: k.name }))]} />
      {what === "all" ? <Say kind="good">{t("sm.reports.no_names")}</Say> : <Say kind="warn">{t("sm.reports.names")}</Say>}
      <Lines><Line icon="print" name={t("sm.reports.paper")} href={what === "all" ? "/reports/school" : `/reports/class/${what}`} /><Line icon="chart" name={t("sm.reports.all")} href="/reports" /></Lines>
    </Sheet>
  );
}
