import { useState } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { Ask, Badge, Btn, Chips, Fold, Line, Lines, Many, Note, OneFold, Part, Quiet, Say, Sheet, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Select, TextInput, Wrong, tell } from "../../kit/ui";

/** A classroom box: a PC of the school that holds the classes of one room without internet (module 9, task 9.1). */
interface Box {
  id: string;
  uid: string;
  name: string;
  room_id: string | null;
  room: string;
  classes: { id: string; name: string }[];
  keep_days: number;
  state: "code" | "new" | "here" | "away" | "blocked";
  last_seen: string | null;
  up_at: string | null;
  waiting: number;
  refused: number;
  clock_off: number;
  disk: "yes" | "no" | "unknown";
  people: number;
}
interface Here {
  name: string;
  room: string;
  waiting: number;
  refused: number;
  last: string | null;
  line: boolean;
  lessons: number;
  lessons_missing: number;
}
interface Code {
  id: string;
  code: string;
  hours: number;
}
interface Sync {
  at: string;
  way: "join" | "up" | "down" | "lesson";
  sent: number;
  saved: number;
  refused: number;
}

/**
 * `<Offered name="box.State" me={me} />`. For a teacher one line for each box of the own classes: does a class there go on without internet, and is everything saved. Nothing where there is
 * no box. For the office of the school the list with everything that is done with a box: add one, its code, its classes, its log, block it. On a box itself: how this box stands.
 */
export function State({ me }: { me: Me }) {
  const { t, date } = useTexts(), office = me.roles.includes("school_admin"), state = useCall<{ here: Here | null; boxes: Box[] }>("/box/state");
  const [open, setOpen] = useState(""), [code, setCode] = useState<Code>();
  const when = (at: string) => (new Date(at).toDateString() === new Date().toDateString() ? date(at, { hour: "2-digit", minute: "2-digit" }) : date(at, { day: "numeric", month: "short" }));
  const own = state.data?.here, boxes = state.data?.boxes ?? [], again = state.again;
  if (state.error && !state.data) return office ? <Wrong error={state.error} again={again} /> : null;
  if (!state.data) return null;
  if (own) return (
    <Note kind={own.waiting && !own.line ? "warn" : "good"} icon={own.line ? "wifi" : "wifioff"} title={t("box.pc.this", { room: own.room || own.name })}>
      {[t(own.line ? "box.pc.line" : "box.pc.no_line"), own.waiting ? t("box.pc.waiting", { n: own.waiting }) : t("box.pc.all_saved"), own.last ? t("box.pc.last", { time: when(own.last) }) : "", own.lessons_missing ? t("box.pc.lessons_load", { n: own.lessons_missing }) : "", t("box.pc.face")].filter(Boolean).map((x) => x.replace(/\.$/, "")).join(" · ")}
    </Note>
  );
  const how = (b: Box): [Kind, string] => b.state === "here" ? (b.refused ? ["warn", t("box.pc.refused", { n: b.refused })] : ["good", b.waiting ? t("box.pc.waiting", { n: b.waiting }) : t("box.pc.all_saved")])
    : b.state === "away" ? ["bad", t("box.pc.away", { time: when(b.last_seen!) })] : b.state === "blocked" ? ["off", t("box.pc.blocked")] : ["wait", t("box.pc.code")];
  const lines = boxes.map((b) => {
    const [kind, says] = how(b);
    return <Line key={b.id} lead={<Badge icon="server" kind={kind === "good" ? "acc" : kind} />} name={b.name} sub={[b.room, b.classes.map((k) => k.name).join(", ")].filter(Boolean).join(" · ")} right={<Say kind={kind}>{says}</Say>} onClick={office ? () => setOpen(b.id) : undefined} />;
  });
  if (!office) return lines.length ? <Lines label={t("box.pc.title")}>{lines}</Lines> : null;
  const one = boxes.find((b) => b.id === open);
  return (
    <Part title={t("box.pc.title")} right={<Btn small icon="plus" onClick={() => setOpen("new")}>{t("box.pc.add")}</Btn>}>
      {lines.length ? <Lines label={t("box.pc.title")}>{lines}</Lines> : <Quiet>{t("box.pc.what")}</Quiet>}
      {(open === "new" || one) && <OneBox key={open} box={one} last={one?.last_seen ? when(one.last_seen) : ""} when={when} onClose={() => setOpen("")} again={again} onCode={(c) => (setOpen(""), again(), setCode(c))} />}
      {code && (
        <Sheet title={t("box.pc.type_code")} onClose={() => (setCode(undefined), again())} foot={<Btn kind="primary" onClick={() => (setCode(undefined), again())}>{t("box.pc.done")}</Btn>}>
          <p className="box-code" dir="ltr">{code.code}</p>
          <Quiet>{t("box.pc.type_where", { n: code.hours })}</Quiet>
        </Sheet>
      )}
    </Part>
  );
}

interface Named {
  id: string;
  name: string;
}

/** One thing after the other: busy while it runs, and what the service refused. */
function useDo() {
  const [busy, setBusy] = useState(false), [wrong, setWrong] = useState<Refused>();
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setWrong(undefined);
    try {
      await work();
      return true;
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      setWrong(e);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, wrong, run };
}

function OneBox({ box, last, when, onClose, again, onCode }: { box?: Box; last: string; when: (at: string) => string; onClose: () => void; again: () => void; onCode: (c: Code) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), classes = useCall<Named[]>("/masters/classes"), rooms = useCall<(Named & { class_id: string | null })[]>("/masters/rooms"), [ask, setAsk] = useState(false);
  const [name, setName] = useState(box?.name ?? ""), [room, setRoom] = useState(box?.room_id ?? ""), [chosen, setChosen] = useState(box?.classes.map((k) => k.id) ?? []), [days, setDays] = useState(String(box?.keep_days ?? 14));
  const form = "box-one", body = { name: name.trim(), room_id: room || null, class_ids: chosen, keep_days: Number(days) };
  const save = () => run(async () => (box ? (await call("PATCH", `/box/boxes/${box.id}`, body), tell(t("kit.saved")), again(), onClose()) : onCode(await call<Code>("POST", "/box/boxes", body))));
  const inRoom = (id: string) => {
    const klass = rooms.data?.find((r) => r.id === id)?.class_id;
    setRoom(id);
    if (klass && !chosen.length) setChosen([klass]);
  };
  const block = () => run(() => call("POST", `/box/boxes/${box!.id}/block`)).then((ok) => (setAsk(false), ok && (again(), onClose())));
  return (
    <Sheet title={box ? box.name : t("box.pc.add")} sub={box ? (last ? t("box.pc.last", { time: last }) : t("box.pc.never")) : undefined} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form={form} busy={busy} disabled={!name.trim() || !chosen.length}>{t(box ? "kit.save" : "box.pc.add_it")}</Btn></>}>
      <form id={form} className="sf-col" onSubmit={(e) => (e.preventDefault(), void save())}>
        <Wrong error={wrong} fields={{ name: t("box.pc.name") }} />
        {box && box.disk === "no" && <Note kind="warn" icon="lock" title={t("box.pc.disk_no")}>{t("box.pc.disk_how")}</Note>}
        {box && Math.abs(box.clock_off) > 120 && <Note kind="warn" icon="clock" title={t("box.pc.clock")}>{t("box.pc.clock_how")}</Note>}
        <TextInput label={t("box.pc.name")} value={name} maxLength={60} autoComplete="off" onChange={(e) => setName(e.target.value)} data-first />
        <Select label={t("box.pc.room")} value={room} onChange={(e) => inRoom(e.target.value)} options={[{ value: "", label: t("box.pc.no_room") }, ...(rooms.data ?? []).map((r) => ({ value: r.id, label: r.name }))]} />
        <div className="sf-col"><b>{t("box.pc.classes")}</b><Many label={t("box.pc.classes")} value={chosen} options={(classes.data ?? []).map((k) => ({ value: k.id, label: k.name }))} set={setChosen} /></div>
        <div className="sf-col"><b>{t("box.pc.keep")}</b><Chips label={t("box.pc.keep")} value={days} options={["7", "14", "30"].map((d) => ({ value: d, label: t("box.pc.days", { n: Number(d) }) }))} set={setDays} /></div>
      </form>
      {box && (
        <OneFold>
          <Lines>
            <Fold icon="users" label={t("box.pc.people")} value={t("box.pc.people_n", { n: box.people })}><Quiet>{t("box.pc.people_why")}</Quiet></Fold>
            <Log id={box.id} when={when} />
            <Fold icon="key" label={t("box.pc.change")} value="">
              <Quiet>{t("box.pc.new_code_what")}</Quiet>
              <div className="sf-row">
                <Btn icon="key" busy={busy} onClick={() => run(async () => onCode(await call<Code>("POST", `/box/boxes/${box.id}/code`)))}>{t("box.pc.new_code")}</Btn>
                {box.state !== "blocked" && <Btn kind="warn" icon="lock" onClick={() => setAsk(true)}>{t("box.pc.block")}</Btn>}
              </div>
            </Fold>
          </Lines>
        </OneFold>
      )}
      {ask && <Ask title={t("box.pc.block_ask", { name: box!.name })} yes={t("box.pc.block")} no={t("kit.cancel")} onYes={block} onClose={() => setAsk(false)}>{t("box.pc.block_what")}</Ask>}
    </Sheet>
  );
}

function Log({ id, when }: { id: string; when: (at: string) => string }) {
  const { t } = useTexts(), log = useCall<Sync[]>(`/box/boxes/${id}/log`), rows = (log.data ?? []).slice(0, 8);
  return (
    <Fold icon="repeat" label={t("box.pc.log")} value={rows.length ? when(rows[0].at) : t("box.pc.never")}>
      {rows.length ? <ul className="box-log">{rows.map((r) => <li key={r.at}><time dateTime={r.at}>{when(r.at)}</time><span>{t(`box.pc.way.${r.way}`, { n: r.saved })}{r.refused ? ` ${t("box.pc.refused", { n: r.refused })}` : ""}</span></li>)}</ul> : <Quiet>{t("box.pc.never")}</Quiet>}
    </Fold>
  );
}
