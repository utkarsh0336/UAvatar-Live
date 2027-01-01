import { useState } from "react";
import { call } from "../../kit/api";
import { go, link } from "../../kit/router";
import { Btn, Chips, Fold, Ic, Lines, None, Note, Page, Quiet, Say, Tag } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { clipName, useAvatar, type Detail, type Made } from "./api";
import { Clip } from "./Clip";
import { Fresh } from "./Fresh";
import { Judge } from "./Judge";
import { Erase, Real, Subjects, nameOf, useTeaches } from "./Settings";
import { InClass } from "./Wishes";
import { Bar, Hear, Portrait, STEPS, books, home, useDo, usePercent, type Mod } from "./simple-parts";

interface Props {
  a: Detail;
  mod: Mod;
  set: (a: Detail) => void;
}
const own = (t: (key: string) => string, key: string, name: string) => (t(key) === key ? name : t(key));

/** One avatar on its way: every state of the studio is one question or one picture of how far it is. */
export function One({ id, mod }: { id: string; mod: Mod }) {
  const { t } = useTexts(), { data: a, error, load, set } = useAvatar(id);
  if (!a) return error ? (
    <Page title={t("studio.simple.title")} back={home(mod)}>{error.status === 404 ? <None icon="face" title={t("problem.no_avatar")}>{t("studio.not_yours")}</None> : <Wrong error={error} again={load} />}</Page>
  ) : <Busy />;
  if (!a.trainer) return <Away a={a} mod={mod} />;
  if (a.state === "draft") return <Fresh key={a.photos[0]?.id ?? "none"} mod={mod} draft={a} load={load} />;
  if (a.state === "first_yes" && !a.first_yes) return <Voices a={a} mod={mod} set={set} />;
  if (a.state === "second_yes") return <Look a={a} mod={mod} set={set} />;
  if (a.state === "ready") return <Ready a={a} mod={mod} set={set} />;
  return <Way a={a} mod={mod} set={set} />;
}

function Away({ a, mod }: Omit<Props, "set">) {
  const { t } = useTexts();
  return (
    <Page title={<bdi>{a.name}</bdi>} back={home(mod)}>
      <div className="av-two">
        <Portrait name={a.name} />
        <div className="sf-card"><None icon="clock" title={t("studio.away.why")}>{t("studio.simple.away_one")}</None></div>
      </div>
    </Page>
  );
}

/** Canvas "UmAvatarTrain": how far it is. The page may be closed, the work goes on. */
function Way({ a, mod, set }: Props) {
  const { t } = useTexts(), percent = usePercent(), { wrong, busy, run } = useDo(), [gone, setGone] = useState(false);
  const at = a.state === "checking" || !a.first_yes ? 0 : 2, runs = a.state === "checking" || a.state === "training", clip = a.clips.at(-1), real = a.request?.open && a.request.place !== "practice";
  const act = (what: "stop" | "go-on" | "train", body?: object) => void run(() => call<Detail>("POST", `/studio/avatars/${a.id}/${what}`, body).then(set)), some = a.state === "failed" && a.first_yes && a.stopped?.code === "failed";
  return (
    <Page title={t(runs ? "studio.simple.training" : "studio.simple.waits", { name: a.name })} back={home(mod)}>
      <div className="av-two">
        {clip ? <Moving a={a} item={clip} /> : <Portrait avatar={a.id} path={a.face} name={a.name} />}
        <div className="sf-card">
          <ol className="av-way" aria-label={t("studio.progress")}>
            {STEPS.map(([s], i) => (
              <li key={s} aria-current={i === at ? "step" : undefined}>
                <span className="av-dot" data-is={i < at ? "done" : i === at ? "now" : undefined}>{i < at && <Ic name="check" size={22} weight={3} />}</span>
                <span>{t(`studio.simple.step.${s}`)}</span>
                {i === at && <span className="av-way__n">{percent(a.percent)}</span>}
                {i === at && <Bar wide percent={a.percent} label={t(`studio.simple.step.${s}`)} />}
              </li>
            ))}
          </ol>
          <div className="av-end">
            {a.stopped && !runs && <Note kind={a.state === "failed" ? "warn" : "info"} title={t(`studio.stopped.${a.stopped.code}`, { done: a.stopped.done ?? 0, of: a.stopped.of ?? 0 })} />}
            <p className="sf-quiet" role="status">{t(runs ? "studio.simple.close_page" : "studio.simple.nothing_lost")} {some && t("studio.simple.without.text")} {runs && t(real ? "studio.run.maker" : "studio.simple.practice_run")}</p>
            {a.request?.used_up && !runs && <Real a={a} set={set} />}
            <Wrong error={wrong} />
            <div className="av-row av-row--start">
              {runs ? <Btn icon="pause" disabled={busy} onClick={() => act("stop")}>{t("studio.simple.pause")}</Btn> : !a.request?.used_up && <Btn kind="primary" icon="play" disabled={busy} onClick={() => act(a.state === "first_yes" ? "train" : "go-on")}>{t(a.state === "first_yes" ? "studio.train.start" : "studio.go_on")}</Btn>}
              {some && !runs && !a.request?.used_up && <Btn icon="next" disabled={busy} onClick={() => act("go-on", { without: true })}>{t("studio.simple.without")}</Btn>}
              <Btn kind="ghost" icon="bin" onClick={() => setGone(true)}>{t("studio.simple.delete")}</Btn>
            </div>
          </div>
        </div>
      </div>
      {gone && <Erase a={a} onClose={() => setGone(false)} onGone={() => go(home(mod))} />}
    </Page>
  );
}

function Moving({ a, item }: { a: Detail; item: Made }) {
  const { t } = useTexts();
  return <div className="av-face"><Clip key={item.id} avatar={a.id} item={item} label={clipName(t, item)} /><Tag kind="dark" icon="sparkle">{t("kit.ai_teacher")}</Tag></div>;
}

/** The maker's first yes: the voice. After it the practice training begins by itself, on this computer and free. */
function Voices({ a, mod, set }: Props) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), [voice, setVoice] = useState(a.voice), [gone, setGone] = useState(false), [judge, setJudge] = useState(false);
  if (judge) return <Judge a={a} set={set} onClose={() => setJudge(false)} />;
  const yes = () => void run(async () => {
    await call("POST", `/studio/avatars/${a.id}/voice`, { voice });
    set(await call<Detail>("POST", `/studio/avatars/${a.id}/train`));
  });
  return (
    <Page title={t("studio.simple.which_voice", { name: a.name })} back={home(mod)}>
      <div className="av-two">
        <Portrait avatar={a.id} path={a.face} name={a.name} />
        <div className="sf-card">
          <fieldset className="av-pick" aria-label={t("studio.voice.title")}>
            {a.voices.map((v) => (
              <div key={v.id}>
                <label>
                  <input type="radio" name="voice" checked={voice === v.id} onChange={() => setVoice(v.id)} />
                  <span>{own(t, `studio.voice.${v.id}`, v.name)}<small dir="auto">{own(t, `studio.voice.${v.id}.about`, v.about)}</small></span>
                </label>
                <Hear avatar={a.id} path={v.file} speed={a.speed} name={own(t, `studio.voice.${v.id}`, v.name)} />
              </div>
            ))}
          </fieldset>
          {a.language !== "en" && <Say kind="info">{t("studio.voice.english")}</Say>}
          <div className="av-end">
            <Wrong error={wrong} />
            <Btn kind="primary" large wide icon="sparkle" disabled={busy || !voice} onClick={yes}>{t("studio.simple.voice_yes")}</Btn>
            <Quiet>{t(a.request?.open && a.request.place !== "practice" ? "studio.run.maker" : "studio.simple.practice_run")}</Quiet>
            <div className="av-row"><Btn kind="ghost" icon="image" onClick={() => setJudge(true)}>{t("studio.judge.pictures_first")}</Btn><Btn kind="ghost" icon="bin" onClick={() => setGone(true)}>{t("studio.simple.delete")}</Btn></div>
          </div>
        </div>
      </div>
      {gone && <Erase a={a} onClose={() => setGone(false)} onGone={() => go(home(mod))} />}
    </Page>
  );
}

const PARTS = ["look", "movements", "expressions", "voice", "writing", "questions"] as const;
/** The maker's second yes: nothing is ready before somebody has looked and listened. */
function Look({ a, mod, set }: Props) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), [shown, setShown] = useState(a.clips[0]?.id), [part, setPart] = useState<(typeof PARTS)[number]>(), [judge, setJudge] = useState(false);
  if (judge) return <Judge a={a} set={set} onClose={() => setJudge(false)} />;
  const act = (what: string, body?: unknown) => void run(() => call<Detail>("POST", `/studio/avatars/${a.id}/${what}`, body).then(set));
  const clip = a.clips.find((c) => c.id === shown) ?? a.clips[0];
  return (
    <Page title={t("studio.simple.good", { name: a.name })} back={home(mod)}>
      <div className="av-two">
        {clip ? <Moving a={a} item={clip} /> : <Portrait avatar={a.id} path={a.face} name={a.name} />}
        <div className="sf-card">
          {a.practice && <Note kind="info" title={t("studio.stand_ins")} />}
          {a.clips.length > 0 && <Chips label={t("studio.results.clips")} value={clip?.id} set={setShown} options={a.clips.slice(0, 6).map((c) => ({ value: c.id, label: clipName(t, c) }))} />}
          {a.sound && <div className="av-row av-row--start"><Hear avatar={a.id} path={a.sound} speed={a.speed} name={a.name} /><Quiet>{t("studio.hear")}</Quiet></div>}
          <div><Btn kind="soft" icon="grid" onClick={() => setJudge(true)}>{t("studio.judge.all")}</Btn></div>
          <Lines>
            <Fold icon="undo" label={t("studio.simple.not_good")} value={t("studio.again")}>
              <Chips label={t("studio.again.part")} value={part} set={setPart} options={PARTS.map((p) => ({ value: p, label: t(`studio.part.${p}`) }))} />
              <Btn small kind="soft" disabled={busy || !part} onClick={() => act("again", { part })}>{t("studio.again")}</Btn>
            </Fold>
          </Lines>
          <div className="av-end">
            <Wrong error={wrong} />
            <Btn kind="primary" large wide icon="check" disabled={busy} onClick={() => act("finish")}>{t("studio.finish")}</Btn>
          </div>
        </div>
      </div>
    </Page>
  );
}

/** Canvas "UmAvatarSubject". UMaster gives the subject at once; a teacher sees what UAvatar gave, because only UAvatar decides what an avatar knows. */
function Ready({ a, mod, set }: Props) {
  const { t } = useTexts(), { wrong, busy, run } = useDo(), teaches = useTeaches(a.known_as || undefined), clip = a.clips[0];
  const teach = () => void run(teaches.save).then((ok) => ok && go(home(mod)));
  return (
    <Page title={t("studio.simple.ready", { name: a.name })} back={home(mod)}>
      <div className="av-two">
        {clip ? <Moving a={a} item={clip} /> : <Portrait avatar={a.id} path={a.face} name={a.name} />}
        <div className="sf-card">
          <h2 className="sf-h2">{t("studio.simple.what_teach", { name: a.name })}</h2>
          {a.known_as ? (
            <>
              <Subjects of={teaches} label={t("studio.simple.what_teach", { name: a.name })} />
              <a className="sf-link" href={link(books(mod))}><Ic name="file" size={18} /><span>{t("studio.simple.document")}</span></a>
            </>
          ) : a.lessons.length ? <Lines>{a.lessons.map((l) => <Say key={`${l.name} ${l.version}`}>{[subjectName(t, nameOf(l.subject)), l.grade !== null && t("studio.simple.grade", { grade: l.grade })].filter(Boolean).join(", ")}</Say>)}</Lines>
            : <Note kind="info" title={t("studio.simple.uavatar_gives", { name: a.name })} />}
          {a.practice && <Lines><Fold icon="sync" label={t("studio.step.train")} value={t(a.request?.state === "waiting" ? "studio.request.waiting" : "studio.simple.practice")}><Real a={a} set={set} /></Fold></Lines>}
          <div className="av-end">
            <InClass a={a} set={set} />
            <Wrong error={wrong} />
            {a.known_as ? <Btn kind="primary" large wide icon="check" disabled={busy || !teaches.changed} onClick={teach}>{t("studio.simple.let_teach", { name: a.name })}</Btn> : <Btn kind="primary" large wide icon="check" href={home(mod)}>{t("studio.simple.done")}</Btn>}
          </div>
        </div>
      </div>
    </Page>
  );
}
