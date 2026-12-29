import { readTable } from "./answerTable";
import { FRAME_MAGIC, LiveAvatarPlayer } from "./liveAvatar";
import type { AvatarSession, CallState, ConnectOptions, LiveState, ReplyState, ReplyStatus, SessionEvent, TurnMetrics } from "./types";

/**
 * VOICE PREVIEW: real spoken conversation with a local backend (backend/uav_backend).
 * Mic audio → WebSocket (PCM16, 16 kHz) → VAD + Whisper → LLM (streaming) → Kokoro stock voice → playback.
 * No avatar video: the portrait stays still. The UI labels this mode "Voice preview".
 *
 * VIDEO REPLIES (mode "video"): the same call, but each reply is rendered into a clip by the backend's video
 * renderer (InfiniteTalk, or a labelled local fixture in tests) and played with its own audio. Nothing else is
 * played for that reply. Speaking again or ending the call stops the clip and invalidates the turn.
 */

const CAPTURE_WORKLET = `
class Capture extends AudioWorkletProcessor {
  constructor() {
    super(); this.ratio = sampleRate / 16000; this.pos = 0; this.out = new Int16Array(320); this.n = 0; this.prev = 0;
    // 63-tap Blackman-windowed sinc low-pass at 7.2 kHz before decimation, so 8-24 kHz content
    // (sibilants, hiss) does not alias into the speech band.
    const N = 63, fc = 7200 / sampleRate; this.N = N; this.h = new Float32Array(N); let sum = 0;
    for (let k = 0; k < N; k++) {
      const t = k - (N - 1) / 2;
      const sinc = t === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * t) / (Math.PI * t);
      const w = 0.42 - 0.5 * Math.cos(2 * Math.PI * k / (N - 1)) + 0.08 * Math.cos(4 * Math.PI * k / (N - 1));
      this.h[k] = sinc * w; sum += this.h[k];
    }
    for (let k = 0; k < N; k++) this.h[k] /= sum;
    this.z = new Float32Array(2 * N); this.zi = 0; this.buf = new Float32Array(128);
  }
  process(inputs) {
    const raw = inputs[0] && inputs[0][0];
    if (!raw) return true;
    if (this.buf.length !== raw.length) this.buf = new Float32Array(raw.length);
    const N = this.N, h = this.h, z = this.z, ch = this.buf;
    for (let j = 0; j < raw.length; j++) {
      z[this.zi] = z[this.zi + N] = raw[j];
      this.zi = (this.zi + 1) % N;
      let acc = 0;
      for (let k = 0; k < N; k++) acc += h[k] * z[this.zi + k];
      ch[j] = acc;
    }
    // Linear-interpolation resampler to 16 kHz, emitted in 20 ms frames.
    while (this.pos < ch.length) {
      const i = Math.floor(this.pos), f = this.pos - i;
      const a = i === 0 ? this.prev : ch[i - 1], b = ch[i];
      const s = a + (b - a) * f;
      this.out[this.n++] = Math.max(-32768, Math.min(32767, Math.round(s * 32767)));
      if (this.n === 320) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = new Int16Array(320); this.n = 0; }
      this.pos += this.ratio;
    }
    this.pos -= ch.length;
    this.prev = ch[ch.length - 1];
    return true;
  }
}
registerProcessor("uav-capture", Capture);
`;

export function backendWsUrl(): string {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${location.host}/ws`;
}

export class VoiceSession implements AvatarSession {
  readonly capabilities: { liveCaptions: boolean; remoteVideo: boolean; simulated: boolean; label: string; videoReplies: boolean };
  readonly videoElement: HTMLVideoElement | null = null;
  private videoTurn: number | null = null;
  private videoPlaying = false;
  private videoInfo = { fixture: false, renderer: "" };
  private state: CallState = "idle";
  private avatarId = "";
  private avatarName = "the avatar";
  private listeners = new Set<(e: SessionEvent) => void>();
  private ws: WebSocket | null = null;
  private liveRequestId = "";
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private ctx: AudioContext | null = null;
  private node: AudioWorkletNode | null = null;
  private src: MediaStreamAudioSourceNode | null = null;
  private micEnabled = true;
  private hasMic = false;
  private ended = false;
  // playback
  private playTurn: number | null = null;
  private playStartAt = 0; // audio-clock time the current turn's first chunk started
  private nextTime = 0;
  private sources: { node: AudioBufferSourceNode; startAt: number; turn: number }[] = [];
  // pacing check: silent gaps inside a reply (a chunk arrived after the previous one had finished playing)
  private gapMs = 0;
  private gapCount = 0;
  private gapMaxMs = 0;
  private cutTurns = new Set<number>();
  private audioDoneTurns = new Set<number>();
  /** Public calls: of these turns only the sentence that is being said is played to its end. */
  private lastSentence = new Set<number>();
  private lastMetrics: TurnMetrics | null = null;
  // live avatar (benchmark; active only when the backend announces it)
  readonly live: LiveAvatarPlayer | null = null;
  private held = new Map<number, ArrayBuffer[]>();
  private heldTimers = new Map<number, ReturnType<typeof setTimeout>>();

  constructor(
    private readonly url: string = backendWsUrl(),
    private readonly mode: "voice" | "video" | "live" = "voice",
  ) {
    const video = mode === "video";
    this.capabilities = {
      liveCaptions: true,
      remoteVideo: video,
      simulated: false,
      label: video ? "Video replies" : mode === "live" ? "Live video call" : "Voice preview",
      videoReplies: video,
    };
    if (!video && typeof document !== "undefined") {
      this.live = new LiveAvatarPlayer(() => this.ctx, (turn) => this.releaseHeld(turn, "frame"));
      this.live.onPainted = () => this.send({ type: "live_media", request_id: this.liveRequestId });
    }
    if (video && typeof document !== "undefined") {
      const v = document.createElement("video");
      v.playsInline = true;
      v.preload = "auto";
      v.className = "uav-room__reply-video";
      v.setAttribute("aria-label", "Video reply");
      v.onplaying = () => this.onVideoPlaying();
      v.onended = () => this.onVideoEnded();
      v.onerror = () => this.onVideoError();
      this.videoElement = v;
    }
  }

  getState(): CallState {
    return this.state;
  }

  get metrics(): TurnMetrics | null {
    return this.lastMetrics;
  }

  connect(options: ConnectOptions): void {
    if (this.state !== "idle") return;
    this.micEnabled = options.microphone?.enabled ?? false;
    this.hasMic = !!options.microphone && options.microphone.readyState === "live";
    this.avatarId = options.avatarId;
    this.avatarName = options.avatarName;
    this.live?.canvas.setAttribute("aria-label", `${this.avatarName}, live avatar`);
    this.videoElement?.setAttribute("aria-label", `${this.avatarName}'s video reply`);
    this.set("connecting");
    void this.start(options.microphone, options.displayName);
  }

  private async start(mic: MediaStreamTrack | null, displayName?: string): Promise<void> {
    try {
      this.ctx = new AudioContext({ latencyHint: "interactive" });
      await this.ctx.resume().catch(() => undefined);
      if (mic) {
        const url = URL.createObjectURL(new Blob([CAPTURE_WORKLET], { type: "application/javascript" }));
        try {
          await this.ctx.audioWorklet.addModule(url);
        } finally {
          URL.revokeObjectURL(url);
        }
        if (this.ended) return;
        this.src = this.ctx.createMediaStreamSource(new MediaStream([mic]));
        this.node = new AudioWorkletNode(this.ctx, "uav-capture", { numberOfInputs: 1, numberOfOutputs: 0 });
        this.node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
          if (this.micEnabled && this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data);
        };
        this.src.connect(this.node);
      }
    } catch {
      this.fail("Your browser couldn't start audio for the voice preview.");
      return;
    }
    if (this.ended) return;
    const ws = new WebSocket(this.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    let opened = false;
    ws.onopen = () => {
      opened = true;
      // A live video call allocates a GPU: only with a usable microphone. Without one the call is voice (listen-only).
      const mode = this.mode === "live" && !this.hasMic ? "voice" : this.mode;
      // The name the caller typed at sign-in, so the avatar can greet them by it (owner, 2026-12-23). Our server uses it
      // only for the welcome and "what's my name?"; it is never put in a model prompt, logged or saved.
      ws.send(JSON.stringify({ type: "hello", sampleRate: 16000, mode, avatar: this.avatarId, display_name: displayName || undefined }));
      if (mode !== this.mode) this.emit({ type: "notice", text: "No usable microphone, so video was not started." });
      if (!this.micEnabled) ws.send(JSON.stringify({ type: "mic", enabled: false }));
      // heartbeat: the server treats 30 s without any message as a lost connection (silence and mute still ping)
      this.pingTimer = setInterval(() => this.send({ type: "ping" }), 5000);
    };
    ws.onmessage = (e) => {
      if (typeof e.data === "string") this.onMessage(JSON.parse(e.data));
      else {
        const buf = e.data as ArrayBuffer;
        if (this.live && buf.byteLength > 17 && new DataView(buf).getUint32(0, true) === FRAME_MAGIC) this.live.onFrame(buf);
        else this.onAudio(buf);
      }
    };
    ws.onclose = (ev) => {
      if (this.ended) return;
      if (ev.code === 4001) return this.end(ev.reason || "The time is over"); // a public call ends by itself
      if (opened) {
        this.fail(ev.code === 1008 ? "The call reached its time limit. You can start a new one." : `The connection to ${this.avatarName} was lost.`);
        return;
      }
      void this.explainRefusal().then((why) => this.fail(why));
    };
  }

  /** The WebSocket handshake failed: ask the server why (busy, access expired) without exposing developer details. */
  private async explainRefusal(): Promise<string> {
    const local = ["localhost", "127.0.0.1"].includes(location.hostname);
    try {
      const r = await fetch("/api/access", { credentials: "same-origin" });
      const a = (await r.json()) as { required?: boolean; ok?: boolean; calls_available?: boolean };
      if (a.required && !a.ok) return "Your access has expired. Reload the page and enter the access code again.";
      if (a.calls_available === false) return `${this.avatarName} is in another call right now. Please try again in a few minutes.`;
    } catch {
      if (local) return "The voice backend isn't running. Start it with: python -m uav_backend.server (in backend/)";
    }
    return `Couldn't connect to ${this.avatarName}. Check your connection and try again.`;
  }

  private onMessage(msg: Record<string, unknown>): void {
    switch (msg.type) {
      case "state": {
        const s = msg.state as string;
        if (s === "listening" || s === "thinking" || s === "speaking") {
          // In streamed mode the server's speaking state means work has started, not audio is audible.
          // Local playback owns the speaking label; keep listening/think states honest while frames are held.
          if (s === "speaking" && this.mode === "live" && this.playTurn === null) { this.set("thinking"); return; }
          if (s === "listening" && (this.sources.length > 0 || this.videoPlaying || this.held.size > 0)) return;
          this.set(s);
        }
        break;
      }
      case "caption": {
        // Only the finite local first-party fact cards can add a citation.
        // Never render a URL supplied by the provider or the transcript.
        const meta = typeof msg.source === "object" && msg.source !== null
          ? msg.source as Record<string, unknown> : {};
        const id = meta.id;
        const scoped = msg.speaker === "avatar" && msg.final === true && meta.review === "owner_review_pending";
        const salesSource = scoped && (id === "UCXO-OVERVIEW-01" || id === "UCXO-FORMS-01" || id === "UCXO-RECORDS-01") ? "UCXO"
          : scoped && typeof id === "string" && /^UCXO-(?:MODULES|UOBJECTIVE|UENGINE|UPINGME|UDO|URECORDS|UFORMS|UAPPROVE|UDASHVIEW)-01$/.test(id) ? "UCXO modules"
          : scoped && id === "UBOSS-OVERVIEW-01" ? "UBOSS AI"
          : scoped && id === "UAVATAR-OVERVIEW-01" ? "UAvatar AI"
          : scoped && id === "UBOSS-DEMO-01" ? "UBOSS contact" : undefined;
        this.emit({
          type: "caption",
          speaker: msg.speaker === "user" ? "user" : "avatar",
          text: String(msg.text ?? ""),
          final: Boolean(msg.final),
          salesSource,
        });
        break;
      }
      case "table": {
        const table = readTable(msg);
        if (table) this.emit({ type: "table", ...table });
        break;
      }
      case "interrupt":
        if (this.mode === "video" && this.videoTurn === Number(msg.turn_id)) this.stopVideo(Number(msg.turn_id));
        else if (this.mode === "video" && this.sources.length === 0) {
          // interrupted before its clip existed (transcribing / preparing / rendering): nothing to stop
          this.emit({ type: "reply-state", status: null });
          this.set("listening");
        } else this.stopTurn(Number(msg.turn_id));
        break;
      case "clock":
        this.emit({ type: "clock", leftS: Number(msg.left_s) || 0 });
        break;
      case "goodbye":
        this.emit({ type: "goodbye" });
        break;
      case "finish":
        this.finishSentence(Number(msg.turn_id));
        break;
      case "turn_audio_done": {
        const turn = Number(msg.turn_id);
        if (this.cutTurns.has(turn)) break;
        this.audioDoneTurns.add(turn);
        this.maybeEnded();
        break;
      }
      case "mode":
        if (this.mode === "video" && msg.mode !== "video") {
          this.fail(String(msg.error ?? "The backend could not start video replies."));
        } else if (msg.mode === "video") {
          this.videoInfo = { fixture: Boolean(msg.fixture), renderer: String(msg.renderer ?? "") };
        }
        break;
      case "reply_state": {
        const status: ReplyStatus = {
          turnId: Number(msg.turn_id),
          state: msg.state as ReplyState,
          since: Date.now(),
          waitingForPrevious: Boolean(msg.waiting_for_previous),
          renderer: msg.renderer ? String(msg.renderer) : this.videoInfo.renderer,
          fixture: msg.fixture !== undefined ? Boolean(msg.fixture) : this.videoInfo.fixture,
          error: msg.error ? String(msg.error) : undefined,
          renderS: typeof msg.render_s === "number" ? msg.render_s : undefined,
        };
        this.emit({ type: "reply-state", status });
        break;
      }
      case "video":
        this.playVideo(Number(msg.turn_id), String(msg.url));
        break;
      case "avatar":
        if (this.live && msg.live) {
          this.liveRequestId = String(msg.request_id ?? "");
          this.live.enable(String(msg.label ?? ""));
          this.emit({ type: "live-avatar", on: true, renderer: String(msg.renderer ?? ""), label: String(msg.label ?? "") });
        } else if (this.live && msg.live === false) {
          for (const t of [...this.held.keys()]) this.releaseHeld(t, "timeout", false);
          this.live.disable();
          this.emit({ type: "live-avatar", on: false, renderer: "" });
        }
        break;
      case "live_status":
        this.emit({
          type: "live-status",
          state: String(msg.state) as LiveState,
          message: String(msg.message ?? ""),
          etaS: typeof msg.eta_s === "number" ? msg.eta_s : undefined,
          aboutS: typeof msg.about_s === "number" ? msg.about_s : undefined,
          code: msg.code ? String(msg.code) : undefined,
          requestId: msg.request_id ? String(msg.request_id) : undefined,
        });
        break;
      case "metrics":
        this.lastMetrics = msg as unknown as TurnMetrics;
        this.emit({ type: "metrics", metrics: this.lastMetrics });
        break;
      case "error":
        this.emit({ type: "notice", text: String(msg.message ?? "Something went wrong.") });
        break;
    }
  }

  private onAudio(buf: ArrayBuffer): void {
    if (!this.ctx || this.ended) return;
    const turn = new DataView(buf).getUint32(0, true);
    if (this.cutTurns.has(turn)) return; // queued audio from an interrupted turn is discarded
    if (this.lastSentence.has(turn) && (this.playTurn === turn || this.held.has(turn))) return; // its last sentence is here already
    const live = this.live;
    if (live?.enabled) {
      live.noteAudioArrival(turn, (buf.byteLength - 8) / 2 / 24000);
      if (!live.released(turn)) {
        // Hold the reply audio until its first video frame exists, so voice and face start together.
        const q = this.held.get(turn);
        if (q) q.push(buf);
        else {
          this.held.set(turn, [buf]);
          this.heldTimers.set(turn, setTimeout(() => this.releaseHeld(turn, "timeout"), 3000));
        }
        return;
      }
    }
    this.playAudio(buf);
  }

  private clearHeldTimer(turn: number): void {
    const timer = this.heldTimers.get(turn);
    if (timer !== undefined) clearTimeout(timer);
    this.heldTimers.delete(turn);
  }

  private releaseHeld(turn: number, by: "frame" | "timeout", warn = true): void {
    const live = this.live;
    if (this.ended || !live || this.cutTurns.has(turn) || live.released(turn)) return;
    this.clearHeldTimer(turn);
    live.release(turn, by);
    const q = this.held.get(turn) ?? [];
    this.held.delete(turn);
    if (warn && by === "timeout" && q.length) {
      this.emit({ type: "notice", text: `Video was delayed for this reply, so ${this.avatarName}’s audio started first.` });
    }
    for (const b of q) this.playAudio(b);
  }

  private playAudio(buf: ArrayBuffer): void {
    const ctx = this.ctx;
    if (!ctx || this.ended) return;
    const view = new DataView(buf);
    const turn = view.getUint32(0, true);
    if (this.cutTurns.has(turn)) return;
    const pcm = new Int16Array(buf, 8);
    const ab = ctx.createBuffer(1, pcm.length, 24000);
    const ch = ab.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const node = ctx.createBufferSource();
    node.buffer = ab;
    node.connect(ctx.destination);
    const now = ctx.currentTime;
    const first = this.playTurn !== turn;
    if (first) {
      this.playTurn = turn;
      this.nextTime = now;
      this.gapMs = this.gapCount = this.gapMaxMs = 0;
    } else if (this.nextTime < now) {
      const g = (now - this.nextTime) * 1000;
      this.gapMs += g;
      this.gapCount++;
      this.gapMaxMs = Math.max(this.gapMaxMs, g);
    }
    const startAt = Math.max(this.nextTime, now + 0.005);
    node.start(startAt);
    this.nextTime = startAt + ab.duration;
    const entry = { node, startAt, turn };
    this.sources.push(entry);
    node.onended = () => {
      this.sources = this.sources.filter((s) => s !== entry);
      this.maybeEnded();
    };
    if (first) {
      this.playStartAt = startAt;
      if (this.live?.enabled) this.live.audioStarted(turn, startAt);
      this.set("speaking");
      this.send({
        type: "playback",
        event: "started",
        turn_id: turn,
        wait_ms: (startAt - now) * 1000,
        output_latency_ms: ((ctx.baseLatency || 0) + ((ctx as AudioContext & { outputLatency?: number }).outputLatency || 0)) * 1000,
      });
    }
  }

  /** The time is nearly over: the sentence that sounds now is said to its end, those after it are left out. */
  private finishSentence(turn: number): void {
    this.lastSentence.add(turn);
    this.held.get(turn)?.splice(1);
    const now = this.ctx?.currentTime ?? 0;
    const later = this.sources.filter((s) => s.turn === turn).slice(1).filter((s) => s.startAt > now);
    for (const s of later) {
      s.node.onended = null;
      s.node.stop();
      s.node.disconnect();
    }
    this.sources = this.sources.filter((s) => !later.includes(s));
    this.maybeEnded();
  }

  private maybeEnded(): void {
    if (this.playTurn !== null && this.audioDoneTurns.has(this.playTurn) &&
        !this.sources.some((source) => source.turn === this.playTurn)) {
      if (this.live?.enabled) {
        this.live.endTurn(this.playTurn);
        this.send({ type: "avatar_stats", ...this.live.stats(this.playTurn) });
      }
      this.send({
        type: "playback",
        event: "ended",
        turn_id: this.playTurn,
        gap_ms: Math.round(this.gapMs),
        gap_count: this.gapCount,
        gap_max_ms: Math.round(this.gapMaxMs),
      });
      this.audioDoneTurns.delete(this.playTurn);
      this.cutTurns.add(this.playTurn); // late packets do not reopen a completed utterance
      this.playTurn = null;
      if (this.state === "speaking") this.set("listening");
    }
  }

  private stopTurn(turn: number): void {
    const t0 = performance.now();
    this.cutTurns.add(turn);
    const now = this.ctx?.currentTime ?? 0;
    const wasPlaying = this.playTurn === turn;
    // A line cut off before it was really heard must not stay on screen as if the avatar had said it.
    if (!wasPlaying || now - this.playStartAt < 0.4) {
      this.emit({ type: "caption", speaker: "avatar", text: "", final: true });
    }
    let discarded = 0;
    for (const s of this.sources) {
      if (s.turn !== turn) continue;  // a late interrupt must not stop a newer reply
      if (s.startAt > now) discarded++;
      s.node.onended = null;
      try {
        s.node.stop();
      } catch {
        /* already stopped */
      }
      s.node.disconnect();
    }
    this.sources = this.sources.filter((s) => s.turn !== turn);
    this.clearHeldTimer(turn);
    this.held.delete(turn);
    if (this.live?.enabled) {
      this.live.stopTurn(turn);
      this.send({ type: "avatar_stats", ...this.live.stats(turn) });
    }
    if (wasPlaying) this.playTurn = null;
    this.audioDoneTurns.delete(turn);
    this.send({ type: "playback", event: "stopped", turn_id: turn, discarded_chunks: discarded, stop_ms: performance.now() - t0 });
    if (wasPlaying || this.playTurn === null) this.set("listening");
  }

  // ---------- video replies ----------
  private playVideo(turn: number, url: string): void {
    const v = this.videoElement;
    if (!v || this.ended) return;
    this.videoTurn = turn;
    this.videoPlaying = false;
    v.src = url;
    v.currentTime = 0;
    v.play().catch((err: unknown) => {
      if (this.videoTurn !== turn) return; // superseded or stopped meanwhile
      this.emit({ type: "notice", text: `The browser blocked video playback (${String((err as Error)?.name ?? err)}).` });
      this.onVideoError();
    });
  }

  private onVideoPlaying(): void {
    const turn = this.videoTurn;
    if (turn === null || this.videoPlaying) return;
    this.videoPlaying = true;
    this.set("speaking");
    this.emit({ type: "reply-video", showing: true, turnId: turn, ...this.videoInfo });
    this.send({ type: "playback", event: "started", turn_id: turn, wait_ms: 0, output_latency_ms: 0 });
  }

  private onVideoEnded(): void {
    const turn = this.videoTurn;
    if (turn === null) return;
    this.videoTurn = null;
    this.videoPlaying = false;
    this.emit({ type: "reply-video", showing: false, turnId: turn, ...this.videoInfo });
    this.emit({ type: "reply-state", status: null });
    this.send({ type: "playback", event: "ended", turn_id: turn });
    if (this.state === "speaking") this.set("listening");
  }

  private onVideoError(): void {
    const turn = this.videoTurn;
    if (turn === null) return;
    // Report as ended so the backend closes the turn instead of waiting forever.
    this.onVideoEnded();
  }

  private stopVideo(turn: number): void {
    const t0 = performance.now();
    const v = this.videoElement;
    const wasPlaying = this.videoPlaying;
    this.videoTurn = null;
    this.videoPlaying = false;
    if (v) {
      v.pause();
      v.removeAttribute("src");
      v.load();
    }
    this.emit({ type: "reply-video", showing: false, turnId: turn, ...this.videoInfo });
    this.emit({ type: "reply-state", status: null });
    this.send({ type: "playback", event: "stopped", turn_id: turn, discarded_chunks: wasPlaying ? 0 : 1, stop_ms: performance.now() - t0 });
    this.set("listening");
  }

  setMicrophoneEnabled(enabled: boolean): void {
    this.micEnabled = enabled;
    this.send({ type: "mic", enabled });
  }

  /** Live video failed or was lost: try again on the same call. */
  retryLive(): void {
    this.send({ type: "live_retry" });
  }

  /** Live video failed: continue this call by voice only (the caller's explicit choice). */
  voiceOnly(): void {
    this.send({ type: "live_voice_only" });
  }

  end(reason = "You ended the call"): void {
    if (this.ended) return;
    this.ended = true;
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.teardown();
    this.set("ended", reason);
  }

  subscribe(listener: (e: SessionEvent) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private fail(reason: string): void {
    if (this.ended) return;
    this.ended = true;
    this.teardown();
    this.set("failed", reason);
  }

  private teardown(): void {
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = null;
    for (const timer of this.heldTimers.values()) clearTimeout(timer);
    this.heldTimers.clear();
    this.held.clear();
    this.audioDoneTurns.clear();
    try {
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "bye" }));
    } catch {
      /* ignore */
    }
    if (this.ws) {
      this.ws.onclose = null;
      this.ws.onmessage = null;
      this.ws.close();
    }
    this.ws = null;
    for (const s of this.sources) {
      try {
        s.node.stop();
      } catch {
        /* ignore */
      }
    }
    this.sources = [];
    if (this.videoElement) {
      this.videoElement.onplaying = null;
      this.videoElement.onended = null;
      this.videoElement.onerror = null;
      this.videoElement.pause();
      this.videoElement.removeAttribute("src");
      this.videoElement.load();
    }
    this.videoTurn = null;
    this.videoPlaying = false;
    this.src?.disconnect();
    this.node?.disconnect();
    if (this.node) this.node.port.onmessage = null;
    this.live?.dispose();
    this.src = null;
    this.node = null;
    void this.ctx?.close().catch(() => undefined);
    this.ctx = null;
  }

  private send(obj: unknown): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(obj));
  }

  private set(state: CallState, reason?: string): void {
    if (this.state === state && !reason) return;
    this.state = state;
    this.emit({ type: "state", state, reason });
  }

  private emit(e: SessionEvent): void {
    for (const l of this.listeners) l(e);
  }
}
