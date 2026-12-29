import { use } from "react";
import { AVATARS, type AvatarProfile } from "../avatars";
import { Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { OwnArt } from "../home/art";
import { Calls } from "../home/calls";
import { SiteHeader } from "../home/SiteHeader";
import { SOFIA_CREDITS, SofiaPicture, useSofia } from "../sofia/Sofia";
import "../home/home.css";

interface Props {
  /** The avatars of the public calls, when they are switched on. */
  avatars?: AvatarProfile[];
  onStart: (avatar: AvatarProfile) => void;
  onHome: () => void;
  /** Opens the home page at one of its parts. */
  onPart: (part: string) => void;
  /** Opens the custom module for an own avatar. */
  onCreate: () => void;
}

export function AvatarSelect({ avatars = AVATARS, onStart, onHome, onPart, onCreate }: Props) {
  const { talk, talking, end } = useSofia();
  const t = use(Calls);
  return (
    <div className="hm hm-choose">
      <div className="hm-hero__lines" aria-hidden="true" />
      <div className="hm-hero__glow" aria-hidden="true" />
      <SiteHeader home={false} onHome={onHome} onPart={onPart} onStart={() => onStart(AVATARS[0])} onTalk={() => talk()} />
      <main className="hm-wrap hm-choose__in" aria-labelledby="select-title">
        <p className="hm-eyebrow">Avatars</p>
        <h1 id="select-title">Who would you like to talk to?</h1>
        <p className="hm-lead">{avatars === AVATARS ? "Choose an avatar to start a live voice call." : "Choose an avatar to start a live call."} You'll check your microphone first.</p>

        <ul className="hm-people" aria-label="Available avatars">
          {avatars.map((a) => (
            <li key={a.id} className="hm-person uav-avatar-card">
              <div className="hm-person__picture">
                <Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} eager />
                <span className="hm-chip">
                  <span className="hm-red" aria-hidden="true" />
                  {avatars === AVATARS ? "AI avatar · Voice call" : "AI avatar"}
                </span>
              </div>
              <div className="hm-person__text">
                <h2>{a.name}</h2>
                <p className="hm-person__role">{a.role}</p>
                <p>{t.about(a.description)}</p>
                <ul className="hm-person__tags" aria-label="Languages">
                  {a.languages.map((l) => (
                    <li key={l}>{l}</li>
                  ))}
                </ul>
                <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={() => onStart(a)} aria-label={`Start a call with ${a.name}`}>
                  Start a call
                </button>
              </div>
            </li>
          ))}
          <li className="hm-person">
            <div className="hm-person__picture">
              <SofiaPicture alt="Sofia, an AI avatar" />
              <span className="hm-chip">AI avatar · On this site</span>
            </div>
            <div className="hm-person__text">
              <h2>Sofia</h2>
              <p className="hm-person__role">Guide on this site</p>
              <p>Sofia shows you around and can answer other questions when live AI is on. She is free and needs no call.</p>
              <ul className="hm-person__tags" aria-label="Languages">
                <li>English</li>
              </ul>
              <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={talking ? end : () => talk()}>
                {talking ? "End the talk" : "Talk to Sofia"}
              </button>
            </div>
          </li>
        </ul>
        <section className="hm-panel hm-choose__own" aria-labelledby="own-title">
          <span className="hm-choose__art" aria-hidden="true">
            <OwnArt />
          </span>
          <div className="hm-panel__text">
            <h2 id="own-title">Create your own avatar</h2>
            <p>Upload photos, choose a voice and approve the result. You can try every step today as a preview.</p>
          </div>
          <button type="button" className="hm-btn hm-btn--line" onClick={onCreate}>
            Try the steps <Icon name="arrowRight" size={15} />
          </button>
        </section>
        <p className="hm-choose__foot">
          {avatars.map((a) => a.name).join(", ")} and Sofia are AI avatars.{" "}
          <a href={SOFIA_CREDITS} target="_blank" rel="noopener">
            Credits and licences
          </a>
        </p>
      </main>
    </div>
  );
}
