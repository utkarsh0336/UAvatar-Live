import { useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Card, Notice, PageHead, Pill, Wrong } from "../../kit/ui";

/** Plan 1.10: for UAvatar's own admin: over which line the picture of the AI teacher goes to the classes, and whether it is there. It only looks; it is set on the server (docs/school/papers/ONLINE.md). */
interface State {
  wanted: "own" | "livekit";
  line: "own" | "livekit";
  state: "own" | "on" | "away" | "not_set";
  rooms: number;
}
const SIGN = { own: "good", on: "good", away: "warning", not_set: "bad" } as const;

function Online() {
  const { t } = useTexts();
  const { data, error, again } = useCall<State>("/online/state");
  return (
    <>
      <PageHead title={t("online.title")} text={t("online.about")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("online.line.title")}>
          <p><Pill kind={SIGN[data.state]}>{t(`online.state.${data.state}`)}</Pill> {t(`online.line.${data.line}`)}</p>
          {data.line === "livekit" && <p>{t("online.rooms", { n: data.rooms })}</p>}
          {(data.state === "away" || data.state === "not_set") && <Notice kind="warning">{t(`online.note.${data.state}`)}</Notice>}
          <p>{t("online.kept")}</p>
        </Card>
      )}
    </>
  );
}

export const pages: Page[] = [{ path: "/online", title: "online.title", roles: ["platform_admin"], view: Online }];
