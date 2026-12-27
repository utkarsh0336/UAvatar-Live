import { standIn, useCall } from "../../kit/api";
import { PAGES, type Me } from "../../kit/pages";
import { go, link, useAddress } from "../../kit/router";
import { setLanguage, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Button, Pill, Wrong } from "../../kit/ui";
import { CutClip } from "./Clip";
import { pageFor, STATES, useLookThere, useTeacher, useTeacherName, type State } from "./common";

interface ShowLink {
  module: number;
  path: string;
  person: string;
  state: State;
}
interface ShowStep {
  n: number;
  key: string;
  links: ShowLink[];
}

const KEPT = "uav-home-show-step";
/** The private page with the film, the recording and the clips old and new: a link of step 6 when there is something to see on this PC. */
const LOOK: ShowLink = { module: 1, path: "/home/look", person: "platform@uavatar", state: "works" };
/** Who a stand-in is, in words: principal@cedar, teacher4@cedar, student1@cedar, platform@uavatar. */
const ROLES: Record<string, Me["roles"]> = { platform: ["platform_admin"], admin: ["school_admin"], principal: ["school_admin"], teacher: ["teacher"], student: ["student"],
  parent: ["guardian"], trustee: ["guardian"] };
const role = (person: string) => (person.startsWith("platform@") ? "platform" : person.split("@")[0].replace(/\d+$/, ""));

/** 17.4: the show in ten steps. Each step opens the pages of its modules as the person it needs; a step whose module is not on main says so and is filled in later. */
export function Show({ me }: { me: Me }) {
  const { t } = useTexts();
  const address = useAddress();
  const { data, error, again } = useCall<ShowStep[]>("/home/show");
  const look = useLookThere();
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const asked = Number(new URLSearchParams(address.split("?")[1] ?? "").get("step") || sessionStorage.getItem(KEPT) || 1);
  const found = data.find((s) => s.n === asked) ?? data[0];
  const step = look && found.key === "start" ? { ...found, links: [...found.links, LOOK] } : found;
  sessionStorage.setItem(KEPT, String(step.n));
  const to = (n: number) => go(`/home/show?step=${n}`);
  const ready = step.links.filter((l) => l.state !== "building" && pageFor(l.path, { ...me, roles: ["student", "teacher", "school_admin", "guardian", "platform_admin"] }));

  return (
    <div className="ho">
      <section className="ho-stage" aria-labelledby="ho-step">
        <p className="ho-eyebrow ho-eyebrow--light">{t("home.show.eyebrow", { n: step.n, of: data.length })}</p>
        <h1 id="ho-step" className="ho-display">{t(`home.show.${step.key}.title`)}</h1>
        <p className="ho-lead">{t(`home.show.${step.key}.text`)}</p>
        <p className="ho-stage__state">
          <Pill kind={ready.length === step.links.length ? "good" : ready.length ? "warning" : "info"}>
            {t(ready.length === step.links.length ? "home.show.ready" : ready.length ? "home.show.partly" : "home.show.waits")}
          </Pill>
        </p>
      </section>

      <nav className="ho-stepper" aria-label={t("home.show.steps")}>
        <ol>
          {data.map((s) => (
            <li key={s.n}>
              <a href={link(`/home/show?step=${s.n}`)} aria-current={s.n === step.n ? "step" : undefined} className={s.n < step.n ? "ho-stepper__done" : ""}>
                <span>{s.n}</span>
                <span className="ks-hidden">{t(`home.show.${s.key}.title`)}</span>
              </a>
            </li>
          ))}
        </ol>
      </nav>

      {step.key === "start" && <EitanPreview />}
      {step.key === "languages" && <Languages />}

      <ul className="ho-show-links">
        {step.links.map((l, i) => (
          <li key={i}>
            <ShowLinkView item={l} me={me} />
          </li>
        ))}
      </ul>

      <div className="ho-show-do">
        <Button onClick={() => to(step.n - 1)} disabled={step.n === 1}>{t("home.show.back")}</Button>
        {step.n < data.length ? (
          <Button kind="primary" onClick={() => to(step.n + 1)}>{t("home.show.next")}</Button>
        ) : (
          <Button kind="primary" onClick={() => to(1)}>{t("home.show.again")}</Button>
        )}
      </div>
    </div>
  );
}

function ShowLinkView({ item, me }: { item: ShowLink; me: Me }) {
  const { t } = useTexts();
  const as = { ...me, roles: ROLES[role(item.person)] ?? [] };
  // The page the step names, exactly: step 3 shows that a teacher is refused there. Only a page that is not there is looked for among the pages of that person.
  const page = item.state === "building" ? null : (PAGES.find((p) => p.path === item.path) ?? pageFor(item.path, as));
  const who = t(`home.person.${role(item.person)}`);
  const name = item.module > 16 ? t(`home.part.${item.module}`) : t(`home.m.${item.module}.title`);
  const open = () => {
    standIn.set(item.person);
    window.location.hash = page!.path;
    window.location.reload();
  };
  return (
    <div className={`ho-show-link ${page ? "" : "ho-show-link--waits"}`}>
      <span className="ho-show-link__text">
        <b>{page ? t(page.title) : name}</b>
        <span>{t("home.show.as", { person: who, module: item.module })}</span>
      </span>
      {page ? (
        <Button small onClick={open}>{t("home.show.open_as", { person: who })}</Button>
      ) : (
        <Pill kind={STATES[item.state]}>{t("home.show.filled_later", { module: item.module })}</Pill>
      )}
    </div>
  );
}

/** Step 6 until the classroom of module 2 is on main: Eitan as module 1 made him, with a clip of his own, labelled as what it is. */
function EitanPreview() {
  const { t } = useTexts();
  const named = useTeacherName();
  const { data } = useTeacher();
  const clip = data?.clips.find((c) => c.id === "talk_open") ?? data?.clips[0];
  if (!data || data.source === "none" || !clip) return null;
  return (
    <div className="ho-preview">
      <CutClip clip={clip} name={t("home.show.preview", { name: named(data) })} auto big />
      <p><Pill kind="warning">{t("home.show.preview_label")}</Pill></p>
    </div>
  );
}

function Languages() {
  const { t, language } = useTexts();
  return (
    <div className="ho-languages" role="group" aria-label={t("home.show.try_languages")}>
      <span>{t("home.show.try_languages")}</span>
      {LANGUAGES.map((l) => (
        <Button key={l.code} small kind={language === l.code ? "primary" : "secondary"} onClick={() => setLanguage(l.code)} lang={l.code} aria-pressed={language === l.code}>
          {l.name}
        </Button>
      ))}
    </div>
  );
}
