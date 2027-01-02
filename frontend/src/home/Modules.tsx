import { AVATARS, TEACHERS, visitAvatars, type AvatarProfile } from "../avatars";
import { Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { EDUCATION, EducationSignIn } from "./EducationSignIn";
import { JARVIS, moduleCards, type ModuleId } from "./moduleCards";

/** Who is called from a module card needs no second card below. */
export const ON_MODULES = ["nancy", JARVIS];

/** Who stands on which card, and the part of the picture that a square shows. Eitan stands on the left of his picture, with the board beside him. */
const FACES: Record<ModuleId, [AvatarProfile, string]> = {
  sales: [AVATARS[0], "50% 50%"],
  education: [TEACHERS[1], "8% 50%"],
  training: [visitAvatars([JARVIS])[0], "50% 50%"],
};

/** Sales, Education, Training: one large card each. `line` says under a card what its call is ("Live video call with an AI avatar, 2 minutes"). */
export function Modules({ open, video, line, onCall, onAsk, onAvatars }: { open?: string[]; video: (id: string) => boolean; line?: (id: string) => string; onCall: (id: string) => void; onAsk: () => void; onAvatars: () => void }) {
  return (
    <ul className="hm-modules">
      {moduleCards(open, !!EDUCATION, video).map((m) => {
        const [avatar, position] = FACES[m.id];
        return (
          <li key={m.id} className="hm-module" data-module={m.id}>
            <div className="hm-module__picture">
              <Portrait avatar={avatar} className="hm-photo" position={position} alt={`${m.who}, an AI avatar`} />
              <span className="hm-chip hm-module__state">
                {m.live && <span className="hm-red" aria-hidden="true" />}
                {m.state}
              </span>
              <span className="hm-chip hm-module__who">{m.who} · AI avatar</span>
            </div>
            <div className="hm-module__text">
              <h3>{m.title}</h3>
              <p>{m.text}</p>
              {m.go === "call" && line && <p className="hm-module__line">{line(avatar.id)}</p>}
              {m.go === "sign-in" ? (
                <EducationSignIn className="hm-module__edu" />
              ) : (
                <button type="button" className="hm-btn hm-btn--main" onClick={() => (m.go === "call" ? onCall(avatar.id) : m.go === "ask" ? onAsk() : onAvatars())}>
                  {m.go === "call" ? `Talk to ${m.who}` : m.go === "ask" ? "Ask Sofia about it" : "See all avatars"}
                  <Icon name="arrowRight" size={15} />
                </button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
