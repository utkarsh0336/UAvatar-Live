import { useState } from "react";
import { Ask, Badge, Bars, Btn, Cards, Chips, Columns, Count, Dot, Face, Faces, Find, Fold, Ic, Line, Lines, Link, Many, Mark, Need, None, Note, Num, OneFold, OnOff, Page, Part, Quiet, Say, Sheet, Stage, Steps, SUBJECTS, Switch, Tag, Tall, Tile, Views } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { tell } from "../../kit/ui";

/** Only in practice mode, for the builders: every part of the simple look (kit/simple.tsx) at work, in the language of the page. Nothing here is sent anywhere. */
const NAMES = ["Rasha Darwish", "Avi Cohen", "Maya Levi", "Omar Khalil", "Lea Rosenthal", "Dana Peretz"]; // invented
type Day = "sun" | "mon" | "tue";

export function Simple() {
  const { t } = useTexts();
  const [open, setOpen] = useState<"sheet" | "ask">();
  const [day, setDay] = useState<Day>("sun");
  const [days, setDays] = useState<Day[]>(["sun"]);
  const [on, setOn] = useState(true);
  const [find, setFind] = useState("");
  const say = (name: string) => () => tell(t("languages.parts.pressed", { name }));
  const options = (["sun", "mon", "tue"] as const).map((value) => ({ value, label: t(`languages.simple.${value}`) }));
  return (
    <Page title={t("languages.simple.title")} sub={t("languages.simple.about")} back="/languages/parts" act={<Btn kind="primary" icon="plus" onClick={() => setOpen("sheet")}>{t("languages.simple.open")}</Btn>}>
      <Cards n={3} phone={3}>
        <Num value={8} text={t("languages.simple.classes")} icon="users" onClick={say("Num")} />
        <Num value={32} text={t("languages.simple.lessons")} icon="live" onClick={say("Num")} />
        <Num value={12} text={t("languages.simple.teachers")} icon="teacher" onClick={say("Num")} />
      </Cards>
      <Part title="Need, Note, None" right={<Link icon="sync" onClick={say("Link")}>Link</Link>}>
        <Cards n={2} gap={12}>
          <Need icon="power" kind="bad" text={t("languages.simple.room")} act={t("languages.simple.help")} onClick={say("Need")} />
          <Need icon="file" kind="warn" text={t("languages.simple.waits")} act={t("languages.simple.look")} onClick={say("Need")} />
        </Cards>
        <Note kind="info" title={t("languages.simple.note")}>{t("languages.simple.note_text")}</Note>
        <None icon="ok" title={t("languages.simple.none")} />
      </Part>
      <Part title="Stage, Tile, Tall">
        <Cards n={3}>
          <Tile none onClick={say("Tile")}><Stage pose="points" lines={["x + 3 = 8", { gold: "x = 5" }]} live={t("languages.simple.live")} size={1.5} /></Tile>
          <Tile onClick={say("Tile")} on><Stage pose="writes" lines={["2x = 10"]} size={1.5} /></Tile>
          <Tall top={<Face name={NAMES[0]} size={64} />} name={<span dir="auto">{NAMES[0]}</span>} sub={<span><Dot subject="Science" /> <span dir="auto">Science</span></span>} foot={<Say>{t("languages.simple.ready")}</Say>} onClick={say("Tall")} />
        </Cards>
      </Part>
      <Part title="Lines, Fold, OnOff">
        <Lines label={t("languages.simple.teachers")}>
          {NAMES.slice(0, 2).map((n) => <Line key={n} lead={<Face name={n} />} name={<span dir="auto">{n}</span>} sub={t("languages.simple.classes")} right={<Tag kind="good" icon="ok">{t("languages.simple.ready")}</Tag>} onClick={say(n)} />)}
          <Line icon="sync" name="Line" right={<Count n={3} />} />
        </Lines>
        <OneFold>
          <Fold icon="file" label={t("languages.simple.note")} value="maya@example.org"><Quiet>{t("languages.simple.note_text")}</Quiet></Fold>
          <Fold icon="lock" label={t("languages.simple.lesson")} value={t("languages.simple.ready")}><Quiet>{t("languages.simple.note_text")}</Quiet></Fold>
        </OneFold>
        <OnOff icon="cam" name={t("languages.simple.switch")} on={on} set={setOn} />
        <Switch label={t("languages.simple.switch")} on={on} set={setOn} />
      </Part>
      <Part title="Chips, Many, Views, Find, Steps">
        <Chips label={t("languages.simple.day")} value={day} options={options} set={setDay} />
        <Many label={t("languages.simple.day")} value={days} options={options} set={setDays} />
        <Views label={t("languages.simple.day")} value={day} options={options} set={setDay} />
        <Find label={t("languages.simple.find")} value={find} set={setFind} />
        <Steps label={t("languages.simple.lesson")} steps={options.map((o) => o.label)} at={1} />
      </Part>
      <Part title="Bars, Columns">
        <Cards n={2}>
          <Tile onClick={say("Bars")}><Bars label={t("languages.simple.lessons")} rows={options.map((o, i) => ({ name: o.label, value: 40 + i * 20, text: `${40 + i * 20}%` }))} /></Tile>
          <Tile onClick={say("Columns")}><Columns label={t("languages.simple.lessons")} rows={options.map((o, i) => ({ name: o.label, value: 3 + i, text: String(3 + i) }))} /></Tile>
        </Cards>
      </Part>
      <Part title="Mark, Ic, Badge, Face, Faces, Dot, Say, Tag, Btn">
        <div className="sf-row sf-row--wrap"><Mark /><Ic name="ok" /><Badge icon="users" /><Face name={NAMES[2]} /><Faces names={NAMES} />{Object.keys(SUBJECTS).filter((s) => !/^Math(s)?$/.test(s)).map((s) => <Dot key={s} subject={s} />)}</div>
        <div className="sf-row sf-row--wrap">{(["good", "warn", "bad", "info", "wait"] as const).map((k) => <Say key={k} kind={k}>{k}</Say>)}</div>
        <div className="sf-row sf-row--wrap">{(["good", "warn", "bad", "info", "acc", "live", "dark"] as const).map((k) => <Tag key={k} kind={k}>{k}</Tag>)}</div>
        <div className="sf-row sf-row--wrap">{(["primary", "soft", "line", "ghost", "warn", "danger"] as const).map((k) => <Btn key={k} kind={k} onClick={k === "danger" ? () => setOpen("ask") : say(k)}>{k}</Btn>)}</div>
      </Part>
      <Sheet open={open === "sheet"} title={t("languages.simple.lesson")} sub={t("languages.simple.note_text")} onClose={() => setOpen(undefined)} foot={<Btn kind="primary" onClick={() => setOpen(undefined)}>{t("languages.simple.ready")}</Btn>}>
        <Stage pose="explains" lines={["x + 3 = 8"]} />
      </Sheet>
      <Ask open={open === "ask"} title={t("languages.simple.ask")} yes={t("languages.simple.ready")} onYes={() => setOpen(undefined)} onClose={() => setOpen(undefined)}>{t("languages.simple.note_text")}</Ask>
    </Page>
  );
}
