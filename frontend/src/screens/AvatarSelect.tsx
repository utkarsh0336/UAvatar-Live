import { AVATARS, type AvatarProfile } from "../avatars";
import { Portrait } from "../components/Brand";
import { AppHeader } from "../components/AppHeader";

interface Props {
  displayName: string;
  onStart: (avatar: AvatarProfile) => void;
  onSignOut: () => void;
}

export function AvatarSelect({ displayName, onStart, onSignOut }: Props) {
  return (
    <div className="uav-page">
      <AppHeader onSignOut={onSignOut} />
      <main className="uav-container uav-select uav-on-band" aria-labelledby="select-title">
        <p className="uav-eyebrow">{displayName ? `Hi ${displayName}` : "Welcome"}</p>
        <h1 id="select-title" className="uav-page-title">
          Who would you like to talk to?
        </h1>
        <p className="uav-page-lead">Choose an avatar to start a face-to-face call. You'll check your microphone first.</p>

        <ul className="uav-avatar-grid" aria-label="Available avatars">
          {AVATARS.map((a) => (
            <li key={a.id} className="uav-avatar-card">
              <div className="uav-avatar-card__media">
                <Portrait avatar={a} className="uav-avatar-card__img" eager />
                <span className="uav-glass-chip uav-avatar-card__chip" title="Calls are simulated in this preview">
                  Preview avatar
                </span>
              </div>
              <div className="uav-avatar-card__body">
                <h2 className="uav-avatar-card__name">{a.name}</h2>
                <p className="uav-avatar-card__role">{a.role}</p>
                <p className="uav-avatar-card__desc">{a.description}</p>
                <ul className="uav-tags" aria-label="Languages">
                  {a.languages.map((l) => (
                    <li key={l} className="uav-tag">
                      {l}
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="uav-btn uav-btn--primary uav-btn--block"
                  onClick={() => onStart(a)}
                  aria-label={`Start a call with ${a.name}`}
                >
                  Start a call
                </button>
              </div>
            </li>
          ))}
        </ul>
      </main>
    </div>
  );
}
