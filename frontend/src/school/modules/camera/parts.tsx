import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { call, Refused, standIn } from "../../kit/api";
import { link, newTab } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Button, Card, Check, Icon, Notice, Pill, Select, Wrong } from "../../kit/ui";
import type { Counted } from "./counting";
import { Counter } from "./counter";
import { counting, LOADING, ONE, within, type Eye, type Lesson, type Now, type Numbers, type Run } from "./run";
import empty from "./practice/empty.webp";
import five from "./practice/five.webp";
import quiet from "./practice/five-quiet.webp";
import one from "./practice/one.webp";
import two from "./practice/two.webp";

/** The types of the service (school/modules/camera/api.py). */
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
  attention: boolean;
  attention_why: string;
  mine: boolean;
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

function TwoNumbers({ people, hands, front }: Numbers) {
  const { t } = useTexts();
  return (
    <p className="cam-numbers">
      <span><Icon name="user" size={26} />{t("camera.people", { n: people })}</span>
      <span><Icon name="hand" size={26} />{t("camera.hands", { n: hands })}</span>
      {front !== undefined && <span><Icon name="user" size={26} />{t("camera.front", { n: front })}</span>}
    </p>
  );
}

// --- the count of a class -----------------------------------------------------------------------------------------------------------------------------------------

/** Also when the page is just being closed: keepalive lets the call go out. */
const stopRun = (group: string, run: string, opened: boolean) =>
  fetch(`/school-api/camera/classes/${group}/stop`, {
    method: "POST",
    keepalive: true,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
    body: JSON.stringify({ run, opened }),
  }).catch(() => undefined);

/** The camera of this PC, without sound. The video starts with the first picture, so that nobody waits for it while the camera is already open and unknown to the page. */
async function openCamera(gone: () => void): Promise<Eye<ImageBitmap>> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 10 } } }).catch(() => {
    throw new Refused(400, { say: "The browser did not open a camera.", do: "", code: "camera_closed" });
  });
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.srcObject = stream;
  stream.getVideoTracks()[0]?.addEventListener("ended", gone);
  let plays: Promise<void> | undefined;
  return {
    picture: async () => (await (plays ??= video.play()), createImageBitmap(video)),
    close: () => (stream.getTracks().forEach((track) => track.stop()), void (video.srcObject = null)),
  };
}

/** Opens the camera after the yes of the service, counts once a second, and closes it: with the click, with the page, or when the service says no or nothing (run.ts). */
function useCount(canvas: RefObject<HTMLCanvasElement | null>, shown: RefObject<boolean>, painted: () => void, changed: () => void) {
  const { t } = useTexts();
  const [now, setNow] = useState<{ step: "off" | Now["step"]; group?: Group; lesson?: Lesson; seen?: Numbers }>({ step: "off" });
  const [ended, setEnded] = useState<Refused | "stopped">();
  const stop = useRef<((why?: "stopped") => void) | null>(null);
  const word = useRef("");
  word.current = t("camera.hand_up");

  const start = (group: Group) => {
    if (stop.current) return;
    let stopping: Promise<unknown> = Promise.resolve();
    const counter = new Counter(), clock = new Worker(new URL("./clock.ts", import.meta.url), { type: "module" });
    let lesson = ""; // the count goes by the lesson: on a server with two copies it then always reaches the one that holds it
    const count = counting<ImageBitmap>({
      now: () => performance.now(),
      load: counter.opened,
      begin: () => call<Run>("POST", `/camera/classes/${group.id}/start`).then((r) => ((lesson = r.lesson.id), r)),
      life: (run, seen) => call<Run>("PUT", `/camera/sessions/${lesson}/count`, { run, ...seen }),
      end: (run, opened) => void (stopping = stopRun(group.id, run, opened)),
      camera: () => openCamera(() => count.finish("camera_gone")),
      count: async (picture, front) => {
        const board = shown.current ? canvas.current : null, size = { width: picture.width };
        if (board) (paint(board, picture), painted());
        const counted = await counter.count(picture, front);
        if (board && shown.current) draw(board, counted.bodies, size, word.current);
        return counted;
      },
      tell: (is) => setNow({ ...is, group }),
      over: (why) => {
        clearInterval(second);
        clock.terminate();
        counter.close();
        stop.current = null;
        setNow({ step: "off" });
        setEnded(why === undefined || why === "stopped" || why instanceof Refused ? why : new Refused(400, { say: "The camera is off.", do: "", code: typeof why === "string" ? why : why.problem.code }));
        void within(stopping, 5000, "").catch(() => undefined).then(changed); // the table asks only when the service knows that it is over
      },
    });
    clock.onmessage = count.tick;
    const second = setInterval(count.tick, 1000); // in case the clock itself does not start
    stop.current = count.finish;
    setEnded(undefined);
  };

  // closing the page or going to another one closes the camera
  useEffect(() => {
    const leave = () => stop.current?.();
    window.addEventListener("pagehide", leave);
    return () => (window.removeEventListener("pagehide", leave), leave());
  }, []);
  return { now, ended, start, stop: useCallback(() => stop.current?.("stopped"), []) };
}

/** The yes of the students is asked by module 3. As long as that is not built, the pages say what happens instead. */
export function StudentsYes({ yes }: { yes: "asked" | "assumed" | "missing" }): ReactNode {
  const { t } = useTexts();
  if (yes === "asked") return null;
  return yes === "assumed" ? <p className="cam-small">{t("camera.yes.assumed")}</p> : <Notice kind="warning" title={t("camera.yes.missing")} />;
}

/** Start and stop for the classes for which the school said yes. It stays on the page when the last yes is taken back, so that the teacher reads why the camera went off. */
export function CountNow({ groups, changed, running }: { groups: Group[]; changed: () => void; running: (group?: string) => void }) {
  const { t } = useTexts();
  const canvas = useRef<HTMLCanvasElement>(null), shown = useRef(false);
  const [show, setShow] = useState(false), [drawn, setDrawn] = useState(false), [chosen, setChosen] = useState("");
  const { now, ended, start, stop } = useCount(canvas, shown, () => setDrawn(true), changed);
  const group = groups.find((g) => g.id === chosen) ?? groups.find((g) => g.lesson) ?? groups[0];
  const counts = now.step !== "off", here = now.group?.id;
  useEffect(() => void (!counts && (setShow(false), setDrawn(false), (shown.current = false))), [counts]); // each start begins without the picture
  useEffect(() => running(here), [here, running]);
  if (!group && !counts) return ended && ended !== "stopped" ? <Wrong error={ended} /> : null;
  return (
    <Card title={t("camera.count.title")}>
      {ended === "stopped" ? <Notice kind="good" title={t("camera.stopped")} /> : <Wrong error={ended} />}
      {now.step === "off" && (
        <form className="ks-form" onSubmit={(e) => (e.preventDefault(), start(group))}>
          {groups.length > 1 && <Select label={t("camera.class")} value={group.id} onChange={(e) => setChosen(e.target.value)} options={groups.map((g) => ({ value: g.id, label: g.lesson ? t("camera.class_with_lesson", { class: g.name, lesson: g.lesson.title }) : g.name }))} />}
          <p>{group.lesson ? t("camera.start.lesson", { class: group.name, lesson: group.lesson.title }) : t("camera.start.none", { class: group.name })}</p>
          <div className="ks-row">
            {group.lesson ? <Button kind="primary" type="submit" icon="camera">{t("camera.start")}</Button> : <a className="uav-btn uav-btn--secondary" href={link("/classroom")}>{t("camera.to_classroom")}</a>}
          </div>
        </form>
      )}
      {counts && (
        <>
          <div className="cam-sign" role="status">
            {now.step !== "loading" && <span className="cam-dot" aria-hidden="true" />}
            <div>
              <b>{t(now.step === "loading" ? "camera.loading" : now.step === "opening" ? "camera.opening" : "camera.sign.now")}</b>
              {now.step === "on" && now.lesson && <p>{t("camera.goes_to", { class: now.group!.name, lesson: now.lesson.title })}</p>}
            </div>
            <Button kind="danger" icon="cameraOff" onClick={stop}>{t("camera.stop")}</Button>
          </div>
          {now.seen && <TwoNumbers {...now.seen} />}
          <p className="cam-small">{t("camera.uncertain")} {t("camera.leave")}</p>
          {now.seen && <Check label={t("camera.show")} checked={show} onChange={(e) => (setShow(e.target.checked), setDrawn(false), (shown.current = e.target.checked))} />}
          {show && !drawn && <p className="cam-small">{t("camera.show.wait")}</p>}
          <canvas ref={canvas} hidden={!show || !drawn} className="cam-picture" width={960} height={540} role="img" aria-label={t("camera.picture")} />
          {now.lesson && <p><a href={link(`/classroom/console/${now.lesson.id}`)} {...newTab}>{t("camera.console")}</a></p>}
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
      await within(counter.current.opened(), LOADING, "camera_practice");
      const counted = await within(counter.current.count(picture), ONE, "camera_practice");
      if (mine !== turn.current || !canvas.current) return;
      draw(canvas.current, counted.bodies, size, t("camera.hand_up"));
      setSeen(counted);
    } catch (e) {
      if (mine !== turn.current) return;
      close();
      const late = (e as { problem?: { code: string } })?.problem?.code;
      setWrong(e instanceof Refused ? e : new Refused(400, { say: String(e), do: "", code: late ?? "camera_counting" }));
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
