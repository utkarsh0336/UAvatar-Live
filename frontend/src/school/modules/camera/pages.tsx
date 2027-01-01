import { useCallback, useEffect, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Formula, Notice, PageHead, pageCount, pageOf, Pager, Pill, Table, tell, TextInput, Wrong } from "../../kit/ui";
import { CountNow, StudentsYes, TryIt, type Group } from "./parts";
import "./camera.css";

interface State {
  uavatar_on: boolean;
  models_ready: boolean;
  yes: "asked" | "assumed" | "missing";
  may_switch: boolean;
  attention_possible: boolean;
  time_zone: string;
  office: string[];
  classes: Group[];
}

function Camera() {
  const { t } = useTexts();
  const { data, error, again } = useCall<State>("/camera/state");
  // What this page knows itself about its own camera is newer than the answer of the service: `here` counts now, `gone` has just ended and the service was not asked since.
  const [own, setOwn] = useState<{ here?: string; gone?: string }>({});
  const running = useCallback((here?: string) => setOwn((was) => ({ here, gone: here ? undefined : (was.here ?? was.gone) })), []);
  useEffect(() => setOwn((was) => (was.here ? was : {})), [data]);
  useEffect(() => { // a lesson begins, the office switches: the page notices it without being loaded again
    const i = setInterval(again, 10_000);
    return () => clearInterval(i);
  }, [again]);
  const [turn, setTurn] = useState(0);
  const changed = useCallback(() => (again(), setTurn((n) => n + 1)), [again]);
  const mine = data?.classes.filter((g) => g.mine) ?? [], ready = data?.uavatar_on ? mine.filter((g) => g.on && !g.without_yes) : [];
  const known = data && { ...data, classes: data.classes.map((g) => ({ ...g, counting: g.id === own.here || (g.counting && g.id !== own.gone) })) };
  return (
    <>
      <PageHead title={t("camera.title")} text={t("camera.about")}>
        <a className="uav-btn uav-btn--secondary" href={link("/camera/sheet")}>{t("camera.sheet.link")}</a>
      </PageHead>
      <Wrong error={data && error?.status === 0 ? undefined : error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.uavatar_on && <Notice kind="warning" title={t("camera.off")}><p>{t("camera.off.uavatar")}</p></Notice>}
      {data && !data.models_ready && <Notice kind="warning" title={t("problem.camera_no_models")}><p>{t("camera.fetch")} <Formula><code>python -m school.modules.camera fetch</code></Formula></p></Notice>}
      {data?.uavatar_on && !data.may_switch && !ready.length && (
        <Notice kind="warning" title={t("camera.off")}>
          <p>{mine.some((g) => g.on) ? t(data.yes === "missing" ? "camera.yes.missing" : "camera.off.no_yes") : t("camera.off.school", { names: data.office.join(", ") })}</p>
        </Notice>
      )}
      {data?.models_ready && mine.length > 0 && <CountNow groups={ready} changed={changed} running={running} />}
      {known && <Classes data={known} changed={changed} />}
      {data && (data.may_switch || data.classes.some((g) => g.attention)) && <Attention data={data} changed={changed} />}
      <TryIt disabled={!!own.here || data?.models_ready === false} />
      {data?.may_switch && <Log key={turn} zone={data.time_zone} />}
    </>
  );
}

/** The office switches each class; a teacher sees where it is on, and who can switch it on. */
function Classes({ data, changed }: { data: State; changed: () => void }) {
  const { t, date } = useTexts();
  const [open, setOpen] = useState<Group>();
  return (
    <Card title={t(data.may_switch ? "camera.classes.all" : "camera.classes.mine")}>
      <p>{data.may_switch ? t("camera.classes.about_office") : t("camera.classes.about_teacher", { names: data.office.join(", ") })}</p>
      <StudentsYes yes={data.yes} />
      <Table
        title={t(data.may_switch ? "camera.classes.all" : "camera.classes.mine")}
        rows={data.classes}
        rowKey={(g) => g.id}
        columns={[
          { title: t("camera.class"), cell: (g) => <b>{g.name}</b> },
          { title: t("camera.state"), cell: (g) => (g.counting ? <Pill kind="bad">{t("camera.state.counting")}</Pill> : g.on ? <Pill kind={g.without_yes || !data.uavatar_on ? "warning" : "good"}>{t("camera.state.on")}</Pill> : <Pill>{t("camera.state.off")}</Pill>) },
          {
            title: t("camera.why"),
            cell: (g) => (
              <span className="cam-why">
                <span dir="auto">{g.why || (g.at ? "—" : t("camera.never"))}</span>
                {g.on && g.without_yes > 0 && <><br />{t("camera.without_yes", { n: g.without_yes })}</>}
              </span>
            ),
          },
          { title: t("camera.who"), cell: (g) => (g.at ? <span><bdi>{g.who}</bdi>{", "}<bdi>{date(g.at, { dateStyle: "medium", timeStyle: "short", timeZone: data.time_zone })}</bdi></span> : "—") },
          ...(data.may_switch
            ? [{ title: t("camera.do"), cell: (g: Group) => <Button small className="cam-do" kind={g.on ? "danger" : "secondary"} disabled={!g.on && !data.uavatar_on} aria-label={`${t(g.on ? "camera.switch.off" : "camera.switch.on")}: ${g.name}`} onClick={() => setOpen(g)}>{t(g.on ? "camera.switch.off" : "camera.switch.on")}</Button> }]
            : []),
        ]}
      />
      <Dialog open={!!open} title={open ? t(open.on ? "camera.switch.off_for" : "camera.switch.on_for", { class: open.name }) : ""} onClose={() => setOpen(undefined)}>
        {open && <Switch key={open.id} group={open} yes={data.yes} done={() => (setOpen(undefined), changed())} cancel={() => setOpen(undefined)} />}
      </Dialog>
    </Card>
  );
}

/** A yes of its own, for each class: may it also be looked whether somebody looks at the lesson? In the EU and the EEA nobody can switch it on, and it says why. */
function Attention({ data, changed }: { data: State; changed: () => void }) {
  const { t } = useTexts();
  const [open, setOpen] = useState<Group>();
  return (
    <Card title={t("camera.att.title")}>
      <p>{t("camera.att.about")} <a href={link("/camera/sheet")}>{t("camera.sheet.link")}</a></p>
      {!data.attention_possible ? <Notice kind="info">{t("problem.camera_eu")}</Notice> : (
        <Table
          title={t("camera.att.title")}
          rows={data.may_switch ? data.classes : data.classes.filter((g) => g.attention)}
          rowKey={(g) => g.id}
          columns={[
            { title: t("camera.class"), cell: (g) => <b>{g.name}</b> },
            { title: t("camera.att.state"), cell: (g) => <Pill kind={g.attention ? (data.uavatar_on ? "good" : "warning") : undefined}>{t(g.attention ? "camera.state.on" : "camera.state.off")}</Pill> },
            { title: t("camera.why"), cell: (g) => <span className="cam-why" dir="auto">{g.attention_why || "—"}</span> },
            ...(data.may_switch
              ? [{ title: t("camera.do"), cell: (g: Group) => <Button small className="cam-do" kind={g.attention ? "danger" : "secondary"} disabled={!g.attention && !data.uavatar_on} aria-label={`${t(g.attention ? "camera.switch.off" : "camera.switch.on")}: ${t("camera.att.title")}, ${g.name}`} onClick={() => setOpen(g)}>{t(g.attention ? "camera.switch.off" : "camera.switch.on")}</Button> }]
              : []),
          ]}
        />
      )}
      <Dialog open={!!open} title={open ? t(open.attention ? "camera.att.off_for" : "camera.att.on_for", { class: open.name }) : ""} onClose={() => setOpen(undefined)}>
        {open && <AttentionSwitch key={open.id} group={open} done={() => (setOpen(undefined), changed())} cancel={() => setOpen(undefined)} />}
      </Dialog>
    </Card>
  );
}

function AttentionSwitch({ group, done, cancel }: { group: Group; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false), on = group.attention;
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (busy) return;
    const why = String(new FormData(e.currentTarget).get("why") ?? "");
    setBusy(true);
    call("PUT", `/camera/classes/${group.id}/attention`, { on: !on, why }).then(() => (tell(t(on ? "camera.att.is_off" : "camera.att.is_on", { class: group.name })), done()), (no: Refused) => (setWrong(no), setBusy(false)));
  };
  return (
    <form className="ks-form" onSubmit={save}>
      <p>{t(on ? "camera.att.off_text" : "camera.att.on_text")}</p>
      {!on && <p>{t("camera.att.yes")}</p>}
      <TextInput label={t(on ? "camera.why_off" : "camera.why_on")} name="why" hint={t("camera.why_hint")} minLength={on ? undefined : 3} maxLength={300} optional={on} autoComplete="off" data-first />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind={on ? "danger" : "primary"} type="submit" busy={busy}>{t(on ? "camera.switch.off" : "camera.switch.on")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function Switch({ group, yes, done, cancel }: { group: Group; yes: State["yes"]; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (busy) return;
    const why = String(new FormData(e.currentTarget).get("why") ?? "");
    setBusy(true);
    call("PUT", `/camera/classes/${group.id}`, { on: !group.on, why }).then(() => (tell(t(group.on ? "camera.switched.off" : "camera.switched.on", { class: group.name })), done()), (no: Refused) => (setWrong(no), setBusy(false)));
  };
  return (
    <form className="ks-form" onSubmit={save}>
      <p>{t(group.on ? "camera.switch.off_text" : "camera.switch.on_text")}</p>
      {!group.on && <StudentsYes yes={yes} />}
      {!group.on && yes === "asked" && group.without_yes > 0 && <Notice kind="warning">{t("camera.without_yes", { n: group.without_yes })}</Notice>}
      <TextInput label={t(group.on ? "camera.why_off" : "camera.why_on")} name="why" hint={t("camera.why_hint")} minLength={group.on ? undefined : 3} maxLength={300} optional={group.on} autoComplete="off" data-first />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind={group.on ? "danger" : "primary"} type="submit" busy={busy}>{t(group.on ? "camera.switch.off" : "camera.switch.on")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

interface Logged {
  at: string;
  who: string;
  what: "on" | "off" | "started" | "stopped" | "not_opened" | "attention_on" | "attention_off";
  class_name: string;
  why: string;
}
/** Who, when and why: from the log of the school, which only grows. */
function Log({ zone }: { zone: string }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Logged[]>("/camera/log");
  const [page, setPage] = useState(1);
  const why = (l: Logged) => (l.what === "stopped" && l.why ? t(`camera.by.${l.why}`) : l.why || "—");
  return (
    <Card title={t("camera.log.title")}>
      <p>{t("camera.log.about")}</p>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <>
          <Table
            title={t("camera.log.title")}
            rows={pageOf(data, page, 10)}
            rowKey={(l) => `${l.at}${l.what}${l.class_name}`}
            columns={[
              { title: t("camera.log.when"), cell: (l) => <bdi>{date(l.at, { dateStyle: "medium", timeStyle: "short", timeZone: zone })}</bdi> },
              { title: t("camera.class"), cell: (l) => l.class_name },
              { title: t("camera.log.what"), cell: (l) => t(`camera.log.${l.what}`) },
              { title: t("camera.log.who"), cell: (l) => <bdi>{l.who}</bdi> },
              { title: t("camera.why"), cell: (l) => <span className="cam-why" dir="auto">{why(l)}</span> },
            ]}
          />
          <Pager page={page} pages={pageCount(data.length, 10)} onPage={setPage} />
        </>
      )}
    </Card>
  );
}

const QUESTIONS = ["where", "stored", "faces", "biometric", "who", "how_long", "deleted", "others"];
/** The eight questions of the requirements (9.2), each with an answer that is true for the code. For everybody: students and parents too. */
function Sheet() {
  const { t } = useTexts();
  const { data, error, again } = useCall<{ models: { name: string; file: string; licence: string; source: string; megabytes: number }[] }>("/camera/sheet");
  return (
    <>
      <PageHead title={t("camera.sheet.title")} text={t("camera.about")}>
        <Button onClick={() => window.print()}>{t("camera.sheet.print")}</Button>
      </PageHead>
      <Card title={t("camera.sheet.who")}>
        <p>{t("camera.sheet.who_text")}</p>
      </Card>
      <Card title={t("camera.sheet.questions")}>
        <dl className="cam-questions">
          {QUESTIONS.map((q) => (
            <div key={q}>
              <dt>{t(`camera.q.${q}`)}</dt>
              <dd>{t(`camera.a.${q}`)}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card title={t("camera.att.title")}>
        <p>{t("camera.sheet.att")}</p>
        <p>{t("camera.sheet.att_own")}</p>
        <p>{t("camera.sheet.att_then")}</p>
        <p>{t("camera.sheet.att_yes")}</p>
        <p>{t("camera.sheet.att_wrong")}</p>
      </Card>
      <Card title={t("camera.sheet.never")}>
        <p>{t("camera.sheet.never_text")}</p>
      </Card>
      <Card title={t("camera.sheet.models")}>
        <p>{t("camera.sheet.models_text")}</p>
        <Wrong error={error} again={again} />
        {!data && !error && <Busy />}
        {data && (
          <ul className="cam-models">
            {data.models.map((m) => (
              <li key={m.name}>
                {t(`camera.model.${m.name}`)} <bdi dir="ltr" className="cam-file">{m.file}, {m.megabytes} MB, {m.licence}</bdi>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}

export const pages: Page[] = [
  { path: "/camera", title: "camera.title", roles: ["teacher", "school_admin"], menu: { order: 100, icon: "camera" }, view: Camera },
  { path: "/camera/sheet", title: "camera.sheet.title", roles: ["student", "teacher", "school_admin", "guardian", "platform_admin"], view: Sheet },
];
