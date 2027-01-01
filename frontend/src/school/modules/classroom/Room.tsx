import { useEffect, useRef, useState } from "react";
import { call } from "../../kit/api";
import { useTexts } from "../../kit/texts";
import { Icon, Select } from "../../kit/ui";
import { Recorder, sendVoice, type Asked } from "./live";

/** A press that is shorter than this opens the microphone; a longer one is held, and letting go ends it. */
const PRESSED = 400;
const KEPT = "uav-room-microphone";

/** What became of a question, as a text of this module. */
export const fate = (q: Asked) => `classroom.asked.${q.note.startsWith("room_") ? q.note : q.state === "waiting" ? q.note || "waiting" : q.state}`;

/**
 * The microphone behind a button: held, or with `press` also pressed once, and then it listens until nobody speaks any more. He is quiet while it is open.
 * The noise of the room is learned while it is open, and the next time it starts with what it knows. No sound is kept.
 */
export function useMic(session: string, sent: (q: Asked) => void, tells: (text: string) => void, { press = false, device = "" } = {}) {
  const { t } = useTexts();
  const [mic, setMic] = useState<"" | "opening" | "open" | "sending">("");
  const recorder = useRef<Recorder | null>(null), since = useRef(0), stays = useRef(false), noise = useRef(-1), gone = useRef(false), early = useRef(false);
  useEffect(() => {
    gone.current = false;
    return () => void ((gone.current = true), recorder.current?.stop()); // it never stays open behind a page that is gone
  }, []);
  const listening = (on: boolean) => void call("POST", `/classroom/sessions/${session}/listening`, { on }).catch(() => undefined);
  const open = async () => {
    if (mic) return;
    since.current = Date.now();
    stays.current = early.current = false;
    setMic("opening");
    tells("");
    listening(true);
    const r = new Recorder((what) => (what === "long" || (what === "ended" && stays.current)) && void close(), noise.current);
    try {
      await r.start(device);
      if (gone.current) return void r.stop();
      recorder.current = r;
      setMic("open");
      if (early.current) void close(); // let go before it was open
    } catch {
      setMic("");
      listening(false);
      tells(t("classroom.mic_refused"));
    }
  };
  const close = async () => {
    const r = recorder.current;
    if (!r) return void (early.current = true);
    recorder.current = null;
    setMic("sending");
    noise.current = r.noise;
    const sound = await r.stop();
    if (sound.length < 3200) {
      listening(false);
      tells(t("classroom.mic_short"));
    } else await sendVoice(session, sound).then(sent, () => (listening(false), tells(t("problem.mistake"))));
    setMic("");
  };
  /** Letting go: a short press leaves it open, where that is wanted. */
  const up = () => (press && !stays.current && Date.now() - since.current < PRESSED ? void (stays.current = true) : void close());
  const down = () => (mic === "open" && stays.current ? void (since.current = 0) : void open());
  return {
    mic,
    hold: {
      "aria-pressed": mic === "open",
      onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => e.button === 0 && (e.currentTarget.setPointerCapture(e.pointerId), down()),
      onPointerUp: up,
      onPointerCancel: () => void close(),
      onKeyDown: (e: React.KeyboardEvent) => (e.key === " " || e.key === "Enter") && (e.preventDefault(), e.stopPropagation(), e.repeat || down()), // on the big screen the space bar stops the lesson
      onKeyUp: (e: React.KeyboardEvent) => (e.key === " " || e.key === "Enter") && up(),
      onClick: (e: React.MouseEvent) => !e.detail && (mic === "open" ? void close() : (void open(), void (stays.current = press))), // from a screen reader: once to open, once to end
    },
  };
}

/** One microphone for the whole class. The teacher holds the button or presses it once; one student speaks. */
export function RoomMic({ session, tells, sent }: { session: string; tells: (text: string) => void; sent: (q: Asked) => void }) {
  const { t } = useTexts();
  const { mic, hold } = useMic(session, sent, tells, { press: true, device: localStorage.getItem(KEPT) ?? "" });
  return (
    <button type="button" className={`uav-btn uav-btn--primary cl-room ${mic === "open" ? "cl-room--on" : ""}`} {...hold} title={t("classroom.room.how")}>
      <Icon name="mic" size={20} />
      {t({ "": "classroom.room.hold", opening: "classroom.mic_opens", open: "classroom.room.open", sending: "classroom.sending" }[mic])}
    </button>
  );
}

/** Which microphone it is, when this computer has more than one; and how many in this class may not be heard. */
export function RoomSettings({ session }: { session: string }) {
  const { t } = useTexts(), [all, setAll] = useState<MediaDeviceInfo[]>([]), [device, setDevice] = useState(localStorage.getItem(KEPT) ?? ""), [without, setWithout] = useState(0);
  useEffect(() => {
    void navigator.mediaDevices?.enumerateDevices().then((d) => setAll(d.filter((x) => x.kind === "audioinput" && x.label && x.deviceId !== "default" && x.deviceId !== "communications")), () => undefined); // no names before the first yes to the microphone
    void call<{ without: number }>("GET", `/classroom/sessions/${session}/room`).then((r) => setWithout(r.without), () => undefined);
  }, [session]);
  const choose = (id: string) => (setDevice(id), id ? localStorage.setItem(KEPT, id) : localStorage.removeItem(KEPT));
  return (
    <>
      {all.length > 1 && (
        <Select label={t("classroom.room.which")} value={all.some((d) => d.deviceId === device) ? device : ""} onChange={(e) => choose(e.target.value)}
          options={[{ value: "", label: t("classroom.room.usual") }, ...all.map((d) => ({ value: d.deviceId, label: d.label }))]} />
      )}
      {without > 0 && <p className="cl-muted">{t("classroom.room.without", { n: without })}</p>}
    </>
  );
}
