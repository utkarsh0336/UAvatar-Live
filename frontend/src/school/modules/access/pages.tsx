import { useState } from "react";
import { useCall } from "../../kit/api";
import type { Me, Page, Role } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Card, Empty, Icon, Notice, PageHead, Pill, Select, Table, Wrong } from "../../kit/ui";
import { Captions } from "./offers";
import { Panel, percent } from "./Panel";
import { same, STANDARD, useAccess, type Settings } from "./store";
import "./access.css";

/** Module 8: accessibility (PDF A1). The button in the header opens the same choices; this page adds a preview, and for teachers the help in their classes. */

const everyone: Role[] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];

/** "10 minutes" for a quiz of 600 seconds, in the language of the page. */
function useMinutes() {
  const { language } = useTexts();
  return (minutes: number) => new Intl.NumberFormat(language, { style: "unit", unit: "minute", unitDisplay: "long", maximumFractionDigits: 1 }).format(minutes);
}

function Preview() {
  const { t } = useTexts();
  const { settings: s } = useAccess();
  const minutes = useMinutes();
  return (
    <>
      <Card title={t("access.preview.title")}>
        <p className="ac-note ks-more">{t("access.preview.about")}</p>
        <figure className="ac-stage" data-place={s.captions.place}>
          <span className="ac-stage__tag"><Icon name="sparkle" size={16} />{t("access.preview.ai")}</span>
          <figcaption className="ac-stage__caption">
            <Captions text={t("access.preview.sentence")} who={t("access.preview.name")} />
            {!s.captions.on && <span className="ac-stage__off">{t("access.preview.off")}</span>}
          </figcaption>
        </figure>
      </Card>
      <Card title={t("access.part.time")}>
        <p>{s.more_time === null ? t("access.preview.no_limit", { quiz: minutes(10) }) : t("access.preview.time", { quiz: minutes(10), mine: minutes(10 * s.more_time) })}</p>
        <p className="ac-note">{t("access.preview.time_where")}</p>
      </Card>
    </>
  );
}

function Mine({ me }: { me: Me }) {
  const { t } = useTexts();
  return (
    <>
      <PageHead title={t("access.title")} text={t("access.about")} />
      <div className="ac-page">
        <Card>
          <Panel page student={me.roles.includes("student")} />
        </Card>
        <div className="ac-side">
          <Preview />
          {me.roles.includes("teacher") && (
            <a className="ks-card ks-card--link" href={link("/access/students")}>
              <Icon name="user" size={26} />
              <b>{t("access.students.title")}</b>
              <span className="ac-note">{t("access.students.short")}</span>
            </a>
          )}
        </div>
      </div>
    </>
  );
}

interface Group {
  id: string;
  name: string;
  students: number;
  practice: boolean;
}
interface Student {
  id: string;
  name: string;
  settings: Settings;
  saved: boolean;
}

/** What a teacher needs in class, in words, never only as a colour. */
function useSaid() {
  const { t, language } = useTexts();
  const minutes = useMinutes();
  return {
    captions: (s: Settings) => (!s.captions.on ? t("access.said.captions_off")
      : [s.captions.size !== 1 && percent(s.captions.size, language), s.captions.colour !== "light" && t(`access.colour.${s.captions.colour}`), s.captions.place !== "bottom" && t(`access.place.${s.captions.place}`),
         s.captions.read && t("access.said.read")].filter(Boolean).join(" · ") || t("access.said.standard")),
    time: (s: Settings) => (s.more_time === null ? t("access.time.none") : s.more_time === 1 ? t("access.said.standard") : t("access.said.time", { quiz: minutes(10), mine: minutes(10 * s.more_time) })),
  };
}

function Students() {
  const { t, language } = useTexts();
  const said = useSaid();
  const { data: groups, error, again } = useCall<Group[]>("/access/classes");
  const [chosen, setChosen] = useState("");
  const group = chosen || groups?.[0]?.id || "";
  const { data: rows, error: wrong, again: tryAgain } = useCall<Student[]>(group ? `/access/classes/${group}` : "");
  const yes = (on: boolean) => (on ? <Pill kind="good">{t("access.said.on")}</Pill> : <span className="ac-muted">{t("access.said.standard")}</span>);
  return (
    <>
      <PageHead title={t("access.students.title")} text={t("access.students.about")} />
      {groups?.some((g) => g.practice) && <Notice title={t("access.students.practice")} />}
      <Notice kind="info" title={t("access.students.private")} />
      <Wrong error={error} again={again} />
      {!groups && !error && <Busy />}
      {groups && !groups.length && <Empty title={t("access.students.no_class")} />}
      {groups && groups.length > 0 && (
        <Card>
          <div className="ac-pick">
            <Select label={t("access.students.class")} value={group} onChange={(e) => setChosen(e.target.value)} options={groups.map((g) => ({ value: g.id, label: t("access.students.class_option", { name: g.name, n: g.students }) }))} />
          </div>
          <Wrong error={wrong} again={tryAgain} />
          {group && !rows && !wrong && <Busy />}
          {rows && (
            <>
              <p className="ac-note" role="status">{t("access.students.count", { n: rows.filter((r) => !same(r.settings, STANDARD)).length })}</p>
              <Table title={t("access.students.title")} rows={rows} rowKey={(r) => r.id} columns={[
                { title: t("access.students.name"), cell: (r) => <b dir="auto">{r.name}</b> },
                { title: t("access.part.captions"), cell: (r) => said.captions(r.settings) },
                { title: t("access.text_size"), cell: (r) => (r.settings.text_size === 1 ? <span className="ac-muted">{t("access.said.standard")}</span> : percent(r.settings.text_size, language)) },
                { title: t("access.said.contrast"), cell: (r) => yes(r.settings.contrast) },
                { title: t("access.part.time"), cell: (r) => (r.settings.more_time === 1 ? <span className="ac-muted">{said.time(r.settings)}</span> : <Pill>{said.time(r.settings)}</Pill>) },
                { title: t("access.speech.legend"), cell: (r) => (r.settings.speech === 1 ? <span className="ac-muted">{t("access.said.standard")}</span> : t(`access.speech.${String(r.settings.speech).replace(".", "_")}`)) },
                { title: t("access.part.simple"), cell: (r) => yes(r.settings.simple) },
              ]} />
            </>
          )}
        </Card>
      )}
      <p><a className="uav-btn uav-btn--secondary" href={link("/access")}>{t("access.students.own")}</a></p>
    </>
  );
}

export const pages: Page[] = [
  { path: "/access", title: "access.title", roles: everyone, menu: { order: 80, icon: "captions" }, view: Mine },
  { path: "/access/students", title: "access.students.title", roles: ["teacher"], view: Students },
];
