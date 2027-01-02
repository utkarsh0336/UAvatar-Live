import { useState, type FormEvent, type ReactNode } from "react";
import { call, leaving, Refused, standIn, useCall } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { Leaving } from "../../kit/leave";
import { modsOf } from "../../kit/menu";
import { Offered } from "../../kit/offers";
import type { Me } from "../../kit/pages";
import { Ask, Btn, Face, Fold, Lines, Note, OneFold, Page, useCompact } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { CodeField, fields, isRefused, Login, Password, SpareCodes } from "./parts";

/** GET /people/mine: school/modules/people/api.py. */
interface Mine {
  login: string;
  uid: string;
  factor_needed: boolean;
  factor_on: boolean;
  spare_left: number;
  password_at: string | null;
  signed_in_at: string | null;
  stand_in: boolean;
}

const home = () => (window.location.href = "school.html");
/** As the button in the header: first on this device, then at the service; without a line the service hears of it later (kit/leave.ts). */
export async function signOut(then: () => void = home) {
  const out = new Leaving(() => localStorage, () => call("POST", "/people/sign-out").then(() => 200, (e: Refused) => e.status));
  await leaving();
  out.wish();
  standIn.set("");
  await out.tell();
  then();
}

/** Canvas "SmMe", "UmMe", "TeMe", "StMe": the person, and one line for each thing of the own account. A press opens what can be done about it. */
export function MyAccount({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const small = useCompact(), student = me.roles.includes("student"), office = me.roles.includes("school_admin") || me.roles.includes("platform_admin");
  const { data, error, again } = useCall<Mine>("/people/mine"), classes = useCall<{ students: { uid: string; classes: string }[] }>(student ? "/reports/mine" : "");
  const [spare, setSpare] = useState<string[]>(), [saved, setSaved] = useState(""), [asking, setAsking] = useState(false), [wrong, setWrong] = useState<{ form: string; error: Refused }>();
  const day = (at: string) => date(at, { day: "numeric", month: "long", year: "numeric" });
  const send = (form: string, path: string, body: Record<string, string>, then: (answer: unknown) => void) =>
    call("POST", path, body).then(
      (a) => (setWrong(undefined), then(a)),
      (e) => isRefused(e) && setWrong({ form, error: e }),
    );
  const password = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = fields(e.currentTarget), form = e.currentTarget;
    if (f.new !== f.repeat) return setWrong({ form: "password", error: new Refused(0, { say: t("people.repeat_wrong"), do: "", code: "" }) });
    void send("password", "/people/password", { old: f.old, new: f.new }, () => (form.reset(), setSaved(t("people.password_saved")), again()));
  };
  const everywhere = () => leaving().then(() => call("POST", "/people/sign-out-everywhere")).then(() => signOut(), (e) => (setAsking(false), isRefused(e) && setWrong({ form: "everywhere", error: e })));

  if (!data) return <Page title={t("people.mine_title")}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Page>;
  if (spare) return <section className="sf-card"><SpareCodes codes={spare} done={() => (setSpare(undefined), again())} /></section>;
  const named = classes.data?.students.find((s) => s.uid === me.uid)?.classes, practice = data.stand_in ? <p className="sf-quiet">{t("people.no_own")}</p> : null;
  const fold = (icon: IcName, label: string, value: ReactNode, inside: ReactNode) => <Fold icon={icon} label={label} value={value}>{inside && <div className="pp-in">{inside}</div>}</Fold>;
  return (
    <Page title={t("people.mine_title")} act={<div className="pp-out"><Offered name="box.SignOut" leave={signOut} otherwise={<Btn icon="out" onClick={() => void signOut()}>{t("kit.sign_out")}</Btn>} /></div>}>
      {data.stand_in && <Note kind="warn" title={t("people.stand_in", { name: me.name })} />}
      {saved && <Note kind="good" title={saved} />}
      <div className="pp-mine">
        <section className="sf-card pp-who">
          <Face name={me.name} size={small ? 72 : 112} />
          <b dir="auto">{me.name}</b>
          <span className="sf-quiet" dir="auto">{[named ? t("people.class", { name: named }) : t(`kit.role.${modsOf(me)[0]}`), me.school].filter(Boolean).join(", ")}</span>
        </section>
        <section className="sf-card pp-lines">
          <OneFold>
            <Lines label={t("people.mine_title")} grow>
              {fold("users", t("people.name"), me.name, <p className="sf-quiet">{t(office ? "people.name_office" : "people.name_more")}</p>)}
              {fold("chat", t("people.login"), <Login text={data.login} />, <><p className="sf-quiet">{t("people.your_id")}: <b dir="ltr">{data.uid}</b></p><p className="sf-quiet">{t("people.both")}</p></>)}
              {fold("key", t("people.password"), data.password_at ? t("people.password_since", { date: day(data.password_at) }) : t("people.none_yet"), practice ?? (data.password_at ? (
                <form className="ks-form" onSubmit={password}>
                  <Password label={t("people.old_password")} name="old" autoComplete="current-password" />
                  <Password label={t("people.new_password")} name="new" autoComplete="new-password" hint={t("people.password_rule", { n: 12 })} />
                  <Password label={t("people.repeat")} name="repeat" autoComplete="new-password" />
                  {wrong?.form === "password" && <Wrong error={wrong.error} />}
                  <div className="ks-row"><Btn kind="primary" type="submit">{t("people.save_password")}</Btn></div>
                </form>
              ) : <p className="sf-quiet">{t("people.password_later")}</p>))}
              {fold("shield", t("people.second_factor"), data.factor_on ? t("people.factor_on") : t(data.factor_needed ? "people.needed" : "people.not_needed"), data.factor_on ? (
                <form className="ks-form" onSubmit={(e) => (e.preventDefault(), void send("spare", "/people/spare-codes", { code: fields(e.currentTarget).code }, (a) => setSpare((a as { spare: string[] }).spare)))}>
                  <p className="sf-quiet"><b>{t("people.spare_left_label")}: {t("people.spare_left", { n: data.spare_left })}.</b> {t("people.new_spare_text")}</p>
                  <CodeField label={t("people.code")} />
                  {wrong?.form === "spare" && <Wrong error={wrong.error} />}
                  <div className="ks-row"><Btn type="submit">{t("people.make_spare")}</Btn></div>
                </form>
              ) : <p className="sf-quiet">{t(data.factor_needed ? "people.needed_more" : "people.not_needed_more")}</p>)}
              {fold("server", t("people.devices"), data.signed_in_at ? t("people.signed_in_since", { date: date(data.signed_in_at, { dateStyle: "medium", timeStyle: "short" }) }) : t("people.this_device"), practice ?? (
                <><p className="sf-quiet">{t("people.everywhere_text")}</p>{wrong?.form === "everywhere" && <Wrong error={wrong.error} />}<div className="ks-row"><Btn kind="warn" icon="out" onClick={() => setAsking(true)}>{t("people.everywhere_go")}</Btn></div></>
              ))}
              {fold("file", t("people.data"), t("people.data_see"), <><p className="sf-quiet">{t(office ? "people.data_office" : "people.data_more")}</p><div className="ks-row"><Btn icon="book" href="/safety/notice">{t("people.notice")}</Btn><Btn href="/safety/map">{t("people.data_map")}</Btn></div></>)}
              {student && fold("mic", t("people.voice"), t("people.voice_never"), <p className="sf-quiet">{t("people.voice_more")}</p>)}
            </Lines>
          </OneFold>
        </section>
      </div>
      {asking && <Ask title={t("people.everywhere_ask")} yes={t("people.everywhere_go")} onYes={everywhere} onClose={() => setAsking(false)}>{t("people.everywhere_also")}</Ask>}
    </Page>
  );
}
