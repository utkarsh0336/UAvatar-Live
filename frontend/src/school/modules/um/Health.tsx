import { useState, type ReactNode } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Fold, Line, Lines, Need, Note, Page, Quiet, Say, Sheet, type IcName, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { useDo } from "./bits";

interface Thing { what: string; group: string; state: "works" | "slow" | "down" | "off" | "not_set_up" | "not_checked"; practice: boolean; numbers: Record<string, unknown> }
interface State { checked_at: string; things: Thing[]; availability: { what: string; checks: number; good: number; days: number; share: number }[]; alarms: { open: number } }
interface School { id: string; name: string; rooms: number; rooms_here: number }
const KIND: Record<Thing["state"], Kind> = { works: "good", slow: "warn", down: "bad", off: "off", not_set_up: "off", not_checked: "off" };

/** Canvas "UmHealth": is everything all right? Only what this computer has really measured; what nobody measures yet is called so. */
export function Health() {
  const { t, language, date } = useTexts(), state = useCall<State>("/machines/state"), schools = useCall<School[]>("/um/schools"), list = useCall<{ total: number; counts: { works: number } }>("/acceptance/lines"), [open, setOpen] = useState(""), { busy, no, run } = useDo();
  const error = [state, schools].find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!state.data || !schools.data) return <Busy />;
  const s = state.data, pages = s.things.find((x) => x.what === "pages"), ms = typeof pages?.numbers.ms === "number" ? pages.numbers.ms : null;
  const ours = s.things.filter((x) => x.group === "school" || x.group === "pc"), broken = ours.filter((x) => x.state === "down" || x.state === "slow"), off = schools.data.reduce((n, x) => n + x.rooms - x.rooms_here, 0);
  const share = s.availability.length ? Math.min(...s.availability.map((a) => a.share)) : null, percent = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 2 }), days = Math.max(0, ...s.availability.map((a) => a.days));
  const check = () => run(() => call("POST", "/machines/check", {}), t("um.health.checked")).then((ok) => ok && (state.again(), schools.again()));
  const close = <Btn kind="primary" onClick={() => setOpen("")}>{t("kit.close")}</Btn>;
  const say = (kind: Kind, key: string) => <Say kind={kind}>{t(`um.health.${key}`)}</Say>;
  return (
    <Page title={t("kit.tab.um.health")} act={<Btn icon="sync" busy={busy} onClick={check}>{t("um.health.check")}</Btn>}>
      <Wrong error={no} />
      {s.alarms.open ? <Note kind="bad" title={t("um.health.alarms", { n: s.alarms.open })} act={<Btn kind="primary" small href="/machines">{t("um.health.look")}</Btn>} />
        : broken.length ? <Note kind={broken.some((x) => x.state === "down") ? "bad" : "warn"} title={t("um.health.broken", { what: broken.map((x) => t(`machines.what.${x.what}`)).join(", ") })} act={<Btn kind="primary" small onClick={() => setOpen("pcs")}>{t("um.health.look")}</Btn>} />
          : off ? <Note kind="warn" title={t("um.health.only_rooms", { n: off })} act={<Btn kind="primary" small onClick={() => setOpen("pcs")}>{t("um.health.look")}</Btn>} />
            : <Note kind="good" title={t("um.health.all_well")} />}
      <Doors n={2} least={168} label={t("kit.tab.um.health")} doors={[
        { key: "fast", icon: "speed", name: t("um.health.answers"), sub: ms === null ? t("um.health.not_measured") : t("um.health.pages_after", { n: ms }), foot: ms === null ? say("off", "unknown") : say(ms < 1000 ? "good" : "warn", ms < 1000 ? "fast" : "slow"), open: () => setOpen("fast") },
        { key: "up", icon: "pulse", name: t("um.health.up"), sub: share === null ? t("um.health.not_measured") : t("um.health.up_share", { share: percent.format(share) }), foot: share === null ? say("off", "unknown") : say(share >= 0.99 ? "good" : "warn", share >= 0.99 ? "good" : "look"), open: () => setOpen("up") },
        { key: "pcs", icon: "server", kind: off || broken.length ? "warn" : "acc", name: t("um.health.pcs"), sub: off ? t("um.health.rooms_off", { n: off }) : t("um.health.all_on"), foot: say(off || broken.length ? "warn" : "good", off || broken.length ? "look" : "good"), open: () => setOpen("pcs") },
        { key: "copy", icon: "shield", kind: "warn", name: t("um.health.copy"), sub: t("um.health.no_copy"), foot: say("warn", "missing"), open: () => setOpen("copy") },
      ]} />
      {list.data && <Need icon="target" kind="acc" text={t("um.health.list", { n: list.data.counts.works, of: list.data.total })} act={t("um.health.look")} href="/acceptance" />}
      {open === "fast" && (
        <Sheet title={t("um.health.answers")} sub={t("um.health.answers_sub")} onClose={() => setOpen("")} foot={close}>
          <Lines label={t("um.health.answers")}>
            {ours.filter((x) => typeof x.numbers.ms === "number").map((x) => <Line key={x.what} icon="ok" name={t(`machines.what.${x.what}`)} right={<b className="sf-big">{t("um.health.ms", { n: x.numbers.ms as number })}</b>} />)}
            <Line icon="face" name={t("um.health.ai_answer")} sub={t("um.health.ai_answer_why")} right={<Say kind="off">{t("um.health.not_measured")}</Say>} />
            {s.things.filter((x) => x.group === "module1").map((x) => <Line key={x.what} icon="chip" name={t(`machines.what.${x.what}`)} right={<Say kind={KIND[x.state]}>{t(`um.health.state.${x.state}`)}</Say>} />)}
          </Lines>
        </Sheet>
      )}
      {open === "up" && (
        <Sheet title={t("um.health.up")} sub={t("um.health.up_days", { n: days })} onClose={() => setOpen("")} foot={<><Btn href="/um/audit/incidents">{t("um.health.incidents")}</Btn>{close}</>}>
          {s.availability.length ? <Lines label={t("um.health.up")}>{s.availability.map((a) => <Line key={a.what} icon={a.share === 1 ? "ok" : "alert"} name={t(`machines.what.${a.what}`)} sub={t("um.health.checks", { n: a.good, of: a.checks })} right={<b className="sf-big">{percent.format(a.share)}</b>} />)}</Lines> : <Quiet>{t("um.health.not_measured")}</Quiet>}
          <Quiet>{t("um.health.only_running")}</Quiet>
        </Sheet>
      )}
      {open === "pcs" && <Computers schools={schools.data} things={s.things} at={date(s.checked_at, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })} close={close} onClose={() => setOpen("")} />}
      {open === "copy" && (
        <Sheet title={t("um.health.copy")} onClose={() => setOpen("")} foot={close}>
          <Note kind="warn" title={t("um.health.no_copy_title")}>{t("um.health.no_copy_why")}</Note>
          <Quiet>{t("um.health.no_copy_what")}</Quiet>
        </Sheet>
      )}
    </Page>
  );
}

const PC: Record<string, IcName> = { school: "server", database: "folder", memory: "chip", processor: "speed", disk: "folder", graphics: "chip" };
/** Canvas "UmPcs". The page only looks: nothing is restarted or added from here. */
function Computers({ schools, things, at, close, onClose }: { schools: School[]; things: Thing[]; at: string; close: ReactNode; onClose: () => void }) {
  const { t, language } = useTexts(), n = new Intl.NumberFormat(language, { maximumFractionDigits: 0 });
  const rooms = schools.reduce((x, s) => x + s.rooms, 0), here = schools.reduce((x, s) => x + s.rooms_here, 0);
  const sub = (x: Thing) => (typeof x.numbers.free_gb === "number" ? t("um.health.free", { n: n.format(x.numbers.free_gb), of: n.format(x.numbers.total_gb as number) }) : typeof x.numbers.percent === "number" ? t("um.health.busy", { n: n.format(x.numbers.percent) }) : undefined);
  return (
    <Sheet title={t("um.health.pcs")} sub={t("um.health.looked", { at })} onClose={onClose} foot={<><Btn href="/machines">{t("um.health.details")}</Btn>{close}</>}>
      <Lines label={t("um.health.pcs")}>
        <Fold icon={rooms > here ? "alert" : "ok"} label={t("um.health.rooms")} value={t("um.health.rooms_now", { off: rooms - here, on: here })}>
          <Lines>{schools.filter((s) => s.rooms > s.rooms_here).map((s) => <Line key={s.id} name={s.name} right={<span className="sf-quiet">{t("um.health.off_of", { n: s.rooms - s.rooms_here, of: s.rooms })}</span>} />)}</Lines>
        </Fold>
        {things.filter((x) => x.what in PC).map((x) => <Line key={x.what} icon={PC[x.what]} name={t(`machines.what.${x.what}`)} sub={sub(x)} right={<Say kind={KIND[x.state]}>{t(`um.health.state.${x.state}`)}</Say>} />)}
      </Lines>
      <Quiet>{t("um.health.no_restart")}</Quiet>
    </Sheet>
  );
}
