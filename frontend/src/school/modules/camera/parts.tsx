import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { call, Refused, standIn } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Button, Card, Check, Icon, Notice, Pill, Select, Wrong } from "../../kit/ui";
import { settled, type Counted } from "./counting";
import { Counter } from "./counter";
import empty from "./practice/empty.webp";
import five from "./practice/five.webp";
import quiet from "./practice/five-quiet.webp";
import one from "./practice/one.webp";
import two from "./practice/two.webp";

/** The types of the service (school/modules/camera/api.py). */
export interface Lesson {
  id: string;
  title: string;
}
export interface Group {
  id: string;
  name: string;
  grade: number;
  on: boolean;
  why: string;
  who: string;
  at: string | null;
  students: number;
  without_yes: number;
  lesson: Lesson | null;
  counting: boolean;
  mine: boolean;
}
interface Run {
  run: string;
  lesson: Lesson | null;
}
interface Numbers {
  people: number;
  hands: number;
}

/** The picture with a frame around each body that was counted, and the word "hand up" where one is. It is drawn on this page only. */
function draw(canvas: HTMLCanvasElement, bodies: Counted["bodies"], from: { width: number }, word: string) {
  const c = canvas.getContext("2d")!, k = canvas.width / from.width, look = getComputedStyle(canvas), colour = (name: string) => look.getPropertyValue(name).trim();
  c.font = `600 ${Math.round(canvas.width / 48)}px ${look.fontFamily}`;
  c.textBaseline = "middle";
  c.textAlign = "center";
  for (const b of bodies) {
    c.lineWidth = b.up ? 4 : 2;
    c.strokeStyle = colour(b.up ? "--uav-warning-bg" : "--uav-violet-100");
    c.strokeRect(b.x * k, b.y * k, b.w * k, b.h * k);
    if (!b.up) continue;
    const wide = c.measureText(word).width + 20, high = canvas.width / 30, x = Math.max(0, Math.min(canvas.width - wide, (b.x + b.w / 2) * k - wide / 2)), y = Math.max(0, b.y * k - high);
    c.fillStyle = colour("--uav-warning-bg");
    c.fillRect(x, y, wide, high);
    c.fillStyle = colour("--uav-warning-ink");
    c.fillText(word, x + wide / 2, y + high / 2);
  }
}
function paint(canvas: HTMLCanvasElement, picture: ImageBitmap) {
  canvas.width = 960;
  canvas.height = Math.round((960 * picture.height) / picture.width);
  canvas.getContext("2d")!.drawImage(picture, 0, 0, canvas.width, canvas.height);
}

function TwoNumbers({ people, hands }: Numbers) {
  const { t } = useTexts();
  return (
    <p className="cam-numbers">
      <span><Icon name="user" size={26} />{t("camera.people", { n: people })}</span>
      <span><Icon name="hand" size={26} />{t("camera.hands", { n: hands })}</span>
    </p>
  );
}

// --- the count of a class -----------------------------------------------------------------------------------------------------------------------------------------

const AWAY = 20_000; // the service forgets a browser that it does not hear for 20 seconds; the browser does not go on without the service either

/** Also when the page is just being closed: keepalive lets the call go out. */
const stopRun = (group: string, run: string) =>
  void fetch(`/school-api/camera/classes/${group}/stop`, {
    method: "POST",
    keepalive: true,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
    body: JSON.stringify({ run }),
  }).catch(() => undefined);

/** Opens the camera after the yes of the service, counts once a second, and closes it: with the click, with the page, or when the service says no. */
function useCount(canvas: RefObject<HTMLCanvasElement | null>, shown: RefObject<boolean>, changed: () => void) {
  const { t } = useTexts();
  const [now, setNow] = useState<{ step: "off" | "opening" | "on"; group?: Group; lesson?: Lesson | null; seen?: Numbers }>({ step: "off" });
  const [ended, setEnded] = useState<Refused | "stopped">();
  const stop = useRef<((why?: Refused | "stopped") => void) | null>(null);
  const word = useRef("");
  word.current = t("camera.hand_up");

  const start = async (group: Group) => {
    if (stop.current) return;
    let over = false, stream: MediaStream | undefined, run = "", lesson: Lesson | null = null, heard = performance.now(), told = 0;
    let counter: Counter | undefined;
    const video = document.createElement("video");
    const finish = (why?: Refused | "stopped") => {
      if (over) return;
      over = true;
      stream?.getTracks().forEach((track) => track.stop());
      video.srcObject = null;
      counter?.close();
      if (run) stopRun(group.id, run);
      stop.current = null;
      setNow({ step: "off" });
      setEnded(why);
      changed();
    };
    stop.current = finish;
    setEnded(undefined);
    setNow({ step: "opening", group });
    try {
      const begun = await call<Run>("POST", `/camera/classes/${group.id}/start`);
      if (over) return stopRun(group.id, begun.run);
      ({ run, lesson } = begun);
      heard = performance.now();
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 10 } } });
      } catch {
        throw new Refused(400, { say: "The browser did not open a camera.", do: "", code: "camera_closed" });
      }
      if (over) return stream.getTracks().forEach((track) => track.stop());
      stream.getVideoTracks()[0]?.addEventListener("ended", () => finish(new Refused(400, { say: "The camera was unplugged or switched off.", do: "", code: "camera_gone" })));
      video.muted = true;
      video.playsInline = true;
      video.srcObject = stream;
      await video.play();
      counter = new Counter();
      const last: Numbers[] = [];
      while (!over) {
        const began = performance.now();
        const picture = await createImageBitmap(video), size = { width: picture.width };
        if (over) return picture.close();
        const board = shown.current ? canvas.current : null;
        if (board) paint(board, picture);
        const counted = await counter.count(picture); // the picture is gone after this
        if (over) return;
        if (board && shown.current) draw(board, counted.bodies, size, word.current);
        last.push({ people: counted.people, hands: counted.hands });
        if (last.length > 3) last.shift();
        const seen = settled(last);
        if (performance.now() - told >= 1900) {
          told = performance.now();
          try {
            lesson = (await call<Run>("PUT", `/camera/classes/${group.id}/count`, lesson ? { run, ...seen } : { run })).lesson;
            heard = performance.now();
          } catch (e) {
            const no = e as Refused;
            if (no.problem?.code === "camera_no_lesson") lesson = null;
            else if ((no.status !== 0 && no.status < 500) || performance.now() - heard > AWAY) return finish(no);
          }
          if (over) return;
        }
        setNow({ step: "on", group, lesson, seen });
        await counter.wait(Math.max(50, 1000 - (performance.now() - began)));
      }
    } catch (e) {
      finish(e instanceof Refused ? e : new Refused(500, { say: String(e), do: "", code: "camera_counting" }));
    }
  };

  // closing the page or going to another one closes the camera
  useEffect(() => {
    const leave = () => stop.current?.();
    window.addEventListener("pagehide", leave);
    return () => (window.removeEventListener("pagehide", leave), leave());
  }, []);
  return { now, ended, start, stop: useCallback(() => stop.current?.("stopped"), []) };
}

/** Start and stop for the classes for which the school said yes. It stays on the page when the last yes is taken back, so that the teacher reads why the camera went off. */
export function CountNow({ groups, changed, running }: { groups: Group[]; changed: () => void; running: (on: boolean) => void }) {
  const { t } = useTexts();
  const canvas = useRef<HTMLCanvasElement>(null), shown = useRef(false);
  const [show, setShow] = useState(false), [chosen, setChosen] = useState("");
  const { now, ended, start, stop } = useCount(canvas, shown, changed);
  const group = groups.find((g) => g.id === chosen) ?? groups.find((g) => g.lesson) ?? groups[0];
  const counts = now.step !== "off";
  useEffect(() => void (!counts && (setShow(false), (shown.current = false))), [counts]); // each start begins without the picture
  useEffect(() => running(counts), [counts, running]);
  if (!group && !counts) return ended && ended !== "stopped" ? <Wrong error={ended} /> : null;
  return (
    <Card title={t("camera.count.title")}>
      {ended === "stopped" ? <Notice kind="good" title={t("camera.stopped")} /> : <Wrong error={ended} />}
      {now.step === "off" && (
        <form className="ks-form" onSubmit={(e) => (e.preventDefault(), void start(group))}>
          {groups.length > 1 && <Select label={t("camera.class")} value={group.id} onChange={(e) => setChosen(e.target.value)} options={groups.map((g) => ({ value: g.id, label: g.lesson ? t("camera.class_with_lesson", { class: g.name, lesson: g.lesson.title }) : g.name }))} />}
          <p>{group.lesson ? t("camera.start.lesson", { class: group.name, lesson: group.lesson.title }) : t("camera.start.alone", { class: group.name })}</p>
          <div className="ks-row"><Button kind="primary" type="submit" icon="camera">{t("camera.start")}</Button></div>
        </form>
      )}
      {counts && (
        <>
          <div className="cam-sign" role="status">
            <span className="cam-dot" aria-hidden="true" />
            <div>
              <b>{now.step === "opening" ? t("camera.opening") : t("camera.sign.now")}</b>
              <p>{now.step === "on" && (now.lesson ? t("camera.goes_to", { class: now.group!.name, lesson: now.lesson.title }) : t("camera.stays_here", { class: now.group!.name }))}</p>
            </div>
            <Button kind="danger" icon="cameraOff" onClick={stop}>{t("camera.stop")}</Button>
          </div>
          {now.seen && <TwoNumbers {...now.seen} />}
          <p className="cam-small">{t("camera.uncertain")} {t("camera.leave")}</p>
          {now.seen && <Check label={t("camera.show")} checked={show} onChange={(e) => (setShow(e.target.checked), (shown.current = e.target.checked))} />}
          <canvas ref={canvas} hidden={!show || !now.seen} className="cam-picture" width={960} height={540} role="img" aria-label={t("camera.picture")} />
          {now.lesson && <p><a href={link(`/classroom/console/${now.lesson.id}`)} target="_blank" rel="noopener">{t("camera.console")}</a></p>}
        </>
      )}
    </Card>
  );
}

// --- the practice pictures: drawn by a computer (frontend/scripts/school/camera/room.py), with what is really in them --------------------------------------------------

const PICTURES = [
  { id: "five", file: five, people: 5, hands: 3 },
  { id: "quiet", file: quiet, people: 5, hands: 0 },
  { id: "two", file: two, people: 2, hands: 1 },
  { id: "one", file: one, people: 1, hands: 1 },
  { id: "empty", file: empty, people: 0, hands: 0 },
] as const;

/** Shows at any time what the counting does, without a camera. */
export function TryIt({ disabled }: { disabled: boolean }) {
  const { t } = useTexts();
  const canvas = useRef<HTMLCanvasElement>(null), counter = useRef<Counter | null>(null), turn = useRef(0);
  const [at, setAt] = useState<(typeof PICTURES)[number]>();
  const [seen, setSeen] = useState<Counted>();
  const [wrong, setWrong] = useState<Refused>();
  const close = () => void (counter.current?.close(), (counter.current = null));
  useEffect(() => close, []);
  useEffect(() => {
    if (disabled) (close(), turn.current++, setAt(undefined), setSeen(undefined)); // the camera counts: one count at a time
  }, [disabled]);
  const look = async (one: (typeof PICTURES)[number]) => {
    const mine = ++turn.current;
    setAt(one);
    setSeen(undefined);
    setWrong(undefined);
    try {
      const picture = await createImageBitmap(await (await fetch(one.file)).blob()), size = { width: picture.width };
      if (mine !== turn.current || !canvas.current) return picture.close();
      paint(canvas.current, picture);
      counter.current ??= new Counter();
      const counted = await counter.current.count(picture);
      if (mine !== turn.current || !canvas.current) return;
      draw(canvas.current, counted.bodies, size, t("camera.hand_up"));
      setSeen(counted);
    } catch (e) {
      if (mine !== turn.current) return;
      close();
      setWrong(e instanceof Refused ? e : new Refused(500, { say: String(e), do: "", code: "camera_counting" }));
    }
  };
  const right = at && seen && seen.people === at.people && seen.hands === at.hands;
  return (
    <Card title={t("camera.try.title")}>
      <p><Pill>{t("camera.practice")}</Pill> {t("camera.try.about")}</p>
      <div className="ks-row" role="group" aria-label={t("camera.try.title")}>
        {!at && <Button icon="play" disabled={disabled} onClick={() => look(PICTURES[0])}>{t("camera.try.go")}</Button>}
        {at && PICTURES.map((p) => <Button key={p.id} small kind={p.id === at.id ? "primary" : "secondary"} aria-pressed={p.id === at.id} disabled={disabled} onClick={() => look(p)}>{t(`camera.try.${p.id}`)}</Button>)}
      </div>
      <canvas ref={canvas} hidden={!at} className="cam-picture" width={960} height={540} role="img" aria-label={at ? t("camera.try.picture", { what: t(`camera.try.${at.id}`) }) : undefined} />
      <Wrong error={wrong} again={at && (() => void look(at))} />
      <div role="status">
        {at && !seen && !wrong && <p className="ks-busy">{t("camera.try.busy")}</p>}
        {at && seen && (
          <div className="cam-result">
            <TwoNumbers people={seen.people} hands={seen.hands} />
            <p>
              {t("camera.try.truth", { people: t("camera.people", { n: at.people }), hands: t("camera.hands", { n: at.hands }) })}{" "}
              <b>{t(right ? "camera.try.right" : "camera.try.wrong")}</b>
            </p>
          </div>
        )}
      </div>
    </Card>
  );
}
