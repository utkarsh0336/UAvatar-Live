import { useEffect, useState, type CSSProperties } from "react";
import type { Me } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Dialog, Icon, keepMath } from "../../kit/ui";
import { Panel } from "./Panel";
import { load, same, STANDARD, useAccess } from "./store";
import "./access.css";

/** The sign of accessibility: a person with open arms in a circle (drawn here, so that it needs no file). */
export function Figure({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="10.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="12" cy="6.6" r="1.7" fill="currentColor" />
      <path d="M6.5 9.4 12 10.6l5.5-1.2M12 10.6v3.6m0 0-2.4 4.8m2.4-4.8 2.4 4.8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/**
 * `<Offered name="access.Button" me={me} />`: the one button on every page (the header of the kit's App.tsx), for captions, text size, contrast,
 * more time and simple mode. `floating`: in a corner, for a page without header, such as the big screen of a class.
 */
export function Button({ me, floating }: { me?: Me; floating?: boolean }) {
  const { t } = useTexts();
  const { settings } = useAccess();
  const [open, setOpen] = useState(false);
  const uid = me?.uid;
  // once for each person, not for each new object of the same person
  useEffect(() => void load(me), [uid]);
  const changed = !same(settings, STANDARD);
  return (
    <>
      <button type="button" className={`ac-button${floating ? " ac-button--floating" : ""}${changed ? " ac-button--on" : ""}`} aria-haspopup="dialog" onClick={() => setOpen(true)}
        title={floating ? t("access.button") : undefined}>
        <Figure />
        <span className="ac-button__name">{t("access.button")}</span>
        {changed && <span className="ks-hidden">{t("access.button_on")}</span>}
      </button>
      <Dialog open={open} title={t("access.title")} onClose={() => setOpen(false)}>
        <Panel close={() => setOpen(false)} student={me?.roles.includes("student")} />
      </Dialog>
    </>
  );
}

/**
 * `<Offered name="access.Captions" text={said} lang="en" who="Eitan" />`: one caption as the person has set it: size, colour, place, a sign that it is spoken.
 * A screen reader reads it only if he chose so: otherwise it would speak over the teacher's voice (M08, 8.1). Captions off: nothing.
 * The place is used by the box around it: the classroom's (.cl-caption) and the preview of /access follow `data-place`.
 */
export function Captions({ text, lang, who }: { text: string; lang?: string; who?: string }) {
  const { t } = useTexts();
  const { settings } = useAccess();
  const c = settings.captions;
  if (!c.on || !text) return null;
  return (
    <p className={`ac-caption ac-caption--${c.colour}`} data-place={c.place} style={{ "--ac-size": c.size } as CSSProperties} lang={lang} dir="auto" aria-hidden={c.read ? undefined : "true"}>
      {c.sounds && (
        <span className="ac-caption__sign" aria-hidden="true" title={who ? t("access.captions.says", { who }) : t("access.captions.speaks")}>
          <Icon name="voice" size={18} />
        </span>
      )}
      {who && <b className="ac-caption__who">{who}: </b>}
      {keepMath(text)}
    </p>
  );
}
