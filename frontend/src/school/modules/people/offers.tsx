import { useState, type FormEvent, type ReactNode } from "react";
import type { IcName } from "../../kit/icons";
import { call, Refused, standIn, useCall } from "../../kit/api";
import { Offered } from "../../kit/offers";
import { go, link, useAddress } from "../../kit/router";
import { Languages } from "../../kit/Frame";
import { Btn, Ic, Mark, Note, Sheet, Stage } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Button, TextInput, Wrong } from "../../kit/ui";
import { CodeField, fields, isRefused, Password, Qr, SpareCodes, tidyCode, type Step } from "./parts";

/**
 * The real sign-in (module 3, task 3.2) in the look of the design (canvas screens CoSign, CoCode, CoFirst): the AI teacher at the board, beside him one thing to do.
 * kit/App.tsx shows it to everybody who is not signed in: `<Offered name="people.SignIn" done practice />`. One form for all: staff and parents with their e-mail,
 * students with their U Avatar ID; staff and UAvatar's admin then type the code of their phone app. "Card from school" takes the start code of a card or an
 * invitation. The practice people (one for each module, and all of them in a list) are shown only when the service says it is a PC.
 */
/** A practice person, as /people/ways names him on a PC: the header X-Stand-In, his name, the name of his school and his role. */
interface Practising {
  stand_in: string;
  name: string;
  school: string;
  role: string;
  position: string;
}
const AS: Record<string, string> = { office: "people.as_office", principal: "people.as_principal", trustee: "people.as_trustee", class_in_charge: "people.as_class_teacher" };
/** Somebody came back from Google, Microsoft or a Moodle (links/arrive.tsx) and still needs the second step; afterwards he goes to what he wanted to open. Both live only in this tab. */
const COMES = "uav-sign-in-step", AFTER = "uav-after-sign-in";
const cameWith = (): Step | undefined => {
  try {
    return JSON.parse(sessionStorage.getItem(COMES) ?? "null") ?? undefined;
  } catch {
    return undefined;
  }
};
const asRole = (p: Practising) => AS[p.position] ?? `people.as_${{ school_admin: "office", platform_admin: "platform", guardian: "parent" }[p.role] ?? p.role}`;

export function SignIn({ done, practice, visit }: { done: () => void; practice?: ReactNode; visit?: string }) {
  const { t } = useTexts();
  const address = useAddress();
  const fromCard = address.startsWith("/people/start") ? new URLSearchParams(address.split("?")[1] ?? "") : null;
  const [first, setFirst] = useState(!!fromCard);
  const [step, setStep] = useState<Step | undefined>(cameWith);
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<"" | "forgot" | "people">("");
  const { data: ways } = useCall<{ practice: boolean; shortest: number; people: Practising[] }>("/people/ways");

  const finish = () => {
    standIn.set("");
    const to = sessionStorage.getItem(AFTER);
    sessionStorage.removeItem(COMES);
    sessionStorage.removeItem(AFTER);
    if (to?.startsWith("/")) go(to);
    else if (address.startsWith("/people/start")) go("/");
    done();
  };
  const after = (s: Step) => (s.next === "done" && !s.spare.length ? finish() : setStep(s));
  const as = (who: string) => (standIn.set(who), go("/"), done());
  const turn = (card: boolean) => (setFirst(card), setWrong(undefined), setOpen(""));
  // Back from the second step: its half-finished sign-in ends, and the page begins again.
  const back = () => void (sessionStorage.removeItem(COMES), call("POST", "/people/sign-out").catch(() => undefined).finally(() => (setStep(undefined), setWrong(undefined))));
  const send = (path: string, body: Record<string, string>) => async () => {
    setBusy(true);
    setWrong(undefined);
    try {
      after(await call<Step>("POST", path, body));
    } catch (no) {
      if (isRefused(no)) setWrong(no);
      if (isRefused(no) && no.problem.code === "sign_in_again") (sessionStorage.removeItem(COMES), setStep(undefined));
    } finally {
      setBusy(false);
    }
  };
  const submit = (path: string, shape: (f: Record<string, string>) => Record<string, string> | string) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const made = shape(fields(e.currentTarget));
    if (typeof made === "string") return setWrong(new Refused(0, { say: t(made), do: "", code: made }));
    void send(path, made)();
  };
  const hour = new Date().getHours(), hello = t(`people.board.${hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening"}`);
  const page = (inside: ReactNode) => <Door lines={[hello, t("people.board.come_in")]} practice={ways?.practice}>{inside}</Door>;

  if (step?.next === "done") return page(<><Way at={3} /><SpareCodes codes={step.spare} done={finish} /></>);
  if (step?.next === "factor")
    return page(
      <form className="si-form" key="factor" onSubmit={submit("/people/factor", (f) => ({ code: f.code }))}>
        <Title sub={t("people.factor_text")}>{t("people.factor_title")}</Title>
        <CodeField label={t("people.code")} hint={t("people.code_hint")} />
        <Wrong error={wrong} />
        <Btn kind="primary" type="submit" large wide round busy={busy}>{t("people.confirm")}</Btn>
        <Btn kind="ghost" onClick={back}>{t("people.back")}</Btn>
      </form>,
    );
  if (step?.next === "enrol")
    return page(
      <form className="si-form" key="enrol" onSubmit={submit("/people/enrol", (f) => ({ code: f.code }))}>
        <Way at={2} />
        <Title sub={t("people.enrol_text")}>{t("people.enrol_title")}</Title>
        <div className="si-qr"><Qr text={step.uri} label={t("people.enrol_qr")} size={176} /></div>
        <details className="si-key"><summary>{t("people.enrol_key")}</summary><code className="pp-key" dir="ltr">{step.key}</code><a className="sf-link" href={step.uri}>{t("people.enrol_here")}</a></details>
        <CodeField label={t("people.code")} />
        <Wrong error={wrong} />
        <Btn kind="primary" type="submit" large wide round busy={busy}>{t("people.confirm")}</Btn>
        <Btn kind="ghost" onClick={back}>{t("people.enrol_cancel")}</Btn>
      </form>,
    );

  const shortest = ways?.shortest ?? 12;
  return page(
    <>
      <Offered name="box.Left" />
      {first ? (
        <form className="si-form" key="start" onSubmit={submit("/people/start", (f) => (f.password !== f.repeat ? "people.repeat_wrong" : { login: f.login, code: f.code, password: f.password }))}>
          <Title sub={t("people.start_text")}>{t("people.start_title")}</Title>
          <TextInput label={t("people.login")} name="login" autoComplete="username" defaultValue={fromCard?.get("login") ?? ""} maxLength={200} dir="ltr" spellCheck={false} data-first />
          <TextInput label={t("people.start_code")} name="code" autoComplete="off" defaultValue={tidyCode(fromCard?.get("code") ?? "")} placeholder="XXXX-XXXX-XXXX" maxLength={20} dir="ltr" spellCheck={false} />
          <Password label={t("people.new_password")} name="password" autoComplete="new-password" hint={t("people.password_rule", { n: shortest })} />
          <Password label={t("people.repeat")} name="repeat" autoComplete="new-password" />
          <Wrong error={wrong} />
          <Btn kind="primary" type="submit" large wide round busy={busy}>{t("people.start_go")}</Btn>
          <Btn kind="ghost" onClick={() => turn(false)}>{t("people.way_password")}</Btn>
        </form>
      ) : (
        <form className="si-form" key="mail" onSubmit={submit("/people/sign-in", (f) => ({ login: f.login, password: f.password }))}>
          <Title>{t("people.title")}</Title>
          <TextInput label={t("people.login")} name="login" autoComplete="username" maxLength={200} dir="ltr" spellCheck={false} data-first />
          <Password label={t("people.password")} name="password" autoComplete="current-password" />
          <Wrong error={wrong} />
          <Btn kind="primary" type="submit" large wide round busy={busy}>{t("people.sign_in")}</Btn>
          <Offered name="links.SignInWith" />
          {open === "forgot" ? <Note icon="help" title={t("people.forgot_do")} /> : <Btn kind="ghost" small onClick={() => setOpen("forgot")}>{t("people.forgot")}</Btn>}
        </form>
      )}
      {!first && (
        <section className="si-other" aria-label={t("people.other_way")}>
          <p>{t("people.other_way")}</p>
          <div><Btn icon="idcard" round onClick={() => turn(true)}>{t("people.way_card")}</Btn>{visit && <Btn icon="eye" round href={visit}>{t("people.way_look")}</Btn>}</div>
        </section>
      )}
      {!first && ways?.practice && (
        <section className="si-other" aria-label={t("people.practice_title")}>
          <p>{t("people.practice_title")}</p>
          <div>
            {MODULES.map(([mod, icon, fits]) => {
              const who = ways.people.filter(fits).sort((a, b) => Number(b.stand_in.endsWith("@cedar")) - Number(a.stand_in.endsWith("@cedar")))[0];
              return who && <button key={mod} type="button" className="si-mod" data-mod={mod} onClick={() => as(who.stand_in)}><Ic name={icon} size={22} /><span><bdi>{t(`kit.mod.${mod}`)}</bdi></span></button>;
            })}
          </div>
          <Btn kind="ghost" small onClick={() => setOpen("people")}>{t("people.practice_all")}</Btn>
          <Sheet open={open === "people"} title={t("people.practice_title")} sub={t("people.practice_note")} onClose={() => setOpen("")} width={640}>
            {ways.people.length ? <PracticeList people={ways.people} as={as} /> : practice}
          </Sheet>
        </section>
      )}
      <div className="si-foot"><Offered name="access.Button" /></div>
    </>,
  );
}

/** The four modules of the design and the practice person with whom each opens: at first somebody of Cedar Hill, the largest practice school. */
const MODULES: ["um" | "sm" | "te" | "st", IcName, (p: Practising) => boolean][] = [
  ["um", "globe", (p) => p.role === "platform_admin"], ["sm", "school", (p) => p.role === "school_admin" && p.position !== "principal"], ["te", "teacher", (p) => p.role === "teacher"], ["st", "users", (p) => p.role === "student"],
];

const Title = ({ children, sub }: { children: ReactNode; sub?: string }) => <div className="si-title"><h1>{children}</h1>{sub && <p>{sub}</p>}</div>;
/** Where a new person is: password, code app, spare codes. */
function Way({ at }: { at: number }) {
  const { t } = useTexts();
  return <p className="si-way" role="img" aria-label={t("people.way_step", { step: at, of: 3 })}>{[1, 2, 3].map((i) => <span key={i} data-on={i <= at || undefined} />)}</p>;
}

/** The way in: he stands at the board, beside him one white field with what has to be done. On a phone the picture is above it. */
function Door({ lines, practice, children }: { lines: string[]; practice?: boolean; children: ReactNode }) {
  const { t } = useTexts();
  return (
    <div className="si">
      <div className="si-pic"><Stage pose="board" fill lines={lines} x={56} y={15} size={1.35} alt={t("people.board.alt")} tag={t("people.board.name")} />{practice && <span className="sf-practice">{t("kit.practice_data")}</span>}</div>
      <main id="content" className="si-main" tabIndex={-1}>
        <header><a className="si-logo" href={link("/")}><Mark size={34} /><b>UAvatar</b></a><Languages /></header>
        <div className="si-do">{children}</div>
        <div className="si-line"><Offered name="box.Line" /></div>
      </main>
    </div>
  );
}

/** The practice people of a PC, by school: the role in the page's language and the invented name. */
function PracticeList({ people, as }: { people: Practising[]; as: (who: string) => void }) {
  const { t } = useTexts();
  const schools = [...new Set(people.map((p) => p.school))];
  return (
    <>
      {schools.map((school) => (
        <section key={school} className="sf-part" aria-label={school || "UAvatar"}>
          <h3 className="sf-big" dir="auto">{school || "UAvatar"}</h3>
          <div className="ks-row pp-as">
            {people.filter((p) => p.school === school).map((p) => (
              <Button key={p.stand_in} small onClick={() => as(p.stand_in)}>
                {t(asRole(p))} <span className="pp-as__name" dir="auto">{p.name}</span>
              </Button>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
