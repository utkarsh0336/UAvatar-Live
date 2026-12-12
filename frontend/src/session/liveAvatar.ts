/**
 * Live avatar player (benchmark wiring, off unless the backend announces {"type":"avatar","live":true}).
 *
 * Frames arrive as binary WebSocket messages: <u32 MAGIC><u8 kind><u32 turn><u32 k><u32 base> JPEG.
 * - kind 0 (idle base loop) is drawn on arrival while no reply is playing.
 * - kind 1 is frame k of a reply turn. The turn's audio is held until frame 0 exists, then audio and video start
 *   together; frame k is drawn when the audible audio position reaches k/25 s (audio clock, output latency included).
 * Per turn it measures what the browser actually delivered: drawn frames and FPS, late or missing frames, the frame
 * vs audio offset at draw time, the hold (added avatar delay), and how fast video stops on an interruption.
 */
export const FRAME_MAGIC = 0xaf00af00;
const FPS = 25;

export interface AvatarTurnStats {
  turn_id: number;
  hold_ms: number | null;            // first audio chunk arrival -> A/V start (the avatar's added delay)
  released_by: "frame" | "timeout" | null;
  frames_received: number;
  frames_drawn: number;
  expected_frames: number | null;
  late_draws: number;                // draws where the needed frame had not arrived (older frame shown)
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
  releasePerf: number | null;
  releasedBy: "frame" | "timeout" | null;
  start: number | null;          // AudioContext time of the first audio sample
  audioS: number;
  drawn: Set<number>;
  drawPerf: number[];
  offsets: number[];
  late: number;
  lastK: number;
  interruptPerf: number | null;
  stopPerf: number | null;
}

export class LiveAvatarPlayer {
  readonly canvas: HTMLCanvasElement;
  enabled = false;
  label = "";
  private g: CanvasRenderingContext2D | null;
  private turns = new Map<number, TurnState>();
  private cut = new Set<number>();
  private playing: number | null = null;
  private raf = 0;
  private idleShown = 0;

  constructor(private readonly audio: () => AudioContext | null, private readonly onFrameZero: (turn: number) => void) {
    this.canvas = document.createElement("canvas");
    this.canvas.width = 896;
    this.canvas.height = 448;
    this.canvas.className = "uav-room__live-canvas";
    this.canvas.setAttribute("aria-label", "Nancy, live avatar");
    this.canvas.dataset.testid = "live-avatar-canvas";
    this.g = this.canvas.getContext("2d");
  }

  enable(label: string): void {
    this.enabled = true;
    this.label = label;
  }

  /** The renderer went away (GPU lost or stopped): stop drawing; the call continues as voice. */
  disable(): void {
    this.enabled = false;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  private st(turn: number): TurnState {
    let s = this.turns.get(turn);
    if (!s) {
      s = {
        frames: new Map(), received: 0, firstAudioPerf: null, releasePerf: null, releasedBy: null, start: null,
        audioS: 0, drawn: new Set(), drawPerf: [], offsets: [], late: 0, lastK: -1, interruptPerf: null, stopPerf: null,
      };
      this.turns.set(turn, s);
    }
    return s;
  }

  /** True once the turn's audio may play (frame 0 arrived or the fallback timer fired). */
  released(turn: number): boolean {
    return this.turns.get(turn)?.releasePerf != null;
  }

  noteAudioArrival(turn: number, seconds: number): void {
    const s = this.st(turn);
    if (s.firstAudioPerf === null) s.firstAudioPerf = performance.now();
    s.audioS += seconds;
  }

  release(turn: number, by: "frame" | "timeout"): void {
    const s = this.st(turn);
    if (s.releasePerf !== null) return;
    s.releasePerf = performance.now();
    s.releasedBy = by;
  }

  audioStarted(turn: number, startAt: number): void {
    const s = this.st(turn);
    s.start = startAt;
    this.playing = turn;
    if (!this.raf) this.raf = requestAnimationFrame(this.tick);
  }

  onFrame(buf: ArrayBuffer): void {
    const v = new DataView(buf);
    const kind = v.getUint8(4);
    const turn = v.getUint32(5, true);
    const k = v.getUint32(9, true);
    if (kind === 1 && this.cut.has(turn)) return;
    const blob = new Blob([new Uint8Array(buf, 17)], { type: "image/jpeg" });
    void createImageBitmap(blob).then((bmp) => {
      if (kind === 0) {
        if (this.playing === null && this.g) {
          this.g.drawImage(bmp, 0, 0, this.canvas.width, this.canvas.height);
          this.idleShown++;
        }
        bmp.close();
        return;
      }
      if (this.cut.has(turn)) {
        bmp.close();
        return;
      }
      const s = this.st(turn);
      s.frames.set(k, bmp);
      s.received++;
      if (k === 0) this.onFrameZero(turn);
    });
  }

  private audiblePos(ctx: AudioContext, start: number): number {
    const ts = ctx.getOutputTimestamp?.();
    const t = ts && ts.contextTime ? ts.contextTime : ctx.currentTime - (ctx.baseLatency || 0);
    return t - start;
  }

  private tick = (): void => {
    this.raf = 0;
    const turn = this.playing;
    const ctx = this.audio();
    if (turn === null || !ctx) return;
    const s = this.turns.get(turn);
    if (!s || s.start === null) return;
    const pos = this.audiblePos(ctx, s.start);
    if (pos >= 0 && this.g) {
      const need = Math.floor(pos * FPS);
      let k = need;
      while (k > s.lastK && !s.frames.has(k)) k--;
      if (k > s.lastK && s.frames.has(k)) {
        if (k < need) s.late++;
        this.g.drawImage(s.frames.get(k)!, 0, 0, this.canvas.width, this.canvas.height);
        s.drawn.add(k);
        s.drawPerf.push(performance.now());
        s.offsets.push(Math.abs(k / FPS - pos) * 1000);
        for (const old of s.frames.keys()) {
          if (old <= k) {
            s.frames.get(old)!.close();
            s.frames.delete(old);
          }
        }
        s.lastK = k;
      } else if (need > s.lastK && s.lastK >= 0 && !s.frames.size) s.late++;
    }
    this.raf = requestAnimationFrame(this.tick);
  };

  /** Audio of the turn finished playing: go back to the idle stream. */
  endTurn(turn: number): void {
    if (this.playing === turn) this.playing = null;
  }

  /** Interruption: stop drawing the turn at once. */
  stopTurn(turn: number): void {
    const s = this.st(turn);
    s.interruptPerf = performance.now();
    this.cut.add(turn);
    if (this.playing === turn) this.playing = null;
    for (const b of s.frames.values()) b.close();
    s.frames.clear();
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
      late_draws: s.late,
      fps_delivered: span > 0 ? r((s.drawn.size - 1) / span) : null,
      offset_ms_mean_abs: off.length ? r(off.reduce((a, b) => a + b, 0) / off.length) : null,
      offset_ms_p95_abs: off.length ? r(off[Math.min(off.length - 1, Math.floor(off.length * 0.95))]) : null,
      first_frame_after_audio_ms: null,
      interrupted: s.interruptPerf !== null,
      video_stop_ms: s.interruptPerf !== null && s.stopPerf !== null ? r(s.stopPerf - s.interruptPerf) : null,
    };
  }

  get idleFramesShown(): number {
    return this.idleShown;
  }

  dispose(): void {
    if (this.raf) cancelAnimationFrame(this.raf);
    for (const s of this.turns.values()) for (const b of s.frames.values()) b.close();
    this.turns.clear();
  }
}
