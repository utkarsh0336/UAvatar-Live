import { useEffect, useRef, useState } from "react";
import { call } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Icon } from "../../kit/ui";
import { Notes, useHow } from "./Helper";
import "./camera.css";

export { Helper } from "./Helper";
export { Own, OwnPicture } from "./OwnCamera";

interface Seen {
  on: boolean;
  people: number | null;
  hands: number | null;
  heads: boolean;
}

/** Does a camera count in this lesson? Asked when the page opens, when a message of the kind "camera" comes (`turn` counts them), and again and again while it counts:
 * so the sign also goes when the browser that counted is simply gone. While none counts, once a minute, in case a message was lost. */
function useSeen(session: string, turn: unknown, every: number) {
  const [seen, setSeen] = useState<Seen>();
  const on = !!seen?.on;
  useEffect(() => {
    let here = true;
    const look = () => void call<Seen>("GET", `/camera/sessions/${session}`).then((s) => here && setSeen(s), () => undefined);
    look();
    const i = setInterval(look, on ? every : 60_000);
    return () => ((here = false), clearInterval(i));
  }, [session, turn, on, every]);
  return seen;
}

/** `<Offered name="camera.Sign" session={id} turn={n} />`: for every screen of a lesson. Shows nothing while no camera counts. `big`: for the big screen, readable from the last row. */
export function Sign({ session, turn, more, big }: { session: string; turn?: number; more?: boolean; big?: boolean }) {
  const { t } = useTexts();
  const seen = useSeen(session, turn, 8_000);
  if (!seen?.on) return null;
  return (
    <p className={`cam-here ${big ? "cam-here--big" : ""}`} role="status">
      <span className="cam-dot" aria-hidden="true" />
      <span>
        {t(seen.heads ? "camera.sign.heads" : "camera.sign.class")}
        {more && <>{" "}<a href={link("/camera/sheet")}>{t("camera.sheet.link")}</a></>}
      </span>
    </p>
  );
}

/** `<Offered name="camera.Hands" session={id} turn={n} />`: for the console of the teacher, "3 hands up", how many look to the front where that is allowed, and that a camera can be wrong.
 * Also the quiet note that somebody seems to look away. Nothing while there is nothing to say. */
export function Hands({ session, turn }: { session: string; turn?: number }) {
  const { t } = useTexts();
  const seen = useSeen(session, turn, 2_000), { how } = useHow(session, turn), had = useRef(false);
  if (!seen?.on) return ((had.current = false), how?.notes.length ? <div className="cam-console"><Notes how={how} /></div> : null);
  if (seen.people !== null) had.current = true;
  return (
    <div className="cam-console">
      {seen.people === null || seen.hands === null ? <p><span className="cam-dot" aria-hidden="true" />{t(had.current ? "camera.console.silent" : "camera.opening")}</p> : (
        <p>
          <Icon name="hand" size={20} />
          <b>{t("camera.hands", { n: seen.hands })}</b>
          <span>{t("camera.people", { n: seen.people })}</span>
          {how?.front != null && <span>{t("camera.front", { n: how.front })}</span>}
        </p>
      )}
      <Notes how={how} />
      <small>{t("camera.console.uncertain")}</small>
    </div>
  );
}
