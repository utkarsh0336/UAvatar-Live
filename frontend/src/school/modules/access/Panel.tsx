import { useId, type ReactNode } from "react";
import { useTexts } from "../../kit/texts";
import { Button, Check, Icon } from "../../kit/ui";
import { change, SIZES, SPEEDS, standard, TIMES, useAccess, type Captions, type Part } from "./store";

/** 125 % in the way of the language of the page. */
export const percent = (n: number, language: string) => new Intl.NumberFormat(language, { style: "percent" }).format(n);

/** A choice of a few: radio buttons that look like the pills of the website. Arrows move between them, as everywhere. */
function Choice<T extends string | number | null>({ legend, value, options, set, first }: { legend: string; value: T; options: { value: T; label: ReactNode }[]; set: (v: T) => void; first?: boolean }) {
  const group = useId();
  return (
    <fieldset className="ac-choice">
      <legend>{legend}</legend>
      <div className="ac-choice__row">
        {options.map((o) => (
          <label key={String(o.value)} className="ac-option">
            <input type="radio" name={group} checked={o.value === value} onChange={() => set(o.value)} data-first={first && o.value === value ? "" : undefined} />
            <span>{o.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/**
 * Everything a person can choose, at once on the page. Used in the dialog of the button and on the page /access.
 * The ways to answer are kept by the service already (access.settings), but not shown: every page offers all of them to everybody (see M08 status, Next).
 */
export function Panel({ close, page, student }: { close?: () => void; page?: boolean; student?: boolean }) {
  const { t, language } = useTexts();
  const { settings: s, standing, chosen } = useAccess();
  const id = useId();
  const said = { saved: t("access.saved"), failed: t("access.not_saved") };
  const set = (part: Part) => change(part, said); // only what he changed
  const caption = (captions: Partial<Captions>) => set({ captions });
  const waits = standing === "not_saved" || standing === "not_there";
  const sizes = SIZES.map((n) => ({ value: n, label: <span className="ac-size" style={{ fontSize: `${0.8 + (n - 1) * 0.6}em` }}>{percent(n, language)}</span> }));
  return (
    <div className="ac-panel">
      <section className="ac-part" aria-labelledby={`${id}-text`}>
        <h2 id={`${id}-text`}>{t("access.part.text")}</h2>
        <Choice legend={t("access.text_size")} value={s.text_size} options={sizes} set={(text_size) => set({ text_size })} first />
        <Check label={t("access.contrast")} checked={s.contrast} onChange={(e) => set({ contrast: e.target.checked })} />
      </section>

      <section className="ac-part" aria-labelledby={`${id}-captions`}>
        <h2 id={`${id}-captions`}>{t("access.part.captions")}</h2>
        <p className="ac-note ks-more">{t("access.captions.about")}</p>
        <Check label={t("access.captions.on")} checked={s.captions.on} onChange={(e) => caption({ on: e.target.checked })} />
        <fieldset className="ac-group" disabled={!s.captions.on}>
          <legend className="ks-hidden">{t("access.captions.how")}</legend>
          <Choice legend={t("access.captions.size")} value={s.captions.size} options={sizes} set={(size) => caption({ size })} />
          <Choice legend={t("access.captions.colour")} value={s.captions.colour} set={(colour) => caption({ colour })}
            options={(["light", "yellow", "dark"] as const).map((c) => ({ value: c, label: <><i className={`ac-swatch ac-caption--${c}`} aria-hidden="true">Aa</i>{t(`access.colour.${c}`)}</> }))} />
          <Choice legend={t("access.captions.place")} value={s.captions.place} set={(place) => caption({ place })}
            options={(["bottom", "top"] as const).map((p) => ({ value: p, label: t(`access.place.${p}`) }))} />
          <Check label={t("access.captions.sounds")} checked={s.captions.sounds} onChange={(e) => caption({ sounds: e.target.checked })} />
          <Check label={t("access.captions.read")} checked={s.captions.read} onChange={(e) => caption({ read: e.target.checked })} />
        </fieldset>
      </section>

      <section className="ac-part" aria-labelledby={`${id}-time`}>
        <h2 id={`${id}-time`}>{t("access.part.time")}</h2>
        <p className="ac-note ks-more">{t("access.time.about")}</p>
        <Choice legend={t("access.time.legend")} value={s.more_time} set={(more_time) => set({ more_time })}
          options={TIMES.map((n) => ({ value: n, label: t(`access.time.${n === null ? "none" : String(n).replace(".", "_")}`) }))} />
      </section>

      <section className="ac-part" aria-labelledby={`${id}-speech`}>
        <h2 id={`${id}-speech`}>{t("access.part.speech")}</h2>
        <p className="ac-note">{t("access.speech.about")}</p>
        <Choice legend={t("access.speech.legend")} value={s.speech} set={(speech) => set({ speech })}
          options={SPEEDS.map((n) => ({ value: n, label: t(`access.speech.${String(n).replace(".", "_")}`) }))} />
      </section>

      <section className="ac-part" aria-labelledby={`${id}-simple`}>
        <h2 id={`${id}-simple`}>{t("access.part.simple")}</h2>
        <Check label={t("access.simple")} checked={s.simple} onChange={(e) => set({ simple: e.target.checked })} />
        <p className="ac-note">{t("access.simple.about")}</p>
      </section>

      {student && <p className="ac-note">{t("access.private")}</p>}
      <div className="ac-panel__more">
        {/* aria-disabled, not disabled: after the click there is nothing left to take back, and the focus of the keyboard stays here instead of falling out of the panel */}
        <Button onClick={() => chosen && standard({ ...said, saved: t("access.back_done") })} aria-disabled={!chosen || undefined}>{t("access.back")}</Button>
        {!page && <a className="uav-btn uav-btn--ghost" href="#/access" onClick={close}>{t("access.more")}</a>}
      </div>
      {/* in the dialog this line stays in sight: whether it is kept, and the way out */}
      <div className="ac-panel__end">
        <p className={`ac-kept${waits ? " ac-kept--waits" : ""}`} role="status">
          {waits && <Icon name="alert" size={18} />}
          <span>{t(`access.standing.${standing}`)}</span>
        </p>
        {close && <Button kind="primary" onClick={close}>{t("access.done")}</Button>}
      </div>
    </div>
  );
}
