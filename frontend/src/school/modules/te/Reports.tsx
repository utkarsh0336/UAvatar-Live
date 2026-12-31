import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Badge, Bars, Btn, Chips, Face, Fold, Go, Lines, Link, None, Page, Quiet, Sheet, Tile } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, tell, Wrong } from "../../kit/ui";
import { fetchFile } from "../safety/offers";
import { ClassTabs, percent, shortNames, useClass, useDay, type ClassReport, type Counted } from "./parts";

interface Last {
  lesson: (Counted & { id: string; day: string; title: string; subject: string }) | null;
  students: { id: string; name: string; present: boolean; group: "" | "got_it" | "nearly" | "not_yet" }[];
}
const GROUPS = ["got_it", "nearly", "not_yet"] as const;

/** Canvas "TeReports": how the last lesson went, by name; what to explain again; the month. */
export function Reports() {
  const { t, language, date } = useTexts(), day = useDay(), k = useClass(), [open, setOpen] = useState<"" | "month" | "send">("");
  const id = k.open?.id, last = useCall<Last>(id ? `/reports/class/${id}/last` : "");
  const lesson = last.data?.lesson, from = `${(lesson?.day ?? new Date().toLocaleDateString("sv")).slice(0, 8)}01`;
  const month = useCall<ClassReport>(id && last.data ? `/reports/class/${id}?since=${from}` : "");
  const topics = (month.data?.class.id === id ? month.data?.topics ?? [] : []).filter((x) => k.mine(x.subject) && x.share !== null), again = topics.filter((x) => x.explain_again).sort((a, b) => a.share! - b.share!)[0];
  const right = topics.reduce((n, x) => n + x.right, 0), marked = topics.reduce((n, x) => n + x.right + x.wrong, 0), name = date(`${from}T12:00:00`, { month: "long" });
  const names = shortNames(last.data?.students.map((s) => s.name) ?? []), silent = last.data?.students.filter((s) => !s.group && s.present).length ?? 0;
  const error = k.error ?? last.error ?? month.error, target = k.next ? `&day=${k.next.day}&at=${k.next.at}` : "";
  return (
    <Page title={t("te.reports")} act={<><Btn icon="download" disabled={!lesson} onClick={() => setOpen("send")}>{t("te.reports.send")}</Btn><ClassTabs classes={k.classes} value={id ?? ""} set={k.set} /></>}>
      <Wrong error={error} again={() => (k.again(), last.again(), month.again())} />
      {!error && (!last.data || !month.data) && (k.ready && !k.open ? <None icon="chart" title={t("te.students.none")} /> : <Busy />)}
      {last.data && month.data && (
        <div className="te-report">
          <Tile className="te-lesson">
            {lesson ? (
              <>
                <div className="te-lesson__head"><h2 dir="auto">{t("te.reports.on", { title: lesson.title || lesson.subject, day: day(lesson.day) })}</h2><span><b>{percent(lesson.share, language)}</b> {t("te.right")}</span></div>
                <div className="te-groups">
                  {GROUPS.map((g) => (
                    <section key={g} data-kind={g}>
                      <h3><b>{last.data!.students.filter((s) => s.group === g).length}</b> {t(`te.reports.${g}`)}</h3>
                      <ul>{last.data!.students.map((s, i) => s.group === g && <li key={s.id}><Face name={s.name} size={44} /><span dir="auto">{names[i]}</span></li>)}</ul>
                    </section>
                  ))}
                </div>
                {silent > 0 && <Quiet>{t("te.reports.silent", { n: silent })}</Quiet>}
              </>
            ) : <None icon="chart" title={t("te.reports.none")}>{t("te.reports.none_sub")}</None>}
          </Tile>
          <div className="te-report__side">
            <Tile className="te-again">
              {again ? (
                <><Badge icon="repeat" kind="warn" size={56} /><div><Quiet>{t("te.reports.again")}</Quiet><h2 dir="auto">{again.name}</h2><Quiet>{t("te.reports.answers", { n: again.right, of: again.right + again.wrong })}</Quiet></div>
                  <Btn kind="primary" icon="plus" wide href={`/te/setup?class=${id}&topic=${again.code}${target}`}>{k.next ? t("te.reports.put", { day: day(k.next.day) }) : t("te.reports.put_any")}</Btn></>
              ) : <><Badge icon="ok" kind="good" size={56} /><div><h2>{t("te.reports.no_topic")}</h2><Quiet>{t("te.reports.no_topic_sub")}</Quiet></div></>}
            </Tile>
            <Tile onClick={() => setOpen("month")} className="te-month"><Badge icon="chart" /><span className="te-now__t"><b>{name}</b><small>{t("te.students.right", { share: percent(marked ? right / marked : null, language) })}</small></span><Go /></Tile>
          </div>
        </div>
      )}
      <div><Link href={id ? `/reports/class/${id}` : "/reports"}>{t("te.reports.whole")}</Link></div>
      <Sheet open={open === "month"} title={t("te.reports.month", { month: name })} sub={t("te.reports.month_sub", { name: k.open?.name ?? "" })} onClose={() => setOpen("")} foot={<><Btn icon="users" href={`/te/students?class=${id}`}>{t("te.reports.students")}</Btn><Btn kind="primary" onClick={() => setOpen("")}>{t("kit.close")}</Btn></>}>
        {topics.length ? <><Bars wide="9.5rem" label={t("te.right")} rows={topics.map((x) => ({ name: x.name, value: 100 * x.share!, text: percent(x.share, language) }))} />
          <Lines><Fold icon="flag" label={t("te.reports.goals")} value={t("te.of", { n: topics.filter((x) => x.reached).length, of: topics.length })}>{topics.some((x) => x.reached) ? <ul className="te-words">{topics.filter((x) => x.reached).map((x) => <li key={x.code} dir="auto">{x.name}</li>)}</ul> : <Quiet>{t("te.reports.goals_none")}</Quiet>}</Fold></Lines></>
          : <None icon="chart" title={t("te.reports.none")} />}
      </Sheet>
      {open === "send" && lesson && k.open && <Send klass={k.open} on={lesson.day} from={from} month={name} onClose={() => setOpen("")} />}
    </Page>
  );
}

/** Canvas "TeReportsExport". A day goes one level up in the school; everything else is a file. */
function Send({ klass, on, from, month, onClose }: { klass: { id: string; name: string; in_charge: boolean }; on: string; from: string; month: string; onClose: () => void }) {
  const { t, language } = useTexts(), day = useDay(), [what, setWhat] = useState<"day" | "month">("day"), [to, setTo] = useState<"file" | "school">("file"), [wrong, setWrong] = useState<Refused>();
  const go = async () => {
    try {
      if (to === "file") await fetchFile(what === "day" ? `/reports/excel/day?level=teacher&on=${on}&language=${language}` : `/reports/excel/class?id=${klass.id}&since=${from}&language=${language}`);
      else await call("POST", "/reports/day/send", { on, level: klass.in_charge ? "class" : "teacher" });
      tell(t(to === "file" ? "te.downloaded" : "te.reports.sent"), "good");
      onClose();
    } catch (e) {
      setWrong(e as Refused);
    }
  };
  const up = to === "school" && what === "day";
  return (
    <Sheet title={t("te.reports.send")} sub={t("te.class_n", { name: klass.name })} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon={up ? "right" : "download"} onClick={go}>{t(up ? "te.reports.send_go" : "te.download")}</Btn></>}>
      <div className="te-field"><b>{t("te.reports.which")}</b><Chips label={t("te.reports.which")} value={what} options={[{ value: "day", label: t("te.reports.day", { day: day(on) }) }, { value: "month", label: month }]} set={(v) => (setWhat(v), v === "month" && setTo("file"))} /></div>
      <div className="te-field"><b>{t("te.reports.where")}</b><Chips label={t("te.reports.where")} value={to} options={[{ value: "file", label: t("te.reports.me") }, ...(what === "day" ? [{ value: "school" as const, label: t(klass.in_charge ? "te.reports.office" : "te.reports.in_charge") }] : [])]} set={setTo} /></div>
      <Quiet>{t(what === "month" ? "te.reports.month_only" : up ? "te.reports.up_sub" : "te.reports.file_sub")}</Quiet>
      <Wrong error={wrong} />
    </Sheet>
  );
}
