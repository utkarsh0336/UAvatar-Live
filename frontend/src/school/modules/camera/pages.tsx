import { useCallback, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Formula, Notice, PageHead, pageCount, pageOf, Pager, Pill, Table, tell, TextInput, Wrong } from "../../kit/ui";
import { CountNow, TryIt, type Group } from "./parts";
import "./camera.css";

interface State {
  uavatar_on: boolean;
  models_ready: boolean;
  may_switch: boolean;
  office: string[];
  classes: Group[];
}

function Camera() {
  const { t } = useTexts();
  const { data, error, again } = useCall<State>("/camera/state");
  const [counts, setCounts] = useState(false);
  const [turn, setTurn] = useState(0);
  const changed = useCallback(() => (again(), setTurn((n) => n + 1)), [again]);
  const mine = data?.classes.filter((g) => g.mine) ?? [], ready = data?.uavatar_on ? mine.filter((g) => g.on && !g.without_yes) : [];
  return (
    <>
      <PageHead title={t("camera.title")} text={t("camera.about")}>
        <a className="uav-btn uav-btn--secondary" href={link("/camera/sheet")}>{t("camera.sheet.link")}</a>
      </PageHead>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.uavatar_on && <Notice kind="warning" title={t("camera.off")}><p>{t("camera.off.uavatar")}</p></Notice>}
      {data && !data.models_ready && <Notice kind="warning" title={t("problem.camera_no_models")}><p>{t("camera.fetch")} <Formula><code>python -m school.modules.camera fetch</code></Formula></p></Notice>}
      {data?.uavatar_on && !data.may_switch && !ready.length && (
        <Notice kind="warning" title={t("camera.off")}>
          <p>{mine.some((g) => g.on) ? t("camera.off.no_yes") : t("camera.off.school", { names: data.office.join(", ") })}</p>
        </Notice>
      )}
      {data?.models_ready && ready.length > 0 && <CountNow groups={ready} changed={changed} running={setCounts} />}
      {data && <Classes data={data} changed={changed} />}
      <TryIt disabled={counts || data?.models_ready === false} />
      {data?.may_switch && <Log key={turn} />}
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
          { title: t("camera.who"), cell: (g) => (g.at ? `${g.who}, ${date(g.at, { dateStyle: "medium", timeStyle: "short" })}` : "—") },
          ...(data.may_switch
            ? [{ title: t("camera.do"), cell: (g: Group) => <Button small kind={g.on ? "danger" : "secondary"} disabled={!g.on && !data.uavatar_on} aria-label={t(g.on ? "camera.switch.off_for" : "camera.switch.on_for", { class: g.name })} onClick={() => setOpen(g)}>{t(g.on ? "camera.switch.off" : "camera.switch.on")}</Button> }]
            : []),
        ]}
      />
      <Dialog open={!!open} title={open ? t(open.on ? "camera.switch.off_for" : "camera.switch.on_for", { class: open.name }) : ""} onClose={() => setOpen(undefined)}>
        {open && <Switch key={open.id} group={open} done={() => (setOpen(undefined), changed())} cancel={() => setOpen(undefined)} />}
      </Dialog>
    </Card>
  );
}

function Switch({ group, done, cancel }: { group: Group; done: () => void; cancel: () => void }) {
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
      {!group.on && group.without_yes > 0 && <Notice kind="warning">{t("camera.without_yes", { n: group.without_yes })}</Notice>}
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
  what: "on" | "off" | "started" | "stopped";
  class_name: string;
  why: string;
}
/** Who, when and why: from the log of the school, which only grows. */
function Log() {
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
              { title: t("camera.log.when"), cell: (l) => date(l.at, { dateStyle: "medium", timeStyle: "short" }) },
              { title: t("camera.class"), cell: (l) => l.class_name },
              { title: t("camera.log.what"), cell: (l) => t(`camera.log.${l.what}`) },
              { title: t("camera.log.who"), cell: (l) => l.who },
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
      <PageHead title={t("camera.sheet.title")} text={t("camera.sheet.about")}>
        <Button onClick={() => window.print()}>{t("camera.sheet.print")}</Button>
      </PageHead>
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
                {t(`camera.model.${m.name}`)} <Formula>{m.file}, {m.megabytes} MB, {m.licence}</Formula>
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
