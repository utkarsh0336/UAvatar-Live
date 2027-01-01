import { useEffect, useRef, useState } from "react";
import { call, standIn, useCall, type Refused } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { Btn, None, Note, Page } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { useDo } from "./bits";
import { refused } from "./nav";

/** Somebody comes back from Moodle, Google or Microsoft (school/modules/links/arrive.py). Open: nobody is signed in yet. */
interface Arrived { state: "in" | "who"; to: string; step: { next: string } | null; stand_in: string; name: string; program: string }
/** The sign-in page of module people goes on with this step (second factor), and afterwards goes to the second address. Both live only in this tab. */
export const STEP = "uav-sign-in-step", AFTER = "uav-after-sign-in";
/** The page that somebody opened (a quiz in a course) before he went to Google or Microsoft to sign in. Only in this tab, and it counts once. */
const WANTED = "uav-wanted";
const remember = () => {
  const here = window.location.hash.slice(1), away = !here || here === "/" || here.startsWith("/links/arrive") || here.startsWith("/people/start");
  if (away) sessionStorage.removeItem(WANTED);
  else sessionStorage.setItem(WANTED, here);
};
const wanted = (to: string) => {
  const was = sessionStorage.getItem(WANTED);
  sessionStorage.removeItem(WANTED);
  return to === "/" && was?.startsWith("/") ? was : to;
};
const KNOWN = ["lti_unknown", "lti_again", "lti_said_no", "lti_wrong", "lti_no_keys", "lti_deployment", "lti_office", "lti_from_course", "signin_again", "signin_said_no", "signin_wrong", "signin_domain", "signin_no_line", "signin_not_in_list", "signin_two_schools", "signin_other_account"];
/** The page is loaded anew: who is signed in has changed. */
const enter = (to: string) => (window.history.replaceState(null, "", `#${to}`), window.location.reload());

export function ArrivePage({ me }: { me: Me }) {
  const { t } = useTexts(), no = new URLSearchParams(window.location.hash.split("?")[1]).get("no"), [who, setWho] = useState<Arrived>(), [wrong, setWrong] = useState<Refused>(), begun = useRef(false), { busy, no: not, run } = useDo();
  useEffect(() => {
    if (no || begun.current) return;
    begun.current = true; // it counts once
    call<Arrived>("POST", "/links/arrive").then((a) => {
      if (a.state === "who") return setWho(a);
      const to = wanted(a.to);
      if (a.stand_in) standIn.set(a.stand_in);
      if (a.step?.next === "done") return enter(to);
      sessionStorage.setItem(STEP, JSON.stringify(a.step));
      sessionStorage.setItem(AFTER, to);
      enter("/");
    }, (e) => setWrong(refused(e)));
  }, [no]);
  const signIn = <Btn kind="primary" icon="key" onClick={() => enter("/")}>{t("links.arrive.sign_in")}</Btn>;
  const first = () => (sessionStorage.setItem(AFTER, "/links/arrive"), enter("/"));
  const isMe = () => run(async () => enter((await call<Arrived>("POST", "/links/arrive/me")).to));
  return (
    <Page title={t("links.arrive.title")}>
      {no && <None icon="alert" title={t(`links.arrive.no.${KNOWN.includes(no) ? no : "signin_wrong"}`)} act={signIn} />}
      {wrong && <><Wrong error={wrong} /><div>{signIn}</div></>}
      {!no && !wrong && !who && <Busy />}
      {who && (
        <>
          <Wrong error={not} />
          <None icon="users" title={t("links.arrive.who", { name: who.name || t("links.arrive.somebody") })} act={me.uid ? <Btn kind="primary" icon="check" busy={busy} onClick={isMe}>{t("links.arrive.me", { name: me.name })}</Btn> : <Btn kind="primary" icon="key" onClick={first}>{t("links.arrive.once")}</Btn>}>{t(me.uid ? "links.arrive.me_why" : "links.arrive.once_why")}</None>
        </>
      )}
    </Page>
  );
}

/** The buttons under the sign-in of module people. Nothing at all, until a school has switched one on. */
export function WithButtons() {
  const { t } = useTexts(), { data } = useCall<{ provider: "google" | "microsoft"; ask: boolean; practice: boolean }[]>("/links/signin/ways"), [ask, setAsk] = useState<"google" | "microsoft">(), [email, setEmail] = useState(""), { busy, no, run } = useDo();
  if (!data?.length) return null;
  const start = (provider: "google" | "microsoft") => run(async () => {
    const { go } = await call<{ go: string }>("POST", "/links/signin/start", { provider, email: email.trim() });
    remember();
    window.location.href = go;
  });
  return (
    <div className="lk-with">
      <Wrong error={no} />
      {ask && (
        <form className="ks-form" onSubmit={(e) => (e.preventDefault(), void start(ask))}>
          <TextInput label={t("links.with.email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} dir="ltr" autoComplete="username" required autoFocus />
          <Btn kind="primary" type="submit" wide busy={busy}>{t("links.with.go")}</Btn>
        </form>
      )}
      {!ask && data.map((w) => <Btn key={w.provider} wide large busy={busy} onClick={() => (w.ask ? setAsk(w.provider) : void start(w.provider))}>{t(`links.with.${w.provider}`)}</Btn>)}
      {data.some((w) => w.practice) && <Note kind="wait" title={t("links.practice.title")} />}
    </div>
  );
}
