import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { call, Refused, standIn, useCall } from "../../kit/api";
import { go, useAddress } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Button, Card, Notice, TextInput, Wrong } from "../../kit/ui";
import { CodeField, fields, isRefused, Password, Qr, SpareCodes, tidyCode, type Step } from "./parts";

/**
 * The real sign-in (module 3, task 3.2). kit/App.tsx shows it to everybody who is not signed in: `<Offered name="people.SignIn" done practice />`.
 * Staff and parents sign in with their e-mail, students with their U Avatar ID; staff and UAvatar's admin then type the code of their phone app.
 * "First time here" takes the start code of a card or an invitation. `practice` (the list of practice people) is shown only when the service says it is a PC.
 */
type Tab = "staff" | "student" | "start";

/** A practice person, as /people/ways names him on a PC: the header X-Stand-In, his name, the name of his school and his role. */
interface Practising {
  stand_in: string;
  name: string;
  school: string;
  role: string;
  position: string;
}
const AS: Record<string, string> = { office: "people.as_office", principal: "people.as_principal", trustee: "people.as_trustee", class_in_charge: "people.as_class_teacher" };
const asRole = (p: Practising) => AS[p.position] ?? `people.as_${{ school_admin: "office", platform_admin: "platform", guardian: "parent" }[p.role] ?? p.role}`;

export function SignIn({ done, practice, visit }: { done: () => void; practice?: ReactNode; visit?: ReactNode }) {
  const { t } = useTexts();
  const address = useAddress();
  const fromCard = address.startsWith("/people/start") ? new URLSearchParams(address.split("?")[1] ?? "") : null;
  const [tab, setTab] = useState<Tab>(fromCard ? "start" : "staff");
  const [step, setStep] = useState<Step>();
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const { data: ways } = useCall<{ practice: boolean; shortest: number; people: Practising[] }>("/people/ways");
  const typed = useRef("");

  const finish = () => {
    standIn.set("");
    if (address.startsWith("/people/start")) go("/");
    done();
  };
  const after = (s: Step) => (s.next === "done" && !s.spare.length ? finish() : setStep(s));
  const as = (who: string) => (standIn.set(who), go("/"), done());
  const switchTo = (k: Tab) => (setTab(k), setWrong(undefined));
  // Back from the second step: its half-finished sign-in ends, and the page begins again.
  const back = () => void call("POST", "/people/sign-out").catch(() => undefined).finally(() => (setStep(undefined), setWrong(undefined)));
  const send = (path: string, body: Record<string, string>) => async (e?: FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setWrong(undefined);
    try {
      after(await call<Step>("POST", path, body));
    } catch (no) {
      if (isRefused(no)) setWrong(no);
      if (isRefused(no) && no.problem.code === "sign_in_again") setStep(undefined);
    } finally {
      setBusy(false);
    }
  };
  const submit = (path: string, shape: (f: Record<string, string>) => Record<string, string> | string) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const made = shape(fields(e.currentTarget));
    typed.current = fields(e.currentTarget).login ?? typed.current;
    if (typeof made === "string") return setWrong(new Refused(0, { say: t(made), do: "", code: made }));
    void send(path, made)();
  };

  const head = (title: string, lead: string) => (
    <div className="pp-head">
      <p className="uav-eyebrow">{t("people.eyebrow")}</p>
      <h1 className="uav-page-title uav-page-title--sm">{title}</h1>
      <p className="uav-page-lead">{lead}</p>
    </div>
  );

  if (step?.next === "done") return <SpareCodes codes={step.spare} done={finish} />;
  if (step?.next === "factor")
    return (
      <section className="pp-step">
        {head(t("people.factor_title"), t("people.factor_text"))}
        <form className="ks-form" onSubmit={submit("/people/factor", (f) => ({ code: f.code }))}>
          <CodeField label={t("people.code")} hint={t("people.code_hint")} />
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="primary" type="submit" disabled={busy}>{t("people.confirm")}</Button>
            <Button onClick={back}>{t("people.back")}</Button>
          </div>
        </form>
      </section>
    );
  if (step?.next === "enrol")
    return (
      <section className="pp-step">
        {head(t("people.enrol_title"), t("people.enrol_text"))}
        <ol className="pp-steps">
          <li><b>{t("people.enrol_1")}</b><span className="uav-muted">{t("people.enrol_1_more")}</span></li>
          <li>
            <b>{t("people.enrol_2")}</b>
            <div className="pp-enrol">
              <Qr text={step.uri} label={t("people.enrol_qr")} />
              <div>
                <a className="uav-btn uav-btn--secondary pp-onphone" href={step.uri}>{t("people.enrol_here")}</a>
                <span className="uav-muted uav-small">{t("people.enrol_key")}</span>
                <code className="pp-key" dir="ltr">{step.key}</code>
              </div>
            </div>
          </li>
          <li>
            <b>{t("people.enrol_3")}</b>
            <form className="ks-form" onSubmit={submit("/people/enrol", (f) => ({ code: f.code }))}>
              <CodeField label={t("people.code")} />
              <Wrong error={wrong} />
              <div className="ks-row">
                <Button kind="primary" type="submit" disabled={busy}>{t("people.confirm")}</Button>
                <Button onClick={back}>{t("people.enrol_cancel")}</Button>
              </div>
            </form>
          </li>
        </ol>
      </section>
    );

  const shortest = ways?.shortest ?? 12;
  return (
    <>
      {head(t("people.title"), t("people.lead"))}
      {visit}
      <div className="pp-tabs" role="radiogroup" aria-label={t("people.who")}>
        {(["staff", "student", "start"] as Tab[]).map((k) => (
          <label key={k} className={`pp-tab ${tab === k ? "is-on" : ""}`}>
            <input type="radio" name="pp-tab" value={k} checked={tab === k} onChange={() => switchTo(k)} />
            {t(`people.tab_${k}`)}
          </label>
        ))}
      </div>
      <section className="ks-card pp-card" key={tab}>
        {tab !== "start" ? (
          <form className="ks-form" onSubmit={submit("/people/sign-in", (f) => ({ login: f.login, password: f.password }))}>
            {tab === "staff" ? (
              <TextInput label={t("people.email")} name="login" type="email" autoComplete="username" maxLength={200} dir="ltr" data-first />
            ) : (
              <TextInput label={t("people.uid")} name="login" autoComplete="username" placeholder="S-4K7Q-9XRT" hint={t("people.uid_hint")} maxLength={20} dir="ltr" spellCheck={false} data-first />
            )}
            <Password label={t("people.password")} name="password" autoComplete="current-password" />
            <Wrong error={wrong} />
            {wrong?.problem.code === "wrong_sign_in" && <Button small className="pp-way" onClick={() => switchTo("start")}>{t("people.way_card")}</Button>}
            <Button kind="primary" type="submit" disabled={busy} className="pp-wide">{t("people.sign_in")}</Button>
            <p className="uav-muted uav-small">{tab === "staff" ? t("people.staff_note") : t("people.student_note")}</p>
          </form>
        ) : (
          <form
            className="ks-form"
            onSubmit={submit("/people/start", (f) => (f.password !== f.repeat ? "people.repeat_wrong" : { login: f.login, code: f.code, password: f.password }))}
          >
            <p>{t("people.start_text")}</p>
            <TextInput label={t("people.login")} name="login" autoComplete="username" defaultValue={fromCard?.get("login") ?? ""} maxLength={200} dir="ltr" spellCheck={false} />
            <TextInput label={t("people.start_code")} name="code" autoComplete="off" defaultValue={tidyCode(fromCard?.get("code") ?? "")} placeholder="XXXX-XXXX-XXXX" maxLength={20} dir="ltr" spellCheck={false} />
            <Password label={t("people.new_password")} name="password" autoComplete="new-password" hint={t("people.password_rule", { n: shortest })} />
            <Password label={t("people.repeat")} name="repeat" autoComplete="new-password" />
            <Wrong error={wrong} />
            {wrong?.problem.code === "wrong_start" && <Button small className="pp-way" onClick={() => switchTo(typed.current.includes("@") ? "staff" : "student")}>{t("people.way_password")}</Button>}
            <Button kind="primary" type="submit" disabled={busy} className="pp-wide">{t("people.start_go")}</Button>
          </form>
        )}
      </section>
      {ways?.practice && (ways.people.length || practice) && (
        <section className="pp-practice" aria-label={t("people.practice_title")}>
          <h2>{t("people.practice_title")}</h2>
          <Notice kind="warning" title={t("kit.practice")} />
          {ways.people.length ? <PracticeList people={ways.people} as={as} /> : practice}
        </section>
      )}
    </>
  );
}

/** The practice people of a PC, by school: the role in the page's language and the invented name. */
function PracticeList({ people, as }: { people: Practising[]; as: (who: string) => void }) {
  const { t } = useTexts();
  const schools = [...new Set(people.map((p) => p.school))];
  return (
    <>
      {schools.map((school) => (
        <Card key={school} title={school || "UAvatar"}>
          <div className="ks-row pp-as">
            {people.filter((p) => p.school === school).map((p) => (
              <Button key={p.stand_in} small onClick={() => as(p.stand_in)}>
                {t(asRole(p))} <span className="pp-as__name" dir="auto">{p.name}</span>
              </Button>
            ))}
          </div>
        </Card>
      ))}
    </>
  );
}
