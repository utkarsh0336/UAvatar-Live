import type { CSSProperties, ReactNode } from "react";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Icon, Notice, Wrong } from "../../kit/ui";
import type { IconName } from "../../../components/Icon";

/** What the service says about the demo class (school/modules/professions/api.py). */
export interface Numbers {
  week: number;
  finished: number;
  questions: number;
  steps: number;
  minutes: number;
}
export interface Lesson {
  id: string;
  title: string;
  teacher: string;
  language: string;
  minutes: number;
  steps: Step[];
  tries: string[];
  voice: "practice" | "none";
  pictures: string[];
}
export interface Step {
  id: string;
  event: string;
  say: string;
  sound: string;
  seconds: number;
  line: number | null;
  parts: { say: string; write: string; at: number; write_seconds: number }[];
  target: string;
  wait: number;
}

export const picture = (name: string) => `/school-api/professions/demo/picture/${encodeURIComponent(name)}`;
type Name = "education" | "sales" | "professional";
const AREAS: { name: Name; icon: IconName; features: IconName[] }[] = [
  { name: "education", icon: "layout", features: ["layout", "shield", "voice", "check", "signal", "user"] },
  { name: "sales", icon: "chat", features: ["mic", "hand", "play", "chat", "shield"] },
  { name: "professional", icon: "user", features: ["chat", "user", "info", "sparkle"] },
];

/** The look of the website: grid lines, the violet glow, the eyebrow, the big heading. */
function Hero({ eyebrow, title, lead, children, side }: { eyebrow: string; title: string; lead: string; children: ReactNode; side?: ReactNode }) {
  return (
    <section className={`pr-hero${side ? "" : " pr-hero--plain"}`}>
      <div className="pr-hero__lines" aria-hidden="true" />
      <div className="pr-hero__glow" aria-hidden="true" />
      <div className="pr-hero__text">
        <p className="pr-eyebrow">{eyebrow}</p>
        <h1 className="pr-display">{title}</h1>
        <p className="pr-lead">{lead}</p>
        <div className="pr-hero__do">{children}</div>
      </div>
      {side && <div className="pr-hero__side">{side}</div>}
    </section>
  );
}

/** The AI teacher as on the cards of the website: his real face, a chip that says AI, his name on a shade. */
export function Portrait({ lesson }: { lesson?: Lesson }) {
  const { t } = useTexts();
  if (!lesson) return <div className="pr-portrait pr-portrait--wait" />;
  if (!lesson.pictures.length) return <p className="pr-portrait pr-portrait--away">{t("professions.portrait.none")}</p>;
  return (
    <a className="pr-portrait" href={link("/professions/demo")}>
      <img src={picture(lesson.pictures[0])} alt="" />
      <span className="pr-chip"><span className="pr-dot" aria-hidden="true" />{t("professions.portrait.chip")}</span>
      <span className="pr-portrait__text">
        <b>{lesson.teacher}</b>
        <span>{t("professions.portrait.lesson", { title: lesson.title })}</span>
        <span className="pr-portrait__go"><Icon name="play" size={16} />{t("professions.try")}</span>
      </span>
    </a>
  );
}

/** The next steps: the demo class always; for a signed-in person all modules, for a visitor the sign-in. */
function Next({ me, primary = true }: { me: Me; primary?: boolean }) {
  const { t } = useTexts();
  return (
    <>
      <a className={`uav-btn uav-btn--${primary ? "primary" : "secondary"}`} href={link("/professions/demo")}><Icon name="play" size={18} />{t("professions.try")}</a>
      {me.roles.length > 0
        ? <a className="uav-btn uav-btn--secondary" href={link("/home/modules")}><Icon name="layout" size={18} />{t("professions.all_modules")}</a>
        : <a className="uav-btn uav-btn--secondary" href={link("/")}><Icon name="user" size={18} />{t("kit.sign_in")}</a>}
    </>
  );
}

export function Overview({ me }: { me: Me }) {
  const { t } = useTexts();
  const numbers = useCall<Numbers>("/professions/numbers"), lesson = useCall<Lesson>("/professions/demo");
  const facts: [string, number | undefined][] = [["week", numbers.data?.week], ["questions", numbers.data?.questions], ["steps", numbers.data?.steps], ["languages", 3]];
  return (
    <div className="pr">
      <Hero eyebrow={t("professions.eyebrow")} title={t("professions.hero.title")} lead={t("professions.hero.lead")} side={<Portrait lesson={lesson.data} />}>
        <Next me={me} />
      </Hero>
      <Wrong error={numbers.error ?? lesson.error} again={() => (numbers.again(), lesson.again())} />
      <section aria-labelledby="pr-facts">
        <h2 id="pr-facts" className="pr-eyebrow pr-eyebrow--muted">{t("professions.facts")}</h2>
        <dl className="pr-facts">
          {facts.map(([key, n], i) => (
            <div key={key} style={{ "--i": i } as CSSProperties}>
              <dt>{t(`professions.facts.${key}`)}</dt>
              <dd>{n === undefined ? "–" : new Intl.NumberFormat().format(n)}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="pr-section" aria-labelledby="pr-areas">
        <h2 id="pr-areas" className="pr-h2">{t("professions.areas")}</h2>
        <ul className="pr-areas">
          {AREAS.map((a, i) => (
            <li key={a.name} style={{ "--i": i } as CSSProperties}>
              <a className="pr-area" href={link(`/professions/${a.name}`)}>
                <span className="pr-icon"><Icon name={a.icon} size={24} /></span>
                <b>{t(`professions.${a.name}.title`)}</b>
                <span>{t(`professions.${a.name}.short`)}</span>
                <span className="pr-area__go">{t("professions.open", { name: t(`professions.${a.name}.title`) })} <Icon name="arrowRight" size={16} /></span>
              </a>
            </li>
          ))}
        </ul>
      </section>
      <Notice kind="info" title={t("professions.note")}><p>{t("professions.note.text")}</p></Notice>
    </div>
  );
}

export function Area({ name, me }: { name: Name; me: Me }) {
  const { t } = useTexts();
  const area = AREAS.find((a) => a.name === name)!;
  return (
    <div className="pr">
      <Hero eyebrow={t("professions.eyebrow")} title={t(`professions.${name}.title`)} lead={t(`professions.${name}.lead`)}>
        <Next me={me} />
      </Hero>
      <ul className="pr-features">
        {area.features.map((icon, i) => (
          <li key={i} className="pr-feature" style={{ "--i": i } as CSSProperties}>
            <span className="pr-icon"><Icon name={icon} size={22} /></span>
            <h2>{t(`professions.${name}.f${i + 1}`)}</h2>
            <p>{t(`professions.${name}.f${i + 1}.text`)}</p>
          </li>
        ))}
      </ul>
      {name !== "education" && <Notice kind={name === "sales" ? "info" : "warning"} title={t(`professions.${name}.now`)}><p>{t(`professions.${name}.now.text`)}</p></Notice>}
      <nav className="pr-others" aria-label={t("professions.areas")}>
        {AREAS.filter((a) => a.name !== name).map((a) => (
          <a key={a.name} className="pr-other" href={link(`/professions/${a.name}`)}><Icon name={a.icon} size={20} />{t(`professions.${a.name}.title`)}<Icon name="arrowRight" size={16} /></a>
        ))}
      </nav>
    </div>
  );
}
