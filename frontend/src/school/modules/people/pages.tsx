import { useState, type FormEvent, type ReactNode } from "react";
import { call, leaving, Refused, standIn, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Notice, PageHead, Pill, Select, Table, TextInput, Wrong } from "../../kit/ui";
import { cardLink, CodeField, fields, isRefused, Login, Password, Printout, Qr, SpareCodes } from "./parts";

/** Module 3, task 3.2: my own sign-in, and for the office who can sign in, with cards and invitations. */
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

function MySignIn({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Mine>("/people/mine");
  const [spare, setSpare] = useState<string[]>();
  const [saved, setSaved] = useState("");
  const [wrong, setWrong] = useState<{ form: string; error: Refused }>();
  const when = (at: string | null) => (at ? date(at, { dateStyle: "medium", timeStyle: "short" }) : t("people.never"));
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

  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  if (spare) return <SpareCodes codes={spare} done={() => (setSpare(undefined), again())} />;
  return (
    <>
      <PageHead title={t("people.mine_title")} text={t("people.mine_text")} />
      {data.stand_in && <Notice kind="warning" title={t("people.stand_in", { name: me.name })} />}
      {saved && <Notice kind="good" title={saved} />}
      <div className="pp-facts">
        <Fact label={t("people.login")} value={<Login text={data.login} />} />
        <Fact label={t("people.your_id")} value={<span dir="ltr">{data.uid}</span>} />
        <Fact label={t("people.password_since")} value={when(data.password_at)} />
        <Fact label={t("people.second_factor")} value={data.factor_on ? <Pill kind="good">{t("people.on")}</Pill> : data.factor_needed ? <Pill kind="warning">{t("people.needed")}</Pill> : <Pill>{t("people.not_needed")}</Pill>} />
        {data.factor_on && <Fact label={t("people.spare_left_label")} value={t("people.spare_left", { n: data.spare_left })} />}
        <Fact label={t("people.last_sign_in")} value={when(data.signed_in_at)} />
      </div>
      {!data.stand_in && data.password_at && (
        <Card title={t("people.change_password")}>
          <form className="ks-form" onSubmit={password}>
            <Password label={t("people.old_password")} name="old" autoComplete="current-password" />
            <Password label={t("people.new_password")} name="new" autoComplete="new-password" hint={t("people.password_rule", { n: 12 })} />
            <Password label={t("people.repeat")} name="repeat" autoComplete="new-password" />
            {wrong?.form === "password" && <Wrong error={wrong.error} />}
            <div className="ks-row"><Button kind="primary" type="submit">{t("people.save_password")}</Button></div>
          </form>
        </Card>
      )}
      {!data.stand_in && data.factor_on && (
        <Card title={t("people.new_spare")}>
          <p className="uav-muted">{t("people.new_spare_text")}</p>
          <form className="ks-form" onSubmit={(e) => (e.preventDefault(), void send("spare", "/people/spare-codes", { code: fields(e.currentTarget).code }, (a) => setSpare((a as { spare: string[] }).spare)))}>
            <CodeField label={t("people.code")} />
            {wrong?.form === "spare" && <Wrong error={wrong.error} />}
            <div className="ks-row"><Button type="submit">{t("people.make_spare")}</Button></div>
          </form>
        </Card>
      )}
      {!data.stand_in && (
        <Card title={t("people.everywhere")}>
          <p className="uav-muted">{t("people.everywhere_text")}</p>
          <div className="ks-row">
            <Button kind="danger" onClick={() => leaving().then(() => call("POST", "/people/sign-out-everywhere")).then(() => (standIn.set(""), (window.location.href = "school.html")))}>{t("people.everywhere_go")}</Button>
          </div>
        </Card>
      )}
    </>
  );
}

function Fact({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="pp-fact">
      <span className="uav-muted uav-small">{label}</span>
      <b>{value}</b>
    </div>
  );
}

interface Row {
  id: string;
  uid: string;
  name: string;
  kind: "student" | "staff" | "guardian";
  roles: string[];
  login: string;
  password: boolean;
  factor_on: boolean;
  factor_needed: boolean;
  start_until: string | null;
  signed_in_at: string | null;
}
interface Made {
  uid: string;
  name: string;
  kind: Row["kind"];
  login: string;
  code: string;
  until: string;
}

function Accounts() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Row[]>("/people/accounts");
  const [find, setFind] = useState("");
  const [kind, setKind] = useState("");
  const [made, setMade] = useState<Made>();
  const [wrong, setWrong] = useState<Refused>();
  const give = (row: Row) => call<Made>("POST", `/people/accounts/${row.id}/start`).then((m) => (setWrong(undefined), setMade(m), again()), setWrong);
  const shown = (data ?? []).filter((r) => (!kind || r.kind === kind) && (!find || `${r.name} ${r.uid} ${r.login}`.toLowerCase().includes(find.toLowerCase())));
  const state = (r: Row) =>
    r.password ? (r.factor_on ? <Pill kind="good">{t("people.state_two")}</Pill> : r.factor_needed ? <Pill kind="warning">{t("people.state_no_factor")}</Pill> : <Pill kind="good">{t("people.state_in")}</Pill>)
    : r.start_until ? <Pill>{t(r.kind === "student" ? "people.state_waiting" : "people.state_invited")}</Pill> : <Pill kind="warning">{t("people.state_none")}</Pill>;

  return (
    <>
      <PageHead title={t("people.accounts_title")} text={t("people.accounts_text")} />
      <Wrong error={wrong ?? error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("kit.entries", { n: shown.length })}>
          <div className="pp-filters">
            <TextInput label={t("kit.search")} type="search" value={find} onChange={(e) => setFind(e.target.value)} optional />
            <Select label={t("people.kind")} value={kind} onChange={(e) => setKind(e.target.value)} options={[{ value: "", label: t("people.all") }, ...(["student", "staff", "guardian"] as const).map((k) => ({ value: k, label: t(`people.kind_${k}`) }))]} />
          </div>
          <Table
            title={t("people.accounts_title")}
            rows={shown}
            rowKey={(r) => r.id}
            columns={[
              { title: t("people.name"), cell: (r) => <span dir="auto">{r.name}</span> },
              { title: t("people.kind"), cell: (r) => t(`people.kind_${r.kind}`) },
              { title: t("people.login"), cell: (r) => <Login text={r.kind === "student" ? r.uid : r.login} /> },
              { title: t("people.state"), cell: state },
              { title: t("people.last_sign_in"), cell: (r) => (r.signed_in_at ? date(r.signed_in_at) : t("people.never")) },
              { title: t("people.do"), cell: (r) => <Button small onClick={() => give(r)}>{r.kind === "student" ? t("people.give_card") : t("people.give_invitation")}</Button> },
            ]}
          />
        </Card>
      )}
      <Dialog open={!!made} title={made?.kind === "student" ? t("people.card_title") : t("people.invitation_title")} onClose={() => setMade(undefined)}>
        {made && <StartCard made={made} close={() => setMade(undefined)} />}
      </Dialog>
    </>
  );
}

/** The card for a student, or the invitation for a parent or a member of staff. The code is shown this once: print it or read it out. */
function StartCard({ made, close }: { made: Made; close: () => void }) {
  const { t } = useTexts();
  return (
    <div className="pp-step">
      <CardFace made={made} />
      <Notice title={t("people.once")} />
      <div className="ks-row">
        <Button kind="primary" icon="check" onClick={() => window.print()}>{t("people.print")}</Button>
        <Button onClick={close}>{t("kit.close")}</Button>
      </div>
      <Printout>
        <div className="pp-paper">
          <CardFace made={made} />
        </div>
      </Printout>
    </div>
  );
}

/** Everything needed to get in, on the screen and on paper: name, ID or e-mail, start code, until when, the QR and how. */
function CardFace({ made }: { made: Made }) {
  const { t, date } = useTexts();
  const student = made.kind === "student";
  return (
    <div className="pp-startcard">
      <div className="pp-startcard__text">
        <p className="uav-eyebrow">UAvatar</p>
        <b className="pp-startcard__name" dir="auto">{made.name}</b>
        <span className="uav-muted uav-small">{student ? t("people.your_id") : t("people.login")}</span>
        <code dir="ltr">{student ? made.uid : made.login}</code>
        <span className="uav-muted uav-small">{t("people.start_code")}</span>
        <code className="pp-startcard__code" dir="ltr">{made.code}</code>
        <span className="uav-muted uav-small">{t("people.valid_until", { date: date(made.until) })}</span>
      </div>
      <Qr text={cardLink(made.login, made.code)} label={t("people.card_qr")} size={168} />
      <p className="pp-startcard__how uav-small">{student ? t("people.card_how") : t("people.invitation_how")}</p>
    </div>
  );
}

interface School {
  id: string;
  uid: string;
  name: string;
  state: string;
}
interface Admin {
  id: string;
  uid: string;
  name: string;
  login: string;
  password: boolean;
}

/** UAvatar's admin: the first administrator of a school gets the invitation from us; the office of the school then invites its own people. */
function Schools() {
  const { t } = useTexts();
  const schools = useCall<School[]>("/people/schools");
  const [school, setSchool] = useState("");
  const chosen = school || schools.data?.[0]?.id || "";
  const admins = useCall<Admin[]>(chosen ? `/people/schools/${chosen}/admins` : "");
  const [made, setMade] = useState<Made>();
  const [wrong, setWrong] = useState<Refused>();
  const give = (row: Admin) => call<Made>("POST", `/people/schools/${chosen}/admins/${row.id}/start`).then((m) => (setWrong(undefined), setMade(m), admins.again()), setWrong);

  return (
    <>
      <PageHead title={t("people.schools_title")} text={t("people.schools_text")} />
      <Wrong error={wrong ?? schools.error ?? admins.error} again={schools.error ? schools.again : admins.again} />
      {!schools.data && !schools.error && <Busy />}
      {schools.data && (
        <Card title={t("kit.entries", { n: admins.data?.length ?? 0 })}>
          <div className="pp-filters">
            <Select label={t("people.school")} value={chosen} onChange={(e) => setSchool(e.target.value)} options={schools.data.map((s) => ({ value: s.id, label: s.name }))} />
          </div>
          {admins.data && !admins.data.length && <Notice title={t("people.no_admins")} />}
          {!!admins.data?.length && (
            <Table
              title={t("people.schools_title")}
              rows={admins.data}
              rowKey={(r) => r.id}
              columns={[
                { title: t("people.name"), cell: (r) => <span dir="auto">{r.name}</span> },
                { title: t("people.login"), cell: (r) => <Login text={r.login} /> },
                { title: t("people.state"), cell: (r) => (r.password ? <Pill kind="good">{t("people.state_in")}</Pill> : <Pill kind="warning">{t("people.state_none")}</Pill>) },
                { title: t("people.do"), cell: (r) => <Button small onClick={() => give(r)}>{t("people.give_invitation")}</Button> },
              ]}
            />
          )}
        </Card>
      )}
      <Dialog open={!!made} title={t("people.invitation_title")} onClose={() => setMade(undefined)}>
        {made && <StartCard made={made} close={() => setMade(undefined)} />}
      </Dialog>
    </>
  );
}

/** A card was scanned while somebody is signed in on this device. */
function Signed({ me }: { me: Me }) {
  const { t } = useTexts();
  return (
    <>
      <PageHead title={t("people.card_here_title")} />
      <Notice kind="warning" title={t("people.card_here", { name: me.name })}>
        <Button onClick={() => leaving().then(() => (standIn.set(""), call("POST", "/people/sign-out"))).catch(() => undefined).finally(() => window.location.reload())}>{t("kit.sign_out")}</Button>
      </Notice>
    </>
  );
}

const ALL: Page["roles"] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];
export const pages: Page[] = [
  { path: "/people/mine", title: "people.mine_title", roles: ALL, menu: { order: 30, icon: "shield", rare: true }, view: MySignIn },
  { path: "/people/accounts", title: "people.accounts_title", roles: ["school_admin"], menu: { order: 31, icon: "user" }, view: Accounts },
  { path: "/people/schools", title: "people.schools_title", roles: ["platform_admin"], menu: { order: 32, icon: "compass" }, view: Schools },
  { path: "/people/start", title: "people.card_here_title", roles: ALL, view: Signed },
];
