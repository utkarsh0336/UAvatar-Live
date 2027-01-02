import { useState } from "react";
import { call, leaving, Refused, standIn, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Notice, PageHead, Pill, Select, Table, TextInput, Wrong, tell } from "../../kit/ui";
import { MyAccount } from "./Mine";
import { cardLink, Login, Printout, Qr } from "./parts";

/** Module 3, task 3.2: for the office who can sign in, with cards and invitations. The own account is in Mine.tsx. */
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
  const [ends, setEnds] = useState<Row>();
  const stop = (row: Row) => call("POST", `/people/accounts/${row.id}/stop`).then(() => (setWrong(undefined), again(), tell(t("sm.acc.stopped", { name: row.name }))), setWrong).finally(() => setEnds(undefined));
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
              { title: t("people.do"), cell: (r) => <div className="ks-row"><Button small onClick={() => give(r)}>{r.kind === "student" ? t("people.give_card") : t("people.give_invitation")}</Button>{r.password && <Button small onClick={() => setEnds(r)}>{t("people.stop")}</Button>}</div> },
            ]}
          />
        </Card>
      )}
      <Dialog open={!!ends} title={t("people.stop_title", { name: ends?.name ?? "" })} onClose={() => setEnds(undefined)}>
        <p>{t("people.stop_text")}</p>
        <div className="ks-row">
          <Button kind="primary" onClick={() => ends && stop(ends)}>{t("people.stop_yes")}</Button>
          <Button onClick={() => setEnds(undefined)}>{t("kit.close")}</Button>
        </div>
      </Dialog>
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
  { path: "/people/mine", title: "people.mine_title", roles: ALL, menu: { order: 30, icon: "shield", rare: true }, view: MyAccount },
  { path: "/people/accounts", title: "people.accounts_title", roles: ["school_admin"], menu: { order: 31, icon: "user" }, view: Accounts },
  { path: "/people/schools", title: "people.schools_title", roles: ["platform_admin"], menu: { order: 32, icon: "compass" }, view: Schools },
  { path: "/people/start", title: "people.card_here_title", roles: ALL, view: Signed },
];
