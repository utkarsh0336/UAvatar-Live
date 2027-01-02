import { readTable } from "./answerTable.ts";
import { Cues, type Mood } from "./cues.ts";
import { Barge } from "./barge.ts";
import { Ear } from "./ear.ts";
import { Hm, hmPlayer } from "./hm.ts";
import { readHearing, readHm, readOff, readOffer, readTongue, type Offer } from "./interaction.ts";
import { FPS, HUNGRY_FIRST_S, HUNGRY_S, LOST_S, NO_PICTURE_S, REFILL_S, RESERVE_S, START_S, drawable, mayPlay } from "./lips.ts";
import { FRAME_MAGIC, LiveAvatarPlayer, playsH264 } from "./liveAvatar.ts";
import { Reactions, type ReactionMessage } from "./reactions.ts";
import { ROOM_ENDS_S, RoomSound } from "./roomSound.ts";
import { Times } from "./times.ts";
import { Volume } from "./volume.ts";
import type { AvatarSession, CallState, ConnectOptions, LiveState, ReplyState, ReplyStatus, SessionEvent, Tongue, TurnMetrics } from "./types";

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

/** So often it is looked whether held sound may go on, besides with every picture and every piece of sound. */
const LOOK_MS = 100;
/** So long after his last sound the microphone may still hear him from the loudspeaker. */
const HUSH_MOST_S = 5; // "hush": then he goes on, whatever the server says
const ECHO_S = 0.3;
const MOODS: readonly unknown[] = ["neutral", "glad", "serious"] satisfies Mood[];
/** A page may take a moment to get its sound; after that the caller reads that it has stopped. */
const SOUND_BACK_MS = 1500;
export const SOUND_STOPPED = "The sound has stopped. Tap the screen to go on.";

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
  private mic: MediaStreamTrack | null = null;
  private wantsVoice = false; // "voice only" was chosen before the line was open
  private unwatchSound: (() => void) | null = null;
  private ended = false;
  // playback
  private playTurn: number | null = null;
  private playStartAt = 0; // audio-clock time the current turn's first chunk started
  private nextTime = 0;
  private sources: { node: AudioBufferSourceNode; startAt: number; turn: number; seq: number; offset: number }[] = [];
  private playSeq = 0; // the sentence scheduled last; a sentence may come in pieces with the same number
  // pacing check: silent gaps inside a reply (a chunk arrived after the previous one had finished playing)
  private gapMs = 0;
  private gapCount = 0;
  private gapMaxMs = 0;
  private cutTurns = new Set<number>();
  private audioDoneTurns = new Set<number>();
  /** Public calls: of these turns only the sentence that is being said is played to its end. */
  private lastSentence = new Map<number, number | undefined>();
  private lastMetrics: TurnMetrics | null = null;
  // live avatar (benchmark; active only when the backend announces it)
  readonly live: LiveAvatarPlayer | null = null;
  /** Sound of an answer that waits for its pictures, in its order. */
  private held = new Map<number, ArrayBuffer[]>();
  private given = new Map<number, number>();  // so many seconds of the answer went to the loudspeaker
  private alone = new Set<number>();          // answers whose pictures were given up: their voice goes on without them
  private pictureAt = 0;                      // audio clock: when the last picture of an answer came, or the wait for one began
  private looks: ReturnType<typeof setInterval> | null = null;
  private stopped = false;                    // this answer had to wait in the middle
  private reserve = 0;

  readonly cues = new Cues();
  private reactions: Reactions | null = null; // only when the server offers them
  private spoken = 0; // samples of the caller that went over the line
  // He listens while the caller speaks, and is heard to stop (docs/STRICT_INTERACTION.md): only what the server offers, else null and everything is as before.
  private offer: Offer | null = null;
  private barge: Barge | null = null;
  private volume: Volume | null = null;
  /** The part "hush": his answer is silent and waits. `at`: since when (audio clock), `rest`: what of it was not heard, `late`: what has come since. */
  private hushed: { turn: number; at: number; gone: number; rest: { buffer: AudioBuffer; offset: number; seq: number }[]; late: ArrayBuffer[] } | null = null;
  private hm: Hm | null = null;
  private times: Times | null = null;
  private readonly ear = new Ear();
  private soundedAt = -Infinity;              // audio clock: he himself was heard until then
  private words: { turn: number; line: SessionEvent & { type: "caption" } } | null = null; // of an answer that is not heard yet
  private shown: number | null = null;        // the answer whose words stand on the page
  private room: RoomSound | null = null;
  private roomOn = false;

  private readonly url: string;
  private readonly mode: "voice" | "video" | "live";

  constructor(url: string = backendWsUrl(), mode: "voice" | "video" | "live" = "voice") {
    this.url = url;
    this.mode = mode;
    const video = mode === "video";
    this.capabilities = {
      liveCaptions: true,
      remoteVideo: video,
      simulated: false,
      label: video ? "Video replies" : mode === "live" ? "Live video call" : "Voice preview",
      videoReplies: video,
    };
    if (!video && typeof document !== "undefined") {
      this.live = new LiveAvatarPlayer(() => this.ctx, (turn) => {
        this.pictureAt = this.ctx?.currentTime ?? 0;
        this.pump(turn);
      });
      this.live.cues = this.cues;
      this.live.onPainted = () => this.send({ type: "live_media", request_id: this.liveRequestId });
      this.live.onNoH264 = () => this.send({ type: "pictures", h264: false });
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
    this.mic = options.microphone;
    this.avatarId = options.avatarId;
    this.avatarName = options.avatarName;
    this.live?.canvas.setAttribute("aria-label", `${this.avatarName}, live avatar`);
    this.videoElement?.setAttribute("aria-label", `${this.avatarName}'s video reply`);
    this.set("connecting");
    void this.start(options.displayName, options.language);
  }

  private async start(displayName?: string, language?: Tongue): Promise<void> {
    try {
      this.ctx = new AudioContext({ latencyHint: "interactive" });
      this.watchSound(this.ctx);
      await this.ctx.resume().catch(() => undefined);
      if (this.mic) {
        const url = URL.createObjectURL(new Blob([CAPTURE_WORKLET], { type: "application/javascript" }));
        try {
          await this.ctx.audioWorklet.addModule(url);
        } finally {
          URL.revokeObjectURL(url);
        }
        if (this.ended) return;
        this.node = new AudioWorkletNode(this.ctx, "uav-capture", { numberOfInputs: 1, numberOfOutputs: 0 });
        this.node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
          if (!this.micEnabled || this.ws?.readyState !== WebSocket.OPEN) return this.ear.rest();
          this.ws.send(e.data);
          this.spoken += e.data.byteLength / 2;
          this.times?.mic(this.spoken);
          this.reactions?.hears(e.data.byteLength / 2);
          this.overhear(new Int16Array(e.data));
        };
        this.listen();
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
      const mode = this.mode === "live" && (!this.hasMic || this.wantsVoice) ? "voice" : this.mode;
      // The name the caller typed at sign-in, so the avatar can greet them by it (owner, 2026-12-23). Our server uses it
      // only for the welcome and "what's my name?"; it is never put in a model prompt, logged or saved.
      ws.send(JSON.stringify({ type: "hello", sampleRate: 16000, mode, avatar: this.avatarId, display_name: displayName || undefined, language }));
      if (mode !== this.mode && !this.wantsVoice) this.emit({ type: "notice", text: "No usable microphone, so video was not started." });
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

  /** The server can choose reactions, and is told that this page can show them. An old server offers nothing, and then nothing is said. */
  private mayReact(offer: unknown): void {
    const { v, session_id } = (offer ?? {}) as Record<string, unknown>;
    if (v !== 1 || typeof session_id !== "string" || this.reactions || this.mode === "video") return;
    this.reactions = new Reactions(session_id, () => this.ctx?.currentTime ?? 0, this.reacts, () => this.ctx?.outputLatency || 0, this.spoken);
    this.cues.give({ type: "reacts" });
    this.send({ type: "reactions", v: 1 });
  }

  private reacts = (what: ReactionMessage): void => {
    if (what.line !== undefined) this.times?.reaction(what);
    this.cues.give({ type: "reaction", what });
  };

  /** The server can hear the caller while he speaks. The page says which parts of it it can do. */
  private mayListen(raw: unknown): void {
    const offer = readOffer(raw), ctx = this.ctx;
    if (!offer || !ctx || this.offer || this.mode === "video") return;
    this.offer = offer;
    const stop = offer.parts.includes("stop"), listen = offer.parts.includes("listen");
    if (offer.measure) {
      this.times = new Times((m) => this.send(m));
      this.cues.seen = (what) => this.times?.seen(what);
      this.cues.drew = () => this.times?.picture();
    }
    if (listen) {
      this.ear.quick = true;
      if (!this.reactions) {
        this.reactions = new Reactions(offer.session, () => this.ctx?.currentTime ?? 0, this.reacts, () => this.ctx?.outputLatency || 0, this.spoken);
        this.cues.give({ type: "reacts" });
      }
      this.cues.give({ type: "listens" });
    }
    if (stop) this.volume = new Volume(() => {
      const gain = ctx.createGain();
      gain.connect(ctx.destination);
      return { node: gain, gain: gain.gain };
    }, () => ctx.currentTime);
    if (stop && this.live) {
      this.live.quick = true;
      this.live.onLipsGone = () => this.times?.lipsGone();
    }
    if (stop || offer.hm.length) this.barge = new Barge();
    if (offer.hm.length) this.hm = new Hm(hmPlayer(ctx, offer.hm, (at, pcm, rate) => this.barge?.plays(at, pcm, rate, 1), (at) => this.barge?.silent(at)));
    this.send({ type: "interaction", v: 2, session_id: offer.session, parts: offer.parts });
  }

  /** Somebody speaks over him, or over his "hm": a voice that is not his own from the loudspeaker. */
  private overHim(pcm: Int16Array): void {
    const { barge, volume, ctx, playTurn: turn } = this;
    if (!barge || !ctx) return;
    barge.usual = this.ear.usual;
    const voice = barge.hear(pcm, ctx.currentTime);
    if (turn !== null && volume?.waited(turn)) barge.wrong(); // the server found nothing in it
    if (this.hushed && ctx.currentTime - this.hushed.at > HUSH_MOST_S) this.goesOn(this.hushed.turn); // the server has forgotten him
    if (!voice) return;
    this.hm?.stop();
    if (turn === null) return void (this.offer?.parts.includes("listen") && this.cues.give({ type: "onset", ago: voice.ago }));
    if (!volume || volume.isSoft(turn)) return;
    volume.soft(turn);
    this.times?.onset(this.spoken - voice.ago, this.times.heard(ctx.currentTime, ctx));
    this.send({ type: "soft", turn_id: turn, at: this.spoken - voice.ago });
  }

  /** For the face: what the page itself hears of the caller. His own voice from the loudspeaker does not count. */
  private overhear(pcm: Int16Array): void {
    const his = this.sounding();
    if (his) {
      this.ear.rest();
      return this.overHim(pcm);
    }
    for (const cue of this.ear.hear(pcm)) {
      if (cue.type === "onset") this.times?.onset(this.spoken - cue.ago);
      else if (cue.type === "calm") this.times?.nothing();
      if (cue.type === "onset" || cue.type === "speech") this.hm?.stop();
      this.cues.give(cue);
    }
    if (this.hm && this.ctx) this.hm.tick(this.spoken, !this.ear.speaking && !this.ear.alert, this.reactions?.lineNow ?? 0, this.ctx.currentTime);
  }

  /** He is heard now, or was a moment ago. */
  private sounding(): boolean {
    const ctx = this.ctx;
    if (!ctx) return false;
    if (this.playTurn !== null || this.sources.length || this.videoPlaying || this.hm?.sounds) this.soundedAt = ctx.currentTime;
    return ctx.currentTime - this.soundedAt < ECHO_S + (ctx.outputLatency || 0);
  }

  /** The microphone's sound goes to the worklet. */
  private listen(): void {
    if (!this.ctx || !this.node || !this.mic) return;
    this.src?.disconnect();
    this.src = this.ctx.createMediaStreamSource(new MediaStream([this.mic]));
    this.src.connect(this.node);
  }

  /** Another microphone in the same call: the one before was unplugged or taken away. False: it cannot be used here. */
  setMicrophone(track: MediaStreamTrack): boolean {
    if (this.ended || (this.ws && !this.node)) return false;
    this.mic = track;
    this.hasMic = track.readyState === "live";
    try {
      this.listen(); // before the call has its worklet, start() does it
      return true;
    } catch {
      return false;
    }
  }

  /**
   * A phone call or another app can stop the sound of a page, and with it the microphone. It is asked back at once, when the page is seen again, and with the next touch: some phones
   * give it back only then. Until it runs a line says so.
   */
  private watchSound(ctx: AudioContext): void {
    let timer: ReturnType<typeof setTimeout> | null = null, told = false;
    const look = () => {
      if (this.ended) return;
      if (ctx.state === "running") {
        if (timer) clearTimeout(timer);
        timer = null;
        if (told) this.emit({ type: "notice", text: "" });
        told = false;
        return;
      }
      void ctx.resume().catch(() => undefined);
      timer ??= setTimeout(() => {
        if (this.ended || ctx.state === "running") return;
        told = true;
        this.emit({ type: "notice", text: SOUND_STOPPED, stays: true });
      }, SOUND_BACK_MS);
    };
    const touch = () => ctx.state !== "running" && look();
    ctx.addEventListener("statechange", look);
    document.addEventListener("visibilitychange", look);
    document.addEventListener("pointerup", touch, true);
    document.addEventListener("keydown", touch, true);
    look();
    this.unwatchSound = () => {
      if (timer) clearTimeout(timer);
      ctx.removeEventListener("statechange", look);
      document.removeEventListener("visibilitychange", look);
      document.removeEventListener("pointerup", touch, true);
      document.removeEventListener("keydown", touch, true);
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
      case "ready":
        this.mayReact(msg.reactions);
        this.mayListen(msg.interaction);
        break;
      case "hearing": {
        const h = this.offer && readHearing(msg, this.offer.session);
        if (!h || !this.micEnabled) break;
        this.reactions?.begins(h.line);
        if (h.state === "begins") this.times?.line(h.line);
        if (h.state === "dropped") {
          this.reactions?.off(h.line, 0);
          this.hm?.stop();
          this.cues.give({ type: "over" });
        } else if ((h.state === "begins" || h.state === "goes_on") && !this.ear.speaking) this.cues.give({ type: "speech" }); // a voice that our own ear did not notice
        break;
      }
      case "reaction_off": {
        const off = this.offer && readOff(msg, this.offer.session);
        if (!off) break;
        this.reactions?.off(off.line, off.from);
        this.cues.give({ type: "off", ...off });
        break;
      }
      case "hush":
        this.hush(Number(msg.turn_id));
        break;
      case "loud":
        if (this.goesOn(Number(msg.turn_id))) this.barge?.wrong();
        else if (this.volume?.loud(Number(msg.turn_id))) this.barge?.wrong();
        break;
      case "hm":
        if (this.micEnabled) this.hm?.take(readHm(msg), this.reactions?.lineNow ?? 0);
        break;
      case "reaction":
        this.reactions?.take(msg);
        break;
      case "state": {
        const s = msg.state as string;
        if (s === "listening" || s === "thinking" || s === "speaking") {
          // In streamed mode the server's speaking state means work has started, not audio is audible.
          // Local playback owns the speaking label; keep listening/think states honest while frames are held.
          if (s === "speaking" && this.mode === "live" && this.playTurn === null) { this.set("thinking"); return; }
          if (s === "listening" && (this.hushed || this.sources.length > 0 || this.videoPlaying || this.held.size > 0)) return;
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
        const line = { type: "caption", speaker: msg.speaker === "user" ? "user" : "avatar", text: String(msg.text ?? ""), final: Boolean(msg.final), salesSource, ...(this.offer?.parts.includes("languages") && readTongue(msg)) } as const;
        const turn = Number(msg.turn_id ?? NaN);
        if (line.speaker === "user" || line.written || this.mode === "video" || Number.isNaN(turn) || this.playTurn === turn) {
          if (line.speaker === "avatar") this.shown = turn;
          this.emit(line);
        } else if (!this.cutTurns.has(turn)) this.words = { turn, line };
        else if (this.shown === turn) this.emit(line); // the whole text of a short answer that is already over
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
      case "vad": // the server's ear knows a voice from an echo: it may say so while he speaks, and for a voice that ours did not notice
        if (msg.event === "speech_start" && this.micEnabled && (this.sounding() || this.ear.quietS > 1)) this.cues.give({ type: "speech" });
        break;
      case "mood":
        if (MOODS.includes(msg.mood)) this.cues.give({ type: "mood", mood: msg.mood as Mood, ...(msg.keeps === true ? { keeps: true } : {}) });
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
        if (msg.chunks === 0) this.showWords(turn); // there is no voice: then the words alone
        this.audioDoneTurns.add(turn);
        this.pump(turn);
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
          if (this.offer?.parts.includes("listen")) this.live.steerBy((msg.hello as { points?: unknown } | null)?.points);
          if ((msg.hello as { small_pictures?: boolean } | null)?.small_pictures === true) void playsH264().then((h264) => this.send({ type: "pictures", h264 }));
          this.emit({ type: "live-avatar", on: true, renderer: String(msg.renderer ?? ""), label: String(msg.label ?? "") });
        } else if (this.live && msg.live === false) {
          for (const t of [...this.held.keys()]) this.goAlone(t);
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
    if (this.lastSentence.has(turn)) { // only what belongs to its last sentence
      const seq = new DataView(buf).getUint32(4, true), last = this.lastSentence.get(turn) ?? seq;
      if (seq !== last) return;
      this.lastSentence.set(turn, last);
    }
    const live = this.live;
    if (live?.enabled) {
      live.noteAudioArrival(turn, (buf.byteLength - 8) / 2 / 24000);
      const midway = this.playTurn === turn && !live.released(turn); // the video came in the middle of this answer: it has no pictures
      if (!midway && !this.alone.has(turn)) {
        const q = this.held.get(turn);
        if (q) q.push(buf);
        else {
          this.held.set(turn, [buf]);
          this.pictureAt = this.ctx.currentTime;
          this.looks ??= setInterval(() => this.look(), LOOK_MS);
        }
        return this.pump(turn);
      }
    }
    this.playAudio(buf);
  }

  /** Voice and face belong together: of the held sound only that goes to the loudspeaker for which the pictures are there. */
  private pump(turn: number): void {
    const live = this.live, ctx = this.ctx, q = this.held.get(turn);
    if (!q || !live || !ctx || this.ended || this.cutTurns.has(turn) || this.hushed?.turn === turn) return;
    let given = this.given.get(turn) ?? 0;
    const all = given + q.reduce((s, b) => s + (b.byteLength - 8) / 48000, 0), done = this.audioDoneTurns.has(turn), began = live.released(turn);
    let ahead = began ? Math.max(0, this.nextTime - ctx.currentTime) : 0;
    let there = live.covered(turn);
    if (done && there >= all - 0.2) there = Infinity; // the last few may be missing: a slow line leaves some out
    const hungry = !done && !ahead && there * FPS + 0.5 >= drawable(all); // no picture is under way: the next sentence is still being thought of
    if (hungry && ctx.currentTime - this.waitsFrom(began) > (began ? HUNGRY_S : HUNGRY_FIRST_S)) there = Infinity;
    let least = !began ? START_S + this.reserve : ahead > 0 ? 0 : REFILL_S;
    if (done) least = Math.min(least, all - given);
    while (q.length) {
      const piece = q[0], pcm = new Int16Array(piece, 8), n = mayPlay(pcm, there - given, ahead, least);
      if (!n) break;
      if (!began) live.release(turn, "frame");
      else if (!ahead) this.stopped = true;
      if (n === pcm.length) q.shift();
      else {
        const rest = new Uint8Array(piece.byteLength - 2 * n); // the same turn and sentence in front
        rest.set(new Uint8Array(piece, 0, 8));
        rest.set(new Uint8Array(piece, 8 + 2 * n), 8);
        q[0] = rest.buffer;
      }
      this.playAudio(piece.slice(0, 8 + 2 * n));
      given += n / 24000;
      ahead = Math.max(0, this.nextTime - ctx.currentTime);
      least = 0;
      if (n < pcm.length) break;
    }
    this.given.set(turn, given);
    if (!q.length) this.held.delete(turn);
  }

  /** Since then (audio clock) nothing was heard and no picture came. */
  private waitsFrom(began: boolean): number {
    return Math.max(this.pictureAt, began ? this.nextTime : 0);
  }

  /** Between the pictures: the end of a part comes near, or no picture comes any more. */
  private look(): void {
    const now = this.ctx?.currentTime ?? 0;
    for (const turn of [...this.held.keys()]) {
      this.pump(turn);
      if (!this.held.has(turn) || this.hushed?.turn === turn) continue;
      const began = !!this.live?.released(turn);
      if (now - this.waitsFrom(began) > (began ? LOST_S : NO_PICTURE_S)) this.goAlone(turn);
    }
    if (this.held.size || !this.looks) return;
    clearInterval(this.looks);
    this.looks = null;
  }

  /** The pictures of this answer are given up: a voice without lips is better than silence. */
  private goAlone(turn: number): void {
    if (this.ended || this.cutTurns.has(turn)) return;
    this.alone.add(turn);
    this.live?.release(turn, "timeout");
    const q = this.held.get(turn) ?? [];
    this.held.delete(turn);
    for (const b of q) this.playAudio(b);
  }

  /** His words come with his voice, like the subtitles of a film. An answer that is dropped before it was heard never shows a word. */
  private showWords(turn: number): void {
    if (this.words?.turn !== turn) return;
    this.shown = turn;
    this.emit(this.words.line);
    this.words = null;
  }

  private playAudio(buf: ArrayBuffer): void {
    const ctx = this.ctx;
    if (!ctx || this.ended) return;
    const view = new DataView(buf);
    const turn = view.getUint32(0, true);
    if (this.cutTurns.has(turn)) return;
    if (this.hushed?.turn === turn) return void this.hushed.late.push(buf);
    const pcm = new Int16Array(buf, 8);
    const ab = ctx.createBuffer(1, pcm.length, 24000);
    const ch = ab.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const node = ctx.createBufferSource();
    node.buffer = ab;
    node.connect(this.volume ? this.volume.of(turn) : ctx.destination);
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
    if (this.live?.enabled) this.live.sounds(turn, startAt, ab.duration, first);
    this.reactions?.plays(turn, startAt, pcm.length);
    this.barge?.plays(startAt, pcm);
    this.nextTime = startAt + ab.duration;
    const entry = { node, startAt, turn, seq: (this.playSeq = view.getUint32(4, true)), offset: 0 };
    this.sources.push(entry);
    node.onended = () => {
      this.sources = this.sources.filter((s) => s !== entry);
      this.maybeEnded();
    };
    if (first) {
      if (this.offer) this.reactions?.over(), this.hm?.stop(); // his turn: nothing of the caller's words waits any more
      this.playStartAt = startAt;
      this.set("speaking");
      this.showWords(turn);
      this.send({
        type: "playback",
        event: "started",
        turn_id: turn,
        wait_ms: (startAt - now) * 1000,
        output_latency_ms: ((ctx.baseLatency || 0) + ((ctx as AudioContext & { outputLatency?: number }).outputLatency || 0)) * 1000,
      });
    }
  }

  /** A voice over him that the server is sure of: silent at once, and what was not heard of his answer is kept. */
  private hush(turn: number): void {
    const { ctx, volume } = this;
    if (!ctx || !volume || !this.offer?.parts.includes("hush") || this.playTurn !== turn || this.hushed) return;
    const at = ctx.currentTime, gone = volume.hush(turn), own = this.sources.filter((s) => s.turn === turn);
    this.hushed = { turn, at, gone, rest: [], late: [] };
    for (const s of own) {
      const buffer = s.node.buffer, offset = s.offset + Math.max(0, at - s.startAt);
      s.node.onended = null;
      if (s.startAt < gone) s.node.stop(gone);
      else s.node.stop(), s.node.disconnect();
      if (buffer && offset < buffer.duration) this.hushed.rest.push({ buffer, offset, seq: s.seq });
    }
    this.sources = this.sources.filter((s) => s.turn !== turn);
    this.live?.waits(turn, at);
    this.reactions?.halts(turn, at);
    this.barge?.silent(gone);
  }

  /** It was nothing: he goes on with the same sample. True: he was silent. */
  private goesOn(turn: number): boolean {
    const { ctx, volume, hushed } = this;
    if (!hushed || hushed.turn !== turn || !ctx || !volume) return false;
    this.hushed = null;
    let at = Math.max(ctx.currentTime + 0.005, hushed.gone);
    volume.back(turn, at);
    for (const { buffer, offset, seq } of hushed.rest) {
      const node = ctx.createBufferSource(), s = buffer.duration - offset, entry = { node, startAt: at, turn, seq, offset };
      node.buffer = buffer;
      node.connect(volume.of(turn));
      node.start(at, offset);
      if (this.live?.enabled) this.live.sounds(turn, at, s, false);
      this.reactions?.plays(turn, at, Math.round(s * 24000));
      this.barge?.plays(at, buffer.getChannelData(0).subarray(Math.round(offset * 24000)), 24000, 1);
      this.sources.push(entry);
      node.onended = () => {
        this.sources = this.sources.filter((x) => x !== entry);
        this.maybeEnded();
      };
      at += s;
    }
    this.nextTime = this.pictureAt = at;
    for (const b of hushed.late) this.playAudio(b);
    if (this.held.has(turn)) this.pump(turn);
    this.maybeEnded();
    return true;
  }

  /** The time is nearly over: the sentence that sounds now is said to its end, those after it are left out. */
  private finishSentence(turn: number): void {
    this.goesOn(turn);
    const now = this.ctx?.currentTime ?? 0;
    const own = this.sources.filter((s) => s.turn === turn), held = this.held.get(turn);
    const of = (b: ArrayBuffer) => new DataView(b).getUint32(4, true);
    const seq = own[0]?.seq ?? (this.playTurn === turn ? this.playSeq : held?.length ? of(held[0]) : undefined);
    this.lastSentence.set(turn, seq);
    const own2 = held?.filter((b) => of(b) === seq) ?? [];
    if (own2.length) this.held.set(turn, own2);
    else this.held.delete(turn);
    const later = own.filter((s) => s.seq !== seq && s.startAt > now);
    for (const s of later) {
      s.node.onended = null;
      s.node.stop();
      s.node.disconnect();
    }
    if (later.length) this.live?.silent(turn, later[0].startAt);
    if (later.length) this.reactions?.silent(turn, later[0].startAt);
    if (later.length) this.barge?.silent(later[0].startAt);
    this.sources = this.sources.filter((s) => !later.includes(s));
    this.maybeEnded();
  }

  private maybeEnded(): void {
    if (this.playTurn !== null && !this.hushed && this.audioDoneTurns.has(this.playTurn) &&
        !this.held.has(this.playTurn) && !this.sources.some((source) => source.turn === this.playTurn)) {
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
      this.reactions?.ended(this.playTurn);
      this.audioDoneTurns.delete(this.playTurn);
      this.cutTurns.add(this.playTurn); // late packets do not reopen a completed utterance
      this.volume?.done(this.playTurn);
      this.given.delete(this.playTurn);
      this.alone.delete(this.playTurn);
      this.reserve = this.stopped ? RESERVE_S : 0;
      this.stopped = false;
      this.playTurn = null;
      if (this.state === "speaking") this.set("listening");
    }
  }

  private stopTurn(turn: number): void {
    const t0 = performance.now();
    this.cutTurns.add(turn);
    if (this.reactions) {
      this.reactions.cut(turn);
      this.cues.give({ type: "cut", turn });
    }
    const now = this.ctx?.currentTime ?? 0;
    const wasPlaying = this.playTurn === turn;
    // A line cut off before it was really heard must not stay on screen as if the avatar had said it.
    if (this.words?.turn === turn) this.words = null;
    if (this.shown === turn && (!wasPlaying || this.volume || now - this.playStartAt < 0.4)) {
      this.emit({ type: "caption", speaker: "avatar", text: "", final: true });
    }
    let discarded = 0;
    const hushed = this.hushed?.turn === turn ? this.hushed : null, silent = this.volume?.silence(turn) ?? now; // softly, in less than 60 ms; without the switch at once
    const fades = hushed ? Math.min(silent, hushed.gone) : silent;
    if (hushed) discarded += hushed.rest.length + hushed.late.length, this.hushed = null;
    for (const s of this.sources) {
      if (s.turn !== turn) continue;  // a late interrupt must not stop a newer reply
      if (s.startAt > now) discarded++;
      s.node.onended = null;
      try {
        if (this.volume && s.startAt < fades) {
          s.node.stop(fades);
          continue;
        }
        s.node.stop();
      } catch {
        /* already stopped */
      }
      s.node.disconnect();
    }
    this.sources = this.sources.filter((s) => s.turn !== turn);
    if (wasPlaying && this.offer) {
      this.barge?.silent(fades);
      this.barge?.right();
      this.times?.stopped(turn, this.times.heard(fades, this.ctx!), 1000 * (this.ctx!.outputLatency || 0));
      this.cues.give({ type: "stopped" });
    }
    this.held.delete(turn);
    this.given.delete(turn);
    this.alone.delete(turn);
    if (wasPlaying) this.stopped = false;
    if (this.live?.enabled) {
      this.live.stopTurn(turn);
      this.send({ type: "avatar_stats", ...this.live.stats(turn) });
    }
    if (wasPlaying) this.playTurn = null;
    if (this.shown === turn) this.shown = null;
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
    if (!this.offer) return;
    this.times?.muted();
    if (enabled) return;
    this.reactions?.over();
    this.hm?.stop();
    this.cues.give({ type: "over" });
  }

  setRoomSound(on: boolean): void {
    this.roomOn = on;
    if (on && this.ctx && !this.ended) this.room ??= new RoomSound(this.ctx);
    this.room?.set(on);
  }

  /** Live video failed or was lost: try again on the same call. */
  retryLive(): void {
    this.send({ type: "live_retry" });
  }

  /** Continue this call by voice only (the caller's explicit choice). Before the line is open the choice is remembered: then the call is a voice call from its first message, and no video is prepared. */
  voiceOnly(): void {
    if (this.ended) return;
    if (this.ws?.readyState === WebSocket.OPEN) return this.send({ type: "live_voice_only" });
    this.wantsVoice = true;
    this.emit({ type: "live-status", state: "voice", message: "" });
  }

  end(reason = "You ended the call"): void {
    if (this.ended) return;
    this.ended = true;
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.teardown(reason);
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

  private teardown(reason = ""): void {
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = null;
    this.unwatchSound?.();
    this.unwatchSound = null;
    if (this.looks) clearInterval(this.looks);
    this.looks = null;
    this.held.clear();
    this.reactions?.close();
    this.hm?.stop();
    this.times?.flush();
    this.cues.seen = this.cues.drew = null;
    if (this.offer) this.cues.give({ type: "over" });
    this.audioDoneTurns.clear();
    try {
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "bye", reason }));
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
    this.hushed = null;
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
    this.mic = null;
    const ctx = this.ctx, close = () => void ctx?.close().catch(() => undefined);
    if (this.room && this.roomOn) {
      this.room.set(false); // it ends softly, and only then the sound of the page
      setTimeout(close, 1000 * ROOM_ENDS_S);
    } else close();
    this.ctx = this.room = null;
  }

  /** What the visitor's own browser noticed (src/seeing): words and numbers, never a picture. Only after the visitor's yes. */
  sees(on: boolean, signs: [string, number, number][]): void { this.send({ type: "sees", on, signs }); }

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
