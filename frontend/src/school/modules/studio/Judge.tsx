import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Cards, Chips, None, Note, Page, Quiet, Say, Tag } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { useFile, type Detail, type Made } from "./api";
import { Clip } from "./Clip";
import { useDo } from "./simple-parts";

interface Row extends Made {
  item: string;
  kind: "pictures" | "poses" | "movements" | "expressions";
  group: string;
  word: "" | "good" | "again";
  wrong: string;
  doubt: boolean;
  mine: boolean;
}
interface Judged {
  rows: Row[];
  missing: number;
  marked: number;
  can_start: boolean;
  trainer: boolean;
}
const SHOWN = 4; // so many stand side by side; a laptop plays them at once

/** Everything that was made, side by side: good, or again with what is wrong. What is marked is made in one run. */
export function Judge({ a, set, onClose }: { a: Detail; set: (a: Detail) => void; onClose: () => void }) {
  const { t } = useTexts(), { data, error, again } = useCall<Judged>(`/studio/avatars/${a.id}/judge`), [fresh, setFresh] = useState<Judged>(), { wrong, busy, run } = useDo(), [kind, setKind] = useState<string>(), [from, setFrom] = useState(0), [what, setWhat] = useState<string>();
  const now = fresh ?? data;
  if (!now) return error ? <Page title={t("studio.judge.title")}><Wrong error={error} again={again} /></Page> : <Busy />;
  const names = new Map<string, string>(), all = now.rows;
  const first: Record<string, string> = {}, count: Record<string, number> = {};
  for (const r of all) { // module 1's names are English: a movement is called by its group and its number in it
    first[r.group] ??= r.id;
    const n = (count[r.kind + r.group] = (count[r.kind + r.group] ?? 0) + 1), key = r.kind === "pictures" ? `studio.place.${r.id}` : r.kind === "poses" ? `studio.pose.${r.id}` : r.kind === "expressions" ? `studio.face.${r.id}` : `studio.clip.${first[r.group]}`;
    names.set(r.item, t(key) === key ? r.name : r.kind === "movements" ? t("studio.judge.nth", { name: t(key), n }) : t(key));
  }
  const kinds = [...new Set(all.map((r) => r.kind))], at = kind ?? kinds[0], rows = all.filter((r) => r.kind === at), shown = rows.slice(from, from + SHOWN), open = all.filter((r) => !r.word).length;
  const say = (r: Row, word: Row["word"], wrong_ = "") => void run(async () => setFresh(await call<Judged>("POST", `/studio/avatars/${a.id}/judge`, { item: r.item, word, wrong: wrong_ }))).then((ok) => ok && setWhat(undefined));
  const why = (said: string) => { const known = WHAT.find(([, s]) => s === said); return known ? t(`studio.judge.wrong.${known[0]}`) : said === "you asked for it" ? "" : said; };
  const start = () => void run(async () => set(await call<Detail>("POST", `/studio/avatars/${a.id}/judge/start`))).then((ok) => ok && onClose());
  return (
    <Page title={t("studio.judge.title")} sub={t("studio.judge.open", { n: open })} act={<Btn icon="prev" onClick={onClose}>{t("kit.back")}</Btn>}>
      {all.some((r) => r.practice) && <Note kind="info" title={t("studio.stand_ins")} />}
      {kinds.length > 1 && <Chips label={t("studio.judge.what")} value={at} set={(v) => (setKind(v), setFrom(0))} options={kinds.map((k) => ({ value: k, label: t(`studio.judge.${k}`) }))} />}
      {!now.trainer ? <None icon="clock" title={t("studio.away.why")} act={<Btn onClick={again}>{t("kit.again")}</Btn>} /> : !all.length ? <None icon="image" title={t("studio.judge.none")} /> : (
        <Cards n={SHOWN} phone={1} list label={t(`studio.judge.${at}`)}>
          {shown.map((r) => (
            <li key={r.item}>
              <div className="sf-card av-judge" data-word={r.word || undefined}>
                <Thing a={a} r={r} name={names.get(r.item)!} />
                <span className="sf-name">{names.get(r.item)}</span>
                {r.word === "again" ? <Say kind="warn" icon="undo">{t("studio.judge.marked")} <bdi>{why(r.wrong)}</bdi></Say> : r.word === "good" ? <Say>{t("studio.judge.good")}</Say> : r.doubt ? <Say kind="wait" icon="eye">{t("studio.judge.doubt")}</Say> : r.mine ? <Quiet>{t("studio.judge.mine")}</Quiet> : <Quiet>{t("studio.judge.not_yet")}</Quiet>}
                {what === r.item ? <Wrongs name={names.get(r.item)!} busy={busy} yes={(w) => say(r, "again", w)} no={() => setWhat(undefined)} /> : (
                  <div className="av-row">
                    <Btn kind={r.word === "good" ? "primary" : "soft"} small icon="check" disabled={busy} aria-pressed={r.word === "good"} aria-label={`${t("studio.judge.good")}: ${names.get(r.item)}`} onClick={() => say(r, r.word === "good" ? "" : "good")}>{t("studio.judge.good")}</Btn>
                    {!r.mine && <Btn small icon="undo" disabled={busy} aria-pressed={r.word === "again"} aria-label={`${t(r.word === "again" ? "studio.judge.take_back" : "studio.judge.again")}: ${names.get(r.item)}`} onClick={() => (r.word === "again" ? say(r, "") : setWhat(r.item))}>{t(r.word === "again" ? "studio.judge.take_back" : "studio.judge.again")}</Btn>}
                  </div>
                )}
              </div>
            </li>
          ))}
        </Cards>
      )}
      <Wrong error={wrong} />
      <div className="av-row av-row--wide">
        {rows.length > SHOWN && <><Btn icon="prev" disabled={!from} onClick={() => setFrom(from - SHOWN)}>{t("studio.judge.before")}</Btn><span role="status">{t("studio.judge.of", { from: from + 1, to: Math.min(from + SHOWN, rows.length), n: rows.length })}</span><Btn after="next" disabled={from + SHOWN >= rows.length} onClick={() => setFrom(from + SHOWN)}>{t("studio.judge.next")}</Btn></>}
        {now.marked > 0 && <Btn kind="primary" icon="undo" disabled={busy || !now.can_start} onClick={start}>{t("studio.judge.start", { n: now.marked })}</Btn>}
      </div>
    </Page>
  );
}

function Thing({ a, r, name }: { a: Detail; r: Row; name: string }) {
  const { t } = useTexts(), clip = r.kind === "movements" || r.kind === "expressions", url = useFile(a.id, clip ? "" : r.file);
  return <div className="av-face">{clip ? <Clip avatar={a.id} item={r} label={name} /> : url ? <img src={url} alt={name} /> : null}<Tag kind="dark" icon="sparkle">{t("kit.ai_teacher")}</Tag></div>;
}

/** What module 1 gets: its checks and its steps read English. The page shows each in the person's language. */
const WRONG = { hand: "a hand or a finger is wrong", face: "the face changes into another person", jump: "the movement jumps or trembles", edge: "an arm or the head leaves the frame" } as const;
const WHAT = Object.entries(WRONG) as [keyof typeof WRONG, string][];
/** What is wrong, with one press or in own words: module 1 makes it again with that. */
function Wrongs({ name, busy, yes, no }: { name: string; busy: boolean; yes: (wrong: string) => void; no: () => void }) {
  const { t } = useTexts(), [own, setOwn] = useState("");
  return (
    <div className="av-wrongs" role="group" aria-label={`${t("studio.judge.wrong")} ${name}`}>
      <Quiet>{t("studio.judge.wrong")}</Quiet>
      <div className="av-row">{WHAT.map(([w, said]) => <Btn key={w} small disabled={busy} onClick={() => yes(said)}>{t(`studio.judge.wrong.${w}`)}</Btn>)}</div>
      <TextInput label={t("studio.judge.wrong.own")} maxLength={200} value={own} onChange={(e) => setOwn(e.target.value)} optional />
      <div className="av-row"><Btn small kind="soft" disabled={busy || !own.trim()} onClick={() => yes(own)}>{t("studio.judge.again")}</Btn><Btn small kind="ghost" onClick={no}>{t("kit.cancel")}</Btn></div>
    </div>
  );
}
