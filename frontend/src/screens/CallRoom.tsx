import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import type { AvatarProfile } from "../avatars";
import { Brand, Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { LevelMeter } from "../components/LevelMeter";
import { audioConstraints, describeMediaError, stopStream, videoConstraints, type MediaProblem } from "../media/media";
import { PreviewSession } from "../session/previewSession";
import { liveMediaLabel } from "../session/callMediaLabel";
import { localQaEnabled, QA_MAX_TURNS, qaReport, qaSample, type QASample } from "../session/qaMetrics";
import type { AnswerTable } from "../session/answerTable";
import type { AvatarSession, CallState, ReplyState, ReplyStatus, SalesSource, Tongue, TurnMetrics } from "../session/types";
import { Said, Tell } from "../visit/Tell";
import { noVideoLine, readyLine } from "../visit/visit";
import { follows, looks, pageIn, say } from "../visit/words";
import type { CallPrefs } from "./PreCall";

// Reviewed first-party pages behind each Sales fact card. Never a URL from the model or the transcript.
const SALES_SOURCE_URL: Record<SalesSource, string> = {
  UCXO: "https://ubossai.com/products/ucxo",
  "UCXO modules": "https://ucxo.ai/",
  "UAvatar AI": "https://ubossai.com/products/ai-avatar",
  "UBOSS AI": "https://ubossai.com/",
  "UBOSS contact": "https://ubossai.com/contact",
};

interface Props {
  avatar: AvatarProfile;
  prefs: CallPrefs;
  displayName: string;
  createSession: () => AvatarSession;
  onLeave: () => void;
  onRejoin: () => void;
}

const STATE_TEXT: Record<CallState, string> = {
  idle: "Getting ready",
  connecting: "Connecting…",
  listening: "Listening",
  thinking: "Thinking…",
  speaking: "Speaking",
  reconnecting: "Reconnecting…",
  ended: "Call ended",
  failed: "Call failed",
};

const REPLY_STEPS: { state: ReplyState; label: string }[] = [
  { state: "transcribing", label: "Transcribing" },
  { state: "preparing", label: "Preparing reply" },
  { state: "rendering", label: "Rendering" },
  { state: "ready", label: "Ready" },
];

function replyTitle(s: ReplyStatus): string {
  switch (s.state) {
    case "transcribing":
      return "Transcribing what you said…";
    case "preparing":
      return "Preparing the reply…";
    case "rendering":
      return s.waitingForPrevious ? "Waiting for the previous render to finish…" : "Rendering the video reply…";
    case "ready":
      return "Video ready";
    case "failed":
      return "The video reply failed";
  }
}

export function CallRoom({ avatar, prefs, displayName, createSession, onLeave, onRejoin }: Props) {
  // One session per mount: StrictMode's mount/unmount/mount must not reuse an ended session.
  const [session, setSession] = useState<AvatarSession | null>(null);
  const sessionRef = useRef<AvatarSession | null>(null);
  const [state, setState] = useState<CallState>("idle");
  const [tongue, setTongue] = useState<Tongue>("en"); // of his last answer: what somebody who talks sees here follows it; what is for testers stays English
  const t = (english: string) => say(tongue, english, avatar.name), tell = (english: string) => <Tell tongue={tongue} name={avatar.name}>{english}</Tell>;
  const mine = tongue === "en" ? {} : { lang: looks(tongue, "").lang }; // for the names of buttons
  const [yours, setYours] = useState<Tongue | undefined>(); // the language of the caller's own line
  const spoken = useRef<Tongue | undefined>(undefined);
  const [written, setWritten] = useState(false);
  const [endReason, setEndReason] = useState<string | undefined>();
  const [micStream, setMicStream] = useState<MediaStream | null>(null);
  const [micOn, setMicOn] = useState(prefs.useMicrophone);
  const [micProblem, setMicProblem] = useState<MediaProblem | null>(null);
  const [camStream, setCamStream] = useState<MediaStream | null>(null);
  const [camProblem, setCamProblem] = useState<MediaProblem | null>(null);
  const [selfView, setSelfView] = useState(true);
  const [layout, setLayout] = useState<"spotlight" | "side-by-side">("spotlight");
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [captionsOn, setCaptionsOn] = useState(true);
  const [userLine, setUserLine] = useState("");
  const [avatarLine, setAvatarLine] = useState("");
  const [salesSource, setSalesSource] = useState<SalesSource>();
  const [table, setTable] = useState<AnswerTable | null>(null);
  const [topics, setTopics] = useState<SalesSource[]>([]); // Sales topics covered, for the end-of-call summary
  const [metrics, setMetrics] = useState<TurnMetrics | null>(null);
  const [qaEnabled] = useState(() => typeof location !== "undefined" && localQaEnabled(location.href));
  const [qaTurns, setQaTurns] = useState<QASample[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [replyStatus, setReplyStatus] = useState<ReplyStatus | null>(null);
  const [videoOn, setVideoOn] = useState<{ fixture: boolean; renderer: string } | null>(null);
  const [, setTick] = useState(0);
  const videoSlotRef = useRef<HTMLDivElement>(null);
  const liveSlotRef = useRef<HTMLDivElement>(null);
  const [liveAvatar, setLiveAvatar] = useState<{ renderer: string; label: string } | null>(null);
  const [livePainted, setLivePainted] = useState(false);
  const [mediaStatus, setMediaStatus] = useState<string>();
  const [liveStatus, setLiveStatus] = useState<
    { state: string; message: string; etaS?: number; code?: string; requestId?: string; t0: number } | null
  >(null);

  const stageRef = useRef<HTMLDivElement>(null);
  const selfRef = useRef<HTMLVideoElement>(null);
  const micRef = useRef<MediaStream | null>(null);
  const camRef = useRef<MediaStream | null>(null);
  const endBtnRef = useRef<HTMLButtonElement>(null);
  const ended = state === "ended" || state === "failed";

  const releaseMedia = useCallback(() => {
    stopStream(micRef.current);
    stopStream(camRef.current);
    micRef.current = null;
    camRef.current = null;
    setMicStream(null);
    setCamStream(null);
  }, []);

  // Create the session, acquire media, then connect. Cleanup always ends the session and stops tracks.
  useEffect(() => {
    let cancelled = false;
    const session = createSession();
    sessionRef.current = session;
    setQaTurns([]);
    setSession(session);
    setState(session.getState());
    const unsub = session.subscribe((e) => {
      if (e.type === "state") {
        setState(e.state);
        if (e.state === "ended" || e.state === "failed") setEndReason(e.reason);
      } else if (e.type === "caption") {
        if (e.speaker === "user") {
          setUserLine(e.text);
          setYours((spoken.current = e.lang));
          setAvatarLine("");
          setSalesSource(undefined);
        } else {
          setAvatarLine(e.text);
          if (e.lang && follows(e.lang, spoken.current)) setTongue(e.lang);
          setWritten(!!e.written);
          setSalesSource(e.salesSource);
          const topic = e.salesSource;
          if (topic) setTopics((t) => (t.includes(topic) ? t : [...t, topic]));
        }
      } else if (e.type === "table") {
        setTable(e);
      } else if (e.type === "metrics") {
        setMetrics(e.metrics);
        if (qaEnabled && session.capabilities.label === "Live video call" && !session.capabilities.simulated) {
          const sample = qaSample(e.metrics);
          setQaTurns((xs) => [...xs.filter((x) => x.turn !== sample.turn), sample].slice(-QA_MAX_TURNS));
        }
      } else if (e.type === "notice") {
        setNotice(e.text);
      } else if (e.type === "reply-state") {
        setReplyStatus(e.status);
      } else if (e.type === "reply-video") {
        setVideoOn(e.showing ? { fixture: e.fixture, renderer: e.renderer } : null);
      } else if (e.type === "live-avatar") {
        setLiveAvatar(e.on ? { renderer: e.renderer, label: e.label ?? "" } : null);
        if (!e.on) setLivePainted(false);
      } else if (e.type === "live-status") {
        setMediaStatus(e.state);
        setLivePainted(e.state === "ready");
        if (e.state === "ready") setLiveStatus(null);
        else if (e.state === "voice") {
          setLiveStatus(null);
          setNotice(e.message);
        } else
          setLiveStatus((prev) => ({
            state: e.state,
            message: e.message,
            etaS: e.etaS,
            code: e.code,
            requestId: e.requestId,
            t0: prev && prev.state !== "failed" && e.state !== "failed" ? prev.t0 : Date.now(),
          }));
      }
    });
    (async () => {
      let mic: MediaStream | null = null;
      if (prefs.useMicrophone && navigator.mediaDevices?.getUserMedia) {
        try {
          mic = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints(prefs.micDeviceId ?? undefined) });
        } catch (err) {
          if (!cancelled) {
            setMicProblem(describeMediaError(err, "microphone"));
            setMicOn(false);
          }
        }
      }
      if (cancelled) {
        stopStream(mic);
        return;
      }
      micRef.current = mic;
      setMicStream(mic);
      session.connect({ avatarId: avatar.id, avatarName: avatar.name, displayName, microphone: mic?.getAudioTracks()[0] ?? null });
      if (prefs.cameraOn) void startCamera(prefs.cameraDeviceId ?? undefined);
    })();
    return () => {
      cancelled = true;
      unsub();
      session.end("You left the call");
      if (sessionRef.current === session) sessionRef.current = null;
      releaseMedia();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Release tracks as soon as the call ends (not only on unmount).
  useEffect(() => {
    if (ended) {
      releaseMedia();
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    }
  }, [ended, releaseMedia]);

  // Live avatar (benchmark): mount the session's canvas inside the frame.
  useEffect(() => {
    const el = session?.live?.canvas;
    const slot = liveSlotRef.current;
    if (!el || !slot) return;
    slot.appendChild(el);
    return () => {
      if (el.parentElement === slot) slot.removeChild(el);
    };
  }, [session]);

  // Video replies: mount the session's clip player inside the frame.
  useEffect(() => {
    const el = session?.videoElement;
    const slot = videoSlotRef.current;
    if (!el || !slot) return;
    slot.appendChild(el);
    return () => {
      if (el.parentElement === slot) slot.removeChild(el);
    };
  }, [session]);

  // Elapsed seconds on the render status.
  useEffect(() => {
    if (!replyStatus || replyStatus.state === "ready" || replyStatus.state === "failed") return;
    const id = setInterval(() => setTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [replyStatus]);

  // A failed render stays visible for a few seconds, then clears.
  useEffect(() => {
    if (replyStatus?.state !== "failed") return;
    const id = setTimeout(() => setReplyStatus((s) => (s?.state === "failed" ? null : s)), 8000);
    return () => clearTimeout(id);
  }, [replyStatus]);

  // Call timer
  useEffect(() => {
    if (state === "idle" || state === "connecting" || ended) return;
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [state, ended]);

  useEffect(() => {
    if (selfRef.current) selfRef.current.srcObject = camStream;
  }, [camStream, selfView]);

  useEffect(() => {
    const onFs = () => setIsFullscreen(document.fullscreenElement === stageRef.current);
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  // Keyboard shortcuts: M mute, V camera, Escape leaves fullscreen (browser default).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (ended || e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (e.key === "m" || e.key === "M") toggleMic();
      if (e.key === "v" || e.key === "V") void toggleCamera();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const startCamera = async (deviceId?: string) => {
    setCamProblem(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: videoConstraints(deviceId) });
      if (!sessionRef.current || sessionRef.current.getState() === "ended") {
        stopStream(s);
        return;
      }
      camRef.current = s;
      setCamStream(s);
      setSelfView(true);
    } catch (err) {
      setCamProblem(describeMediaError(err, "camera"));
    }
  };

  const toggleCamera = async () => {
    if (ended) return;
    if (camRef.current) {
      stopStream(camRef.current);
      camRef.current = null;
      setCamStream(null);
      return;
    }
    await startCamera();
  };

  const toggleMic = () => {
    const track = micRef.current?.getAudioTracks()[0];
    if (!track || ended) return;
    const next = !track.enabled;
    track.enabled = next;
    setMicOn(next);
    sessionRef.current?.setMicrophoneEnabled(next);
  };

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await stageRef.current?.requestFullscreen();
    } catch {
      /* fullscreen refused: ignore */
    }
  };

  const endCall = () => sessionRef.current?.end("You ended the call");

  const fullscreenSupported = typeof document !== "undefined" && !!document.fullscreenEnabled;
  const hasMic = !!micStream;
  const hasCam = !!camStream;
  // Until the session exists, assume simulated so the Preview label never flickers off.
  const simulated = session?.capabilities.simulated ?? true;
  const requestedLive = session?.capabilities.label === "Live video call";
  const actualLiveMedia = requestedLive ? liveMediaLabel(avatar.name, livePainted, mediaStatus) : null;
  const modeLabel = session && prefs.localVideoRehearsal
    ? "Local video rehearsal"
    : actualLiveMedia?.title ?? (session ? session.capabilities.label : "Preview");
  const liveCaptions = !!session?.capabilities.liveCaptions;
  const videoReplies = !!session?.capabilities.videoReplies;
  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  const stateClass = `uav-room--${state}`;
  const busy = state === "connecting" || state === "reconnecting" || state === "idle";

  if (ended) {
    return (
      <main className="uav-call uav-call--ended" aria-labelledby="ended-title">
        <div className="uav-room__backdrop" aria-hidden="true">
          <Portrait avatar={avatar} className="uav-room__backdrop-img" alt="" />
        </div>
        <section className="uav-ended" {...pageIn(tongue)}>
          <div className="uav-ended__avatar">
            <Portrait avatar={avatar} className="uav-ended__portrait" />
          </div>
          <h1 id="ended-title" className="uav-ended__title">
            {t("Call ended")}
          </h1>
          <p className="uav-ended__reason">{t(endReason ?? "The call has finished.")}</p>
          <dl className="uav-ended__summary">
            <div>
              <dt>{t("With")}</dt>
              <dd>{avatar.name}</dd>
            </div>
            <div>
              <dt>{t("Duration")}</dt>
              <dd>
                {mm}:{ss}
              </dd>
            </div>
            <div>
              <dt>{t("Mode")}</dt>
              <dd>{t(modeLabel ?? "Live")}</dd>
            </div>
            {topics.some((t) => t !== "UBOSS contact") && (
              <div>
                <dt>{t("Topics")}</dt>
                <dd>
                  {topics.filter((t) => t !== "UBOSS contact").map((t, i) => (
                    <Fragment key={t}>
                      {i > 0 && ", "}
                      <a href={SALES_SOURCE_URL[t]} target="_blank" rel="noopener noreferrer"
                        style={{ color: "inherit", textDecoration: "underline" }}>{t}</a>
                    </Fragment>
                  ))}
                </dd>
              </div>
            )}
          </dl>
          <p className="uav-ended__media" role="status">
            <Icon name="check" size={18} /> {t("Your microphone and camera are off.")}
          </p>
          <div className="uav-ended__actions">
            <button type="button" className="uav-btn uav-btn--primary uav-btn--lg" onClick={onRejoin}>
              {t(`Call ${avatar.name} again`)}
            </button>
            {topics.length > 0 && (
              <a className="uav-btn uav-btn--on-dark uav-btn--lg" href={SALES_SOURCE_URL["UBOSS contact"]}
                target="_blank" rel="noopener noreferrer">
                {t("Contact the UBOSS team")}
              </a>
            )}
            <button type="button" className="uav-btn uav-btn--on-dark uav-btn--lg" onClick={onLeave}>
              {t("Back to avatars")}
            </button>
            {qaEnabled && qaTurns.length > 0 && (
              <button type="button" className="uav-btn uav-btn--on-dark uav-btn--lg" onClick={() => saveTimings(qaTurns, avatar.id)}>
                Download test timings ({qaTurns.length})
              </button>
            )}
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className={`uav-call uav-room ${stateClass}`} aria-label={t(`Call with ${avatar.name}`)} data-state={state} data-tongue={tongue === "en" ? undefined : tongue}>
      <div className="uav-call__stage" ref={stageRef} tabIndex={-1}>
        <div className="uav-room__backdrop" aria-hidden="true">
          <Portrait avatar={avatar} className="uav-room__backdrop-img" alt="" />
        </div>

        <header className="uav-room__topbar">
          <Brand tone="light" />
          <div className="uav-room__title">
            <span className={`uav-dot uav-dot--${state}`} aria-hidden="true" />
            <span className="uav-room__title-text">{tell(`Call with ${avatar.name}`)}</span>
            <span className="uav-call__timer" aria-label={`Call time ${mm} minutes ${ss} seconds`}>
              {mm}:{ss}
            </span>
          </div>
          <div className="uav-room__topbar-right">
            {modeLabel && (
              <span
                className="uav-badge uav-badge--on-dark"
                title={
                  simulated
                    ? "States are simulated; no live avatar is connected"
                    : videoReplies
                      ? "Each reply is rendered into a video before it plays (render wait)"
                      : actualLiveMedia?.detail ?? "Spoken conversation with a stock voice; still portrait"
                }
              >
                {tell(modeLabel)}
              </span>
            )}
          </div>
        </header>

        {!simulated && videoReplies && (
          <p className="uav-room__notice">
            <Icon name="sparkle" size={16} />
            <span>
              Video replies: each answer is rendered into a video before it plays. Expected wait: about 5–6 minutes per reply.
              You'll hear a stock AI voice, not {avatar.name}'s own. Speak again or end the call at any time.
            </span>
          </p>
        )}
        {!simulated && modeLabel && !videoReplies && (
          <p className="uav-room__notice">
            <Icon name="sparkle" size={16} />
            <span>
              {prefs.localVideoRehearsal
                ? `Rehearsal: ${avatar.name} still photo. Inset tests streaming. `
                : actualLiveMedia
                ? <>{tell(actualLiveMedia.detail)}{" "}</>
                : `${modeLabel}: ${avatar.name} is a still portrait. `}
              {tell(`You'll hear a stock AI voice, not ${avatar.name}'s own. Use headphones to avoid echo.`)}
            </span>
          </p>
        )}
        {simulated && (
          <p className="uav-room__notice">
            <Icon name="sparkle" size={16} />
            <span>
              Preview: {avatar.name} is a still portrait and call states are simulated. No live avatar or audio yet.
            </span>
          </p>
        )}

        <section className="uav-room__media" data-layout={layout} data-camera={hasCam && selfView ? "on" : "off"} aria-label="Call layout">
        <div className={`uav-room__frame uav-room__frame--${state}`}>
          <div className="uav-room__portrait-fill" aria-hidden="true">
            <Portrait avatar={avatar} className="uav-room__portrait-fill-img" eager alt="" />
          </div>
          <Portrait avatar={avatar} className="uav-room__portrait" eager alt={avatar.name} position="center" />
          <div className="uav-room__video-slot" ref={videoSlotRef} hidden={!videoOn} data-testid="reply-video-slot" />
          {prefs.localVideoRehearsal ? (
            <div className="uav-room__rehearsal-tile" hidden={!liveAvatar} aria-label="Video transport test">
              <span>Stream test</span>
              <div className="uav-room__video-slot" ref={liveSlotRef} data-testid="live-avatar-slot" />
            </div>
          ) : (
            <div className="uav-room__video-slot" ref={liveSlotRef} hidden={!liveAvatar} data-testid="live-avatar-slot" />
          )}
          {liveAvatar && !prefs.localVideoRehearsal && (
            <span className={`uav-room__video-tag ${liveAvatar.label ? "uav-room__video-tag--fixture" : ""}`}>
              {prefs.localVideoRehearsal ? "TEST GRAPHIC: no rendered avatar" : liveAvatar.renderer + " · " + t("AI-generated") + (liveAvatar.label ? " · " + liveAvatar.label : "")}
            </span>
          )}
          {liveStatus && liveStatus.state !== "failed" && (
            <div className="uav-room__live-status" role="status" aria-live="polite" data-testid="live-status"
                 data-state={liveStatus.state}>
              <span className="uav-room__live-spinner" aria-hidden="true" />
              <span>
                {tongue === "en" ? liveStatus.message : tell(readyLine(avatar.name, liveStatus.etaS))}
                {tongue === "en" && liveStatus.etaS ? ` Up to ${Math.max(1, Math.round(liveStatus.etaS / 60))} min.` : ""}
              </span>
              <span className="uav-room__live-steps" aria-hidden="true">
                {["allocating", "loading", "connecting"].map((s) => (
                  <i key={s} className={s === liveStatus.state ? "is-on" : ""} />
                ))}
              </span>
              <button type="button" className="uav-room__live-btn" onClick={endCall}>{t("Cancel")}</button>
            </div>
          )}
          {liveStatus && liveStatus.state === "failed" && (
            <div className="uav-room__live-status uav-room__live-status--failed" role="alert"
                 data-testid="live-status" data-state="failed" data-code={liveStatus.code ?? ""}>
              <span>
                {tongue === "en" ? liveStatus.message : tell(noVideoLine(avatar.name, liveStatus.code))}
                {liveStatus.requestId ? <small> Ref {liveStatus.requestId}</small> : null}
              </span>
              <span className="uav-room__live-actions">
                <button type="button" className="uav-room__live-btn" data-testid="live-retry"
                        onClick={() => sessionRef.current?.retryLive?.()}>{t("Retry video")}</button>
                <button type="button" className="uav-room__live-btn" data-testid="live-voice-only"
                        onClick={() => sessionRef.current?.voiceOnly?.()}>{t("Use voice only")}</button>
                <button type="button" className="uav-room__live-btn uav-room__live-btn--end" onClick={endCall}>
                  {t("End call")}
                </button>
              </span>
            </div>
          )}
          {videoOn && (
            <span className={`uav-room__video-tag ${videoOn.fixture ? "uav-room__video-tag--fixture" : ""}`}>
              {videoOn.fixture ? "FIXTURE · not InfiniteTalk" : `Rendered by ${videoOn.renderer} · AI-generated`}
            </span>
          )}
          <div className="uav-room__vignette" aria-hidden="true" />
          {videoReplies && replyStatus && !videoOn && replyStatus.state !== "ready" && (
            <div
              className={`uav-reply-status ${replyStatus.state === "failed" ? "uav-reply-status--failed" : ""}`}
              role="status"
              aria-live="polite"
              data-testid="reply-status"
              data-reply-state={replyStatus.state}
            >
              <p className="uav-reply-status__title">{replyTitle(replyStatus)}</p>
              <p className="uav-reply-status__sub">
                {replyStatus.state === "failed"
                  ? replyStatus.error ?? "Please ask again."
                  : `${Math.max(0, Math.round((Date.now() - replyStatus.since) / 1000))} s`}
                {replyStatus.state === "rendering" && replyStatus.renderer ? ` · ${replyStatus.renderer}` : ""}
              </p>
              {replyStatus.state !== "failed" && (
                <ol className="uav-reply-steps" aria-hidden="true">
                  {REPLY_STEPS.map((s, i) => {
                    const now = REPLY_STEPS.findIndex((x) => x.state === replyStatus.state);
                    return (
                      <li key={s.state} className={i < now ? "is-done" : i === now ? "is-now" : ""}>
                        {s.label}
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          )}

          <div className="uav-room__nameplate">
            <span className="uav-room__name">{avatar.name}</span>
            <span className="uav-room__role">{avatar.role}</span>
          </div>

          <div className="uav-call__state" role="status" aria-live="polite">
            {state === "speaking" ? (
              <span className="uav-eq" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
              </span>
            ) : (
              <span className={`uav-dot uav-dot--${state}`} aria-hidden="true" />
            )}
            <span>
              {avatar.name} ·{" "}
              {videoReplies && state === "thinking" && replyStatus ? replyTitle(replyStatus).replace("…", "") : tell(STATE_TEXT[state])}
            </span>
            {simulated && <span className="uav-call__state-tag">simulated</span>}
          </div>

          {busy && (
            <div className="uav-room__overlay">
              <span className="uav-spinner" aria-hidden="true" />
              <p className="uav-room__overlay-title">
                {tell(state === "reconnecting" ? "Connection interrupted" : `Connecting to ${avatar.name}`)}
              </p>
              <p className="uav-room__overlay-sub">{tell("You can still mute or end the call.")}</p>
            </div>
          )}

        </div>
          <div className="uav-room__self">
            {hasMic && (
              <div className={`uav-room__you ${micOn ? "" : "uav-room__you--muted"}`}>
                <Icon name={micOn ? "mic" : "micOff"} size={16} />
                <span>{tell(micOn ? "You" : "You're muted")}</span>
                {micOn && <LevelMeter stream={micStream} variant="dark" label={t("Your microphone level")} />}
              </div>
            )}
            {hasCam && selfView && (
              <div className="uav-selfview">
                <video ref={selfRef} autoPlay playsInline muted aria-label={t("Your camera")} />
                <button type="button" className="uav-selfview__hide" onClick={() => setSelfView(false)} aria-label={t("Hide self-view")} {...mine}>
                  {t("Hide")}
                </button>
              </div>
            )}
            {hasCam && !selfView && (
              <button type="button" className="uav-btn uav-btn--on-dark uav-btn--sm" onClick={() => setSelfView(true)}>
                {tell("Show self-view")}
              </button>
            )}
          </div>
          {!(hasCam && selfView) && (
            <div className="uav-room__self-placeholder" aria-label={t(hasCam ? "Self-view hidden" : "Your camera is off")}>
              <span className="uav-room__self-initial" aria-hidden="true">{displayName.trim().charAt(0).toUpperCase() || "Y"}</span>
              <strong>{tell("You")}</strong>
              <span>{tell(hasCam ? "Self-view hidden" : "Camera off")}</span>
            </div>
          )}
          {table && (
            <TablePanel
              key={table.turnId}
              table={table}
              tongue={tongue}
              onClose={() => {
                setTable(null);
                stageRef.current?.focus({ preventScroll: true }); // the button is gone: the keyboard stays in the room
              }}
            />
          )}
        </section>

        {liveCaptions && (captionsOn || written) && (userLine || avatarLine) && state !== "connecting" && (
          <div className="uav-room__captions" aria-live="polite">
            {userLine && (
              <p className="uav-room__caption uav-room__caption--user" {...looks(yours, userLine)}>
                <b>{t("You")}</b> <Said text={captionTail(userLine)} lang={yours} />
              </p>
            )}
            {avatarLine && (
              <p className={`uav-room__caption${written ? " uav-room__caption--written" : ""}`} {...(tongue !== "en" && looks(tongue, avatarLine))} style={written ? { maxHeight: "40vh", overflowY: "auto", pointerEvents: "auto" } : undefined}>
                <b>{avatar.name}</b> {written && <small>{t("In writing only")} </small>}<Said text={written ? avatarLine : captionTail(avatarLine)} lang={tongue} />
                {salesSource && <>{" "}<a
                  href={SALES_SOURCE_URL[salesSource]}
                  target="_blank" rel="noopener noreferrer"
                  style={{ color: "inherit", textDecoration: "underline", whiteSpace: "nowrap" }}
                >{tongue === "en" ? `${salesSource} source` : `${t("Source")}: ${salesSource}`}</a></>}
              </p>
            )}
          </div>
        )}

        {(micProblem || camProblem || notice) && (
          <div className="uav-room__toasts">
            {notice && (
              <div className="uav-call__toast" role="alert">
                <Icon name="alert" size={18} /> {tell(notice)}
                <button type="button" className="uav-btn uav-btn--on-dark uav-btn--sm" onClick={() => setNotice(null)}>
                  {tell("Dismiss")}
                </button>
              </div>
            )}
            {micProblem && (
              <div className="uav-call__toast" role="alert">
                <Icon name="alert" size={18} /> {tell(micProblem.title)}. {tell("You're in listen-only mode.")}
              </div>
            )}
            {camProblem && (
              <div className="uav-call__toast" role="alert">
                <Icon name="alert" size={18} /> {tell(camProblem.title)}.
              </div>
            )}
          </div>
        )}

        <div className="uav-room__dock">
          <div className="uav-room__dock-info">{mm}:{ss}<span aria-hidden="true">|</span>{avatar.name}</div>
          <nav className="uav-controls" aria-label={t("Call controls")} {...mine}>
            <div className="uav-room__main-controls">
            <ControlButton
              icon={micOn ? "mic" : "micOff"}
              label={t(hasMic ? (micOn ? "Mute" : "Unmute") : "No mic")}
              ariaLabel={tongue === "en" ? (hasMic ? (micOn ? "Mute microphone (M)" : "Unmute microphone (M)") : "Microphone unavailable") : hasMic ? `${t(micOn ? "Mute" : "Unmute")} (M)` : t("Microphone unavailable")}
              pressed={hasMic ? !micOn : undefined}
              danger={hasMic && !micOn}
              disabled={!hasMic}
              onClick={toggleMic}
            />
            <ControlButton
              icon={hasCam ? "camera" : "cameraOff"}
              label={t(hasCam ? "Camera on" : "Camera off")}
              ariaLabel={`${t(hasCam ? "Turn camera off" : "Turn camera on")} (V)`}
              pressed={hasCam}
              onClick={() => void toggleCamera()}
            />
            <button ref={endBtnRef} type="button" className="uav-end" onClick={endCall} aria-label={t("End call")}>
              <Icon name="phoneEnd" size={24} />
              <span>{t("End call")}</span>
            </button>
            </div>
            <div className="uav-room__tools-controls">
            {liveCaptions ? (
              <ControlButton
                icon="captions"
                label={t(captionsOn ? "Captions" : "Captions off")}
                ariaLabel={t(captionsOn ? "Hide captions" : "Show captions")}
                pressed={captionsOn}
                onClick={() => setCaptionsOn((v) => !v)}
              />
            ) : (
              <ControlButton
                icon="captions"
                label="Captions"
                ariaLabel="Captions unavailable: live captions aren't connected in this preview"
                title="Live captions aren't available yet"
                disabled
                note="No captions"
                onClick={() => undefined}
              />
            )}
            <ControlButton
              icon="layout"
              label={t(layout === "spotlight" ? "Layout" : "Spotlight")}
              ariaLabel={t(layout === "spotlight" ? "Switch to side-by-side layout" : "Switch to spotlight layout")}
              pressed={layout === "side-by-side"}
              onClick={() => setLayout((v) => v === "spotlight" ? "side-by-side" : "spotlight")}
            />
            {fullscreenSupported && (
              <ControlButton
                icon={isFullscreen ? "fullscreenExit" : "fullscreen"}
                label={t(isFullscreen ? "Exit full" : "Fullscreen")}
                ariaLabel={t(isFullscreen ? "Exit fullscreen" : "Enter fullscreen")}
                pressed={isFullscreen}
                onClick={() => void toggleFullscreen()}
              />
            )}
            </div>
          </nav>

          {!simulated && (
            <details className="uav-preview-tools" data-testid="voice-timings">
              <summary>{videoReplies ? "Reply timings" : "Voice timings"}</summary>
              {metrics ? (
                <dl className="uav-timings">
                  {metrics.mode === "video" ? (
                    <>
                      <div>
                        <dt>End of speech → video playing</dt>
                        <dd>{fmtMs(metrics.eos_to_video_playing_ms ?? undefined)}</dd>
                      </div>
                      <div>
                        <dt>Render ({metrics.fixture ? "fixture" : metrics.renderer})</dt>
                        <dd>{metrics.render_s != null ? `${metrics.render_s.toFixed(1)} s` : "—"}</dd>
                      </div>
                    </>
                  ) : (
                    <div>
                      <dt>End of speech → first audio</dt>
                      <dd>{fmtMs(metrics.eos_to_first_audible_ms)}</dd>
                    </div>
                  )}
                  <div>
                    <dt>First {metrics.llm === "groq" ? "Groq" : "LLM"} token</dt>
                    <dd>{fmtMs(metrics.llm_first_token_ms)}</dd>
                  </div>
                  <div>
                    <dt>Speech recognition</dt>
                    <dd>{fmtMs(metrics.stt_ms)}</dd>
                  </div>
                  <div>
                    <dt>First voice chunk</dt>
                    <dd>{fmtMs(metrics.first_tts_ms)}</dd>
                  </div>
                  {metrics.interrupted && (
                    <div>
                      <dt>Interruption → playback stop</dt>
                      <dd>{fmtMs(metrics.barge_onset_to_playback_stop_ms)}</dd>
                    </div>
                  )}
                </dl>
              ) : (
                <p className="uav-timings__empty">Speak to see timings for the last reply.</p>
              )}
            </details>
          )}

          {simulated && session instanceof PreviewSession && (
            <details className="uav-preview-tools">
              <summary>Preview tools</summary>
              <button
                type="button"
                className="uav-btn uav-btn--on-dark uav-btn--sm"
                onClick={() => session.simulateNetworkDrop()}
                disabled={state === "connecting" || state === "reconnecting"}
              >
                <Icon name="signal" size={16} /> Simulate network drop
              </button>
            </details>
          )}
        </div>
      </div>
    </main>
  );
}

function saveTimings(samples: QASample[], avatarId: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(qaReport(samples), null, 2)], { type: "application/json" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${avatarId}-call-timings.json`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** A short cell, a product code above all, stays in one line; a long one breaks between its words. */
const whole = (cell: string) => (cell.length <= 18 ? "uav-room__table-whole" : undefined);

/** The table beside a spoken answer. It lies over the picture only: captions and controls stay free. */
export function TablePanel({ table, tongue = "en", onClose }: { table: AnswerTable; tongue?: Tongue; onClose: () => void }) {
  return (
    <div className="uav-room__table" data-testid="answer-table">
      <button type="button" className="uav-room__table-close" onClick={onClose} aria-label={say(tongue, "Close the table")} {...(tongue !== "en" && { lang: looks(tongue, "").lang })}>
        {say(tongue, "Close")}
      </button>
      <div className="uav-room__table-scroll" role="region" aria-labelledby="answer-table-title" tabIndex={0}>
        <table>
          <caption id="answer-table-title">{table.title}</caption>
          <thead>
            <tr>
              {table.head.map((h, i) => (
                <th key={i} scope="col" className={whole(h)}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (j === 0 ? <th key={j} scope="row" className={whole(cell)}>{cell}</th> : <td key={j} className={whole(cell)}>{cell}</td>))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Captions show the latest words only, cut at a word boundary. */
export function captionTail(text: string, max = 150): string {
  if (text.length <= max) return text;
  const cut = text.slice(text.length - max);
  return "…" + cut.slice(cut.indexOf(" ") + 1);
}

function fmtMs(v: number | null | undefined): string {
  return v == null ? "—" : `${Math.round(v)} ms`;
}

function ControlButton(props: {
  icon: Parameters<typeof Icon>[0]["name"];
  label: string;
  ariaLabel: string;
  pressed?: boolean;
  danger?: boolean;
  disabled?: boolean;
  note?: string;
  title?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`uav-ctrl ${props.danger ? "uav-ctrl--danger" : ""} ${props.pressed ? "uav-ctrl--on" : ""}`}
      aria-label={props.ariaLabel}
      aria-pressed={props.pressed}
      disabled={props.disabled}
      title={props.title ?? props.ariaLabel}
      onClick={props.onClick}
    >
      <span className="uav-ctrl__icon">
        <Icon name={props.icon} />
      </span>
      <span className="uav-ctrl__label">{props.note ?? props.label}</span>
    </button>
  );
}
