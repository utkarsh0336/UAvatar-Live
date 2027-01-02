import { Here } from "./Own";
import type { CSSProperties, ReactNode } from "react";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import type { Language } from "../../kit/texts-core";
import { Icon, keepMath, Notice, Wrong } from "../../kit/ui";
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
  tries: Record<Language, string[]>;
  most_letters: number;
  most_questions: number;
  keep_days: number;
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

/** Eitan's name in the letters of the page, as he writes it himself; the name of any other teacher as the lesson gives it. */
export const named = (teacher: string, t: (key: string) => string) => (teacher === "Eitan" ? t("professions.how.name") : teacher);
export const picture = (name: string) => `/school-api/professions/demo/picture/${encodeURIComponent(name)}`;
type Name = "education" | "sales" | "professional";
const AREAS: { name: Name; icon: IconName; features: IconName[] }[] = [
  { name: "education", icon: "layout", features: ["layout", "shield", "voice", "check", "signal", "user"] },
  { name: "sales", icon: "chat", features: ["mic", "hand", "play", "chat", "shield"] },
  { name: "professional", icon: "user", features: ["chat", "user", "info", "sparkle"] },
];

/** The look of the website: grid lines, the violet glow, the eyebrow, the big heading with its violet words, the small line under the buttons. */
function Hero({ me, eyebrow, title, bright, lead, children, side }: { me: Me; eyebrow: string; title: string; bright?: string; lead: string; children: ReactNode; side?: ReactNode }) {
  const { t } = useTexts();
  return (
    <section className={`pr-hero${side ? "" : " pr-hero--plain"}`}>
      <div className="pr-hero__lines" aria-hidden="true" />
      <div className="pr-hero__glow" aria-hidden="true" />
      <div className="pr-hero__text">
        <p className="pr-eyebrow">{eyebrow}</p>
        <h1 className="pr-display">{title}{bright && <> <em>{bright}</em></>}</h1>
        <p className="pr-lead">{lead}</p>
        <div className="pr-hero__do">{children}</div>
        <p className="pr-print">{t(me.roles.length ? "professions.print.signed_in" : "professions.print")}</p>
      </div>
      {side && <div className="pr-hero__side">{side}</div>}
    </section>
  );
}

/** The title of the sample lesson in the language of the page; a lesson that has no text of ours keeps its own. */
export const titled = (lesson: Lesson, t: (key: string) => string) => (lesson.id === "equation-1" ? t("professions.lesson.equation-1") : lesson.title);

/** The AI teacher as on the cards of the website: his face, made by a computer, a chip that says AI, his name on a shade. */
export function Portrait({ lesson, away }: { lesson?: Lesson; away?: boolean }) {
  const { t } = useTexts();
  if (away) return <p className="pr-portrait pr-portrait--away">{t("professions.portrait.none")}</p>;
  if (!lesson) return <div className="pr-portrait pr-portrait--wait" />;
  if (!lesson.pictures.length) return <p className="pr-portrait pr-portrait--away">{t("professions.portrait.none")}</p>;
  return (
    <a className="pr-portrait" href={link("/professions/demo")}>
      <img src={picture(lesson.pictures[0])} alt="" />
      <span className="pr-chip"><span className="pr-dot" aria-hidden="true" />{t("professions.portrait.chip")}</span>
      <span className="pr-portrait__text">
        <b>{named(lesson.teacher, t)}</b>
        <span>{keepMath(t("professions.portrait.lesson", { title: titled(lesson, t) }))}</span>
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
  const { t, language } = useTexts();
  const numbers = useCall<Numbers>("/professions/numbers"), lesson = useCall<Lesson>("/professions/demo");
  // every one of them comes from the service; before the first demo class of the week there is nothing to count, and four zeros say nothing
  const facts = numbers.data?.week ? (["week", "finished", "questions", "steps"] as const).map((key) => [key, numbers.data![key]] as const) : [];
  return (
    <div className="pr">
      <Hero me={me} eyebrow={t("professions.eyebrow")} title={t("professions.hero.title")} bright={t("professions.hero.bright")} lead={t("professions.hero.lead")} side={<Portrait lesson={lesson.data} away={!!lesson.error} />}>
        <Next me={me} />
      </Hero>
      <Wrong error={numbers.error ?? lesson.error} again={() => (numbers.again(), lesson.again())} />
      {facts.length > 0 && <section aria-labelledby="pr-facts">
        <h2 id="pr-facts" className="pr-eyebrow pr-eyebrow--muted">{t("professions.facts")}</h2>
        <dl className="pr-facts">
          {facts.map(([key, n], i) => (
            <div key={key} style={{ "--i": i } as CSSProperties}>
              <dt>{t(`professions.facts.${key}`)}</dt>
              <dd>{new Intl.NumberFormat(language).format(n)}</dd>
            </div>
          ))}
        </dl>
      </section>}
      <section className="pr-section" aria-labelledby="pr-areas">
        <div className="pr-head pr-head--center">
          <p className="pr-eyebrow">{t("professions.areas.eyebrow")}</p>
          <h2 id="pr-areas" className="pr-h2">{t("professions.areas")}</h2>
        </div>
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
      <How />
      <Notice kind="info" title={t("professions.note")}><p>{t("professions.note.text")}</p></Notice>
    </div>
  );
}

/** The dark part of the website, for the demo class: three steps, and two answers as he gives them (school/modules/professions/tests/test_answers.py compares them). */
function How() {
  const { t } = useTexts();
  return (
    <section className="pr-dark" aria-labelledby="pr-how">
      <div className="pr-head">
        <p className="pr-eyebrow">{t("professions.demo.title")}</p>
        <h2 id="pr-how" className="pr-h2">{t("professions.how")}</h2>
        <ol className="pr-steps">
          {["1", "2", "3"].map((n) => <li key={n}><p><strong>{t(`professions.how.${n}`)}</strong> {keepMath(t(`professions.how.${n}.text`))}</p></li>)}
        </ol>
        <div className="pr-hero__do"><a className="uav-btn uav-btn--primary" href={link("/professions/demo")}>{t("professions.try")}<Icon name="arrowRight" size={18} /></a></div>
      </div>
      <dl className="pr-script">
        {["1", "2"].map((n) => (
          <div key={n}>
            <dt className="pr-script__you">{t("professions.demo.you")}</dt>
            <dd><bdi>{keepMath(t(`professions.how.q${n}`))}</bdi></dd>
            <dt>{t("professions.demo.teacher", { name: t("professions.how.name") })}</dt>
            <dd><bdi>{keepMath(t(`professions.how.a${n}`))}</bdi></dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Area({ name, me }: { name: Name; me: Me }) {
  const { t } = useTexts();
  const area = AREAS.find((a) => a.name === name)!;
  const lesson = useCall<Lesson>(name === "education" ? "/professions/demo" : "");
  return (
    <div className="pr">
      <Hero me={me} eyebrow={t("professions.eyebrow")} title={t(`professions.${name}.title`)} lead={t(`professions.${name}.lead`)} side={name === "education" ? <Portrait lesson={lesson.data} away={!!lesson.error} /> : undefined}>
        <Next me={me} />
      </Hero>
      <Wrong error={lesson.error} again={lesson.again} />
      <Notice kind={name === "professional" ? "warning" : "info"} title={t(`professions.${name}.now`)}><p>{t(`professions.${name}.now.text`)}</p></Notice>
      <section className="pr-section" aria-labelledby="pr-features">
        <div className="pr-head">
          <p className="pr-eyebrow">{t(`professions.${name}.title`)}</p>
          <h2 id="pr-features" className="pr-h2">{t(`professions.${name}.features`)}</h2>
        </div>
        <ul className="pr-features">
          {area.features.map((icon, i) => (
            <li key={i} className="pr-feature">
              <span className="pr-icon"><Icon name={icon} size={20} /></span>
              <h3>{t(`professions.${name}.f${i + 1}`)}</h3>
              <p>{t(`professions.${name}.f${i + 1}.text`)}</p>
            </li>
          ))}
        </ul>
      </section>
      {name === "professional" && <Here />}
      {name === "professional" && me?.roles.includes("platform_admin") && <div className="ks-row"><a className="uav-btn uav-btn--primary" href={link("/professions/own")}>{t("professions.own.title")}</a></div>}
      <Others not={name} />
    </div>
  );
}

/** The way to the other pages: on a phone it is the only one, the header has no place for them. */
export function Others({ not }: { not?: Name }) {
  const { t } = useTexts();
  return (
    <nav className="pr-others" aria-label={t("professions.areas")}>
      {AREAS.filter((a) => a.name !== not).map((a) => (
        <a key={a.name} className="pr-other" href={link(`/professions/${a.name}`)}><Icon name={a.icon} size={20} />{t(`professions.${a.name}.title`)}<Icon name="arrowRight" size={16} /></a>
      ))}
    </nav>
  );
}
