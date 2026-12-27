import { useEffect, useRef, useState, type FormEvent } from "react";
import { call, Refused, upload, useCall } from "../../kit/api";
import type { Me, Page, Role } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Dialog, Empty, FileDrop, Icon, Notice, PageHead, Pill, Progress, Select, Table, TextInput, Wrong } from "../../kit/ui";
import { fileOf, forget, RUNNING, useAvatar, useFile, type Detail, type Made, type Mine, type Shelf, type State, type Upload } from "./api";
import "./studio.css";

/** The studio (module 19): every adult makes avatars from pictures and sees only his own. Module 1 makes them; these pages talk only to the school's service. */
const MAKERS: Role[] = ["teacher", "school_admin", "guardian"];
const LANGUAGES = ["en", "he", "ar"] as const;
const PLACES = ["head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back"];
const PARTS = ["look", "movements", "expressions", "voice", "writing", "questions"];

/** The text of this key in the language of the page, or what module 1 said, when the pages have no text of their own for it. */
const own = (t: (key: string) => string, key: string, otherwise: string) => (t(key) === key ? otherwise : t(key));
const pillOf = (s: State): "good" | "warning" | "bad" | "info" => (s === "ready" ? "good" : s === "failed" ? "bad" : s === "stopped" || s === "first_yes" || s === "second_yes" ? "warning" : "info");

function Face({ avatar, path, alt, big }: { avatar: string; path: string; alt: string; big?: boolean }) {
  const url = useFile(avatar, path);
  return <div className={`sd-face ${big ? "sd-face--big" : ""}`}>{url ? <img src={url} alt={alt} /> : <Icon name="user" size={big ? 48 : 36} />}</div>;
}

function Bar({ percent, label }: { percent: number; label: string }) {
  return (
    <div className="sd-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label={label}>
      <span style={{ inlineSize: `${Math.max(2, percent)}%` }} />
    </div>
  );
}

/* ---------- My avatars ---------- */
function List({ me }: { me: Me }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Shelf>("/studio/avatars");
  const running = data?.avatars.some((a) => RUNNING.includes(a.state));
  useEffect(() => {
    if (!running) return;
    const every = window.setInterval(again, 3000);
    return () => window.clearInterval(every);
  }, [running, again]);
  return (
    <>
      <section className="sd-hero">
        <div>
          <p className="sd-kicker">{t("studio.kicker")}</p>
          <h1>{t("studio.title")}</h1>
          <p className="sd-lead">{t("studio.about")}</p>
          <div className="ks-row">
            <a className="uav-btn uav-btn--primary uav-btn--lg" href={link("/studio/new")}>
              <Icon name="plus" size={18} />
              {t("studio.new")}
            </a>
          </div>
        </div>
        <ol className="sd-steps" aria-label={t("studio.how")}>
          {(["pictures", "train", "approve"] as const).map((step, i) => (
            <li key={step}>
              <span className="sd-steps__n">{i + 1}</span>
              <b>{t(`studio.how.${step}`)}</b>
              <span>{t(`studio.how.${step}.text`)}</span>
            </li>
          ))}
        </ol>
      </section>
      {data?.practice && <Notice title={t("studio.practice")}>{t("studio.practice.text")}</Notice>}
      {data && !data.trainer && <Notice kind="warning" title={t("problem.no_trainer")}>{t("studio.no_trainer.text")}</Notice>}
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <section className="sd-section" aria-labelledby="sd-mine">
          <h2 id="sd-mine">{t("studio.mine")}</h2>
          <div className="sd-grid">
            {data.avatars.map((a) => (
              <AvatarCard key={a.id} a={a} />
            ))}
            <a className="sd-new" href={link("/studio/new")}>
              <span><Icon name="plus" size={22} /></span>
              <b>{t("studio.new")}</b>
            </a>
          </div>
          <p className="sd-note"><Icon name="shield" size={16} />{t("studio.only_you", { name: me.name })}</p>
        </section>
      )}
    </>
  );
}

function AvatarCard({ a }: { a: Mine }) {
  const { t } = useTexts();
  const running = RUNNING.includes(a.state);
  return (
    <article className="sd-card">
      <div className="sd-card__top">
        <Face avatar={a.id} path={a.face} alt={t("studio.face_of", { name: a.name })} />
        <span className="sd-card__state"><Pill kind={pillOf(a.state)}>{t(`studio.state.${a.state}`)}</Pill></span>
      </div>
      <div className="sd-card__body">
        <b dir="auto">{a.name}</b>
        <span>{t("kit.ai")} · {t(`studio.language.${a.language}`)}</span>
        {running && <Bar percent={a.percent} label={t("studio.progress")} />}
        {a.waiting && <Pill kind="warning">{t("studio.request.waiting")}</Pill>}
        <a className="uav-btn uav-btn--secondary" href={link(`/studio/avatar/${a.id}`)}>{t(a.state === "ready" ? "studio.open" : "studio.go_on")}</a>
      </div>
    </article>
  );
}

/** As the service takes them: 27 pictures, 25 MB each, 300 MB in one call (school/modules/studio/api.py). */
const PICTURES_AT_ONCE = 27, PICTURE_BYTES = 25_000_000, PICTURES_BYTES = 300 * 1024 * 1024; // 25 MB as module 1 counts them: 25,000,000 bytes

/* ---------- A new avatar ---------- */
function New() {
  const { t } = useTexts();
  const [person, setPerson] = useState<"ai" | "real">("ai");
  const [speed, setSpeed] = useState(1);
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const make = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const was = new FormData(e.currentTarget), form = new FormData();
    for (const name of ["name", "language", "look", "voice_words"]) form.append(name, String(was.get(name) ?? ""));
    form.append("person", person);
    form.append("speed", String(speed));
    form.append("adult", String(was.get("adult") === "on"));
    form.append("rented", String(was.get("rented") === "on"));
    const consent = was.get("consent");
    const signed = person === "real" && consent instanceof File && consent.size ? [consent] : [];
    if (signed.length && signed[0].size > PICTURE_BYTES) return setWrong(new Refused(413, { say: "The signed form is too large.", do: "", code: "too_large" }));
    setBusy(true);
    upload<Detail>("/studio/avatars", signed, { fields: Object.fromEntries([...form.entries()].map(([k, v]) => [k, String(v)])), name: "consent" })
      .then((a) => go(`/studio/avatar/${a.id}`), (e: Refused) => (setWrong(e), setBusy(false)));
  };
  return (
    <>
      <a className="sd-back" href={link("/studio")}><Icon name="arrowLeft" size={16} />{t("studio.title")}</a>
      <PageHead title={t("studio.new.title")} text={t("studio.new.about")} />
      <form className="sd-new-form" onSubmit={make}>
        <Card title={t("studio.new.who")}>
          <div className="sd-choices" role="radiogroup" aria-label={t("studio.new.who")}>
            {(["ai", "real"] as const).map((p) => (
              <label key={p} className="sd-choice" data-on={person === p || undefined}>
                <input type="radio" name="person" value={p} checked={person === p} onChange={() => setPerson(p)} />
                <span>
                  <b>{t(`studio.person.${p}`)}</b>
                  <small>{t(`studio.person.${p}.text`)}</small>
                </span>
              </label>
            ))}
          </div>
          {person === "real" && (
            <div className="sd-consent">
              <div className="uav-field">
                <label className="uav-field__label" htmlFor="sd-consent">{t("studio.consent")}</label>
                <input id="sd-consent" name="consent" type="file" accept="application/pdf,image/jpeg,image/png" required className="uav-input sd-file" aria-describedby="sd-consent-hint" />
                <p id="sd-consent-hint" className="uav-field__hint">{t("studio.consent.hint")}</p>
              </div>
              <Check name="rented" label={t("studio.consent.rented")} />
            </div>
          )}
          <Check name="adult" required label={<><b>{t("studio.adult")}</b> {t("studio.adult.text")}</>} />
        </Card>
        <Card title={t("studio.new.about_it")}>
          <div className="sd-fields">
            <TextInput label={t("studio.name")} name="name" maxLength={20} hint={t("studio.name.hint")} data-first autoComplete="off" />
            <Select label={t("studio.language")} name="language" defaultValue="en" options={LANGUAGES.map((l) => ({ value: l, label: t(`studio.language.${l}`) }))} hint={t("studio.language.hint")} />
            <Select label={t("studio.look")} name="look" defaultValue="woman" options={(["woman", "man"] as const).map((l) => ({ value: l, label: t(`studio.look.${l}`) }))} hint={t("studio.look.hint")} />
            <TextInput label={t("studio.voice_words")} name="voice_words" maxLength={80} optional hint={t("studio.voice_words.hint")} />
          </div>
          <Speed value={speed} onChange={setSpeed} />
        </Card>
        <Notice title={t("studio.knowledge")}>{t("studio.knowledge.text")}</Notice>
        <Wrong error={wrong} />
        <div className="ks-row">
          <Button kind="primary" type="submit" disabled={busy} icon="sparkle">{t(busy ? "studio.new.busy" : "studio.new.make")}</Button>
          <a className="uav-btn uav-btn--ghost" href={link("/studio")}>{t("kit.cancel")}</a>
        </div>
      </form>
    </>
  );
}

function Speed({ value, onChange, onDone }: { value: number; onChange: (n: number) => void; onDone?: (n: number) => void }) {
  const { t, language } = useTexts();
  return (
    <div className="uav-field sd-speed">
      <label className="uav-field__label" htmlFor="sd-speed">{t("studio.speed")}: <output htmlFor="sd-speed">{new Intl.NumberFormat(language, { style: "percent" }).format(value)}</output></label>
      <input id="sd-speed" type="range" min={0.7} max={1.3} step={0.05} value={value} onChange={(e) => onChange(Number(e.target.value))} onPointerUp={() => onDone?.(value)} onKeyUp={() => onDone?.(value)} aria-describedby="sd-speed-hint" />
      <p id="sd-speed-hint" className="uav-field__hint">{t("studio.speed.hint")}</p>
    </div>
  );
}

/* ---------- One avatar ---------- */
const STEPS = ["pictures", "check", "voice", "train", "look", "ready"] as const;
function stepOf(a: Detail): number {
  if (a.state === "draft") return 0;
  if (a.state === "checking") return 1;
  if (a.state === "first_yes") return a.first_yes ? 3 : 2;
  if (a.state === "training") return 3;
  if (a.state === "second_yes") return 4;
  if (a.state === "ready") return 5;
  return a.first_yes ? 3 : 1;
}

function One({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { data: a, error, load, set } = useAvatar(params.id);
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const act = (method: "POST" | "DELETE", what: string, body?: unknown) => {
    setBusy(true);
    setWrong(undefined);
    return call<Detail>(method, `/studio/avatars/${params.id}/${what}`, body).then(set, setWrong).finally(() => setBusy(false));
  };
  if (!a)
    return error?.status === 404 ? (
      <>
        <a className="sd-back" href={link("/studio")}><Icon name="arrowLeft" size={16} />{t("studio.title")}</a>
        <PageHead title={t("problem.no_avatar")} text={t("studio.not_yours")} />
      </>
    ) : error ? <Wrong error={error} again={load} /> : <Busy />;
  const now = stepOf(a);
  const Step = RUNNING.includes(a.state) ? Working : [Pictures, Working, Voices, Train, Look, Ready][now];
  return (
    <>
      <a className="sd-back" href={link("/studio")}><Icon name="arrowLeft" size={16} />{t("studio.title")}</a>
      <header className="sd-top">
        <Face avatar={a.id} path={a.face} alt={t("studio.face_of", { name: a.name })} big />
        <div>
          <h1 dir="auto">{a.name}</h1>
          <div className="ks-row">
            <Pill>{t("kit.ai")}</Pill>
            <Pill kind={pillOf(a.state)}>{t(`studio.state.${a.state}`)}</Pill>
            <Pill>{t(`studio.language.${a.language}`)}</Pill>
            {a.practice && <Pill kind="warning">{t("studio.practice.short")}</Pill>}
          </div>
        </div>
      </header>
      <ol className="sd-stepper" aria-label={t("studio.steps")}>
        {STEPS.map((s, i) => (
          <li key={s} data-at={i === now ? "now" : i < now ? "done" : undefined} aria-current={i === now ? "step" : undefined}>
            <span>{i < now ? <Icon name="check" size={14} /> : i + 1}</span>
            {t(`studio.step.${s}`)}
          </li>
        ))}
      </ol>
      {a.practice && <Notice title={t("studio.practice")}>{t(a.stand_in ? "studio.practice.stand_in" : "studio.practice.text")}</Notice>}
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), load())} />
      <div className="sd-two">
        <div className="sd-main">
          {["stopped", "failed"].includes(a.state) ? <Stopped a={a} busy={busy} act={act} /> : <Step a={a} busy={busy} act={act} set={set} />}
        </div>
        <aside className="sd-side" aria-label={t("studio.side")}>
          <Lessons a={a} />
          <Settings a={a} set={set} />
          <Privacy a={a} />
        </aside>
      </div>
    </>
  );
}

type Act = (method: "POST" | "DELETE", what: string, body?: unknown) => Promise<void>;
interface StepProps {
  a: Detail;
  busy: boolean;
  act: Act;
  set: (a: Detail) => void;
}

function Pictures({ a, busy, act, set }: StepProps) {
  const { t } = useTexts();
  const [sending, setSending] = useState<number>();
  const [came, setCame] = useState<Upload[]>([]);
  const [wrong, setWrong] = useState<Refused>();
  const stop = useRef<AbortController>(undefined);
  const front = a.photos.some((p) => p.place === "head_front" && !p.problem);
  const reload = () => call<Detail>("GET", `/studio/avatars/${a.id}`).then(set);
  const take = (files: File[]) => {
    stop.current = new AbortController();
    setSending(0);
    setWrong(undefined);
    upload<Upload[]>(`/studio/avatars/${a.id}/photos`, files, { progress: setSending, signal: stop.current.signal })
      .then((u) => (setCame(u), reload()), setWrong)
      .finally(() => setSending(undefined));
  };
  const samples = () => {
    setSending(1);
    setWrong(undefined);
    call<Upload[]>("POST", `/studio/avatars/${a.id}/practice-photos`).then((u) => (setCame(u), reload()), setWrong).finally(() => setSending(undefined));
  };
  const bad = came.filter((u) => !u.ok);
  return (
    <Card title={t("studio.pictures.title")}>
      <p className="sd-lead">{t("studio.pictures.about")}</p>
      {a.person === "real" ? <Notice kind="good" title={t("studio.consent.there")} /> : <p className="sd-small"><Icon name="info" size={16} /> {t("studio.pictures.ai")}</p>}
      <FileDrop label={t("studio.pictures.field")} hint={t("studio.pictures.kinds")} onFiles={take} disabled={sending !== undefined || busy}
        accept={[".jpg", ".jpeg", ".png", ".webp", ".heic"]} max={PICTURES_AT_ONCE} maxBytes={PICTURE_BYTES} maxTotal={PICTURES_BYTES} />
      {a.practice && (
        <div className="ks-row">
          <Button icon="sparkle" disabled={sending !== undefined || busy} onClick={samples}>{t("studio.pictures.samples")}</Button>
        </div>
      )}
      {sending !== undefined && (
        <div className="sd-sending">
          <Progress label={t(sending < 1 ? "studio.pictures.sending" : "studio.pictures.checking")} value={sending < 1 ? sending : undefined} />
          {sending < 1 && <Button kind="ghost" small onClick={() => stop.current?.abort()}>{t("studio.stop")}</Button>}
        </div>
      )}
      <Wrong error={wrong} />
      {bad.length > 0 && (
        <Notice kind="warning" title={t("studio.pictures.not_taken", { n: bad.length })}>
          <ul className="sd-list">{bad.map((u) => <li key={u.file} dir="auto">{u.file}: {u.code ? t(`problem.${u.code}`) : u.problem}</li>)}</ul>
        </Notice>
      )}
      {a.photos.length > 0 ? (
        <ul className="sd-photos" aria-label={t("studio.pictures.yours", { n: a.photos.length })}>
          {a.photos.map((p) => {
            const name = p.place ? t(`studio.place.${p.place}`) : t("studio.place.none");
            return (
              <li key={p.id} data-state={p.problem ? "bad" : "good"}>
                <Face avatar={a.id} path={p.file} alt={name} />
                <div>
                  <b>{name}</b>
                  {p.problem ? <Pill kind="bad">{p.problem}</Pill> : <Pill kind="good">{t("studio.pictures.good")}</Pill>}
                </div>
                <Button kind="ghost" small disabled={busy} onClick={() => act("DELETE", `photos/${p.id}`)} aria-label={t("studio.pictures.out", { name })}>
                  <Icon name="close" size={16} />
                </Button>
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty title={t("studio.pictures.none")}>{t("studio.pictures.best", { places: PLACES.slice(0, 3).map((p) => t(`studio.place.${p}`)).join(", ") })}</Empty>
      )}
      <div className="sd-foot">
        {!front && <span className="sd-small">{t("studio.pictures.need_front")}</span>}
        <Button kind="primary" disabled={!front || busy} onClick={() => act("POST", "check")} icon="sparkle">{t("studio.check.start")}</Button>
      </div>
    </Card>
  );
}

function Working({ a, busy, act }: StepProps) {
  const { t } = useTexts();
  const left = a.seconds_left ? Math.max(1, Math.round(a.seconds_left / 60)) : 0;
  return (
    <Card title={t(a.state === "checking" ? "studio.check.title" : "studio.train.title")}>
      <p className="sd-lead">{t(a.state === "checking" ? "studio.check.about" : "studio.train.about")}</p>
      <div className="sd-work" role="status">
        <b className="sd-big">{a.percent} %</b>
        <Bar percent={a.percent} label={t("studio.progress")} />
        {a.practice ? <span className="sd-small">{t("studio.work.practice")}</span> : left > 0 && <span className="sd-small">{t("studio.work.left", { n: left })}</span>}
      </div>
      <div className="sd-foot">
        <Button disabled={busy} onClick={() => act("POST", "stop")} icon="pause">{t("studio.stop")}</Button>
      </div>
    </Card>
  );
}

function Stopped({ a, busy, act }: Omit<StepProps, "set">) {
  const { t } = useTexts();
  return (
    <Card title={t(`studio.state.${a.state}`)}>
      {a.problem ? <Notice kind="warning" title={a.problem} /> : <p className="sd-lead">{t("studio.stopped.about")}</p>}
      <div className="sd-foot"><Button kind="primary" disabled={busy} onClick={() => act("POST", "go-on")} icon="play">{t("studio.go_on")}</Button></div>
    </Card>
  );
}

function Hear({ avatar, path, speed, label }: { avatar: string; path: string; speed: number; label: string }) {
  const url = useFile(avatar, path), sound = useRef<HTMLAudioElement>(null);
  useEffect(() => {
    if (sound.current) sound.current.playbackRate = speed;
  }, [speed, url]);
  return url ? <audio ref={sound} controls preload="metadata" src={url} aria-label={label} onPlay={(e) => (e.currentTarget.playbackRate = speed)} /> : <span className="sd-small"><Icon name="voice" size={16} /></span>;
}

function Voices({ a, busy, act, set }: StepProps) {
  const { t } = useTexts();
  const [chosen, setChosen] = useState(a.voice || a.voices[0]?.id || "");
  const [speed, setSpeed] = useState(a.speed);
  const keep = (n: number) => call<Detail>("PATCH", `/studio/avatars/${a.id}`, { speed: n }).then(set, () => undefined);
  return (
    <>
      <Card title={t("studio.voice.title")}>
        <p className="sd-lead">{t("studio.voice.about")}</p>
        {a.language !== "en" && <Notice kind="warning" title={t("studio.voice.english")} />}
        <div className="sd-voices" role="radiogroup" aria-label={t("studio.voice.title")}>
          {a.voices.map((v) => (
            <label key={v.id} className="sd-choice" data-on={chosen === v.id || undefined}>
              <input type="radio" name="voice" value={v.id} checked={chosen === v.id} onChange={() => setChosen(v.id)} />
              <span>
                <b>{own(t, `studio.voice.${v.id}`, v.name)}</b>
                <small dir="auto">{own(t, `studio.voice.${v.id}.about`, v.about)}</small>
                <Hear avatar={a.id} path={v.file} speed={speed} label={t("studio.voice.hear", { name: own(t, `studio.voice.${v.id}`, v.name) })} />
              </span>
            </label>
          ))}
        </div>
        <Speed value={speed} onChange={setSpeed} onDone={keep} />
        <div className="sd-foot">
          <Button kind="primary" disabled={!chosen || busy} onClick={() => act("POST", "voice", { voice: chosen })} icon="check">{t("studio.voice.yes")}</Button>
        </div>
      </Card>
      <Gallery a={a} title={t("studio.pictures.made")} items={a.pictures.slice(0, 12)} names="place" />
    </>
  );
}

function Train({ a, busy, act }: StepProps) {
  const { t } = useTexts();
  const [place, setPlace] = useState("modal");
  const r = a.request;
  return (
    <>
      <Card title={t("studio.train.choose")}>
        <div className="sd-ways">
          <div className="sd-way">
            <Icon name="sparkle" size={24} />
            <b>{t("studio.train.practice")}</b>
            <p>{t("studio.train.practice.text")}</p>
            <Button kind="primary" disabled={busy} onClick={() => act("POST", "train")}>{t("studio.train.start")}</Button>
          </div>
          <div className="sd-way">
            <Icon name="shield" size={24} />
            <b>{t("studio.train.rented")}</b>
            <p>{t("studio.train.rented.text")}</p>
            {r?.state === "waiting" ? (
              <>
                <Pill kind="warning">{t("studio.request.waiting")}</Pill>
                <Button disabled={busy} onClick={() => act("DELETE", "request")}>{t("studio.request.withdraw")}</Button>
              </>
            ) : (
              <>
                <Select label={t("studio.train.place")} value={place} onChange={(e) => setPlace(e.target.value)} options={["modal", "amd", "runpod"].map((p) => ({ value: p, label: t(`studio.place_gpu.${p}`) }))} />
                <Button disabled={busy || (a.person === "real" && !a.rented)} onClick={() => act("POST", "request", { place })}>{t("studio.request.ask")}</Button>
                {a.person === "real" && !a.rented && <span className="sd-small">{t("problem.not_rented")}</span>}
              </>
            )}
            {r && r.state !== "waiting" && <Notice kind={r.state === "no" ? "warning" : "info"} title={t(`studio.request.${r.state}`)}>{r.answer && <p dir="auto">{r.answer}</p>}</Notice>}
          </div>
        </div>
      </Card>
      <Gallery a={a} title={t("studio.pictures.made")} items={a.pictures.slice(0, 8)} names="place" />
    </>
  );
}

function Clip({ avatar, item, label }: { avatar: string; item: Made; label: string }) {
  const url = useFile(avatar, item.file);
  return (
    <figure className="sd-clip">
      <div className="sd-clip__frame">{url ? <video src={url} muted loop playsInline autoPlay aria-label={label} /> : <Icon name="play" size={28} />}</div>
      <figcaption>{label}</figcaption>
    </figure>
  );
}

function Gallery({ a, title, items, names, clips }: { a: Detail; title: string; items: Made[]; names: "place" | "pose" | "clip" | "face"; clips?: boolean }) {
  const { t } = useTexts();
  if (!items.length) return null;
  const nameOf = (m: Made) => own(t, `studio.${names}.${m.id}`, m.name);
  return (
    <Card title={title}>
      {items.some((m) => m.practice) && <p className="sd-small"><Icon name="info" size={16} /> {t("studio.stand_ins")}</p>}
      <ul className={clips ? "sd-clips" : "sd-gallery"}>
        {items.map((m) => (
          <li key={m.id}>{clips ? <Clip avatar={a.id} item={m} label={nameOf(m)} /> : <figure><Face avatar={a.id} path={m.file} alt={nameOf(m)} /><figcaption dir="auto">{nameOf(m)}</figcaption></figure>}</li>
        ))}
      </ul>
    </Card>
  );
}

function Look({ a, busy, act }: StepProps) {
  const { t } = useTexts();
  const [part, setPart] = useState("look");
  return (
    <>
      <Card title={t("studio.look.title")}>
        <p className="sd-lead">{t("studio.look.about")}</p>
        <HearIt a={a} />
        <div className="sd-again">
          <Select label={t("studio.again.part")} value={part} onChange={(e) => setPart(e.target.value)} options={PARTS.map((p) => ({ value: p, label: t(`studio.part.${p}`) }))} />
          <Button disabled={busy} onClick={() => act("POST", "again", { part })} icon="again">{t("studio.again")}</Button>
        </div>
        <div className="sd-foot"><Button kind="primary" disabled={busy} onClick={() => act("POST", "finish")} icon="check">{t("studio.finish")}</Button></div>
      </Card>
      <Results a={a} />
    </>
  );
}

function HearIt({ a }: { a: Detail }) {
  const { t } = useTexts();
  const voice = a.voices.find((v) => v.id === a.voice);
  if (!a.sound) return null;
  return (
    <div className="sd-hear">
      <Icon name="voice" size={22} />
      <div>
        <b>{t("studio.hear")}</b>
        <span className="sd-small" dir="auto">{voice?.says}</span>
      </div>
      <Hear avatar={a.id} path={a.sound} speed={a.speed} label={t("studio.hear")} />
    </div>
  );
}

function Results({ a }: { a: Detail }) {
  const { t } = useTexts();
  return (
    <>
      <Gallery a={a} title={t("studio.results.poses")} items={a.poses} names="pose" />
      <Gallery a={a} title={t("studio.results.clips")} items={a.clips.slice(0, 6)} names="clip" clips />
      <Gallery a={a} title={t("studio.results.faces")} items={a.expressions.slice(0, 4)} names="face" clips />
    </>
  );
}

function Ready({ a }: StepProps) {
  const { t } = useTexts();
  return (
    <>
      <Card title={t("studio.ready.title")}>
        <p className="sd-lead">{t("studio.ready.about")}</p>
        <HearIt a={a} />
      </Card>
      <Results a={a} />
    </>
  );
}

function Lessons({ a }: { a: Detail }) {
  const { t } = useTexts();
  return (
    <Card title={t("studio.lessons")}>
      {a.lessons.length ? (
        <ul className="sd-list">{a.lessons.map((l) => <li key={`${l.name} ${l.version}`} dir="auto"><b>{l.name}</b> {[l.subject, l.grade, l.language, l.version].filter(Boolean).join(" · ")}</li>)}</ul>
      ) : (
        <Notice title={t("studio.lessons.none")}>{t("studio.lessons.none.text")}</Notice>
      )}
    </Card>
  );
}

function Settings({ a, set }: { a: Detail; set: (a: Detail) => void }) {
  const { t } = useTexts();
  const [speed, setSpeed] = useState(a.speed);
  const [said, setSaid] = useState<"saved" | Refused>();
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    call<Detail>("PATCH", `/studio/avatars/${a.id}`, { name: String(f.get("name")), language: f.get("language"), speed, ...(a.state === "draft" ? { voice_words: String(f.get("voice_words") ?? "") } : {}) }).then((d) => (set(d), setSaid("saved")), setSaid);
  };
  return (
    <Card title={t("studio.settings")}>
      <form className="ks-form" onSubmit={save} onChange={() => setSaid(undefined)}>
        <TextInput label={t("studio.name")} name="name" defaultValue={a.name} maxLength={20} autoComplete="off" />
        <Select label={t("studio.language")} name="language" defaultValue={a.language} options={LANGUAGES.map((l) => ({ value: l, label: t(`studio.language.${l}`) }))} />
        <Speed value={speed} onChange={(n) => (setSpeed(n), setSaid(undefined))} />
        {a.state === "draft" && <TextInput label={t("studio.voice_words")} name="voice_words" defaultValue={a.voice_words} maxLength={80} optional />}
        {said === "saved" ? <Notice kind="good" title={t("studio.saved")} /> : <Wrong error={said} />}
        <Button type="submit">{t("kit.save")}</Button>
      </form>
    </Card>
  );
}

function Privacy({ a }: { a: Detail }) {
  const { t, date } = useTexts();
  const [why, setWhy] = useState<"delete" | "consent_withdrawn">();
  const [wrong, setWrong] = useState<Refused>();
  const away = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    call("DELETE", `/studio/avatars/${a.id}`, { name: String(new FormData(e.currentTarget).get("name") ?? ""), why }).then(() => (forget(a.id), go("/studio")), setWrong);
  };
  return (
    <Card title={t("studio.privacy")}>
      <p className="sd-small"><Icon name="shield" size={16} /> {t("studio.privacy.only_you")}</p>
      {a.person === "real" && a.consent_at && <p className="sd-small">{t("studio.privacy.consent", { at: date(a.consent_at) })} {t(a.rented ? "studio.privacy.rented" : "studio.privacy.not_rented")}</p>}
      <div className="ks-row">
        <Button kind="danger" small onClick={() => setWhy("delete")}>{t("studio.delete")}</Button>
        {a.person === "real" && <Button small onClick={() => setWhy("consent_withdrawn")}>{t("studio.withdraw")}</Button>}
      </div>
      <Dialog open={!!why} title={t(why === "consent_withdrawn" ? "studio.withdraw" : "studio.delete")} onClose={() => (setWhy(undefined), setWrong(undefined))}>
        <form className="ks-form" onSubmit={away}>
          <p>{t("studio.delete.text", { name: a.name })}</p>
          <TextInput label={t("studio.delete.type", { name: a.name })} name="name" autoComplete="off" data-first />
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="danger" type="submit">{t("studio.delete.yes")}</Button>
            <Button onClick={() => setWhy(undefined)}>{t("kit.cancel")}</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  );
}

/* ---------- UAvatar's admin: requests for a rented GPU ---------- */
interface Queued {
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
}
interface Everyone {
  id: string;
  school: string;
  avatar: string;
  maker: string;
  who: "ai" | "real";
  state: State;
  made_at: string;
}

function Seen({ id, path, alt }: { id: string; path: string; alt: string }) {
  const url = useFile(id, path, "queue");
  return <div className="sd-face sd-face--big">{url ? <img src={url} alt={alt} /> : <Icon name="user" size={48} />}</div>;
}

/** One request: what the maker declared, every picture and the signed form; a yes only after the admin's own look, a no deletes everything. */
function Asked({ q, again }: { q: Queued; again: () => void }) {
  const { t, date } = useTexts();
  const [checked, setChecked] = useState(false);
  const [say, setSay] = useState("");
  const [no, setNo] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const answer = (yes: boolean) => call("POST", `/studio/queue/${q.id}`, { yes, checked, say }).then(() => (forget(q.id), again()), setWrong);
  const form = () => fileOf(q.id, "form", "queue").then((url) => window.open(url, "_blank", "noopener"), () => setWrong(new Refused(404, { say: "This file does not exist.", do: "", code: "no_file" })));
  return (
    <Card title={q.avatar}>
      <div className="ks-row">
        <Pill>{t(q.who === "real" ? "studio.queue.real" : "studio.queue.ai")}</Pill>
        <Pill>{t("studio.queue.adult")}</Pill>
        <Pill>{t(`studio.place_gpu.${q.place}`)}</Pill>
      </div>
      <p className="sd-small">{t("studio.queue.asked_by", { person: q.person, school: q.school, at: date(q.asked_at) })}</p>
      {q.who === "real" && (
        <p className="ks-row">
          {q.form ? <Button small icon="browser" onClick={form}>{t("studio.queue.form")}</Button> : <Pill kind="bad">{t("studio.queue.no_form")}</Pill>}
          <span className="sd-small">{t(q.rented ? "studio.privacy.rented" : "studio.privacy.not_rented")}</span>
        </p>
      )}
      {q.photos.length ? (
        <ul className="sd-gallery" aria-label={t("studio.pictures.yours", { n: q.photos.length })}>
          {q.photos.map((p, i) => {
            const name = p.place ? t(`studio.place.${p.place}`) : t("studio.queue.picture", { n: i + 1 });
            return <li key={p.id}><Seen id={q.id} path={p.file} alt={name} /><span>{name}</span></li>;
          })}
        </ul>
      ) : (
        <Notice kind="warning" title={t("studio.pictures.none")} />
      )}
      <Check label={<><b>{t("studio.queue.checked")}</b> {t(q.who === "real" ? "studio.queue.checked.real" : "studio.queue.checked.ai")}</>} checked={checked} onChange={(e) => setChecked(e.currentTarget.checked)} />
      <TextInput label={t("studio.queue.say")} value={say} onChange={(e) => setSay(e.currentTarget.value)} maxLength={300} optional />
      <Wrong error={wrong} />
      <div className="sd-foot">
        <Button kind="danger" onClick={() => setNo(true)}>{t("studio.queue.no")}</Button>
        <Button kind="primary" disabled={!checked} onClick={() => answer(true)}>{t("studio.queue.yes")}</Button>
      </div>
      {(
        <Dialog open={no} title={t("studio.queue.no.title", { name: q.avatar })} onClose={() => setNo(false)}>
          <p>{t("studio.queue.no.text")}</p>
          <div className="sd-foot">
            <Button onClick={() => setNo(false)}>{t("kit.cancel")}</Button>
            <Button kind="danger" onClick={() => (setNo(false), answer(false))}>{t("studio.queue.no.yes")}</Button>
          </div>
        </Dialog>
      )}
    </Card>
  );
}

function EraseOne({ a, done }: { a: Everyone; done: () => void }) {
  const { t } = useTexts();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [say, setSay] = useState("");
  const [wrong, setWrong] = useState<Refused>();
  const erase = () => call("DELETE", `/studio/everyone/${a.id}`, { name, why: "consent_withdrawn", say }).then(() => (setOpen(false), done()), setWrong);
  return (
    <>
      <Button small kind="danger" onClick={() => setOpen(true)} aria-label={t("studio.everyone.erase", { name: a.avatar })}>{t("studio.delete")}</Button>
      {(
        <Dialog open={open} title={t("studio.everyone.erase", { name: a.avatar })} onClose={() => setOpen(false)}>
          <p>{t("studio.everyone.erase.text", { name: a.avatar, maker: a.maker })}</p>
          <TextInput label={t("studio.delete.type", { name: a.avatar })} value={name} onChange={(e) => setName(e.currentTarget.value)} />
          <TextInput label={t("studio.queue.say")} value={say} onChange={(e) => setSay(e.currentTarget.value)} maxLength={300} optional />
          <Wrong error={wrong} />
          <div className="sd-foot">
            <Button onClick={() => setOpen(false)}>{t("kit.cancel")}</Button>
            <Button kind="danger" disabled={name.trim() !== a.avatar} onClick={erase}>{t("studio.delete.yes")}</Button>
          </div>
        </Dialog>
      )}
    </>
  );
}

function Queue() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Queued[]>("/studio/queue");
  const all = useCall<Everyone[]>("/studio/everyone");
  return (
    <>
      <PageHead title={t("studio.queue.title")} text={t("studio.queue.about")} />
      <Notice title={t("studio.queue.yes_means")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.length && <Empty title={t("studio.queue.none")} />}
      {data?.map((q) => <Asked key={q.id} q={q} again={() => (again(), all.again())} />)}
      <Card title={t("studio.everyone.title")}>
        <p className="sd-small">{t("studio.everyone.about")}</p>
        <Wrong error={all.error} again={all.again} />
        {all.data && (
          <Table
            title={t("studio.everyone.title")}
            rows={all.data}
            rowKey={(a) => a.id}
            columns={[
              { title: t("studio.queue.avatar"), cell: (a) => <span dir="auto">{a.avatar}</span> },
              { title: t("studio.queue.school"), cell: (a) => a.school },
              { title: t("studio.queue.person"), cell: (a) => a.maker },
              { title: t("studio.everyone.state"), cell: (a) => t(`studio.state.${a.state}`) },
              { title: t("studio.everyone.made"), cell: (a) => date(a.made_at) },
              { title: t("studio.delete"), cell: (a) => <EraseOne a={a} done={() => (all.again(), again())} /> },
            ]}
          />
        )}
      </Card>
    </>
  );
}

export const pages: Page[] = [
  { path: "/studio", title: "studio.title", roles: MAKERS, menu: { order: 190, icon: "sparkle" }, view: List },
  { path: "/studio/new", title: "studio.new.title", roles: MAKERS, view: New },
  { path: "/studio/avatar/:id", title: "studio.one.title", roles: MAKERS, view: One },
  { path: "/studio/queue", title: "studio.queue.title", roles: ["platform_admin"], menu: { order: 191, icon: "shield" }, view: Queue },
];

