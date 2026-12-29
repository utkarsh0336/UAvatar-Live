import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { AvatarProfile } from "../avatars";
import { AppHeader } from "../components/AppHeader";
import { Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";
import { LevelMeter } from "../components/LevelMeter";
import {
  audioConstraints,
  describeMediaError,
  deviceLabel,
  listDevices,
  mediaSupported,
  stopStream,
  videoConstraints,
  type MediaProblem,
} from "../media/media";

export interface CallPrefs {
  micDeviceId: string | null;
  /** "voice": instant spoken replies (still portrait). "video": each reply is rendered into a video first. */
  replyMode: "voice" | "video" | "live";
  localVideoRehearsal?: boolean;
  /** False when joining listen-only (no microphone). */
  useMicrophone: boolean;
  cameraOn: boolean;
  cameraDeviceId: string | null;
}

interface Props {
  avatar: AvatarProfile;
  onBack: () => void;
  onJoin: (prefs: CallPrefs) => void;
  /** False when this server has no video renderer configured (the default on a hosted deploy). */
  videoRepliesAvailable?: boolean;
  liveVideoAvailable?: boolean;
  localVideoRehearsal?: boolean;
}

type MicStatus = "idle" | "requesting" | "live" | "error";
type CamStatus = "off" | "requesting" | "on" | "error";

export function PreCall({ avatar, onBack, onJoin, videoRepliesAvailable = true, liveVideoAvailable = false, localVideoRehearsal = false }: Props) {
  const supported = mediaSupported();
  const [micStatus, setMicStatus] = useState<MicStatus>("idle");
  const [micStream, setMicStream] = useState<MediaStream | null>(null);
  const [micProblem, setMicProblem] = useState<MediaProblem | null>(null);
  const [mics, setMics] = useState<MediaDeviceInfo[]>([]);
  const [micId, setMicId] = useState<string>("");
  const [heard, setHeard] = useState(false);

  const [camStatus, setCamStatus] = useState<CamStatus>("off");
  const [camStream, setCamStream] = useState<MediaStream | null>(null);
  const [camProblem, setCamProblem] = useState<MediaProblem | null>(null);
  const [camId, setCamId] = useState<string | null>(null);
  const [replyMode, setReplyMode] = useState<"voice" | "video" | "live">("voice");

  const micRef = useRef<MediaStream | null>(null);
  const camRef = useRef<MediaStream | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const selectId = useId();
  const statusId = useId();

  // Release every track when leaving this screen.
  useEffect(
    () => () => {
      stopStream(micRef.current);
      stopStream(camRef.current);
      micRef.current = null;
      camRef.current = null;
    },
    [],
  );

  const refreshMics = useCallback(async () => {
    try {
      setMics(await listDevices("audioinput"));
    } catch {
      setMics([]);
    }
  }, []);

  useEffect(() => {
    if (!navigator.mediaDevices?.addEventListener) return;
    const onChange = () => void refreshMics();
    navigator.mediaDevices.addEventListener("devicechange", onChange);
    return () => navigator.mediaDevices.removeEventListener("devicechange", onChange);
  }, [refreshMics]);

  const startMic = useCallback(
    async (deviceId?: string) => {
      stopStream(micRef.current);
      micRef.current = null;
      setMicStream(null);
      setMicProblem(null);
      setHeard(false);
      setMicStatus("requesting");
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints(deviceId) });
        micRef.current = stream;
        setMicStream(stream);
        setMicStatus("live");
        const track = stream.getAudioTracks()[0];
        setMicId(track?.getSettings().deviceId ?? deviceId ?? "");
        track?.addEventListener("ended", () => {
          setMicStatus("error");
          setMicProblem({
            title: "Your microphone was disconnected",
            detail: "The selected microphone stopped sending audio.",
            steps: ["Reconnect it or choose another microphone, then try again."],
            canRetry: true,
          });
        });
        await refreshMics();
      } catch (err) {
        setMicStatus("error");
        setMicProblem(describeMediaError(err, "microphone"));
      }
    },
    [refreshMics],
  );

  const stopMic = () => {
    stopStream(micRef.current);
    micRef.current = null;
    setMicStream(null);
    setMicStatus("idle");
    setHeard(false);
  };

  const toggleCamera = async () => {
    if (camStatus === "on" || camStatus === "requesting") {
      stopStream(camRef.current);
      camRef.current = null;
      setCamStream(null);
      setCamStatus("off");
      return;
    }
    setCamProblem(null);
    setCamStatus("requesting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: videoConstraints() });
      camRef.current = stream;
      setCamStream(stream);
      setCamId(stream.getVideoTracks()[0]?.getSettings().deviceId ?? null);
      setCamStatus("on");
    } catch (err) {
      setCamStatus("error");
      setCamProblem(describeMediaError(err, "camera"));
    }
  };

  useEffect(() => {
    if (videoRef.current) videoRef.current.srcObject = camStream;
  }, [camStream]);

  const join = (useMicrophone: boolean) => {
    onJoin({
      replyMode,
      localVideoRehearsal: replyMode === "live" && localVideoRehearsal,
      micDeviceId: useMicrophone ? micId || null : null,
      useMicrophone,
      cameraOn: camStatus === "on",
      cameraDeviceId: camStatus === "on" ? camId : null,
    });
  };

  const micStatusText =
    micStatus === "idle"
      ? "Not tested yet"
      : micStatus === "requesting"
        ? "Waiting for permission…"
        : micStatus === "live"
          ? heard
            ? "We can hear you"
            : "Microphone on. Say something to test it."
          : "Microphone not available";

  return (
    <div className="uav-page">
      <AppHeader onBack={onBack} backLabel="Avatars" />
      <main className="uav-container uav-precall uav-on-band" aria-labelledby="precall-title">
        <aside className="uav-precall__avatar">
          <Portrait avatar={avatar} className="uav-precall__portrait" eager />
          <div>
            <p className="uav-eyebrow">You're about to call</p>
            <p className="uav-precall__name">{avatar.name}</p>
            <p className="uav-muted">{avatar.role}</p>
          </div>
        </aside>

        <section className="uav-card uav-precall__card">
          <h1 id="precall-title" className="uav-page-title uav-page-title--sm">
            Check your microphone
          </h1>
          <p className="uav-page-lead">
            {avatar.name} needs to hear you. We'll only turn your microphone on when you select the button below.
          </p>

          {!supported ? (
            <div className="uav-alert uav-alert--warning" role="alert">
              <Icon name="alert" />
              <div>
                <p className="uav-alert__title">This browser can't use a microphone here</p>
                <p>Try a recent version of Chrome, Edge, Firefox or Safari. You can still join and listen.</p>
              </div>
            </div>
          ) : (
            <>
              <div className="uav-mic-row">
                {micStatus === "idle" || micStatus === "error" ? (
                  <button
                    type="button"
                    className="uav-btn uav-btn--secondary"
                    onClick={() => void startMic(micId || undefined)}
                  >
                    <Icon name="mic" size={18} />
                    {micStatus === "error" ? "Try again" : "Test microphone"}
                  </button>
                ) : (
                  <button type="button" className="uav-btn uav-btn--secondary" onClick={stopMic} disabled={micStatus === "requesting"}>
                    <Icon name="micOff" size={18} />
                    Turn microphone off
                  </button>
                )}
                <p id={statusId} className={`uav-status ${heard ? "uav-status--ok" : ""}`} role="status" aria-live="polite">
                  {heard && <Icon name="check" size={18} />}
                  {micStatusText}
                </p>
              </div>

              {micStatus === "live" && (
                <>
                  <LevelMeter stream={micStream} onHeard={() => setHeard(true)} />
                  {mics.length > 0 && (
                    <label className="uav-field" htmlFor={selectId}>
                      <span className="uav-field__label">Microphone</span>
                      <select
                        id={selectId}
                        className="uav-input uav-select-input"
                        value={micId}
                        onChange={(e) => {
                          setMicId(e.target.value);
                          void startMic(e.target.value);
                        }}
                      >
                        {mics.map((d, i) => (
                          <option key={d.deviceId} value={d.deviceId}>
                            {deviceLabel(d, i, "microphone")}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                </>
              )}

              {micStatus === "error" && micProblem && <ProblemAlert problem={micProblem} />}
            </>
          )}

          <div className="uav-divider" />

          <div className="uav-camera-row">
            <div>
              <p className="uav-field__label">
                Camera <span className="uav-field__optional">(optional)</span>
              </p>
              <p className="uav-muted uav-small">
                {avatar.name} doesn't need to see you. Turn it on only if you'd like a self-view.
              </p>
            </div>
            {supported && (
              <button
                type="button"
                className="uav-switch"
                role="switch"
                aria-checked={camStatus === "on"}
                aria-label="Camera self-view"
                onClick={() => void toggleCamera()}
                disabled={camStatus === "requesting"}
              >
                <span className="uav-switch__knob" />
              </button>
            )}
          </div>
          {camStatus === "on" && (
            <video ref={videoRef} className="uav-selfview-preview" autoPlay playsInline muted aria-label="Your camera preview" />
          )}
          {camStatus === "error" && camProblem && <ProblemAlert problem={camProblem} compact />}

          <fieldset className="uav-field uav-replymode">
            <legend className="uav-field__label">How {avatar.name} replies</legend>
            <label className={`uav-replymode__opt ${replyMode === "voice" ? "is-on" : ""}`}>
              <input type="radio" name="replymode" value="voice" checked={replyMode === "voice"} onChange={() => setReplyMode("voice")} />
              <span>
                <b>Voice call</b> <span className="uav-muted uav-small">· instant spoken replies, still portrait</span>
              </span>
            </label>
            <label className={`uav-replymode__opt ${replyMode === "live" ? "is-on" : ""}`}>
              <input
                type="radio"
                name="replymode"
                value="live"
                checked={replyMode === "live"}
                disabled={!liveVideoAvailable}
                onChange={() => setReplyMode("live")}
              />
              <span>
                <b>{localVideoRehearsal ? "Local video rehearsal" : "Live video call"}</b>{" "}
                <span className="uav-muted uav-small">
                  {localVideoRehearsal
                    ? `Test the camera, captions and interruption with real voice and a test graphic. No rendered ${avatar.name} or GPU.`
                    : liveVideoAvailable
                    ? `· talk face to face; ${avatar.name} listens and answers on camera in real time. The video may need a short moment to start.`
                    : "· unavailable on this server. Voice calls use a still portrait, not animated video."}
                </span>
              </span>
            </label>
            <label className={`uav-replymode__opt ${replyMode === "video" ? "is-on" : ""}`}>
              <input
                type="radio"
                name="replymode"
                value="video"
                checked={replyMode === "video"}
                disabled={!videoRepliesAvailable}
                onChange={() => setReplyMode("video")}
              />
              <span>
                <b>Video replies</b>{" "}
                <span className="uav-muted uav-small">
                  {videoRepliesAvailable
                    ? `· ${avatar.name} answers in a rendered video. Expected wait: about 5–6 minutes per reply.`
                    : "· not switched on for this server yet."}
                </span>
              </span>
            </label>
          </fieldset>

          <div className="uav-precall__actions">
            <button
              type="button"
              className="uav-btn uav-btn--primary uav-btn--lg"
              disabled={micStatus !== "live"}
              aria-describedby={micStatus !== "live" ? statusId : undefined}
              onClick={() => join(true)}
            >
              Join the call
            </button>
            {(micStatus === "error" || !supported) && (
              <button type="button" className="uav-btn uav-btn--ghost" onClick={() => join(false)}>
                Join without a microphone (listen only)
              </button>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

export function ProblemAlert({ problem, compact = false }: { problem: MediaProblem; compact?: boolean }) {
  return (
    <div className={`uav-alert uav-alert--danger ${compact ? "uav-alert--compact" : ""}`} role="alert">
      <Icon name="alert" />
      <div>
        <p className="uav-alert__title">{problem.title}</p>
        <p>{problem.detail}</p>
        {problem.steps.length > 0 && (
          <ol className="uav-alert__steps">
            {problem.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}
