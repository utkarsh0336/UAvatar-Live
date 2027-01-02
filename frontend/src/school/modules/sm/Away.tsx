import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Ask, Btn, Face, Line, Lines, None, Note, Quiet, Sheet } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { useDate } from "./days";
import { fullName, useDo, type Pupil } from "./office";

type Staff = Pupil & { roles: string[] };
interface Away { id: string; person_id: string; name: string; from_on: string; until_on: string; who: string[] }
interface Look { groups: { class_id: string; class_name: string; subject_id: string; subject: string; lessons: number; able: string[] }[]; lessons: number }
const NOBODY = "-";

/** A teacher is away for a day or some days: who stands in gets the class for these days and not longer. Nobody is chosen beforehand: a person decides it. */
export function AwaySheet({ given, today, onClose, changed }: { given?: { person: string; day: string }; today: string; onClose: () => void; changed: () => void }) {
  const { t } = useTexts(), date = useDate(), { busy, wrong, run } = useDo();
  const list = useCall<Away[]>("/masters/away"), staff = useCall<Staff[]>("/masters/people/staff");
  const [adds, setAdds] = useState(!!given), [back, setBack] = useState<Away>();
  const [person, setPerson] = useState(given?.person ?? ""), [from, setFrom] = useState(given?.day ?? today), [until, setUntil] = useState(given?.day ?? today), [who, setWho] = useState<Record<string, string>>({});
  const right = person && from && until && from <= until, look = useCall<Look>(right ? `/masters/away/look?person_id=${person}&from_on=${from}&until_on=${until}` : "");
  const teachers = (staff.data ?? []).filter((p) => p.roles.includes("teacher") && !p.left_on), name = (id: string) => fullName(teachers.find((p) => p.id === id) ?? { given_name: "", family_name: "" });
  const groups = right ? look.data?.groups ?? [] : [], key = (g: Look["groups"][number]) => `${g.class_id} ${g.subject_id}`, ready = groups.length > 0 && groups.every((g) => who[key(g)]);
  const error = list.error ?? staff.error, fresh = (say: string) => (tell(say), list.again(), changed());
  const save = () => run(() => call("POST", "/masters/away", { person_id: person, from_on: from, until_on: until, who: groups.map((g) => ({ class_id: g.class_id, subject_id: g.subject_id, person_id: who[key(g)] === NOBODY ? null : who[key(g)] })) }))
    .then((ok) => ok && (fresh(t("sm.away.saved")), given ? onClose() : (setAdds(false), setPerson(""), setWho({}))));
  const days = (a: { from_on: string; until_on: string }) => (a.from_on === a.until_on ? date(a.from_on) : t("sm.days_from", { from: date(a.from_on, "month"), to: date(a.until_on, "month") }));
  if (back) return <Ask title={t("sm.away.back_ask", { name: back.name })} yes={t("sm.away.back")} onClose={() => setBack(undefined)} onYes={() => run(() => call("DELETE", `/masters/away/${back.id}`)).then((ok) => (setBack(undefined), ok && fresh(t("sm.away.back_done"))))}>{t("sm.away.back_sub")}</Ask>;
  if (!adds)
    return (
      <Sheet title={t("sm.away")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.close")}</Btn><Btn kind="primary" icon="plus" onClick={() => setAdds(true)}>{t("sm.away.add")}</Btn></>}>
        <Wrong error={wrong ?? error} />
        {!list.data ? !error && <Busy /> : list.data.length ? (
          <Lines>{list.data.map((a) => <Line key={a.id} lead={<Face name={a.name} size={44} />} name={a.name} sub={`${days(a)}. ${a.who.filter(Boolean).length ? t("sm.away.stands_in", { name: a.who.filter(Boolean).join(comma()) }) : t("sm.away.dropped")}`} right={<Btn small onClick={() => setBack(a)}>{t("sm.away.back")}</Btn>} />)}</Lines>
        ) : <None icon="teacher" title={t("sm.away.none")} />}
      </Sheet>
    );
  return (
    <Sheet title={t("sm.away.add")} onClose={onClose} busy={busy} foot={<><Btn onClick={() => (given ? onClose() : setAdds(false))}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!ready} onClick={save}>{t("kit.save")}</Btn></>}>
      <Wrong error={wrong ?? error ?? (right ? look.error : undefined)} />
      <Select label={t("sm.plan.teacher")} value={person} onChange={(e) => (setPerson(e.target.value), setWho({}))} options={[{ value: "", label: t("sm.choose") }, ...teachers.map((p) => ({ value: p.id, label: fullName(p) }))]} />
      <div className="sm-plan-own">
        <TextInput label={t("sm.from")} type="date" min={today} value={from} onChange={(e) => (setFrom(e.target.value), setWho({}), until < e.target.value && setUntil(e.target.value))} />
        <TextInput label={t("sm.until")} type="date" min={from} value={until} onChange={(e) => (setUntil(e.target.value), setWho({}))} />
      </div>
      {right && look.data && !groups.length && <Note icon="info" title={t("sm.away.nothing")} />}
      {groups.map((g) => (
        <Select key={key(g)} label={t("sm.away.who", { name: g.class_name, subject: subjectName(t, g.subject), n: g.lessons })} value={who[key(g)] ?? ""} onChange={(e) => setWho({ ...who, [key(g)]: e.target.value })}
          options={[{ value: "", label: t("sm.choose") }, ...g.able.filter((id) => name(id)).map((id) => ({ value: id, label: name(id) })), { value: NOBODY, label: t("sm.away.drop") }]} />
      ))}
      {groups.length > 0 && <Quiet>{t("sm.away.rights")}</Quiet>}
    </Sheet>
  );
}
