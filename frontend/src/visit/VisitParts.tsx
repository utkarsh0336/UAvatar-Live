import type { AvatarProfile } from "../avatars";
import { Portrait } from "../components/Brand";
import { Dialog } from "../components/Dialog";
import { useState } from "react";
import type { Tongue } from "../session/types";
import { apart, firstTongue, keepTongue, looks, OWN_NAME, pageIn, say } from "./words";
import { callLine, contactParts, sheetLines } from "./visit";
import "./visit.css";

/** The avatars that any visitor may call. */
export function VisitCards({ avatars, video, callS, onCall }: { avatars: AvatarProfile[]; video: (id: string) => boolean; callS: number; onCall: (id: string) => void }) {
  return (
    <ul className="vs-cards">
      {avatars.map((a) => (
        <li key={a.id} className="hm-person vs-card">
          <div className="vs-card__picture">
            <Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} />
            <span className="hm-chip vs-card__chip">AI avatar</span>
          </div>
          <div className="vs-card__text">
            <h3>{a.name}</h3>
            <p>{callLine(video(a.id), callS)}</p>
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={() => onCall(a.id)}>
              Talk to {a.name}
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** What a visitor has to know before the call, and where the server can begin in more than one language, the choice of it. */
export function VisitSheet({ avatar, rented, languages, onClose, onStart }: { avatar?: AvatarProfile; rented?: boolean; languages?: Tongue[]; onClose: () => void; onStart: () => void }) {
  const [chosen, choose] = useState<Tongue | null>(null), tongue = chosen ?? firstTongue(languages), t = (english: string) => say(tongue, english, avatar?.name);
  return (
    <Dialog open={!!avatar} title={apart(tongue, t(`Talk to ${avatar?.name ?? ""}`))} onClose={onClose} {...(tongue !== "en" && { closeLabel: t("Close") })}>
      <div className="uav-dialog__text" {...pageIn(tongue)}>
        {!!languages?.length && (
          <fieldset className="vs-tongues">
            <legend>{t("Language")}</legend>
            {languages.map((l) => (
              <label key={l} {...looks(l, OWN_NAME[l])}>
                <input type="radio" name="vs-tongue" checked={l === tongue} onChange={() => (keepTongue(l), choose(l))} />
                <span>{OWN_NAME[l]}</span>
              </label>
            ))}
          </fieldset>
        )}
        {sheetLines(rented).map((line) => <p key={line}>{t(line)}</p>)}
        <button type="button" className="uav-btn uav-btn--primary uav-btn--block" onClick={onStart} data-first>
          {t("Start the call")}
        </button>
      </div>
    </Dialog>
  );
}

export function Contact({ lines }: { lines: string[] }) {
  if (!lines.length) return null;
  return (
    <address className="vs-contact">
      {lines.map((line) => (
        <p key={line}>
          {contactParts(line).map((p, i) => (p.href ? <a key={i} href={p.href}>{p.text}</a> : p.text))}
        </p>
      ))}
    </address>
  );
}
