import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Cards, Link, Need, None, Num, Page, Part, Stage, Tile, type IcName, type Kind } from "../../kit/simple";
import { figure, useStart, type TodayLesson } from "../../kit/start";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong, tell } from "../../kit/ui";
import { LessonSheet, type Shown } from "./Lesson";
import { useDo, useRoomName, type Locked, type Room } from "./office";

type Hour = TodayLesson & { title?: string | null; live?: boolean };
/** What can wait for the office (school/modules/home/api.py, _waiting): its sign and the word on its button. */
const WAITS: Record<string, { icon: IcName; kind: Kind; act: string }> = {
  help_new: { icon: "info", kind: "acc", act: "sm.act.look" },
  look_asked: { icon: "eye", kind: "warn", act: "sm.act.answer" },
  licence_ends: { icon: "card", kind: "warn", act: "sm.act.look" },
  licence_over: { icon: "card", kind: "bad", act: "sm.act.look" },
  documents: { icon: "file", kind: "warn", act: "sm.act.look" },
  rooms_off: { icon: "power", kind: "bad", act: "sm.act.help" },
  asked: { icon: "users", kind: "warn", act: "sm.act.answer" },
  without_class: { icon: "users", kind: "warn", act: "sm.act.choose" },
  without_charge: { icon: "teacher", kind: "warn", act: "sm.act.choose" },
};

/** Canvas "Sm": three numbers, what needs the office, and what runs now. */
export function Dash() {
  const { t, date } = useTexts();
  const { data, error, again } = useStart();
  const [open, setOpen] = useState<Shown>();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const today = data.lessons as Hour[], around = (data as { around?: Hour[] }).around ?? [], live = around.filter((l) => l.live);
  const now = [...live, ...today.filter((l) => l.now === "now" && !live.some((x) => x.class_name === l.class_name))];
  const lessons = now.length ? now : today.some((l) => l.now === "later") ? today.filter((l) => l.now === "later") : around;
  const rooms = data.numbers.find((n) => n.key === "devices_seen");
  const day = lessons[0]?.day === data.today ? "" : lessons[0] && date(`${lessons[0].day}T12:00:00`, { weekday: "long" });
  return (
    <Page title={t("sm.dash")} sub={date(`${data.today}T12:00:00`, { weekday: "long", day: "numeric", month: "long" })}>
      <Cards n={3} phone={3}>
        <Num value={figure(data, "classes")} text={t("sm.n.classes")} icon="users" href="/sm/students" />
        <Num value={figure(data, "today_lessons")} text={t("sm.n.today")} icon="live" href="/sm/plan" />
        <Num value={figure(data, "teachers")} text={t("sm.n.teachers")} icon="teacher" href="/sm/teachers" />
      </Cards>
      <Part title={t("sm.needs")}><Waiting steps={data.steps.filter((s) => s.n)} again={again} /></Part>
      <Part title={now.length ? t(live.length ? "sm.running" : "sm.this_hour") : t("sm.next")} right={rooms && <Link icon="sync" href="/sm/audit">{t("sm.in_sync", { n: rooms.n, of: rooms.of ?? 0 })}</Link>}>
        {lessons.length ? (
          <Cards n={3}>
            {lessons.slice(0, 3).map((l, i) => {
              const subject = subjectName(t, l.subject), at = [day, l.at].filter(Boolean).join(" ");
              return (
                <Tile key={l.class_name + l.at} none className="sf-view"
                  onClick={() => setOpen({ ...l, state: l.live ? "live" : l.now })}>
                  <Stage alt="" pose={(["points", "explains", "listens"] as const)[i]} lines={l.live ? [subject] : [subject, { gold: at }]} live={l.live ? t("sm.live") : undefined} size={1.5} y={l.live ? 24 : undefined} />
                  <span className="sm-lesson"><b dir="auto">{l.class_name}</b><span><bdi>{l.title ?? subject}</bdi>{!l.title && <small><bdi>{l.teacher}</bdi></small>}</span></span>
                </Tile>
              );
            })}
          </Cards>
        ) : <None icon="calendar" title={t("sm.no_lessons")} />}
      </Part>
      {open && <LessonSheet lesson={open} onClose={() => setOpen(undefined)} changed={again} />}
    </Page>
  );
}

function Waiting({ steps, again }: { steps: { key: string; path: string; n: number | null }[]; again: () => void }) {
  const { t } = useTexts(), roomName = useRoomName(), { wrong, run } = useDo();
  const has = (key: string) => steps.some((s) => s.key === key);
  const rooms = useCall<Room[]>(has("rooms_off") ? "/masters/rooms" : ""), locked = useCall<Locked[]>(has("locked") ? "/people/locked" : "");
  const off = rooms.data?.filter((r) => !r.on && !r.blocked && r.last_seen) ?? [];
  const unlock = (p: Locked) => run(() => call("POST", `/people/accounts/${p.id}/unlock`)).then((ok) => ok && (tell(t("sm.unlocked", { name: p.name })), locked.again(), again()));
  if (!steps.length) return <None icon="ok" title={t("sm.needs_none")} />;
  const shown = steps.filter((s) => WAITS[s.key]).length + (locked.data?.slice(0, 4).length ?? 0);
  return (
    <>
      <Wrong error={wrong} />
      <Cards n={shown === 3 ? 3 : 2} gap={12}>
        {steps.filter((s) => WAITS[s.key]).map((s) => (
          <Need key={s.key} {...WAITS[s.key]} act={t(WAITS[s.key].act)} href={s.path} text={s.key === "rooms_off" && off.length === 1 ? t("sm.need.room", { name: roomName(off[0]) }) : t(`home.step.${s.key}`, { n: s.n ?? 0 })} />
        ))}
        {locked.data?.slice(0, 4).map((p) => <Need key={p.id} icon="lock" kind="off" text={t("sm.need.locked", { name: p.name })} act={t("sm.act.unlock")} onClick={() => unlock(p)} />)}
      </Cards>
    </>
  );
}
