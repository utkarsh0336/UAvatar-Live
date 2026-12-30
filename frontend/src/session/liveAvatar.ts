/**
 * Live avatar player (benchmark wiring, off unless the backend announces {"type":"avatar","live":true}).
 *
 * Frames arrive as binary WebSocket messages: <u32 MAGIC><u8 kind><u32 turn><u32 k><u32 base> JPEG.
 * - kind 0 (idle base loop) is drawn on arrival while no lips are shown.
 * - kind 1 is frame k of a reply turn. The turn's audio is held until its first frames exist, then audio and video start
 *   together, and the audio never goes further than the frames that are there (voiceSession.ts, pump); frame k is drawn when
 *   the audible audio position reaches k/25 s (audio clock, output latency included).
 *   Only when the pictures are given up the audio goes alone. A frame that comes too late for it is not drawn (lips.ts): the resting picture stays, and the lips join in where the voice is.
 * Per turn it measures what the browser actually delivered: drawn frames and FPS, late or missing frames, the frame
 * vs audio offset at draw time, the hold (added avatar delay), and how fast video stops on an interruption.
 *
 * With LIVE_PICTURES=small on the server the pictures are one H.264 stream, if this browser can play it (playsH264).
 */
import { FPS, Lips, Sound } from "./lips.ts";
import type { Match } from "./match.ts";

export const FRAME_MAGIC = 0xaf00af00;
/** So many first frames of a reply the face server mixes with its own listening picture (fh_stream_server.py, _speak). */
export const MIXED_FRAMES = 6;
const STAYS_MS = 130;
/** The last picture of an answer goes over into the listening face, as the face server does it at the beginning. */
const MELTS_MS = 240;
/** So near (parts of the width) must his head be to the one of the page's own resting picture: the first picture of an answer, the first one that is not mixed, and the last one.
 *  Then nobody sees two faces, and the change needs no blink. FlashHead begins at the portrait and is there again after a silence (measured: 0.001, 0.006, 0.000 to 0.015). */
const NEAR = { first: 0.004, begins: 0.01, ends: 0.017 };
/** While the sound itself is stopped (a phone call), no more pictures of an answer are kept than this. */
const STOPPED_KEEPS = 50;

/** Chrome, Edge, Safari from 16.4. The others get small JPEGs from the server. */
export async function playsH264(): Promise<boolean> {
  try {
    return typeof VideoDecoder !== "undefined" && (await VideoDecoder.isConfigSupported({ codec: "avc1.42c01f", optimizeForLatency: true })).supported === true;
  } catch {
    return false;
  }
}

type Place = { kind: number; turn: number; k: number };

export interface AvatarTurnStats {
  turn_id: number;
  hold_ms: number | null;            // first audio chunk arrival -> A/V start (the avatar's added delay)
  released_by: "frame" | "timeout" | null;
  frames_received: number;
  frames_drawn: number;
  expected_frames: number | null;
  late_draws: number;                // screen pictures for which the needed frame had not arrived
  fps_delivered: number | null;      // unique turn frames drawn per second of playback
  offset_ms_mean_abs: number | null; // |frame time - audible audio time| at draw
  offset_ms_p95_abs: number | null;
  first_frame_after_audio_ms: number | null;
  interrupted: boolean;
  video_stop_ms: number | null;      // interrupt received -> turn frames no longer drawn
}

interface TurnState {
  frames: Map<number, ImageBitmap>;
  received: number;
  firstAudioPerf: number | null;
  firstFramePerf: number | null;
  releasePerf: number | null;
  releasedBy: "frame" | "timeout" | null;
  sound: Sound;                  // when which second of the answer is heard
  audioS: number;
  drawn: Set<number>;
  drawPerf: number[];
  offsets: number[];
  lips: Lips;
  near: boolean;                 // its first picture lies where the resting picture of the page is
  newest: number;
  interruptPerf: number | null;
  stopPerf: number | null;
}

export class LiveAvatarPlayer {
  readonly canvas: HTMLCanvasElement;
  enabled = false;
  label = "";
  private g: CanvasRenderingContext2D | null;
  private turns = new Map<number, TurnState>();
  /** Interrupted or heard to the end: nobody will see a picture of these turns any more. */
  private over = new Set<number>();
  private playing: number | null = null;
  /** The last listening picture: what is seen again when the lips are lost. */
  private rest: ImageBitmap | null = null;
  private restFrom = 0;
  /** "soon": a reply is on its way. "on": the canvas shows lips that belong to the voice. The canvas carries it as data-lips, set together with the drawing. */
  private face: "off" | "soon" | "on" = "off";
  onFace: ((face: "off" | "soon" | "on") => void) | null = null;
  /** The first frame of a reply that is shown. MIXED_FRAMES where the page has its own resting picture: there the mixed ones would be two faces over each other, unless they are NEAR. */
  from = 0;
  /** Brings the pictures back to the colours and the sharpness of the photo around them. */
  match: Match | null = null;
  private raf = 0;
  private idleShown = 0;
  /** Called once per enable() when the first live frame has been painted (browser media delivery confirmed). */
  onPainted: (() => void) | null = null;
  private paintedSinceEnable = false;
  /** H.264 was asked for but cannot be played after all. */
  onNoH264: (() => void) | null = null;
  private decoder: VideoDecoder | null = null;
  private fed = 0;
  private places = new Map<number, Place>();
  private readonly audio: () => AudioContext | null;
  private readonly onPicture: (turn: number) => void;

  constructor(audio: () => AudioContext | null, onPicture: (turn: number) => void) {
    this.audio = audio;
    this.onPicture = onPicture;
    this.canvas = document.createElement("canvas");
    this.canvas.width = 896;
    this.canvas.height = 448;
    this.canvas.className = "uav-room__live-canvas";
    this.canvas.setAttribute("aria-label", "Live avatar");
    this.canvas.dataset.testid = "live-avatar-canvas";
    this.canvas.dataset.lips = "off";
    this.g = this.canvas.getContext("2d");
  }

  enable(label: string): void {
    this.enabled = true;
    this.label = label;
    this.paintedSinceEnable = false;
  }

  private small: HTMLCanvasElement | null = null;

  /** Whole frame, never cropped: the frame is fitted inside the call window and the rest of the window is filled
   *  with a soft, blurred, darkened copy of the same frame (like a phone video call of a portrait video). The
   *  blur comes from drawing through a tiny canvas, so it works in every browser and costs almost nothing. */
  private draw(raw: ImageBitmap, look = false): void {
    const g = this.g;
    if (!g) return;
    const bmp = this.match?.dress(raw, look) ?? raw;
    const W = this.canvas.width, H = this.canvas.height;
    const fit = Math.min(W / bmp.width, H / bmp.height);
    const fw = Math.round(bmp.width * fit), fh = Math.round(bmp.height * fit);
    if (fw < W - 1 || fh < H - 1) {
      if (!this.small) {
        this.small = document.createElement("canvas");
        this.small.width = 24;
        this.small.height = 24;
      }
      const sg = this.small.getContext("2d");
      if (sg) {
        sg.drawImage(bmp, 0, 0, 24, 24);
        const cover = Math.max(W / 24, H / 24);
        g.imageSmoothingEnabled = true;
        g.drawImage(this.small, (W - 24 * cover) / 2, (H - 24 * cover) / 2, 24 * cover, 24 * cover);
        g.fillStyle = "rgba(0,0,0,0.35)";
        g.fillRect(0, 0, W, H);
      }
    }
    g.drawImage(bmp, Math.round((W - fw) / 2), Math.round((H - fh) / 2), fw, fh);
  }

  private painted(bmp: ImageBitmap): void {
    // canvas takes the call window's shape (CSS size), at the frame's resolution in height
    const cw = this.canvas.clientWidth, ch = this.canvas.clientHeight;
    const h = bmp.height;
    const w = cw > 0 && ch > 0 ? Math.max(1, Math.min(Math.round((h * cw) / ch), 4 * h)) : bmp.width;
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
    if (this.enabled && !this.paintedSinceEnable) {
      this.paintedSinceEnable = true;
      this.onPainted?.();
    }
  }

  /** The renderer went away (GPU lost or stopped): stop drawing; the call continues as voice. */
  disable(): void {
    this.enabled = false;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    this.playing = null;
    this.closeDecoder();
    for (const s of this.turns.values()) this.empty(s);
    this.show("off");
  }

  private show(face: "off" | "soon" | "on"): void {
    if (face === this.face) return;
    const lost = this.face === "on";
    this.face = face;
    this.canvas.dataset.lips = face === "on" ? "on" : "off";
    this.onFace?.(face);
    if (!lost) return;
    const away = this.from ? this.away(this.canvas, NEAR.ends) : { x: 0, y: 0 };
    if (away && this.g && (this.from || this.rest)) return this.melt(away);
    // The page takes the canvas away behind his closed eyelids (visit.css): until then the last picture of the answer stays, else there would be two changes.
    const wait = this.from ? STAYS_MS : 0;
    this.restFrom = performance.now() + wait;
    if (wait) setTimeout(this.back, wait);
    else this.back();
  }

  private back = (): void => {
    if (this.face !== "on" && this.rest && performance.now() >= this.restFrom - 5) this.draw(this.rest);
  };

  private away(picture: ImageBitmap | HTMLCanvasElement, most: number): { x: number; y: number } | null {
    const away = this.match?.away(picture);
    return away && Math.hypot(away.x, away.y) <= most ? away : null;
  }

  /** The mouth closes softly instead of with a jump, and a head that ended a little elsewhere goes back meanwhile. Below lies the listening picture, or, seen through the canvas,
   *  the page's own (visit.css, data-melts). */
  private melt(away: { x: number; y: number }): void {
    const g = this.g!, last = document.createElement("canvas"), begins = performance.now(), W = (last.width = this.canvas.width), H = (last.height = this.canvas.height), page = this.from > 0;
    last.getContext("2d")?.drawImage(this.canvas, 0, 0);
    this.restFrom = begins + MELTS_MS + (page ? STAYS_MS : 0);
    if (page) this.canvas.dataset.melts = "";
    const step = () => {
      const u = Math.min(1, (performance.now() - begins) / MELTS_MS), much = u * u * (3 - 2 * u), first = 1 - (1 - u) ** 3;
      if (u >= 1 || this.face === "on" || !this.enabled) delete this.canvas.dataset.melts;
      if (this.face === "on" || !this.enabled) return;
      if (page) g.clearRect(0, 0, W, H);
      else if (this.rest) this.draw(this.rest);
      if (u >= 1) return void (page && setTimeout(this.back, STAYS_MS));
      g.globalAlpha = 1 - much;
      g.drawImage(last, -away.x * W * first, -away.y * W * first);
      g.globalAlpha = 1;
      requestAnimationFrame(step);
    };
    step();
  }

  private st(turn: number): TurnState {
    let s = this.turns.get(turn);
    if (!s) {
      s = {
        frames: new Map(), received: 0, firstAudioPerf: null, firstFramePerf: null, releasePerf: null, releasedBy: null, sound: new Sound(),
        audioS: 0, drawn: new Set(), drawPerf: [], offsets: [], lips: new Lips(this.from), near: false, newest: -1, interruptPerf: null, stopPerf: null,
      };
      this.turns.set(turn, s);
    }
    return s;
  }

  /** So many seconds of the answer have their pictures. */
  covered(turn: number): number {
    return ((this.turns.get(turn)?.newest ?? -1) + 1) / FPS;
  }

  /** True once the turn's audio may play (its first frames arrived, or they were given up). */
  released(turn: number): boolean {
    return this.turns.get(turn)?.releasePerf != null;
  }

  noteAudioArrival(turn: number, seconds: number): void {
    const s = this.st(turn);
    if (s.firstAudioPerf === null) {
      s.firstAudioPerf = performance.now();
      if (this.face === "off") this.show("soon");
    }
    s.audioS += seconds;
  }

  release(turn: number, by: "frame" | "timeout"): void {
    const s = this.st(turn);
    if (s.releasePerf !== null) return;
    s.releasePerf = performance.now();
    s.releasedBy = by;
  }

  /** A piece of the turn's sound will be heard from `at` (audio clock) on. The first one starts the lips. */
  sounds(turn: number, at: number, seconds: number, first: boolean): void {
    if (!first && this.playing !== turn) return; // the video came in the middle of this answer: it has no pictures
    this.st(turn).sound.add(at, seconds);
    this.playing = turn;
    if (!this.raf) this.raf = requestAnimationFrame(this.tick);
  }

  /** The pieces from `at` on are left out: no lips for them. */
  silent(turn: number, at: number): void {
    this.turns.get(turn)?.sound.cut(at);
  }

  onFrame(buf: ArrayBuffer): void {
    if (!this.enabled || buf.byteLength <= 17) return;
    const v = new DataView(buf);
    const kind = v.getUint8(4);
    const turn = v.getUint32(5, true);
    const k = v.getUint32(9, true);
    const img = new Uint8Array(buf, 17);
    if (img[0] === 0 && img[1] === 0 && img[2] === 0 && img[3] === 1) return this.decode({ kind, turn, k }, img);
    if (kind === 1 && this.over.has(turn)) return;
    const webp = img.length > 12 && img[0] === 0x52 && img[1] === 0x49 && img[8] === 0x57 && img[9] === 0x45; // RIFF....WEBP
    const blob = new Blob([img], { type: webp ? "image/webp" : "image/jpeg" });
    void createImageBitmap(blob).then((bmp) => this.take({ kind, turn, k }, bmp)).catch(() => { /* a broken frame does not terminate the speech stream */ });
  }

  /** Every picture builds on the one before: all are decoded in their order, also those that are not shown. */
  private decode(place: Place, data: Uint8Array): void {
    const whole = (data[4] & 31) === 7; // a whole picture comes with its settings in front
    try {
      if (whole) {
        this.decoder ??= new VideoDecoder({ output: this.decoded, error: () => this.noH264() });
        const codec = "avc1." + [data[5], data[6], data[7]].map((b) => b.toString(16).padStart(2, "0")).join("");
        this.decoder.configure({ codec, optimizeForLatency: true });
      }
      if (!this.decoder) return;
      this.places.set(this.fed, place);
      this.decoder.decode(new EncodedVideoChunk({ type: whole ? "key" : "delta", timestamp: this.fed++, data }));
    } catch {
      this.noH264();
    }
  }

  private decoded = (frame: VideoFrame): void => {
    const place = this.places.get(frame.timestamp);
    this.places.delete(frame.timestamp);
    if (!place || (place.kind === 1 ? this.over.has(place.turn) : this.face === "on")) return frame.close();
    void createImageBitmap(frame).then((bmp) => this.take(place, bmp), () => this.noH264()).finally(() => frame.close());
  };

  private noH264(): void {
    if (!this.decoder) return;
    this.closeDecoder();
    this.onNoH264?.();
  }

  private closeDecoder(): void {
    const d = this.decoder;
    this.decoder = null;
    this.places.clear();
    if (d && d.state !== "closed") d.close();
  }

  private take({ kind, turn, k }: Place, bmp: ImageBitmap): void {
    if (!this.enabled) { bmp.close(); return; }
    if (kind === 0) {
      this.rest?.close();
      this.rest = bmp;
      if (this.face !== "on" && this.g && performance.now() >= this.restFrom) {
        this.painted(bmp);
        this.draw(bmp, true);
        this.idleShown++;
      }
      return;
    }
    if (this.over.has(turn)) {
      bmp.close();
      return;
    }
    const s = this.st(turn), now = this.playing === turn ? this.heard(s) : null;
    if (this.from && k === 0) s.near = !!this.away(bmp, NEAR.first);
    if (this.from && k === this.from && s.near && this.away(bmp, NEAR.begins)) s.lips.from = 0;
    s.received++;
    s.newest = Math.max(s.newest, k);
    if (now?.quiet === Infinity && s.frames.size >= STOPPED_KEEPS) bmp.close();
    else s.frames.set(k, bmp);
    if (now) this.sweep(s, now.at); // here too, not only with the drawing: a hidden tab draws nothing
    if (k === 0) s.firstFramePerf ??= performance.now();
    this.onPicture(turn);
  }

  /** What the ear hears of the turn now (output latency included). */
  private heard(s: TurnState): { at: number; quiet: number } | null {
    const ctx = this.audio();
    if (!ctx) return null;
    const ts = ctx.getOutputTimestamp?.();
    const now = s.sound.heard(ts && ts.contextTime ? ts.contextTime : ctx.currentTime - (ctx.baseLatency || 0));
    return now && ctx.state !== "running" ? { at: now.at, quiet: Infinity } : now;
  }

  /** Closes the pictures that no later moment can show. */
  private sweep(s: TurnState, at: number): void {
    for (const [k, bmp] of s.frames) {
      if (!s.lips.over(k, at)) continue;
      bmp.close();
      s.frames.delete(k);
    }
  }

  private empty(s: TurnState): void {
    for (const bmp of s.frames.values()) bmp.close();
    s.frames.clear();
  }

  /** What still comes of this turn is closed on arrival. */
  private finish(turn: number): void {
    this.over.add(turn);
    if (this.playing === turn) this.playing = null;
    if (this.playing === null) this.show("off");
    const s = this.turns.get(turn);
    if (s) this.empty(s);
  }

  private tick = (): void => {
    this.raf = 0;
    const s = this.playing === null ? undefined : this.turns.get(this.playing);
    if (!s || !this.audio()) return;
    const now = this.heard(s);
    if (now && this.g) {
      const k = s.lips.step(now.at, (n) => s.frames.has(n), s.newest, now.quiet);
      if (k !== null) {
        this.draw(s.frames.get(k)!);
        s.drawn.add(k);
        s.drawPerf.push(performance.now());
        s.offsets.push(Math.abs(k / FPS - now.at) * 1000);
      }
      this.sweep(s, now.at);
      this.show(s.lips.on ? "on" : "soon");
    }
    this.raf = requestAnimationFrame(this.tick);
  };

  /** Audio of the turn finished playing: go back to the idle stream. */
  endTurn(turn: number): void {
    this.finish(turn);
  }

  /** Interruption: stop drawing the turn at once. */
  stopTurn(turn: number): void {
    const s = this.st(turn);
    s.interruptPerf = performance.now();
    this.finish(turn);
    s.stopPerf = performance.now();
  }

  stats(turn: number): AvatarTurnStats {
    const s = this.st(turn);
    const off = [...s.offsets].sort((a, b) => a - b);
    const span = s.drawPerf.length > 1 ? (s.drawPerf[s.drawPerf.length - 1] - s.drawPerf[0]) / 1000 : 0;
    const r = (x: number | null) => (x === null ? null : Math.round(x * 10) / 10);
    return {
      turn_id: turn,
      hold_ms: s.firstAudioPerf !== null && s.releasePerf !== null ? r(s.releasePerf - s.firstAudioPerf) : null,
      released_by: s.releasedBy,
      frames_received: s.received,
      frames_drawn: s.drawn.size,
      expected_frames: s.audioS ? Math.floor(s.audioS * FPS) : null,
      late_draws: s.lips.late,
      fps_delivered: span > 0 ? r((s.drawn.size - 1) / span) : null,
      offset_ms_mean_abs: off.length ? r(off.reduce((a, b) => a + b, 0) / off.length) : null,
      offset_ms_p95_abs: off.length ? r(off[Math.min(off.length - 1, Math.floor(off.length * 0.95))]) : null,
      first_frame_after_audio_ms: s.firstFramePerf !== null && s.firstAudioPerf !== null ?
        r(s.firstFramePerf - s.firstAudioPerf) : null,
      interrupted: s.interruptPerf !== null,
      video_stop_ms: s.interruptPerf !== null && s.stopPerf !== null ? r(s.stopPerf - s.interruptPerf) : null,
    };
  }

  get idleFramesShown(): number {
    return this.idleShown;
  }

  dispose(): void {
    this.enabled = false; // a picture that is still being unpacked is closed when it is ready
    this.closeDecoder();
    this.match?.dispose();
    if (this.raf) cancelAnimationFrame(this.raf);
    for (const s of this.turns.values()) this.empty(s);
    this.turns.clear();
    this.rest?.close();
    this.rest = null;
  }
}
