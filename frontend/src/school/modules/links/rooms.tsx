import { useEffect, useState } from "react";
import { call, useCall } from "../../kit/api";
import { go } from "../../kit/router";
import { Btn, Chips, Find, Line, Lines, None, Note, Page, Part, Quiet, Say, Sheet, Views } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import { useDo } from "./bits";
import { Practice } from "./programs";

/** Google Classroom and Microsoft Teams for a teacher, and the page on which he chooses what an activity in Moodle opens. */
interface Course { id: string | null; course: string; name: string; class_id: string | null }
interface Given { course_id: string; what: "quiz" | "lesson"; thing_id: string; title: string; link: string }
interface Way { provider: "google" | "microsoft"; on: boolean; practice: boolean; allowed: boolean; linked: Course[]; given: Given[] }
interface Rooms { ways: Way[]; classes: { id: string; name: string }[] }
interface Compared { id: string; same: number; only_there: string[]; only_here: string[] }
const NAME = { google: "Google Classroom", microsoft: "Microsoft Teams" };

/** What he may put somewhere: his quizzes that can still be answered, and the approved lessons. */
interface Thing { what: "quiz" | "lesson"; id: string; title: string; sub: string; class_id?: string }
function useThings() {
  const quizzes = useCall<{ id: string; title: string; class_id: string; class_name: string; subject: string; state: string }[]>("/learning/quizzes"), lessons = useCall<{ id: string; title: string; topic: string; state: string }[]>("/lessons");
  const ready = (quizzes.data || quizzes.error) && (lessons.data || lessons.error);
  const all: Thing[] = [...(quizzes.data ?? []).filter((q) => q.state === "open" || q.state === "ready").map((q) => ({ what: "quiz" as const, id: q.id, title: q.title, sub: `${q.class_name}, ${q.subject}`, class_id: q.class_id })), ...(lessons.data ?? []).filter((l) => l.state === "approved").map((l) => ({ what: "lesson" as const, id: l.id, title: l.title, sub: l.topic }))];
  return ready ? all : undefined;
}

function Choose({ only, pick, busy }: { only?: string; pick: (t: Thing) => void; busy: boolean }) {
  const { t } = useTexts(), all = useThings(), [kind, setKind] = useState<Thing["what"]>("quiz"), [find, setFind] = useState("");
  if (!all) return <Busy />;
  const rows = all.filter((x) => x.what === kind && (!only || !x.class_id || x.class_id === only) && x.title.toLowerCase().includes(find.trim().toLowerCase()));
  return (
    <>
      <Chips label={t("links.choose.kind")} value={kind} set={setKind} options={[{ value: "quiz", label: t("links.choose.quiz"), icon: "quiz" }, { value: "lesson", label: t("links.choose.lesson"), icon: "book" }]} />
      <Find label={t("links.choose.find")} value={find} set={setFind} />
      {rows.length ? <><Lines label={t(`links.choose.${kind}`)}>{rows.slice(0, 7).map((x) => <Line key={x.id} icon={x.what === "quiz" ? "quiz" : "book"} name={x.title} sub={x.sub || undefined} onClick={busy ? undefined : () => pick(x)} />)}</Lines>{rows.length > 7 && <Quiet>{t("links.choose.more", { n: rows.length - 7 })}</Quiet>}</> : <Quiet>{t("links.choose.none")}</Quiet>}
    </>
  );
}

export function RoomsPage() {
  const { t } = useTexts(), { data, error, again } = useCall<Rooms>("/links/rooms"), [at, setAt] = useState<Way["provider"]>(), no = new URLSearchParams(window.location.hash.split("?")[1]).get("no");
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const on = data.ways.filter((w) => w.on), way = on.find((w) => w.provider === at) ?? on.find((w) => w.allowed) ?? on[0];
  return (
    <Page title={t("links.rooms.title")}>
      {no && <Note kind="bad" title={t(`links.rooms.no.${no === "said_no" ? "said_no" : "no_permit"}`)} />}
      {!way && <None icon="users" title={t("links.rooms.off")}>{t("links.rooms.off_why")}</None>}
      {on.length > 1 && <Views label={t("links.rooms.title")} value={way!.provider} set={setAt} options={on.map((w) => ({ value: w.provider, label: NAME[w.provider] }))} />}
      {way && <OneWay key={way.provider} w={way} classes={data.classes} again={() => (setAt(way.provider), again())} />}
    </Page>
  );
}

function OneWay({ w, classes, again }: { w: Way; classes: Rooms["classes"]; again: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), p = w.provider, courses = useCall<Course[]>(w.allowed ? `/links/rooms/${p}/courses` : ""), [join, setJoin] = useState<Course>(), [give, setGive] = useState<Course>();
  const permit = () => run(async () => void (window.location.href = (await call<{ go: string }>("POST", `/links/rooms/${p}/permit`)).go));
  const over = courses.error?.problem.code === "no_permit";
  const nameOf = (id: string | null) => classes.find((k) => k.id === id)?.name ?? "";
  return (
    <>
      {w.practice && <Practice />}
      <Wrong error={no} />
      {(!w.allowed || over) && <None icon="users" title={t(over ? "links.rooms.over" : "links.rooms.ask", { name: NAME[p] })} act={<Btn kind="primary" busy={busy} onClick={permit}>{t("links.rooms.allow", { name: NAME[p] })}</Btn>}>{t("links.rooms.ask_why")}</None>}
      {w.allowed && !over && (
        <>
          {courses.error && <Wrong error={courses.error} again={courses.again} />}
          {!courses.data && !courses.error && <Busy />}
          {courses.data && (
            <Part title={t("links.rooms.courses")} right={<Btn small kind="ghost" busy={busy} onClick={() => run(() => call("DELETE", `/links/rooms/${p}/permit`), t("links.rooms.stopped")).then(again)}>{t("links.rooms.stop")}</Btn>}>
              {courses.data.length ? <Lines>{courses.data.map((c) => <Line key={c.course} icon="users" name={c.name} sub={c.class_id ? t("links.rooms.is_class", { name: nameOf(c.class_id) }) : undefined}
                right={c.id ? <span className="sf-row lk-acts"><Btn small label={`${t("links.rooms.change")}: ${c.name}`} onClick={() => setJoin(c)}>{t("links.rooms.change")}</Btn><Btn small kind="soft" icon="plus" label={`${t("links.rooms.give")}: ${c.name}`} onClick={() => setGive(c)}>{t("links.rooms.give")}</Btn></span> : <Btn small kind="soft" label={`${t("links.rooms.join")}: ${c.name}`} onClick={() => setJoin(c)}>{t("links.rooms.join")}</Btn>} />)}</Lines> : <Quiet>{t("links.rooms.no_courses")}</Quiet>}
            </Part>
          )}
          {w.given.length > 0 && <Part title={t("links.rooms.given")} grow><Lines>{w.given.slice(0, 8).map((g) => <Line key={g.course_id + g.thing_id} icon={g.what === "quiz" ? "quiz" : "book"} name={g.title} sub={w.linked.find((c) => c.id === g.course_id)?.name} right={<Say>{t("links.rooms.there")}</Say>} />)}</Lines></Part>}
          {join && <Join p={p} c={join} classes={classes} onClose={() => (setJoin(undefined), courses.again(), again())} />}
          {give && <Give c={give} onClose={() => (setGive(undefined), again())} />}
        </>
      )}
    </>
  );
}

function Join({ p, c, classes, onClose }: { p: Way["provider"]; c: Course; classes: Rooms["classes"]; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [id, setId] = useState(c.class_id ?? ""), [seen, setSeen] = useState<Compared>();
  const names = (title: string, rows: string[]) => rows.length > 0 && <Note kind="warn" title={title}>{rows.join(", ")}</Note>;
  return (
    <Sheet title={c.name} sub={t("links.rooms.which")} onClose={onClose} busy={busy} foot={seen ? <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn> : <><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!id} onClick={() => run(async () => setSeen(await call<Compared>("PUT", `/links/rooms/${p}/courses`, { course: c.course, class_id: id })))}>{t("links.rooms.compare")}</Btn></>}>
      <Wrong error={no} />
      {seen ? (
        <>
          <Note kind="good" title={t("links.rooms.same", { n: seen.same })}>{t("links.rooms.nothing_changed")}</Note>
          {names(t("links.rooms.only_there", { n: seen.only_there.length }), seen.only_there)}
          {names(t("links.rooms.only_here", { n: seen.only_here.length }), seen.only_here)}
        </>
      ) : <Select label={t("links.rooms.own_class")} value={id} onChange={(e) => setId(e.target.value)} options={[{ value: "", label: t("links.rooms.pick_class") }, ...classes.map((k) => ({ value: k.id, label: k.name }))]} />}
    </Sheet>
  );
}

function Give({ c, onClose }: { c: Course; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [due, setDue] = useState(""), [done, setDone] = useState<Given>();
  const pick = (x: Thing) => run(async () => setDone(await call<Given>("POST", "/links/rooms/give", { course_id: c.id, what: x.what, id: x.id, due: due || null })));
  return (
    <Sheet title={t("links.rooms.give")} sub={c.name} onClose={onClose} busy={busy} foot={<Btn kind={done ? "primary" : "line"} onClick={onClose}>{t(done ? "kit.close" : "kit.cancel")}</Btn>}>
      <Wrong error={no} />
      {done ? <Note kind="good" title={t("links.rooms.put", { title: done.title })}>{t(done.what === "quiz" ? "links.rooms.put_marks" : "links.rooms.put_lesson")}</Note> : <><TextInput label={t("links.rooms.due")} type="date" value={due} onChange={(e) => setDue(e.target.value)} optional hint={t("links.rooms.due_hint")} /><Choose only={c.class_id ?? undefined} pick={pick} busy={busy} /></>}
    </Sheet>
  );
}

/** A teacher adds an activity in Moodle and chooses here what it opens. Then the browser carries the choice back. */
export function ChooseFor({ token }: { token: string }) {
  const { t } = useTexts(), { busy, no, run } = useDo();
  const pick = (x: Thing) => run(async () => void (window.location.href = (await call<{ go: string }>("POST", "/links/lti/choose", { token, what: x.what, id: x.id })).go));
  return (
    <Page title={t("links.choose.title")} sub={t("links.choose.sub")}>
      <Wrong error={no} />
      <Choose pick={pick} busy={busy} />
    </Page>
  );
}

/** The address that stands in a course: to the page of this person for that quiz or lesson. */
export function Opens({ what, id, teacher }: { what: string; id: string; teacher: boolean }) {
  useEffect(() => {
    const to = what === "quiz" ? (teacher ? `/learning/quiz/${id}` : `/st/quizzes/${id}`) : what === "lesson" ? (teacher ? `/lessons/${id}` : `/st/things/${id}`) : "/";
    window.history.replaceState(null, "", "#/");
    go(to);
  }, [what, id, teacher]);
  return <Busy />;
}
