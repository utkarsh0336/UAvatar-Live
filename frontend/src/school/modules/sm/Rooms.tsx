import { useState } from "react";
import { call, useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { Ask, Badge, Btn, Cards, Chips, Face, Fold, Lines, Link, Many, None, Note, OneFold, Page, Quiet, Say, Sheet, Tall, Tile, useCompact } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { THINGS, fullName, useDo, useRoomName, type Klass, type Pupil, type Room, type Thing } from "./office";

const isOff = (r: Room) => !r.on && !r.blocked && !r.waiting && !!r.last_seen;

/** Canvas "SmRooms": every classroom and whether it works. */
export function Rooms({ me }: { me: Me }) {
  const { t, date } = useTexts(), small = useCompact(), roomName = useRoomName();
  const rooms = useCall<Room[]>("/masters/rooms"), classes = useCall<Klass[]>("/masters/classes"), [open, setOpen] = useState(""), [code, setCode] = useState<Made>();
  const error = [rooms, classes].find((x) => x.error && !x.data)?.error, again = () => (rooms.again(), classes.again());
  if (error) return <Wrong error={error} again={again} />;
  if (!rooms.data || !classes.data) return <Busy />;
  const day = (r: Room) => date(r.last_seen!, { day: "numeric", month: "short" }), one = rooms.data.find((r) => r.id === open);
  const how = (r: Room) => r.on ? <Say>{t("sm.room.works")}</Say> : r.blocked ? <Say kind="off">{t("sm.room.blocked")}</Say> : isOff(r) ? <Say kind="bad">{small ? t("sm.room.off") : t("sm.room.off_since", { day: day(r) })}</Say> : <Say kind="wait">{t("sm.room.waits")}</Say>;
  return (
    <Page title={t(small ? "sm.rooms_short" : "sm.rooms")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("sm.room.add")}</Btn>}>
      {rooms.data.length ? (
        <Cards n={4} phone={2} grow least={small ? 0 : 200}>
          {rooms.data.map((r) => (
            <Tall key={r.id} top={<Badge icon="room" size={small ? 44 : 56} kind={isOff(r) ? "bad" : r.on ? "acc" : "off"} />} name={roomName(r, small)} sub={r.class_name ? t("sm.class", { name: r.class_name }) : t("sm.room.no_class")} foot={how(r)} onClick={() => setOpen(r.id)} />
          ))}
        </Cards>
      ) : <None icon="room" title={t("sm.room.none")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("sm.room.add")}</Btn>} />}
      {open === "new" && <NewRoom classes={classes.data} onClose={() => setOpen("")} done={(m) => (setOpen(""), rooms.again(), setCode(m))} />}
      {one && <OneRoom key={one.id} room={one} me={me} classes={classes.data} since={one.last_seen ? day(one) : ""} onClose={() => setOpen("")} again={rooms.again} onCode={(m) => (setOpen(""), rooms.again(), setCode(m))} />}
      {code && <Code made={code} onClose={() => (setCode(undefined), rooms.again())} />}
    </Page>
  );
}

function Things({ value, set }: { value: Thing[]; set: (v: Thing[]) => void }) {
  const { t } = useTexts();
  return <div className="sf-col sm-field"><b>{t("sm.room.what")}</b><Many label={t("sm.room.what")} value={value} options={THINGS.map((x) => ({ value: x, label: t(`sm.room.thing.${x}`) }))} set={set} /></div>;
}
const seatsOf = (typed: string) => (typed ? Number(typed) : null);

/** Canvas "SmRoomOne" and "SmRoomOff". */
function OneRoom({ room, me, classes, since, onClose, again, onCode }: { room: Room; me: Me; classes: Klass[]; since: string; onClose: () => void; again: () => void; onCode: (made: Made) => void }) {
  const { t } = useTexts(), roomName = useRoomName(), { busy, wrong, run } = useDo(), [ask, setAsk] = useState(false);
  const [where, setWhere] = useState(room.class_id ?? ""), [seats, setSeats] = useState(String(room.seats ?? "")), [things, setThings] = useState(room.things);
  const same = where === (room.class_id ?? "") && seats === String(room.seats ?? "") && things === room.things;
  const save = () => run(() => call("PATCH", `/masters/rooms/${room.id}`, { name: room.name, class_id: where || null, seats: seatsOf(seats), things })).then((ok) => ok && (tell(t("kit.saved")), again(), onClose()));
  const look = () => run(async () => {
    const now = (await call<Room[]>("GET", "/masters/rooms")).find((r) => r.id === room.id);
    tell(t(now?.on ? "sm.room.on_again" : "sm.room.still_off"));
    if (now?.on) again();
  });
  const code = () => run(async () => onCode(await call<Made>("POST", `/masters/rooms/${room.id}/code`)));
  const remove = () => run(() => call("DELETE", `/masters/rooms/${room.id}`)).then((ok) => (setAsk(false), ok && (tell(t("sm.room.removed")), again(), onClose())));
  return (
    <Sheet title={roomName(room)} sub={room.class_name ? t("sm.class", { name: room.class_name }) : undefined} lead={<Badge icon="room" size={48} kind={isOff(room) ? "bad" : "acc"} />} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={same} onClick={save}>{t("kit.save")}</Btn></>}>
      {isOff(room) && <Note kind="bad" icon="power" title={t("sm.room.off_since", { day: since })} act={<Btn small icon="repeat" busy={busy} onClick={look}>{t("kit.again")}</Btn>}>{t("sm.room.off_help")}</Note>}
      <Wrong error={wrong} />
      <OneFold>
        <Lines>
          <Fold icon="plug" label={t("sm.room.devices")} value={things?.length ? [t("sm.room.thing.computer"), ...THINGS.filter((x) => things.includes(x)).map((x) => t(`sm.room.thing.${x}`))].join(", ") : t(things ? "sm.room.thing.computer" : "sm.room.not_said")}>
            <Things value={things ?? []} set={setThings} />
            <div className="sf-row"><Btn icon="key" busy={busy} onClick={code}>{t("sm.room.new_code")}</Btn><Btn kind="warn" onClick={() => setAsk(true)}>{t("sm.room.remove")}</Btn></div>
            <Link href="/masters/devices">{t("sm.all_details")}</Link>
          </Fold>
          <Fold icon="seat" label={t("sm.room.seats")} value={seats ? t("sm.room.seats_n", { n: Number(seats) }) : t("sm.room.not_said")}>
            <TextInput label={t("sm.room.how_many")} type="number" min={1} max={200} optional value={seats} onChange={(e) => setSeats(e.target.value)} />
            {room.class_id && <Link icon="seat" href={`/sm/rooms/${room.id}/seats`}>{t("sm.room.who_sits")}</Link>}
          </Fold>
          <Camera klass={classes.find((k) => k.id === room.class_id)} />
          <Fold icon="server" label={t("sm.room.ai_in")} value={t(me.practice ? "sm.room.ai_practice" : "sm.room.ai_server")}><Quiet>{t("sm.room.ai_other")}</Quiet></Fold>
          <Fold icon="users" label={t("sm.stu.class")} value={classes.find((k) => k.id === where)?.name ?? t("sm.room.no_class")}>
            <Select label={t("sm.stu.class")} value={where} onChange={(e) => setWhere(e.target.value)} options={[{ value: "", label: t("sm.room.no_class") }, ...classes.map((k) => ({ value: k.id, label: k.name }))]} />
          </Fold>
        </Lines>
      </OneFold>
      {ask && <Ask title={t("sm.room.remove_ask", { name: roomName(room) })} yes={t("sm.room.remove")} no={t("sm.les.keep")} onYes={remove} onClose={() => setAsk(false)}>{t("sm.room.remove_what")}</Ask>}
    </Sheet>
  );
}

interface CameraState {
  uavatar_on: boolean;
  classes: { id: string; on: boolean; why: string }[];
}
/** The camera belongs to a class (module 10): the office switches it on with a reason, and the reason stands in the log. */
function Camera({ klass }: { klass?: Klass }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), camera = useCall<CameraState>("/camera/state"), [why, setWhy] = useState("");
  const mine = camera.data?.classes.find((k) => k.id === klass?.id);
  const put = (on: boolean) => run(() => call("PUT", `/camera/classes/${klass!.id}`, { on, why: on ? why : "" })).then((ok) => ok && (setWhy(""), camera.again(), tell(t("kit.saved"))));
  return (
    <Fold icon={mine?.on ? "cam" : "camoff"} label={t("sm.room.camera")} value={camera.error ? t("sm.room.not_known") : !camera.data ? "…" : t(mine?.on ? "sm.on" : "sm.off")}>
      <Quiet>{t("sm.room.camera_sees")}</Quiet>
      <Wrong error={wrong} />
      {!klass ? <Quiet>{t("sm.room.camera_class")}</Quiet> : camera.data && !camera.data.uavatar_on ? <Quiet>{t("sm.room.camera_uavatar")}</Quiet> : mine?.on ? (
        <Btn icon="camoff" busy={busy} onClick={() => put(false)}>{t("sm.room.camera_off")}</Btn>
      ) : (
        <form className="sf-col" onSubmit={(e) => (e.preventDefault(), put(true))}>
          <TextInput label={t("sm.room.camera_why")} value={why} minLength={3} maxLength={200} onChange={(e) => setWhy(e.target.value)} />
          <Btn icon="cam" type="submit" busy={busy}>{t("sm.room.camera_on")}</Btn>
        </form>
      )}
      <Link href="/camera/sheet">{t("sm.room.camera_more")}</Link>
    </Fold>
  );
}

interface Made {
  id: string;
  code: string;
  hours: number;
}
/** Canvas "SmRoomNew". The service makes the code when the room is there, so it stands in the next window. */
function NewRoom({ classes, onClose, done }: { classes: Klass[]; onClose: () => void; done: (made: Made) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), form = "sm-new-room";
  const [name, setName] = useState(""), [seats, setSeats] = useState(""), [where, setWhere] = useState(""), [things, setThings] = useState<Thing[]>([]);
  const save = () => run(async () => done(await call<Made>("POST", "/masters/rooms", { name, class_id: where || null, seats: seatsOf(seats), things })));
  return (
    <Sheet title={t("sm.room.add")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form={form} busy={busy}>{t("sm.room.add_it")}</Btn></>}>
      <form id={form} className="sf-col sm-form" onSubmit={(e) => (e.preventDefault(), save())}>
        <Wrong error={wrong} fields={{ name: t("sm.room.name"), seats: t("sm.room.seats") }} />
        <div className="sm-plan-own">
          <TextInput label={t("sm.room.name")} value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoComplete="off" data-first />
          <TextInput label={t("sm.room.seats")} type="number" min={1} max={200} optional value={seats} onChange={(e) => setSeats(e.target.value)} />
        </div>
        <Select label={t("sm.stu.class")} value={where} onChange={(e) => setWhere(e.target.value)} options={[{ value: "", label: t("sm.room.no_class") }, ...classes.map((k) => ({ value: k.id, label: k.name }))]} />
        <Things value={things} set={setThings} />
      </form>
    </Sheet>
  );
}
function Code({ made, onClose }: { made: Made; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t("sm.room.type_code")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("sm.acc.done")}</Btn>}>
      <p className="sm-code__big" dir="ltr">{made.code}</p>
      <Quiet>{t("sm.room.type_where", { n: made.hours })} <bdi dir="ltr">{`${window.location.origin}${window.location.pathname}#/sm/here`}</bdi></Quiet>
    </Sheet>
  );
}

const seat = (row: number, column: number) => `${String.fromCharCode(65 + row)}${column + 1}`;
const spot = (text: string) => /^([A-Z])(\d{1,2})$/.exec(text.trim().toUpperCase());
const ACROSS = 5; // seats side by side while nobody sits yet

/** Canvas "SmSeats": row A sits at the board. Press one name, then the seat or the name it changes with. */
export function Seats({ params }: { params: Record<string, string> }) {
  const { t } = useTexts(), roomName = useRoomName(), small = useCompact(), { busy, wrong, run } = useDo(), [held, setHeld] = useState("");
  const rooms = useCall<Room[]>("/masters/rooms"), room = rooms.data?.find((r) => r.id === params.id), group = useCall<{ students_list: Pupil[] }>(room?.class_id ? `/masters/classes/${room.class_id}` : "");
  const error = [rooms, group].find((x) => x.error && !x.data)?.error;
  if (error) return <Wrong error={error} again={() => (rooms.again(), group.again())} />;
  if (!rooms.data || (room?.class_id && !group.data)) return <Busy />;
  if (!room?.class_id) return <Page title={t("sm.room.seats")} back="/sm/rooms"><None icon="seat" title={t("sm.room.no_class_yet")} /></Page>;
  const people = group.data!.students_list.filter((p) => !p.left_on), placed = people.filter((p) => spot(p.seat)), loose = people.filter((p) => !spot(p.seat));
  const at = placed.map((p) => spot(p.seat)!), across = Math.max(1, ...at.map((m) => Number(m[2]))), columns = placed.length ? across : ACROSS;
  const rows = Math.min(26, Math.max(Math.ceil(Math.max(room.seats ?? 0, people.length) / columns), ...at.map((m) => m[1].charCodeAt(0) - 64), 1));
  const put = (p: Pupil, to: string) => call("POST", `/masters/classes/${room.class_id}/students`, { person_id: p.id, seat: to });
  const press = (place: string, who?: Pupil) => {
    const first = people.find((p) => p.id === held);
    if (!first) return who && setHeld(who.id);
    if (who?.id === held) return setHeld("");
    void run(async () => {
      await put(first, place);
      if (who) await put(who, first.seat);
    }).then(() => (setHeld(""), group.again()));
  };
  return (
    <Page title={t("sm.room.seats_in", { name: roomName(room) })} sub={t(held ? "sm.room.seat_now" : "sm.room.seat_how")} back="/sm/rooms">
      <Wrong error={wrong} />
      <div className="sm-seats__board">{t("sm.room.thing.board")}</div>
      <div className="sm-seats" style={{ "--n": columns } as React.CSSProperties} aria-busy={busy}>
        {Array.from({ length: rows * columns }, (_, i) => {
          const place = seat(Math.floor(i / columns), i % columns), who = placed.find((p) => spot(p.seat)![0] === place);
          return (
            <Tile key={place} mid none className={`sm-seat${who ? "" : " sm-seat--free"}`} on={!!who && who.id === held} disabled={busy || (!who && !held)} onClick={() => press(place, who)}>
              {who ? <Face name={fullName(who)} size={small ? 32 : 44} /> : <span className="sf-quiet">{place}</span>}
              <span className="ks-hidden">{who ? place : t("sm.room.free")}</span>
              {who && <span className="sf-big" dir="auto">{small ? who.shown_name || who.given_name : fullName(who)}</span>}
            </Tile>
          );
        })}
      </div>
      {loose.length > 0 && <div className="sf-col sm-field"><b>{t("sm.room.no_seat")}</b><Chips label={t("sm.room.no_seat")} value={held} options={loose.map((p) => ({ value: p.id, label: fullName(p) }))} set={(v) => setHeld(v === held ? "" : v)} /></div>}
    </Page>
  );
}
