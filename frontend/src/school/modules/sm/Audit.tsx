import { useState } from "react";
import { useCall } from "../../kit/api";
import { Offered } from "../../kit/offers";
import type { Me } from "../../kit/pages";
import { Badge, Btn, Cards, Link, None, Note, Page, Say, Tall, Tile, Views, useCompact } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong, tell } from "../../kit/ui";
import { LogList, fetchFile } from "../safety/offers";
import { useDo, useRoomName, type Room } from "./office";

/** Canvas "SmAudit" and "SmAuditSync": who did what in the school, and whether every classroom has everything. */
export function Audit({ me }: { me: Me }) {
  const { t, language } = useTexts(), [view, setView] = useState<"log" | "sync">("log"), { busy, wrong, run } = useDo();
  const get = () => run(() => fetchFile(`/safety/log/export?language=${language}`)).then((ok) => ok && tell(t("sm.care.got")));
  return (
    <Page title={t("kit.tab.sm.audit")} act={<><Views label={t("kit.tab.sm.audit")} value={view} set={setView} options={[{ value: "log", label: t("sm.audit.log") }, { value: "sync", label: t("sm.audit.sync") }]} />{view === "log" && <Btn icon="download" busy={busy} onClick={get}>{t("sm.care.download")}</Btn>}</>}>
      <Wrong error={wrong} />
      {view === "sync" ? <Sync me={me} /> : (
        <LogList end={<Link href="/safety">{t("sm.audit.all")}</Link>}
          groups={[{ value: "", label: t("sm.audit.g.all") }, { value: "seen", label: t("sm.audit.g.seen") }, { value: "changes", label: t("sm.audit.g.changes") }, { value: "signins", label: t("sm.audit.g.signins") }]} />
      )}
    </Page>
  );
}

function Sync({ me }: { me: Me }) {
  const { t, date } = useTexts(), roomName = useRoomName(), small = useCompact(), { data, error, again } = useCall<Room[]>("/masters/rooms");
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const rooms = data.filter((r) => !r.blocked), off = rooms.filter((r) => !r.on);
  if (!rooms.length) return <None icon="room" title={t("sm.audit.no_rooms")} act={<Btn kind="primary" href="/sm/rooms">{t("sm.audit.to_rooms")}</Btn>} />;
  const seen = (r: Room) => {
    if (!r.last_seen) return t("sm.audit.never");
    const today = new Date(r.last_seen).toDateString() === new Date().toDateString();
    return date(r.last_seen, today ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23" } : { day: "numeric", month: "short" });
  };
  return (
    <>
      <Note kind={off.length ? "warn" : "good"} title={t("sm.in_sync", { n: rooms.length - off.length, of: rooms.length })} act={<Btn kind={off.length ? "primary" : "line"} icon="sync" onClick={again}>{t("sm.audit.again")}</Btn>}>
        {off.length === 1 ? t("sm.audit.off_one", { name: roomName(off[0]), at: seen(off[0]) }) : off.length > 1 && t("sm.audit.off_more", { n: off.length })}
      </Note>
      <Cards n={4} phone={2} least={150} grow label={t("sm.audit.sync")}>
        {rooms.map((r) => <Tall key={r.id} top={<Badge icon="sync" kind={r.on ? "good" : "bad"} size={small ? 42 : 52} />} name={roomName(r)} foot={<Say kind={r.on ? "good" : "bad"}>{r.on ? seen(r) : t("sm.audit.since", { at: seen(r) })}</Say>} />)}
      </Cards>
      <Tile><Offered name="box.State" me={me} /></Tile>
      <div><Link href="/links">{t("links.hub.title")}</Link></div>
    </>
  );
}
