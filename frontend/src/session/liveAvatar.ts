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
import type { Cues } from "./cues.ts";
import type { Match } from "./match.ts";
import { Steer, readPoints } from "./steer.ts";

export const FRAME_MAGIC = 0xaf00af00;
/** So many first frames of a reply the face server mixes with its own listening picture (fh_stream_server.py, _speak). */
export const MIXED_FRAMES = 6;
const STAYS_MS = 130;
/** So long takes the way between the live face and the listening one. */
const MELTS_MS = 260;
/** And so long when he was interrupted: he is to be seen listening at once. It counts from the interruption, so that the mouth is closed within 100 ms, also when the way had to be found first. */
const QUICK_MS = 70;
/** He has finished and listens now (docs/STRICT_INTERACTION.md). First the pictures of the face server that come after the last word, at most so many: the model closes the mouth itself.
 *  Then his face goes over into the page's own one, which lives already: the mouth first, the head slowly. Somebody speaks meanwhile, or the next answer comes: the rest is quick. */
const ENDS = { pictures: 14, mouth: 260, head: 850, quick: 130 };
/** So near (parts of the width) must his head be to the one of the page's own resting picture: the first picture of an answer, and the first one that is not mixed. Then the mixed
 *  pictures are no two faces. FlashHead begins at the portrait (measured: 0.001, 0.006). `same`: two live pictures of one pose, which may be laid over each other. */
const NEAR = { first: 0.004, begins: 0.01, same: 0.003 };
/** The listening face needs this long back to the pose of the portrait. It is told so late, for until then he listens and thinks: a face that waits for its picture looks frozen. */
const LEAD_MS = 320, POSED_MS = 240; // the second: it is there
/** So long the first pictures of an answer took, before one was measured. */
const HOLD_MS = 950;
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
  near: "" | "first" | "all";    // its first picture lies where the resting picture of the page is; so does the first one that is not mixed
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
  /** An interruption is seen at once (docs/STRICT_INTERACTION.md, "stop"). */
  quick = false;
  /** The first picture after the lips of an interrupted answer is drawn. */
  onLipsGone: (() => void) | null = null;
  cues: Cues | null = null;
  /** Moves the listening picture of the face server a little, where the page has none of its own. */
  private steer: Steer | null = null;
  private unsteer: (() => void) | null = null;
  private steers = 0;
  private cut = false; // he is being interrupted just now
  private after: ImageBitmap[] = []; // what the face server drew after the last word of this answer
  private holds = HOLD_MS;
  private soonAt = 0;
  /** The live face comes out of the photo: the way, and since when. */
  private comes: { way: Float32Array; at: number } | null = null;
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

  /** Where the face is in the square (parts of it), measured for these clips: then it can be moved. Without them it stays as it is sent. */
  steerBy(raw: unknown): void {
    const points = readPoints(raw), { cues } = this;
    this.unsteer?.();
    this.steer = this.unsteer = null;
    if (!points || !cues) return;
    const steer = (this.steer = new Steer(points, matchMedia("(prefers-reduced-motion: reduce)").matches));
    const off = cues.on((cue) => {
      steer.take(cue);
      if (!this.steers && !this.from) this.steers = requestAnimationFrame(this.steered);
    });
    this.unsteer = () => (off(), steer.free());
  }
  /** Between two pictures of the server too: what he shows begins with the next picture of the screen, and moves smoothly. */
  private steered = (): void => {
    this.steers = 0;
    if (!this.steer || !this.enabled || this.from) return;
    if (this.face !== "on" && this.rest && !this.leaving && performance.now() >= this.restFrom) this.draw(this.rest, true);
    else if (this.face === "on") this.steer.step(performance.now() / 1000, true);
    if (this.steer.moves) this.steers = requestAnimationFrame(this.steered);
  };
  private leaving = false;

  /** Whole frame, never cropped: the frame is fitted inside the call window and the rest of the window is filled
   *  with a soft, blurred, darkened copy of the same frame (like a phone video call of a portrait video). The
   *  blur comes from drawing through a tiny canvas, so it works in every browser and costs almost nothing. */
  private draw(raw: ImageBitmap, look = false): void {
    const g = this.g;
    if (!g) return;
    let bmp = this.match?.dress(raw, !look, Math.abs(this.canvas.width - this.canvas.height) < 3 ? this.canvas.height : undefined) ?? raw;
    const u = this.comes && !look ? (performance.now() - this.comes.at) / MELTS_MS : 1;
    if (u < 1) bmp = this.match!.between(bmp, this.comes!.way, u * u * (3 - 2 * u)) as ImageBitmap;
    else this.comes = null;
    const steer = this.from ? null : this.steer;
    if (steer && look && this.face === "off") steer.prepare(), this.match?.mayBend(); // now, and not in the moment in which it is needed
    if (steer) bmp = steer.paint(bmp, performance.now() / 1000, this.face === "on") as ImageBitmap;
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
    if (steer) for (const what of steer.shown()) this.cues?.seen?.(what);
    if (!this.from) this.cues?.drew?.();
  }

  private painted(bmp: ImageBitmap): void {
    // canvas takes the call window's shape (CSS size), at the frame's resolution in height
    const cw = this.canvas.clientWidth, ch = this.canvas.clientHeight;
    const h = this.match && ch > 0 ? Math.round(ch * Math.min(2, devicePixelRatio)) : bmp.height; // with the photo beside it: drawn for the points of the screen, not made larger or smaller later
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
    this.unsteer?.();
    this.steer = this.unsteer = null;
    this.show("off");
  }

  private show(face: "off" | "soon" | "on"): void {
    if (face === this.face) return;
    const lost = this.face === "on";
    this.lostAt = performance.now();
    this.face = face;
    this.canvas.dataset.lips = face === "on" ? "on" : "off";
    if (face === "soon") this.soonAt = performance.now();
    if (face === "on") delete this.canvas.dataset.gone;
    if (lost && face === "off" && !this.cut && this.quick && this.cues && this.from && this.enabled && this.match?.bends) return this.settle(this.match, this.cues);
    const way = lost && this.from && this.enabled ? this.match?.way(this.canvas, this.cut && !!this.cues) : null;
    if (way) return this.bend(way); // the page hears of it when he is there
    this.onFace?.(face);
    if (!lost) return;
    if (!this.from && this.rest && this.match && this.match.apart(this.canvas, this.rest) < NEAR.same) return this.melt();
    if (!this.from && this.cut && this.rest && this.steer && this.turnTo(this.rest)) return;
    // The page takes the canvas away behind his closed eyelids (visit.css): until then the last picture of the answer stays, else there would be two changes.
    const wait = this.from ? STAYS_MS : 0;
    this.restFrom = performance.now() + wait;
    if (wait) setTimeout(this.back, wait);
    else this.back();
    if (this.cut) this.onLipsGone?.();
  }

  private back = (): void => {
    if (this.face !== "on" && this.rest && performance.now() >= this.restFrom - 5) this.draw(this.rest);
  };

  private near(picture: ImageBitmap, most: number): boolean {
    const away = this.match?.away(picture);
    return !!away && Math.hypot(away.x, away.y) <= most;
  }

  /** When the lips stopped (performance.now()). */
  private lostAt = 0;
  /** What is on the canvas now, and a step for every picture of the screen, `u` from 0 to 1, until the lips are back. */
  private leave(step: (last: HTMLCanvasElement, u: number) => void, then: () => void): void {
    const melts = this.cut ? QUICK_MS : MELTS_MS, gone = this.cut ? this.onLipsGone : null, quick = this.cut && !!this.cues;
    let told = false;
    this.leaving = true;
    const last = Object.assign(document.createElement("canvas"), { width: this.canvas.width, height: this.canvas.height }), begins = quick ? this.lostAt : performance.now();
    last.getContext("2d")?.drawImage(this.canvas, 0, 0);
    let before = Infinity;
    const go = () => {
      const now = performance.now(), soon = quick && now + (now - before) / 2 >= begins + melts; // the next picture would come later than the end is away: this one is the last
      const u = soon ? 1 : Math.min(1, (now - begins) / melts);
      before = now;
      if (this.face === "on" || !this.enabled) {
        this.leaving = false;
        if (this.cues) this.cues.under = null;
        return void delete this.canvas.dataset.melts;
      }
      step(last, quick ? u : u * u * (3 - 2 * u)); // so few pictures: each takes an equal part
      if (u > 0 && !told) told = true, gone?.();
      if (u < 1) return void requestAnimationFrame(go);
      this.leaving = false;
      then();
    };
    this.restFrom = begins + melts + (this.from ? STAYS_MS : 0);
    if (quick) requestAnimationFrame(go); // what is drawn now would be drawn over before anybody sees it
    else go();
  }

  /** Two live pictures of the same pose: the mouth closes softly instead of with a jump. */
  private melt(): void {
    this.leave((last, u) => {
      if (this.rest) this.draw(this.rest);
      this.g!.globalAlpha = 1 - u;
      this.g!.drawImage(last, 0, 0);
      this.g!.globalAlpha = 1;
    }, () => undefined);
  }

  /** Interrupted, and the page has no picture of its own: from the middle of a word into the listening picture, which goes on meanwhile. False: he may not be bent. */
  private turnTo(rest: ImageBitmap): boolean {
    const { match } = this;
    const way = Math.abs(this.canvas.width - this.canvas.height) < 3 ? match?.wayTo(this.canvas, rest) : null;
    if (!match || !way) return false;
    this.leave((last, u) => {
      if (this.rest) this.draw(this.rest);
      if (u >= 1) return;
      match.ends(this.canvas, true);
      this.g?.drawImage(match.between(last, way, 1 - u) as CanvasImageSource, 0, 0, this.canvas.width, this.canvas.height);
    }, () => match.ends(null));
    return true;
  }

  /** From where he is, mouth open or in the middle of a word, back into the pose of the photo, where the page's own picture waits for him (visit.css, data-melts). One face all the way. */
  private bend(way: Float32Array): void {
    this.canvas.dataset.melts = "";
    const quick = this.cut && !!this.cues;
    if (quick) {
      this.onFace?.(this.face); // the page's own face listens already while the lips go over into it
      this.cues!.under = (picture) => this.match?.ends(picture);
    }
    this.leave((last, u) => this.g?.drawImage(this.match!.between(last, way, 1 - u) as CanvasImageSource, 0, 0, this.canvas.width, this.canvas.height), () => {
      delete this.canvas.dataset.melts;
      if (quick) this.cues!.under = null, this.match?.ends(null);
      else this.onFace?.(this.face);
      setTimeout(this.back, STAYS_MS);
    });
  }

  /** The end of an answer that nobody interrupts (ENDS). One face all the way, and it never stands still. */
  private settle(match: Match, cues: Cues): void {
    const { canvas } = this, after = this.after.splice(0), copy = () => {
      const last = Object.assign(document.createElement("canvas"), { width: canvas.width, height: canvas.height });
      last.getContext("2d")?.drawImage(canvas, 0, 0);
      return last;
    };
    let last: HTMLCanvasElement | null = null, way: Float32Array | null = null, shown = -1, before = performance.now(), head = 0, mouth = 0, quick = false;
    const begins = before, off = cues.on((cue) => void (quick ||= cue.type === "onset" || cue.type === "speech"));
    this.leaving = true;
    canvas.dataset.melts = canvas.dataset.gone = ""; // gone: then the page takes the canvas away at once (visit.css), for what is under it is the same picture
    this.restFrom = Infinity;
    let told = false;
    const tell = () => { // the page's own face lives already while the lips go over into it. After a picture was drawn: the page needs a moment for it
      if (told) return;
      told = true;
      cues.under = (picture) => match.ends(picture);
      this.onFace?.(this.face);
    };
    const over = () => {
      off();
      tell();
      after.forEach((b) => b.close());
      this.leaving = false;
      cues.under = null;
      match.ends(null);
      delete canvas.dataset.melts;
      this.restFrom = performance.now() + STAYS_MS;
      setTimeout(this.back, STAYS_MS);
    };
    const go = () => {
      if (this.face === "on" || !this.enabled) return over();
      const now = performance.now(), k = Math.floor(((now - begins) / 1000) * FPS);
      quick ||= this.face === "soon";
      if (!last) {
        if (k < after.length && !quick) {
          if (k !== shown) this.draw(after[(shown = k)]);
          else if (k > 1 && !told) tell(); // one thing at a time, between two pictures, so that none comes late
          else if (k > 3) way ??= match.way(after[after.length - 1], true);
          return void requestAnimationFrame(go);
        }
        last = copy();
        if (shown !== after.length - 1) way = null; // another picture than the one for which it was found
        way ??= match.way(last, true); // the quick one: he stands still meanwhile
        before = performance.now() - 16; // to find the way is no part of it, and the first step is seen at once
      }
      if (!way) return over();
      const since = performance.now() - before;
      head = Math.min(1, head + since / (quick ? ENDS.quick : ENDS.head));
      mouth = Math.min(1, mouth + since / (quick ? ENDS.quick : ENDS.mouth));
      before += since;
      this.g?.drawImage(match.between(last, way, 1 - head * head * (3 - 2 * head), (1 - mouth) ** 2) as CanvasImageSource, 0, 0, canvas.width, canvas.height);
      if (head > 0.03) tell();
      if (head < 1) return void requestAnimationFrame(go);
      over();
    };
    go();
  }

  /** The lips begin or are back. Where the photo is not already in their pose, his face comes out of it. */
  private begin(picture: ImageBitmap, k: number): void {
    const way = this.from && k >= this.from ? this.match?.way(picture) : null;
    this.comes = way ? { way, at: performance.now() } : null;
  }

  private st(turn: number): TurnState {
    let s = this.turns.get(turn);
    if (!s) {
      s = {
        frames: new Map(), received: 0, firstAudioPerf: null, firstFramePerf: null, releasePerf: null, releasedBy: null, sound: new Sound(),
        audioS: 0, drawn: new Set(), drawPerf: [], offsets: [], lips: new Lips(this.from), near: "", newest: -1, interruptPerf: null, stopPerf: null,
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
      if (this.face === "off") {
        if (this.from) setTimeout(() => this.awaits(turn), Math.max(0, this.holds - LEAD_MS));
        else this.show("soon");
      }
    }
    s.audioS += seconds;
  }

  /** The first picture of this answer is there or will be in a moment. */
  private awaits(turn: number): void {
    if (this.enabled && this.face === "off" && !this.over.has(turn)) this.show("soon");
  }

  release(turn: number, by: "frame" | "timeout"): void {
    const s = this.st(turn);
    if (s.releasePerf !== null) return;
    s.releasePerf = performance.now();
    s.releasedBy = by;
    if (by === "frame" && s.firstAudioPerf !== null) this.holds = Math.min(s.releasePerf - s.firstAudioPerf, (this.holds + s.releasePerf - s.firstAudioPerf) / 2, 2500); // told too late costs more than too early
    this.awaits(turn);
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

  /** From `at` on he is silent for a moment, in the middle of a piece: the lips wait with the voice. */
  waits(turn: number, at: number): void {
    this.turns.get(turn)?.sound.stop(at);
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
    if (k === 0) this.awaits(turn);
    if (k >= MIXED_FRAMES) this.match?.learn(bmp, true);
    if (this.from && k === 0) s.near = this.near(bmp, NEAR.first) ? "first" : "";
    if (this.from && k === this.from && s.near && this.near(bmp, NEAR.begins)) s.near = "all";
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
    const s = this.turns.get(turn), heard = this.playing === turn && this.face === "on" && !this.cut;
    this.over.add(turn);
    for (let k = s && heard ? s.lips.last + 1 : Infinity; s?.frames.has(k) && this.after.length < ENDS.pictures; k++) {
      this.after.push(s.frames.get(k)!);
      s.frames.delete(k);
    }
    if (this.playing === turn) this.playing = null;
    if (this.playing === null) this.show("off");
    this.after.splice(0).forEach((b) => b.close()); // nobody wanted them
    if (s) this.empty(s);
  }

  private tick = (): void => {
    this.raf = 0;
    const s = this.playing === null ? undefined : this.turns.get(this.playing);
    if (!s || !this.audio()) return;
    const now = this.heard(s);
    if (now && this.g) {
      if (s.near === "all" && performance.now() - this.soonAt >= POSED_MS) s.lips.from = 0; // else the answer came sooner than expected, and the listening face is still on its way
      const k = s.lips.step(now.at, (n) => s.frames.has(n), s.newest, now.quiet);
      if (k !== null) {
        if (this.face !== "on") this.begin(s.frames.get(k)!, k);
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
    this.cut = this.quick && this.playing === turn;
    this.finish(turn);
    this.cut = false;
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
    this.unsteer?.();
    this.steer = this.unsteer = null;
    if (this.raf) cancelAnimationFrame(this.raf);
    for (const s of this.turns.values()) this.empty(s);
    this.turns.clear();
    this.rest?.close();
    this.rest = null;
  }
}
