import type { AvatarProfile } from "../avatars";
import { Portrait } from "../components/Brand";
import { Dialog } from "../components/Dialog";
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

/** What a visitor has to know before the call. */
export function VisitSheet({ avatar, rented, onClose, onStart }: { avatar?: AvatarProfile; rented?: boolean; onClose: () => void; onStart: () => void }) {
  return (
    <Dialog open={!!avatar} title={`Talk to ${avatar?.name ?? ""}`} onClose={onClose}>
      <div className="uav-dialog__text">
        {sheetLines(rented).map((line) => <p key={line}>{line}</p>)}
        <button type="button" className="uav-btn uav-btn--primary uav-btn--block" onClick={onStart} data-first>
          Start the call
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
