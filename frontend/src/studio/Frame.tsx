import type { ReactNode } from "react";
import { Icon } from "../components/Icon";
import { SiteHeader } from "../home/SiteHeader";
import { useSofia } from "../sofia/Sofia";
import { Shot, type OpenPage, type StudioPage } from "./ui";
import "../home/home.css";
import "./studio.css";

export interface StudioProps {
  page: StudioPage;
  open: OpenPage;
  onHome: () => void;
  onPart: (part: string) => void;
  onStart: () => void;
}
/** Where you are: the avatar, the page, and the page before it. */
export interface Where {
  avatar: string;
  page: string;
  back?: { name: string; page: StudioPage };
}

/** What surrounds every page of the module: the header, a line that says what is real here, and where you are. */
export function Frame({ label, about, where, open, onHome, onPart, onStart, children }: Omit<StudioProps, "page"> & { label: string; about: string; where?: Where; children: ReactNode }) {
  const { talk } = useSofia();
  return (
    <div className="hm hm-choose st">
      <div className="hm-hero__lines" aria-hidden="true" />
      <div className="hm-hero__glow" aria-hidden="true" />
      <SiteHeader home={false} onHome={onHome} onPart={onPart} onStart={onStart} onTalk={() => talk()} />
      <main className="hm-wrap hm-choose__in st-in">
        <p className="st-strip">
          <b>{label}</b>
          <span>{about}</span>
        </p>
        {where && (
          <nav className="st-crumbs" aria-label="Where you are">
            <button type="button" className="hm-round" onClick={() => open(where.back?.page ?? { at: "start" })} aria-label={where.back ? `Back to: ${where.back.name}` : "Back to my avatars"}>
              <Icon name="arrowLeft" size={16} />
            </button>
            <ol>
              <li>
                <button type="button" onClick={() => open({ at: "start" })}>
                  My avatars
                </button>
              </li>
              <li>{where.avatar || "New avatar"}</li>
              <li aria-current="page">{where.page}</li>
            </ol>
          </nav>
        )}
        {children}
      </main>
    </div>
  );
}

const STEPS: [string, string][] = [
  ["Upload", "One clear front photo is enough to start. Eight or more are better."],
  ["Train", "One button. You see a first live version after 15 minutes."],
  ["Approve", "You watch a sample lesson. Nothing goes live without your yes."],
];
/** One avatar in the list: its face, its state, and what its button does. */
export interface Card {
  id: string;
  name: string;
  face: ReactNode;
  stage: "draft" | "training" | "check" | "ready";
  state: string;
  action: string;
  page: StudioPage;
}

/** The first page: what the module does, and my avatars. */
export function Start({ cards, onNew, open, children }: { cards: Card[]; onNew: () => void; open: OpenPage; children: ReactNode }) {
  const { talk } = useSofia();
  return (
    <>
      <section className="st-start" aria-labelledby="studio-title">
        <div>
          <p className="hm-eyebrow">Custom module</p>
          <h1 id="studio-title">Create your own avatar</h1>
          <p className="hm-lead">Upload photos. The module trains the look, the movements, the voice and the lips. You approve the result.</p>
          <div className="hm-actions">
            <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onNew}>
              New avatar
              <Icon name="arrowRight" size={16} />
            </button>
            <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={() => talk("Can I have an avatar of my own?")}>
              Ask Sofia about it
            </button>
          </div>
        </div>
        <figure className="hm-call st-example">
          <div className="hm-call__picture">
            <Shot file="lesson/eitan-4-points.jpg" alt="Eitan, an AI teacher, points at the smart board: x = 5" eager />
            <span className="hm-chip hm-call__left">Example: Eitan</span>
            <span className="hm-chip hm-call__right">AI avatar</span>
          </div>
          <figcaption className="hm-call__note">
            <b>3 h</b>
            <span>for one avatar, estimate</span>
          </figcaption>
        </figure>
      </section>

      <ol className="hm-ways st-three">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="hm-way">
            <span className="st-number" aria-hidden="true">
              {i + 1}
            </span>
            <h2>{title}</h2>
            <p>{text}</p>
          </li>
        ))}
      </ol>

      <section className="st-mine" aria-labelledby="mine-title">
        <h2 id="mine-title">My avatars</h2>
        <ul className="hm-people">
          {cards.map((c) => (
            <li key={c.id} className="hm-person">
              <div className="hm-person__picture">
                {c.face}
                <span className="hm-chip st-stage" data-stage={c.stage}>
                  {c.state}
                </span>
              </div>
              <div className="hm-person__text">
                <h3>{c.name || "New avatar"}</h3>
                <p>Teacher</p>
                <button type="button" className="hm-btn hm-btn--line" onClick={() => open(c.page)} aria-label={`${c.action}: ${c.name || "New avatar"}`}>
                  {c.action}
                </button>
              </div>
            </li>
          ))}
          <li>
            <button type="button" className="st-new" onClick={onNew}>
              <span className="hm-tile">
                <Icon name="plus" size={20} />
              </span>
              New avatar
            </button>
          </li>
        </ul>
        <p className="hm-tiny hm-tiny--left">{children}</p>
      </section>
    </>
  );
}
