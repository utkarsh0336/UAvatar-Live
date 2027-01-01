import { useRef, useState } from "react";
import { call, upload, useCall } from "../../kit/api";
import { link, newTab } from "../../kit/router";
import { Ask, Btn, Ic, Line, Lines, None, Note, OnOff, Page, Quiet, Say, Sheet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Check, Wrong } from "../../kit/ui";
import { Bar, home, useDo } from "./simple-parts";

interface Film {
  movement: string;
  clips: number;
  there: boolean;
  on: boolean;
  at: string | null;
  seconds: number;
}
interface Films {
  films: Film[];
  model: boolean;
  trainer: boolean;
}

/** UMaster: a real adult shows a large movement in a short film, and the next avatars follow it. Never tried with the real model yet, and the page says so. */
export function Leads() {
  const { t } = useTexts(), { data, error, again } = useCall<Films>("/studio/leads"), [open, setOpen] = useState<string>();
  const one = data?.films.find((f) => f.movement === open);
  if (error && !data) return <Page title={t("studio.leads.title")} back={home("um")}><Wrong error={error} again={again} /></Page>;
  if (!data) return <Busy />;
  return (
    <Page title={t("studio.leads.title")} back={home("um")}>
      <Note kind="warn" title={t("studio.leads.untried")}>{t("studio.leads.text")}</Note>
      {!data.trainer && <None icon="clock" title={t("studio.away.why")} act={<Btn onClick={again}>{t("kit.again")}</Btn>} />}
      <Lines label={t("studio.leads.title")}>
        {data.films.map((f) => <Line key={f.movement} icon="cam" name={t(`studio.leads.${f.movement}`)} right={<Say kind={f.on ? "good" : f.there ? "info" : "wait"}>{t(f.on ? "studio.leads.on" : f.there ? "studio.leads.there" : "studio.leads.none")}</Say>} onClick={() => setOpen(f.movement)} />)}
      </Lines>
      {one && <OneFilm key={one.movement} f={one} model={data.model} again={again} onClose={() => setOpen(undefined)} />}
    </Page>
  );
}

function OneFilm({ f, model, again, onClose }: { f: Film; model: boolean; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), { wrong, busy, run } = useDo(), [film, setFilm] = useState<File>(), [form, setForm] = useState<File>(), [adult, setAdult] = useState(false), [gone, setGone] = useState(false), [part, setPart] = useState(0);
  const pickFilm = useRef<HTMLInputElement>(null), pickForm = useRef<HTMLInputElement>(null);
  const send = () => void run(async () => {
    await upload("/studio/leads", [film!, form!], { fields: { movement: f.movement, adult: String(adult) }, progress: (share) => setPart(Math.round(share * 100)) });
    again();
  });
  return (
    <Sheet title={t(`studio.leads.${f.movement}`)} width={560} busy={busy} onClose={onClose}
      foot={f.there ? <><Btn kind="ghost" icon="bin" disabled={busy} onClick={() => setGone(true)}>{t("studio.leads.delete")}</Btn><span style={{ flex: "1 1 auto" }} /><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>
        : <Btn kind="primary" icon="upload" disabled={busy || !film || !form || !adult} onClick={send}>{t(busy ? "studio.leads.reads" : "studio.leads.add")}</Btn>}>
      {f.there ? (
        <>
          <Quiet>{t("studio.leads.kept", { at: f.at ? date(f.at) : "" })}</Quiet>
          <OnOff icon="cam" name={t("studio.leads.follow")} sub={t(model ? "studio.leads.follow.text" : "problem.film_model")} on={f.on} disabled={busy || (!model && !f.on)}
            set={(on) => void run(() => call("PATCH", `/studio/leads/${f.movement}`, { on }).then(again))} />
        </>
      ) : (
        <>
          <Quiet>{t("studio.leads.how")}</Quiet>
          <input ref={pickFilm} type="file" accept="video/*" hidden onChange={(e) => setFilm(e.target.files?.[0])} />
          <input ref={pickForm} type="file" accept="application/pdf,image/*" hidden onChange={(e) => setForm(e.target.files?.[0])} />
          <div className="av-row av-row--start">
            <Btn kind={film ? "line" : "soft"} icon={film ? "check" : "cam"} disabled={busy} onClick={() => pickFilm.current?.click()}>{film ? <bdi>{film.name}</bdi> : t("studio.leads.film")}</Btn>
            <Btn kind={form ? "line" : "soft"} icon={form ? "check" : "upload"} disabled={busy} onClick={() => pickForm.current?.click()}>{form ? <bdi>{form.name}</bdi> : t("studio.simple.signed")}</Btn>
            <a className="uav-btn uav-btn--secondary" href={link("/studio/film-form")} {...newTab}><Ic name="print" size={18} />{t("studio.simple.print")}</a>
          </div>
          <Check label={t("studio.leads.adult")} checked={adult} onChange={(e) => setAdult(e.target.checked)} />
          {busy && <Bar wide percent={part} label={t("studio.leads.reads")} />}
        </>
      )}
      <Wrong error={wrong} />
      {gone && <Ask title={t("studio.leads.delete.title")} yes={t("studio.leads.delete")} onYes={() => { setGone(false); void run(() => call("DELETE", `/studio/leads/${f.movement}`)).then((ok) => ok && (onClose(), again())); }} onClose={() => setGone(false)}>{t("studio.leads.delete.text")}</Ask>}
    </Sheet>
  );
}

/** The form that the person in such a film signs. It is another one than that of the photos: this person does not become an avatar. */
export function FilmForm() {
  const { t } = useTexts();
  return (
    <article className="sd-form">
      <div className="sd-form__tools"><Button kind="primary" icon="browser" onClick={() => window.print()}>{t("studio.form.print")}</Button></div>
      <h1>{t("studio.film_form.title")}</h1>
      <p>{t("studio.form.intro")}</p>
      {(["made", "where", "stays", "withdraw"] as const).map((k) => (
        <section key={k}>
          <h2>{t(`studio.form.${k}`)}</h2>
          <p>{t(`studio.film_form.${k}`)}</p>
        </section>
      ))}
      <section>
        <h2>{t("studio.form.agree")}</h2>
        <ul className="sd-form__ticks">
          <li><span aria-hidden="true">☐</span> {t("studio.form.tick.adult")}</li>
          <li><span aria-hidden="true">☐</span> {t("studio.film_form.allow")}</li>
        </ul>
        <dl className="sd-form__lines">{(["name", "date", "sign"] as const).map((k) => <div key={k}><dt>{t(`studio.form.line.${k}`)}</dt><dd /></div>)}</dl>
      </section>
    </article>
  );
}
