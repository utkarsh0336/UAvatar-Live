import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Btn, Chips, Fold, Lines, OneFold, Quiet, Sheet, Switch } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, tell, TextInput, Wrong } from "../../kit/ui";

/** A learning plan (school/modules/reports/plan.py): drafted from the numbers, changed and approved by the teacher, read by the student and the parents. */
export interface Step {
  kind: "practise" | "revise" | "catch_up" | "go_on" | "own";
  topic: string;
  name?: string;
  right: number;
  of: number;
  now_right?: number;
  now_of?: number;
  text: string;
}
interface Plans {
  plans: { subject_id: string; subject: string; steps: Step[]; look_at: string; due: boolean; teacher: string }[];
  subjects: { id: string; name: string }[];
  subject_id: string | null;
  draft: Step[];
}
const WEEKS = [1, 2, 4];

/** Whose plan the teacher wanted to look at again by today. */
export function useDuePlans(klass?: string): Set<string> {
  return new Set(useCall<{ person_id: string }[]>(klass ? `/reports/plans?class_id=${klass}` : "").data?.map((p) => p.person_id));
}

export function Plan({ id, name, back, onClose }: { id: string; name: string; back: () => void; onClose: () => void }) {
  const { t, date, language } = useTexts(), [subject, setSubject] = useState(""), { data, error, again } = useCall<Plans>(`/reports/student/${id}/plan?language=${language}${subject && `&subject_id=${subject}`}`);
  const [steps, setSteps] = useState<Step[]>(), [out, setOut] = useState<number[]>([]), [weeks, setWeeks] = useState("2"), [wrong, setWrong] = useState<Refused>();
  const kept = data?.plans.find((p) => p.subject_id === data.subject_id), all = steps ?? (kept && !kept.due ? kept.steps : data?.draft) ?? [];
  const set = (i: number, text: string) => setSteps(all.map((s, n) => (n === i ? { ...s, text } : s)));
  const wanted = all.filter((s, i) => !out.includes(i) && (s.kind !== "own" || s.text.trim()));
  const says = (s: Step) => (s.kind === "own" ? s.text || t("te.level.step.own") : t(`te.level.step.${s.kind}`, { topic: s.name ?? "" }));
  const why = (s: Step) => (s.kind === "own" ? t("te.level.step.own") : s.kind === "catch_up" ? t("te.level.missed_of", { n: s.right, of: s.of }) : s.now_of ? t("te.level.now_right", { a: s.right, b: s.of, c: s.now_right!, d: s.now_of }) : t("te.level.right_of", { n: s.right, of: s.of }));
  const fresh = () => (setSteps(undefined), setOut([]), setWrong(undefined), again());
  const approve = () => {
    const look = new Date();
    look.setDate(look.getDate() + 7 * Number(weeks));
    void call("PUT", `/reports/student/${id}/plan`, { subject_id: data!.subject_id, look_at: look.toLocaleDateString("sv"), steps: wanted.map(({ kind, topic, text }) => ({ kind, topic, text })) }).then(() => (tell(t("te.level.plan_kept"), "good"), back()), setWrong);
  };
  const away = () => call("DELETE", `/reports/student/${id}/plan?subject_id=${data!.subject_id}`).then(() => (tell(t("te.taken_back"), "good"), fresh()), setWrong);
  return (
    <Sheet title={t("te.level.plan")} sub={kept && !kept.due ? `${name}. ${t("te.level.plan_until", { date: date(`${kept.look_at}T12:00:00`, { day: "numeric", month: "long" }) })}` : name} onClose={onClose}
      foot={<><Btn kind="ghost" onClick={back}>{t("kit.back")}</Btn>{kept && <Btn kind="warn" icon="bin" onClick={() => void away()}>{t("te.level.plan_away")}</Btn>}<Btn kind="primary" icon="check" disabled={!data?.subject_id || !wanted.length} onClick={approve}>{t("te.level.plan_yes")}</Btn></>}>
      <Wrong error={wrong ?? error} />
      {!data && !error && <Busy />}
      {data && (
        <>
          {data.subjects.length > 1 && <Chips label={t("te.level.plan")} value={data.subject_id ?? ""} options={data.subjects.map((s) => ({ value: s.id, label: s.name }))} set={(s) => (setSubject(s), setSteps(undefined), setOut([]))} />}
          <Quiet>{t(all.length ? "te.level.plan_sub" : "te.level.plan_few")}</Quiet>
          <OneFold>
            <Lines label={t("te.level.plan")}>
              {all.map((s, i) => (
                <Fold key={i} icon={s.kind === "own" ? "pen" : s.kind === "catch_up" ? "book" : s.kind === "go_on" ? "right" : "repeat"} label={out.includes(i) ? t("te.tips.away") : why(s)} value={says(s)}>
                  <div className="te-say"><TextInput label={t("te.level.step_words")} value={s.text} onChange={(e) => set(i, e.target.value)} maxLength={200} dir="auto" /><Switch label={`${t("te.level.in_it")}: ${says(s)}`} on={!out.includes(i)} set={(on) => setOut(on ? out.filter((n) => n !== i) : [...out, i])} /></div>
                </Fold>
              ))}
            </Lines>
          </OneFold>
          {all.length < 6 && <div className="sf-row"><Btn kind="soft" icon="plus" onClick={() => setSteps([...all, { kind: "own", topic: "", right: 0, of: 0, text: "" }])}>{t("te.level.step_add")}</Btn></div>}
          <div className="te-field"><b>{t("te.level.look_in")}</b><Chips label={t("te.level.look_in")} value={weeks} options={WEEKS.map((n) => ({ value: String(n), label: t("te.level.weeks", { n }) }))} set={setWeeks} /></div>
        </>
      )}
    </Sheet>
  );
}
