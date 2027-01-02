import type { CSSProperties } from "react";
import { standIn, useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Pill, Wrong } from "../../kit/ui";
import { LESSON, pageFor, STATES, useLookThere, type State } from "./common";

export interface Part {
  number: number;
  state: State;
  done: number;
  total: number;
  there: boolean;
  paths: string[];
}
export interface ModuleCard extends Part {
  parts: Part[];
}

const two = (n: number) => String(n).padStart(2, "0");

/** 17.2: sixteen cards. Each says honestly what its own status file says, and opens only pages that are there. */
export function Modules({ me }: { me: Me }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<ModuleCard[]>("/home/modules");
  const look = useLookThere();
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const count = (s: State) => data.filter((c) => c.state === s).length;
  return (
    <div className="ho">
      <section className="ho-intro">
        <p className="ho-eyebrow">{t("home.modules.eyebrow")}</p>
        <h1 className="ho-display">{t("home.modules.title")}</h1>
        <p className="ho-lead">{t("home.modules.lead")}</p>
        <ul className="ho-legend" aria-label={t("home.modules.legend")}>
          {(["works", "practice", "building"] as State[]).filter((s) => count(s) > 0).map((s) => (
            <li key={s}>
              <Pill kind={STATES[s]}>{t(`home.state.${s}`)}</Pill>
              <span>{t("home.number", { n: count(s) })}</span>
            </li>
          ))}
        </ul>
      </section>
      <ol className="ho-mods">
        {data.map((card, i) => (
          <li key={card.number} style={{ "--i": i } as CSSProperties}>
            <ModuleView card={card} me={me} look={card.number === 1 && look} />
          </li>
        ))}
      </ol>
    </div>
  );
}

function ModuleView({ card, me, look }: { card: ModuleCard; me: Me; look?: boolean }) {
  const { t } = useTexts();
  const opens = card.state === "building" ? [] : card.paths.map((p) => pageFor(p, me)).filter((p) => !!p).slice(0, 1); // the page of this person, the first that fits
  const lesson = card.number === 1 && LESSON && card.parts.find((p) => p.number === 20)?.there;
  return (
    <article className={`ho-mod ho-mod--${card.state}`} aria-labelledby={`ho-mod-${card.number}`}>
      <header>
        <span className="ho-mod__no" aria-hidden="true">{two(card.number)}</span>
        <Pill kind={STATES[card.state]}>{t(`home.state.${card.state}`)}</Pill>
      </header>
      <h2 id={`ho-mod-${card.number}`}>
        <span className="ks-hidden">{t("home.modules.number", { n: card.number })} </span>
        {t(`home.m.${card.number}.title`)}
      </h2>
      <p>{t(`home.m.${card.number}.about`)}</p>
      <Progress done={card.done} total={card.total} unit={card.number === 1 ? "home.modules.prompts" : "home.modules.tasks"} />
      {card.parts.length > 0 && (
        <ul className="ho-mod__parts">
          {card.parts.map((part) => (
            <li key={part.number}>
              <span>
                <b>{t(`home.part.${part.number}`)}</b> <span className="ho-quiet">{t("home.modules.part_no", { n: part.number })}</span>
              </span>
              <PartLink part={part} me={me} />
            </li>
          ))}
        </ul>
      )}
      <div className="ho-mod__open">
        {opens.map((p) => (
          <a key={p!.path} className="ho-textlink" href={link(p!.path)}>
            {t("home.modules.open", { page: t(p!.title) })} <span className="ks-flip" aria-hidden="true">→</span>
          </a>
        ))}
        {lesson && (
          <a className="ho-textlink" href={LESSON}>
            {t("home.modules.lesson")} <span className="ks-flip" aria-hidden="true">→</span>
          </a>
        )}
        {look && <LookLink me={me} />}
        {!opens.length && !lesson && !look && <ForOthers card={card} me={me} />}
      </div>
    </article>
  );
}

/** The private page "His look": UAvatar's admin opens it, everybody else opens it as him, like the links of the show. */
function LookLink({ me }: { me: Me }) {
  const { t } = useTexts();
  if (me.roles.includes("platform_admin"))
    return <a className="ho-textlink" href={link("/home/look")}>{t("home.look.title")} <span className="ks-flip" aria-hidden="true">→</span></a>;
  const open = () => {
    standIn.set("platform@uavatar");
    window.location.hash = "/home/look";
    window.location.reload();
  };
  return <Button small onClick={open}>{t("home.look.as", { person: t("home.person.platform") })}</Button>;
}

const EVERYBODY: Me["roles"] = ["teacher", "student", "school_admin", "guardian", "platform_admin"];
const STAND_IN: Record<string, [string, string]> = { teacher: ["teacher", "teacher"], student: ["student1", "student"], school_admin: ["admin", "admin"], guardian: ["parent", "parent"], platform_admin: ["platform", "platform"] };

/** A module whose pages are for other people: in a practice school one click opens it as one of them; otherwise the card says for whom it is. */
function ForOthers({ card, me }: { card: ModuleCard; me: Me }) {
  const { t } = useTexts();
  const page = card.state === "building" ? null : card.paths.map((p) => pageFor(p, { ...me, roles: EVERYBODY })).find((p) => !!p);
  const role = page?.roles.find((r) => STAND_IN[r]);
  if (!page || !role) return <span className="ho-quiet">{t(card.state === "building" ? "home.modules.not_yet" : "home.modules.no_page")}</span>;
  const [name, key] = STAND_IN[role], person = t(`home.person.${key}`), here = standIn.get().split("@")[1];
  const school = here === "uavatar" ? "cedar" : here; // UAvatar's admin has no school: the school of the show, Cedar Hill
  if (!school) return <span className="ho-quiet">{t("home.modules.for_others", { person })}</span>;
  const open = () => {
    standIn.set(`${name}@${role === "platform_admin" ? "uavatar" : school}`);
    window.location.hash = page.path;
    window.location.reload();
  };
  return <Button small onClick={open} aria-describedby={`ho-mod-${card.number}`}>{t("home.show.open_as", { person })}</Button>;
}

function PartLink({ part, me }: { part: Part; me: Me }) {
  const { t } = useTexts();
  const page = part.state === "building" ? null : part.paths.map((p) => pageFor(p, me)).find((p) => !!p);
  if (page) return <a className="ho-textlink" href={link(page.path)}>{t("home.modules.open_short")} <span className="ks-flip" aria-hidden="true">→</span></a>;
  return <Pill kind={STATES[part.state]}>{t(`home.state.${part.state}`)}</Pill>;
}

function Progress({ done, total, unit }: { done: number; total: number; unit: string }) {
  const { t } = useTexts();
  const share = total ? Math.round((100 * done) / total) : 0;
  return (
    <div className="ho-progress">
      <span className="ho-progress__bar" aria-hidden="true"><span style={{ inlineSize: `${share}%` }} /></span>
      <span>{t(unit, { done, total })}</span>
    </div>
  );
}
