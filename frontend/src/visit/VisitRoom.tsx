import { useCallback, useEffect, useRef, useState } from "react";
import type { AvatarProfile } from "../avatars";
import { Brand, Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { LevelMeter } from "../components/LevelMeter";
import { audioConstraints, describeMediaError, stopStream, type MediaProblem } from "../media/media";
import { captionTail, TablePanel } from "../screens/CallRoom";
import { ProblemAlert } from "../screens/PreCall";
import type { AnswerTable } from "../session/answerTable";
import { createSession } from "../session/createSession";
import type { AvatarSession, CallState } from "../session/types";
import { askAccess, clock, noVideoLine, queueLine, readyLine, refusedText, VOICE_NOW, waitForPlace, type PublicCalls, type Refused } from "./visit";
import { Contact } from "./VisitParts";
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

const STATE: Record<CallState, string> = { idle: "Connecting…", connecting: "Connecting…", listening: "Listening", thinking: "Thinking…", speaking: "Speaking", reconnecting: "Connecting…", ended: "Call ended", failed: "Call ended" };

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
  const mic = useRef<MediaStream | null>(null);
  const leaveQueue = useRef<(() => void) | null>(null);
  const alive = useRef(true);

  const askMic = useCallback(async () => {
    setProblem(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints() });
      if (!alive.current) return stopStream(s);
      stopStream(mic.current);
      mic.current = s;
      setStream(s);
    } catch (err) {
      if (alive.current) setProblem(describeMediaError(err, "microphone"));
    }
  }, []);
  const quit = useCallback(() => {
    leaveQueue.current?.();
    leaveQueue.current = null;
    stopStream(mic.current);
    mic.current = null;
    setStream(null);
  }, []);
  useEffect(() => {
    alive.current = true;
    if (!refused.current) void askMic();
    return () => {
      alive.current = false;
      quit();
    };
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

  const left = useCountdown(phase.at === "turn" ? phase.until : null);
  const title = phase.at === "turn" ? "It is your turn" : null;
  useEffect(() => {
    if (!title) return;
    const before = document.title;
    document.title = title;
    return () => void (document.title = before);
  }, [title]);

  if (phase.at === "call" && stream) return <Call avatar={avatar} video={video} stream={stream} callS={calls.call_s} onConnected={connected} onOver={over} />;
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

function Call({ avatar, video, stream, callS, onConnected, onOver }: { avatar: AvatarProfile; video: boolean; stream: MediaStream; callS: number; onConnected: () => void; onOver: (reason: string) => void }) {
  const [state, setState] = useState<CallState>("idle");
  const [until, setUntil] = useState<number | null>(null);
  const [bye, setBye] = useState(false);
  const [picture, setPicture] = useState(false);
  const [preparing, setPreparing] = useState<{ until: number | null } | null>(video ? { until: null } : null);
  const [failed, setFailed] = useState<{ code?: string } | null>(null);
  const [lines, setLines] = useState({ you: "", avatar: "" });
  const [captions, setCaptions] = useState(true);
  const [micOn, setMicOn] = useState(true);
  const [table, setTable] = useState<AnswerTable | null>(null);
  const [notice, setNotice] = useState("");
  const session = useRef<AvatarSession | null>(null);
  const slot = useRef<HTMLDivElement>(null);
  const left = useCountdown(until) ?? callS;
  const ready = useCountdown(preparing?.until ?? null);

  useEffect(() => {
    const s = createSession(video ? "live" : "voice");
    session.current = s;
    if (s.live) slot.current?.appendChild(s.live.canvas);
    const off = s.subscribe((e) => {
      if (e.type === "state") {
        setState(e.state);
        if (e.state !== "connecting") onConnected();
        if (e.state === "ended" || e.state === "failed") onOver(e.reason ?? "");
      } else if (e.type === "clock") setUntil(Date.now() + e.leftS * 1000);
      else if (e.type === "goodbye") setBye(true);
      else if (e.type === "table") setTable(e);
      else if (e.type === "notice") setNotice(e.text);
      else if (e.type === "caption") setLines((l) => (e.speaker === "user" ? { you: e.text, avatar: "" } : { ...l, avatar: e.text }));
      else if (e.type === "live-avatar" && !e.on) setPicture(false);
      else if (e.type === "live-status") {
        setFailed(e.state === "failed" ? { code: e.code } : null);
        if (e.state === "voice" && e.code === "lost") setNotice(VOICE_NOW);
        setPicture(e.state === "ready");
        if (e.state === "ready" || e.state === "voice" || e.state === "failed") setPreparing(null);
        else setPreparing((p) => ({ until: p?.until ?? (e.aboutS ?? e.etaS ? Date.now() + (e.aboutS ?? e.etaS ?? 0) * 1000 : null) }));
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

  const mute = () => {
    const track = stream.getAudioTracks()[0];
    if (!track) return;
    track.enabled = !micOn;
    session.current?.setMicrophoneEnabled(!micOn);
    setMicOn(!micOn);
  };
  const waiting = preparing || failed;
  return (
    <main className="vs vs-call" aria-label={`Call with ${avatar.name}`} data-state={state} data-picture={picture ? "live" : "still"}>
      <div className="vs-call__picture">
        <Portrait avatar={avatar} className="vs-call__still" eager alt={`${avatar.name}, an AI avatar`} />
        <div className="vs-call__live" ref={slot} hidden={!picture} />
        <div className="vs-call__top">
          <span className="vs-label">AI avatar</span>
          <span className="vs-clock" role="timer" aria-label="Time left">{clock(left)}</span>
        </div>
        {waiting ? (
          <div className="vs-call__wait" role="status">
            <p>{failed ? noVideoLine(avatar.name, failed.code) : readyLine(avatar.name, ready ?? undefined)}</p>
            <button type="button" className="vs-btn vs-btn--main" onClick={() => session.current?.voiceOnly?.()}>Talk by voice now</button>
          </div>
        ) : (
          <p className="vs-call__state" role="status">{avatar.name} · {bye ? "Goodbye" : STATE[state]}</p>
        )}
        {table && <TablePanel key={table.turnId} table={table} onClose={() => setTable(null)} />}
      </div>
      <div className="vs-call__words" aria-live="polite">
        {notice && <p className="vs-caption">{notice}</p>}
        {captions && lines.you && <p className="vs-caption vs-caption--you"><b>You</b> {captionTail(lines.you)}</p>}
        {captions && lines.avatar && <p className="vs-caption"><b>{avatar.name}</b> {captionTail(lines.avatar)}</p>}
      </div>
      <nav className="vs-call__buttons" aria-label="Call controls">
        <button type="button" className="vs-btn" aria-pressed={!micOn} onClick={mute}>
          <Icon name={micOn ? "mic" : "micOff"} size={20} /> {micOn ? "Mute" : "Unmute"}
        </button>
        <button type="button" className="vs-btn" aria-pressed={captions} onClick={() => setCaptions((c) => !c)}>
          <Icon name="captions" size={20} /> Captions
        </button>
        <button type="button" className="vs-btn vs-btn--end" onClick={() => session.current?.end("You ended the call")}>
          <Icon name="phoneEnd" size={20} /> End
        </button>
      </nav>
    </main>
  );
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
        <button type="button" className="vs-btn" onClick={onLeave}>Back to the first page</button>
      </section>
    </main>
  );
}
