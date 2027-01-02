import { useCallback, useEffect, useRef, useState, type ComponentProps, type CSSProperties } from "react";
import type { AvatarProfile } from "../avatars";
import { Brand, Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { LevelMeter } from "../components/LevelMeter";
import { audioConstraints, describeMediaError, stopStream, type MediaProblem } from "../media/media";
import { captionTail, TablePanel } from "../screens/CallRoom";
import { ProblemAlert } from "../screens/PreCall";
import { SeeingPart, useSeeing } from "../seeing/SeeingParts";
import type { AnswerTable } from "../session/answerTable";
import { createSession } from "../session/createSession";
import type { Cues } from "../session/cues";
import { MIXED_FRAMES } from "../session/liveAvatar";
import { Match } from "../session/match";
import type { AvatarSession, CallState, Tongue } from "../session/types";
import { AlivePicture } from "./AlivePicture";
import { asLines, device, Measure, measuring } from "./measure";
import { askAccess, asksAgain, clock, joinsLine, MIC_GONE, noVideoLine, queueLine, readyLine, refusedText, VOICE_NOW, waitForPlace, type PublicCalls, type Refused } from "./visit";
import { Contact } from "./VisitParts";
import { looks, pieces, WORDS } from "./words";
import "./visit.css";

interface Props {
  avatar: AvatarProfile;
  others: AvatarProfile[];
  calls: PublicCalls;
  video: boolean;
  /** Asks for the next call: the sheet comes first. */
  onCall: (id: string) => void;
  onLeave: () => void;
}

type Phase =
  | { at: "microphone" }
  | { at: "queue"; number?: number; waitS: number }
  | { at: "turn"; until: number }
  | { at: "call" }
  | { at: "over"; reason: string }
  | { at: "refused"; why: Refused };


/** The caller's choice for the room sound, kept in this browser: on until he turns it off. */
const ROOM_KEY = "uav-room-sound";
function roomSoundWanted(): boolean {
  try {
    return localStorage.getItem(ROOM_KEY) !== "off";
  } catch {
    return true; // this browser keeps nothing
  }
}
function keepRoomSound(on: boolean): void {
  try {
    localStorage.setItem(ROOM_KEY, on ? "on" : "off");
  } catch {
    /* then for this call only */
  }
}

/** The measured calls of this tab, with ?measure in the address; else it stays empty. */
const measured: Measure[] = [];

/** A phone goes dark when nobody touches it, and its microphone stops: not while a visitor waits or talks. */
function useAwake(on: boolean): void {
  useEffect(() => {
    if (!on) return;
    let lock: WakeLockSentinel | null = null;
    let here = true;
    const keep = () => void navigator.wakeLock?.request("screen").then((l) => {
      if (here) lock = l;
      else void l.release();
    }).catch(() => undefined);
    const again = () => document.visibilityState === "visible" && keep();
    keep();
    document.addEventListener("visibilitychange", again); // the browser lets go when the page is hidden
    return () => {
      here = false;
      document.removeEventListener("visibilitychange", again);
      void lock?.release();
    };
  }, [on]);
}

/** Seconds until a moment, counted down on the screen. */
function useCountdown(until: number | null): number | null {
  const [, tick] = useState(0);
  useEffect(() => {
    if (until === null) return;
    const id = setInterval(() => tick((n) => n + 1), 250);
    return () => clearInterval(id);
  }, [until]);
  return until === null ? null : Math.max(0, Math.ceil((until - Date.now()) / 1000));
}

/** One public call from the microphone check to the page after it. */
export function VisitRoom({ avatar, others, calls, video, onCall, onLeave }: Props) {
  const [phase, setPhase] = useState<Phase>(calls.refused ? { at: "refused", why: calls.refused } : { at: "microphone" });
  const refused = useRef(!!calls.refused);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [problem, setProblem] = useState<MediaProblem | null>(null);
  const [heard, setHeard] = useState(false);
  const [micGone, setMicGone] = useState(false); // it ended by itself, and there is no other
  const mic = useRef<MediaStream | null>(null);
  const leaveQueue = useRef<(() => void) | null>(null);
  const asked = useRef(0); // which question for the microphone counts: after the end none does

  const askMic = useCallback(async () => {
    const mine = ++asked.current;
    setProblem(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints() }), since = performance.now();
      if (mine !== asked.current) return stopStream(s);
      stopStream(mic.current);
      mic.current = s;
      s.getAudioTracks()[0]?.addEventListener("ended", () => { // unplugged, or taken back in the browser: perhaps there is another one
        if (mic.current !== s) return;
        if (asksAgain(performance.now() - since)) void askMic();
        else setMicGone(true);
      });
      setStream(s);
      setMicGone(false);
    } catch (err) {
      if (mine !== asked.current) return;
      setProblem(describeMediaError(err, "microphone"));
      setMicGone(!!mic.current);
    }
  }, []);
  const quit = useCallback(() => {
    asked.current++;
    leaveQueue.current?.();
    leaveQueue.current = null;
    stopStream(mic.current);
    mic.current = null;
    setStream(null);
  }, []);
  useEffect(() => {
    if (!refused.current) void askMic();
    return quit;
  }, [askMic, quit]);

  const join = () => {
    let waited = false;
    setPhase({ at: "queue", waitS: 0 });
    leaveQueue.current?.();
    leaveQueue.current = waitForPlace((w) => {
      if (w.type === "queue") {
        waited = true;
        setPhase({ at: "queue", number: w.number, waitS: w.wait_s });
      } else if (w.type === "turn") setPhase((p) => (p.at !== "queue" ? p : waited ? { at: "turn", until: Date.now() + w.keep_s * 1000 } : { at: "call" }));
      else setPhase((p) => (p.at === "call" ? p : { at: "refused", why: w.type === "lost" ? { code: "taken", wait_s: 0 } : w }));
    });
  };
  const connected = useCallback(() => {
    leaveQueue.current?.(); // the call has its place now
    leaveQueue.current = null;
  }, []);
  const over = useCallback((reason: string) => {
    quit();
    setPhase({ at: "over", reason });
  }, [quit]);

  useAwake(phase.at === "queue" || phase.at === "turn" || phase.at === "call");
  const left = useCountdown(phase.at === "turn" ? phase.until : null);
  const title = phase.at === "turn" ? "It is your turn" : null;
  useEffect(() => {
    if (!title) return;
    const before = document.title;
    document.title = title;
    return () => void (document.title = before);
  }, [title]);

  if (phase.at === "call" && stream) return <Call avatar={avatar} video={video} stream={stream} micGone={micGone} onMic={() => void askMic()} callS={calls.call_s} sees={!!calls.sees} onConnected={connected} onOver={over} />;
  if (phase.at === "over" || phase.at === "refused") {
    return <After key={phase.at} avatar={avatar} others={others} calls={calls} why={phase.at === "refused" ? phase.why : null} reason={phase.at === "over" ? phase.reason : ""} onCall={onCall} onLeave={onLeave} />;
  }
  return (
    <main className="vs vs-page" aria-labelledby="vs-title">
      <Brand />
      <section className="vs-panel">
        <Portrait avatar={avatar} className="vs-panel__picture" alt={`${avatar.name}, an AI avatar`} eager />
        {phase.at === "microphone" ? (
          <>
            <h1 id="vs-title">Check your microphone</h1>
            {problem ? <ProblemAlert problem={problem} /> : <p role="status">{!stream ? "Allow the microphone in your browser." : heard ? "We can hear you" : "Say something to test it."}</p>}
            {stream && <LevelMeter stream={stream} variant="dark" onHeard={() => setHeard(true)} />}
            {problem ? (
              <button type="button" className="vs-btn vs-btn--main" onClick={() => void askMic()}>Try again</button>
            ) : (
              <button type="button" className="vs-btn vs-btn--main" disabled={!stream} onClick={join}>Join the call</button>
            )}
          </>
        ) : (
          <div className="vs-stack" role="status">
            <h1 id="vs-title">{phase.at === "turn" ? "It is your turn" : phase.at === "queue" && phase.number ? queueLine(phase.number, phase.waitS) : "Connecting…"}</h1>
            {phase.at === "queue" && !!phase.number && <p>Another visitor is in a call. Keep this page open.</p>}
          </div>
        )}
        {phase.at === "turn" && (
          <>
            <button type="button" className="vs-btn vs-btn--main" onClick={() => setPhase({ at: "call" })} autoFocus>Start the call</button>
            <p>Your place is kept for <span role="timer">{left}</span> s.</p>
          </>
        )}
        <button type="button" className="vs-btn" onClick={onLeave}>Leave</button>
      </section>
    </main>
  );
}

function Call({ avatar, video, stream, micGone, onMic, callS, sees, onConnected, onOver }: { avatar: AvatarProfile; video: boolean; stream: MediaStream; micGone: boolean; onMic: () => void; callS: number; sees: boolean; onConnected: () => void; onOver: (reason: string) => void }) {
  const [state, setState] = useState<CallState>("idle");
  const [until, setUntil] = useState<number | null>(null);
  const [bye, setBye] = useState(false);
  const [picture, setPicture] = useState(false);
  const [preparing, setPreparing] = useState<{ until: number | null; cold?: boolean; joins?: boolean } | null>(video ? { until: null } : null);
  const [failed, setFailed] = useState<{ code?: string } | null>(null);
  const [lines, setLines] = useState<{ you: string; avatar: string; yours?: Tongue; his?: Tongue; written?: boolean }>({ you: "", avatar: "" });
  const [tongue, setTongue] = useState<Tongue>("en"); // of his last answer: the small words of the page follow it
  const [captions, setCaptions] = useState(true);
  const [micOn, setMicOn] = useState(true);
  const [room, setRoom] = useState(roomSoundWanted);
  const [cues, setCues] = useState<Cues | null>(null);
  const [table, setTable] = useState<AnswerTable | null>(null);
  const [notice, setNotice] = useState("");
  const [stopped, setStopped] = useState(""); // a line that stays until it is no longer true
  const [deaf, setDeaf] = useState(false); // this browser cannot take another microphone into the call
  const [face, setFace] = useState<"off" | "soon" | "on">("off"); // of the live picture: "soon" while his answer waits for it
  const session = useRef<AvatarSession | null>(null);
  const slot = useRef<HTMLDivElement>(null);
  const left = useCountdown(until) ?? callS;
  const ready = useCountdown(preparing?.until ?? null);

  useEffect(() => {
    const s = createSession(video ? "live" : "voice");
    session.current = s;
    setCues(s.cues);
    if (s.live) {
      slot.current?.appendChild(s.live.canvas);
      s.live.match = new Match(avatar.portraitUrl, avatar.live, !!avatar.alive?.head); // `head` is measured for made-up people only: no picture of a real person is bent
      s.live.onFace = setFace;
    }
    const times = measuring() ? new Measure(avatar.name, device(navigator.userAgent), new Date().toLocaleString("en-GB")) : null;
    if (times) measured.push(times);
    const off = s.subscribe((e) => {
      times?.on(e);
      if (e.type === "state") {
        setState(e.state);
        if (e.state !== "connecting") onConnected();
        if (e.state === "ended" || e.state === "failed") onOver(e.reason ?? "");
      } else if (e.type === "clock") setUntil(Date.now() + e.leftS * 1000);
      else if (e.type === "goodbye") setBye(true);
      else if (e.type === "table") setTable(e);
      else if (e.type === "notice") (e.stays || !e.text ? setStopped : setNotice)(e.text);
      else if (e.type === "caption") {
        setLines((l) => (e.speaker === "user" ? { you: e.text, avatar: "", yours: e.lang } : { ...l, avatar: e.text, his: e.lang, written: e.written }));
        if (e.speaker === "avatar" && e.lang) setTongue(e.lang);
      }
      else if (e.type === "live-avatar" && !e.on) setPicture(false);
      else if (e.type === "live-status") {
        setFailed(e.state === "failed" ? { code: e.code } : null);
        if (e.state === "voice" && e.code === "lost") setNotice(VOICE_NOW);
        setPicture(e.state === "ready");
        if (e.state === "ready" || e.state === "voice" || e.state === "failed") setPreparing(null);
        else setPreparing((p) => ({
          until: p?.until ?? (e.aboutS ?? e.etaS ? Date.now() + (e.aboutS ?? e.etaS ?? 0) * 1000 : null),
          cold: p?.cold || e.state !== "connecting",
          joins: !!p?.cold && e.state === "connecting", // the GPU has started and is ready: only seconds are missing
        }));
      }
    });
    s.connect({ avatarId: avatar.id, avatarName: avatar.name, microphone: stream.getAudioTracks()[0] ?? null });
    return () => {
      off();
      s.live?.canvas.remove();
      s.end("You left the call");
      session.current = null;
    };
    // One session for one call.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 8000);
    return () => clearTimeout(id);
  }, [notice]);

  const from = useRef(stream);
  useEffect(() => { // another microphone in the same call; whoever is muted stays muted
    const track = stream.getAudioTracks()[0];
    if (from.current === stream || !track) return;
    from.current = stream;
    track.enabled = micOn;
    setDeaf(session.current?.setMicrophone?.(track) === false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream]);
  const noMic = micGone || deaf, hears = micOn && !noMic, line = stopped || (noMic ? MIC_GONE : notice);

  const mute = () => {
    if (noMic) {
      session.current?.setMicrophoneEnabled(true);
      setMicOn(true);
      return onMic();
    }
    const track = stream.getAudioTracks()[0];
    if (!track) return;
    track.enabled = !micOn;
    session.current?.setMicrophoneEnabled(!micOn);
    setMicOn(!micOn);
  };
  const camera = useCamera((text) => setNotice(text), sees), seeing = useSeeing(camera.stream, session, sees, setNotice);
  const waiting = preparing || failed;
  const together = !waiting && (state === "listening" || state === "thinking" || state === "speaking");
  useEffect(() => session.current?.setRoomSound?.(room && together), [room, together]);
  const toggleRoom = () => {
    keepRoomSound(!room);
    setRoom(!room);
  };
  const words = WORDS[tongue], of = (text: string) => (tongue === "en" ? {} : looks(tongue, text)), say = (text: string) => (tongue === "en" ? text : <span {...of(text)}>{text}</span>);
  return (
    <main className="vs vs-call" aria-label={`Call with ${avatar.name}`} data-state={state} data-picture={picture ? "live" : "still"} data-words={captions || line || lines.written ? "on" : "off"} data-hands={avatar.alive?.hands ? "on" : "off"}
      style={{ "--photo": avatar.ratio ?? 1, "--shape": Math.max(avatar.ratio ?? 1, 4 / 3), "--from-top": parseFloat(avatar.portraitPosition.split(" ")[1]) / 100 } as CSSProperties}>
      <div className="vs-call__stage">
        <div className="vs-call__frame">
          <div className="vs-call__picture">
            <div className="vs-call__scene">
              <Portrait avatar={avatar} className="vs-call__still" eager alt={`${avatar.name}, an AI avatar`} />
              {avatar.alive && cues && <AlivePicture url={avatar.portraitUrl} map={avatar.alive} now={{ speaking: state === "speaking", covered: picture && face !== "off", state, waits: !!preparing, cut: !session.current?.live?.match?.bends }} cues={cues}
                onAlive={(on) => void (session.current?.live && (session.current.live.from = on ? MIXED_FRAMES : 0))} />}
              <div className={`vs-call__live${avatar.live ? " vs-call__live--part" : ""}`} ref={slot} hidden={!picture}
                style={avatar.live && { left: `${avatar.live.x * 100}%`, top: `${avatar.live.y * 100}%`, width: `${avatar.live.width * 100}%` }} />
            </div>
            <span className="vs-label vs-call__label">AI avatar</span>
            {waiting && (
              <div className="vs-call__wait" role="status">
                <p>{failed ? noVideoLine(avatar.name, failed.code) : preparing?.joins ? joinsLine(avatar.name) : readyLine(avatar.name, ready ?? undefined)}</p>
                {!failed && <small>{avatar.name} cannot hear you yet, and will greet you first.</small>}
                <button type="button" className="vs-btn vs-btn--main" onClick={() => session.current?.voiceOnly?.()}>Talk by voice now</button>
              </div>
            )}
          </div>
          {table && <TablePanel key={table.turnId} table={table} onClose={() => setTable(null)} />}
          <SeeingPart name={avatar.name} seeing={seeing} />
          <div className="vs-call__you" data-camera={camera.stream ? "on" : "off"}>
            {camera.stream ? <SelfPicture stream={camera.stream} /> : <Icon name="user" size={32} />}
            <p className="vs-call__me">{!hears && <Icon name="micOff" size={14} />}<b {...of(words.you)}>{words.you}</b>{camera.stream && <small {...of(words.onlyYou)}>{words.onlyYou}</small>}</p>
          </div>
        </div>
      </div>
      <div className="vs-call__words" aria-live="polite">
        {line && <p className="vs-caption vs-caption--notice">{line}</p>}
        {captions && lines.you && <p className="vs-caption vs-caption--you" {...looks(lines.yours, lines.you)}><b>{words.you}</b> <Said text={captionTail(lines.you)} lang={lines.yours} /></p>}
        {(captions || lines.written) && lines.avatar && (
          <p className={`vs-caption${lines.written ? " vs-caption--written" : ""}`} {...looks(lines.his, lines.avatar)}>
            <b>{avatar.name}</b> {lines.written && <><small className="vs-caption__mark">{words.written}</small>{" "}</>}<Said text={lines.written ? lines.avatar : captionTail(lines.avatar)} lang={lines.his} />
          </p>
        )}
      </div>
      <footer className="vs-call__bar">
        <p className="vs-call__info">
          <span {...of(words.left[0])}>{words.left[0]}<span className="vs-clock" role="timer" aria-label="Time left">{clock(left)}</span>{words.left[1]}</span>
          <span role="status"><b>{avatar.name}</b>{!waiting && <> · {say(bye ? words.goodbye : words.state[state])}</>}</span>
          <span className="vs-call__voice" aria-hidden="true"><i /><i /><i /></span>
        </p>
        <nav className="vs-call__buttons" {...(tongue !== "en" && { lang: looks(tongue, words.end).lang })} aria-label="Call controls">
          <RoundButton name={hears ? words.mute : words.unmute} icon={hears ? "mic" : "micOff"} pressed={!hears} look={hears ? "" : "off"} onClick={mute} />
          <RoundButton name={camera.stream ? words.cameraOff : words.cameraOn} icon={camera.stream ? "camera" : "cameraOff"} pressed={!!camera.stream} look={camera.stream ? "" : "off"} onClick={camera.toggle} />
          <RoundButton name={words.end} icon="phoneEnd" look="end" onClick={() => session.current?.end("You ended the call")} />
        </nav>
        <div className="vs-call__more" {...(tongue !== "en" && { lang: looks(tongue, words.end).lang })}>
          <RoundButton name={words.room} icon="room" pressed={room} look={room ? "plain-on" : "plain"} onClick={toggleRoom} />
          <RoundButton name={words.captions} icon="captions" pressed={captions} look={captions ? "plain-on" : "plain"} onClick={() => setCaptions((c) => !c)} />
        </div>
      </footer>
    </main>
  );
}

/** In a line from right to left a name, a price or a telephone number keeps its own order. */
function Said({ text, lang }: { text: string; lang?: Tongue }) {
  return looks(lang, text).dir !== "rtl" ? <>{text}</> : <>{pieces(text).map((piece, i) => (i % 2 ? <bdi key={i} dir="ltr">{piece}</bdi> : piece))}</>;
}

function RoundButton({ name, icon, pressed, look = "", onClick }: { name: string; icon: ComponentProps<typeof Icon>["name"]; pressed?: boolean; look?: "" | "off" | "end" | "plain" | "plain-on"; onClick: () => void }) {
  return (
    <button type="button" className={`vs-round${look && ` vs-round--${look}`}`} aria-label={name} title={name} aria-pressed={pressed} onClick={onClick}>
      <Icon name={icon} size={24} />
    </button>
  );
}

/** The caller's own camera, off until they turn it on. Its picture stays in this page: no line of the call gets it. After a yes of its own this browser looks at it too
 *  (seeing/SeeingParts.tsx), and only words such as "nod" go to the avatar. */
function useCamera(onProblem: (text: string) => void, fine: boolean) {
  const [stream, setStream] = useState<MediaStream | null>(null);
  const now = useRef<MediaStream | null>(null);
  const asking = useRef(false);
  const here = useRef(true);
  const stop = () => {
    stopStream(now.current);
    now.current = null;
  };
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      stop();
    };
  }, []);
  const toggle = async () => {
    if (asking.current) return;
    if (now.current) {
      stop();
      return setStream(null);
    }
    asking.current = true;
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: fine ? 1280 : 640 }, height: { ideal: fine ? 720 : 360 }, facingMode: "user" } }); // a smile is two points wide in the small one
      if (!here.current) return stopStream(s);
      now.current = s;
      s.getVideoTracks()[0]?.addEventListener("ended", () => now.current === s && (stop(), setStream(null))); // unplugged, or taken back in the browser
      setStream(s);
    } catch (err) {
      if (here.current) onProblem(describeMediaError(err, "camera").title);
    } finally {
      asking.current = false;
    }
  };
  return { stream, toggle: () => void toggle() };
}

function SelfPicture({ stream }: { stream: MediaStream }) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (video.current) video.current.srcObject = stream;
  }, [stream]);
  return <video ref={video} autoPlay muted playsInline aria-label="Your camera" />;
}

/** After a call, and when a call cannot start: why, the way to the next one, and the contact. */
function After({ avatar, others, calls, why, reason, onCall, onLeave }: { avatar: AvatarProfile; others: AvatarProfile[]; calls: PublicCalls; why: Refused | null; reason: string; onCall: (id: string) => void; onLeave: () => void }) {
  const [no, setNo] = useState<Refused | null>(why);
  const [until, setUntil] = useState<number | null>(why?.code === "gap" ? Date.now() + why.wait_s * 1000 : null);
  const [checked, setChecked] = useState(!!why); // may he call again? Until the server has said it, the buttons wait
  useEffect(() => {
    if (why) return;
    let here = true;
    // The server counts the end of the call a moment after the page.
    const id = setTimeout(() => void askAccess().then((a) => {
      const r = a?.public_calls?.refused ?? null;
      if (!here) return;
      setChecked(true);
      if (r?.code === "busy") return;
      setNo(r);
      setUntil(r?.code === "gap" ? Date.now() + r.wait_s * 1000 : null);
    }), 700);
    return () => {
      here = false;
      clearTimeout(id);
    };
  }, [why]);
  const wait = useCountdown(until);
  const now = no?.code === "gap" && wait === 0 ? null : no;
  const text = why && now ? refusedText(now, avatar.name) : null;
  const stop = !checked || now?.code === "day" || now?.code === "gap";
  return (
    <main className="vs vs-page" aria-labelledby="vs-title" data-refused={now?.code ?? ""}>
      <Brand />
      <section className="vs-panel">
        <Portrait avatar={avatar} className="vs-panel__picture" alt={`${avatar.name}, an AI avatar`} />
        <h1 id="vs-title">{text?.title ?? (why ? "You can call now" : "Thank you for the call")}</h1>
        {text ? <p>{text.text}</p> : reason && <p>{reason.replace(/\.?$/, ".")}</p>}
        {!why && now?.code === "day" && <p>{refusedText(now, avatar.name).text}</p>}
        {now?.code === "gap" && <p>You can call again in <span role="timer">{wait}</span> s.</p>}
        {now?.code !== "day" && (
          <div className="vs-row">
            <button type="button" className="vs-btn vs-btn--main" disabled={stop} onClick={() => onCall(avatar.id)}>Call again</button>
            {others.map((a) => (
              <button key={a.id} type="button" className="vs-btn" disabled={stop} onClick={() => onCall(a.id)}>Talk to {a.name}</button>
            ))}
          </div>
        )}
        <Contact lines={calls.contact} />
        {!why && measured.length > 0 && <Times />}
        <button type="button" className="vs-btn" onClick={onLeave}>Back to the first page</button>
      </section>
    </main>
  );
}

/** For the testers, with ?measure in the address: the times of the last call to read, and those of all calls of this tab to copy. */
function Times() {
  const [copied, setCopied] = useState(false);
  return (
    <section className="vs-times" aria-label="Test times">
      <dl>
        {measured[measured.length - 1].rows().map(([what, value]) => (
          <div key={what}>
            <dt>{what}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <button type="button" className="vs-btn" onClick={() => void navigator.clipboard.writeText(asLines(measured)).then(() => setCopied(true), () => setCopied(false))}>
        {copied ? "Copied" : measured.length > 1 ? `Copy the times of ${measured.length} calls` : "Copy the times"}
      </button>
    </section>
  );
}
