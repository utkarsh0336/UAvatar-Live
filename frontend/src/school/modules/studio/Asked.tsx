import { useState } from "react";
import { Refused, call, useCall } from "../../kit/api";
import { Ask, Btn, Cards, Chips, None, Note, Page, Part, Quiet, Say, Sheet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Check, TextInput, Wrong } from "../../kit/ui";
import { AWAY, fileOf, forget, useAgain, useFile } from "./api";
import { Bar, Portrait, home, useDo, usePercent } from "./simple-parts";

interface Where {
  id: string;
  ready: boolean;
  code: string;
  inr: number | null;
  seconds: number | null;
  /** The same with only the movements that a class needs. */
  class_inr: number | null;
  class_seconds: number | null;
}
export interface Queued {
  id: string;
  school: string;
  avatar: string;
  person: string;
  place: string;
  asked_at: string;
  who: "ai" | "real";
  consent_at: string | null;
  rented: boolean;
  form: boolean;
  photos: { id: string; place: string; file: string }[];
  /** False: the Avatar Trainer does not run, so the pictures cannot be looked at now and nothing can be answered. */
  trainer: boolean;
  places: Where[];
}
interface Run {
  id: string;
  school: string;
  avatar: string;
  person: string;
  place: string;
  limit_inr: number;
  used_inr: number;
  state: string;
  percent: number;
  seconds_left: number | null;
  stopped: { code: string; done: number | null; of: number | null } | null;
  works: boolean;
  trainer: boolean;
  /** The Avatar Trainer has nothing of this avatar any more: the approval can only be ended. */
  gone: boolean;
}

const useAmounts = () => {
  const { t, language } = useTexts();
  const rupees = (n: number) => new Intl.NumberFormat(language, { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);
  const time = (s: number) => (s < 5400 ? t("studio.run.minutes", { n: Math.max(1, Math.round(s / 60)) }) : t("studio.run.hours", { n: Math.round(s / 3600) }));
  return { rupees, time };
};
/** A number of rupees as somebody types it. 0: none yet. */
const typed = (s: string) => Math.max(0, Math.floor(Number(s.replace(/[^\d.]/g, "")) || 0));

/** UMaster: who asks for a real training, and how far those are that were allowed. The yes needs a look at every picture and a limit that is typed here. */
export function Asked({ id }: { id?: string }) {
  const { t, date } = useTexts(), queue = useCall<Queued[]>("/studio/queue"), runs = useCall<Run[]>("/studio/runs"), [open, setOpen] = useState(id);
  const fresh = () => (queue.again(), runs.again()), one = queue.data?.find((q) => q.id === open);
  useAgain(runs.data?.some((r) => r.works), runs.again, 3000);
  useAgain(queue.data?.some((q) => !q.trainer) || runs.data?.some((r) => !r.trainer), fresh, AWAY);
  const wrong = queue.error ?? runs.error;
  if (wrong && !(queue.data && runs.data)) return <Page title={t("studio.run.title")} back={home("um")}><Wrong error={wrong} again={fresh} /></Page>;
  if (!queue.data || !runs.data) return <Busy />;
  return (
    <Page title={t("studio.run.title")} back={home("um")}>
      {!queue.data.length && !runs.data.length && <None icon="check" title={t("studio.run.none")}>{t("studio.run.none.text")}</None>}
      {queue.data.length > 0 && (
        <Part title={t("studio.run.waiting")}>
          <Cards n={queue.data.length > 2 ? 3 : 2} list label={t("studio.run.waiting")}>
            {queue.data.map((q) => (
              <li key={q.id}>
                <div className="sf-card av-wait">
                  <Portrait avatar={q.id} path={q.photos[0]?.file} from="queue" name={q.avatar} />
                  <div><span className="sf-name" dir="auto">{q.avatar}</span><Quiet>{t("studio.run.by", { person: q.person, school: q.school, at: date(q.asked_at) })}</Quiet></div>
                  <Btn kind="soft" icon="eye" aria-label={`${t("studio.run.look")}: ${q.avatar}`} onClick={() => setOpen(q.id)}>{t("studio.run.look")}</Btn>
                </div>
              </li>
            ))}
          </Cards>
        </Part>
      )}
      {runs.data.length > 0 && <Part title={t("studio.run.allowed")}><Cards n={runs.data.length > 1 ? 2 : 1} list label={t("studio.run.allowed")}>{runs.data.map((r) => <li key={r.id}><One r={r} again={runs.again} /></li>)}</Cards></Part>}
      {one && <Answer key={one.id} q={one} onClose={() => setOpen(undefined)} done={() => (forget(one.id), setOpen(undefined), fresh())} />}
    </Page>
  );
}

function One({ r, again }: { r: Run; again: () => void }) {
  const { t } = useTexts(), { rupees, time } = useAmounts(), percent = usePercent(), { wrong, busy, run } = useDo(), [more, setMore] = useState(""), [end, setEnd] = useState(false);
  const act = (what: string, body: object = {}) => void run(() => call("POST", `/studio/runs/${r.id}/${what}`, body)).then(again), up = r.used_inr >= r.limit_inr, maker = !r.works && r.state === "first_yes", judge = r.state === "second_yes";
  return (
    <div className="sf-card av-run">
      <div><span className="sf-name" dir="auto">{r.avatar}</span> <Quiet>{t("studio.run.who", { person: r.person, school: r.school })}</Quiet></div>
      {r.works ? <Bar wide percent={r.percent} label={t("studio.progress")} /> : null}
      <p className="av-run__n" role="status">
        {r.gone ? t("studio.run.gone") : !r.trainer ? t("studio.queue.away") : r.works ? [percent(r.percent), r.seconds_left !== null && t("studio.run.left", { time: time(r.seconds_left) })].filter(Boolean).join(", ")
          : maker ? t("studio.run.maker_voice") : judge ? t("studio.run.maker_looks") : r.stopped ? t(`studio.stopped.${r.stopped.code}`, { done: r.stopped.done ?? 0, of: r.stopped.of ?? 0 }) : t("studio.run.not_begun")}
      </p>
      {r.place === "practice" ? <Say kind="info">{t("studio.run.free")}</Say> : <Say kind={up ? "warn" : "info"} icon="speed">{t("studio.run.used", { used: rupees(r.used_inr), limit: rupees(r.limit_inr) })}</Say>}
      {!r.works && !r.gone && up && <TextInput label={t("studio.run.new_limit")} inputMode="numeric" autoComplete="off" value={more} onChange={(e) => setMore(e.target.value)} />}
      <Wrong error={wrong} />
      <div className="av-row av-row--start">
        {r.works ? <Btn icon="stop" disabled={busy} onClick={() => act("stop")}>{t("studio.run.stop")}</Btn>
          : !r.gone && !maker && !judge && <Btn kind="soft" icon="play" disabled={busy || !r.trainer || (up && typed(more) <= r.used_inr)} onClick={() => act("go-on", up ? { limit_inr: typed(more) } : {})}>{t("studio.go_on")}</Btn>}
        <Btn kind="ghost" disabled={busy} onClick={() => setEnd(true)}>{t("studio.run.end")}</Btn>
      </div>
      {end && <Ask title={t("studio.run.end.title", { name: r.avatar })} yes={t("studio.run.end.yes")} onYes={() => { setEnd(false); act("end"); }} onClose={() => setEnd(false)}>{t("studio.run.end.text")}</Ask>}
    </div>
  );
}

function Seen({ id, path, alt }: { id: string; path: string; alt: string }) {
  const url = useFile(id, path, "queue");
  return <figure className="av-seen">{url ? <img src={url} alt={alt} /> : <span aria-hidden="true" />}<figcaption>{alt}</figcaption></figure>;
}

/** One request. First the pictures and the form, then the place and the limit. A no deletes everything of the avatar. */
function Answer({ q, onClose, done }: { q: Queued; onClose: () => void; done: () => void }) {
  const { t, date } = useTexts(), { rupees, time } = useAmounts(), { wrong, setWrong, busy, run } = useDo();
  const [checked, setChecked] = useState(false), [limit, setLimit] = useState(""), [place, setPlace] = useState(q.places.length === 1 ? q.places[0].id : undefined), [no, setNo] = useState(false), [say, setSay] = useState(""), [moves, setMoves] = useState<"class" | "all">("class");
  const at = q.places.find((p) => p.id === place), inr = at && (moves === "class" ? at.class_inr : at.inr), seconds = at && (moves === "class" ? at.class_seconds : at.seconds);
  const answer = (yes: boolean) => run(() => call("POST", `/studio/queue/${q.id}`, { yes, checked, say, ...(yes ? { limit_inr: typed(limit), place, movements: moves } : {}) })).then((ok) => ok && done());
  const form = () => fileOf(q.id, "form", "queue").then((url) => window.open(url, "_blank", "noopener"), () => setWrong(new Refused(404, { say: "This file does not exist.", do: "", code: "no_file" })));
  return (
    <Sheet title={<bdi>{q.avatar}</bdi>} sub={t("studio.run.by", { person: q.person, school: q.school, at: date(q.asked_at) })} width={860} busy={busy} onClose={onClose}
      foot={<><Btn kind="warn" disabled={busy || !q.trainer} onClick={() => setNo(true)}>{t("studio.queue.no")}</Btn><span style={{ flex: "1 1 auto" }} /><Btn kind="primary" icon="play" disabled={busy || !checked || !typed(limit) || !at?.ready} onClick={() => void answer(true)}>{t(place === "practice" ? "studio.run.yes_free" : "studio.run.yes")}</Btn></>}>
      {!q.trainer ? <Note kind="warn" title={t("studio.queue.away")}>{t("studio.queue.away.text")}</Note> : (
        <>
          <div className="av-seen-all" role="group" aria-label={t("studio.pictures.yours", { n: q.photos.length })}>{q.photos.map((p, i) => <Seen key={p.id} id={q.id} path={p.file} alt={p.place ? t(`studio.place.${p.place}`) : t("studio.queue.picture", { n: i + 1 })} />)}</div>
          {q.who === "real" && <div className="av-row av-row--start">{q.form ? <Btn small icon="file" onClick={() => void form()}>{t("studio.queue.form")}</Btn> : <Say kind="bad">{t("studio.queue.no_form")}</Say>}<Quiet>{t(q.rented ? "studio.privacy.rented" : "studio.privacy.not_rented")}</Quiet></div>}
          <Check label={<><b>{t("studio.queue.checked")}</b> {t(q.who === "real" ? "studio.queue.checked.real" : "studio.queue.checked.ai")}</>} checked={checked} onChange={(e) => setChecked(e.currentTarget.checked)} />
          <Chips label={t("studio.train.place")} value={place} set={setPlace} options={q.places.map((p) => ({ value: p.id, label: t(p.id === "practice" ? "studio.run.practice" : `studio.place_gpu.${p.id}`) }))} />
          <div><p className="av-label">{t("studio.run.moves")}</p><Chips label={t("studio.run.moves")} value={moves} set={setMoves} options={(["class", "all"] as const).map((v) => ({ value: v, label: t(`studio.run.moves.${v}`) }))} /></div>
          {at && !at.ready && <Say kind="warn">{t(`problem.${at.code}`)}</Say>}
          {at?.ready && (at.id === "practice" ? <Quiet>{t("studio.run.practice.text")}</Quiet> : inr != null && seconds != null && <Quiet>{t("studio.run.about", { inr: rupees(inr), time: time(seconds) })}</Quiet>)}
          <TextInput label={t("studio.run.limit")} hint={t("studio.run.limit.hint")} inputMode="numeric" autoComplete="off" value={limit} onChange={(e) => setLimit(e.target.value)} />
        </>
      )}
      <Wrong error={wrong} />
      {no && (
        <Ask title={t("studio.queue.no.title", { name: q.avatar })} yes={t("studio.queue.no.yes")} onYes={() => { setNo(false); void answer(false); }} onClose={() => setNo(false)}>
          <p>{t(q.who === "real" ? "studio.queue.no.text_real" : "studio.queue.no.text")}</p>
          <TextInput label={t("studio.queue.say")} value={say} onChange={(e) => setSay(e.currentTarget.value)} maxLength={300} optional />
        </Ask>
      )}
    </Sheet>
  );
}
