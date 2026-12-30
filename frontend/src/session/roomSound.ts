/**
 * The very quiet sound of a room around his voice: without it there is dead silence between two sentences, and that sounds like a machine.
 * It is made here, of noise, plays only in this page and goes nowhere: not to the server, not into the microphone's line.
 */
export const ROOM_DB = -60;       // dBFS, the root of the mean square: far below his voice (about -23)
export const ROOM_BEGINS_S = 1.5;
export const ROOM_ENDS_S = 0.6;

/** Two layers whose lengths and swells never meet again: s, low and high end in Hz, share of the power, Hz of the swell, how much it swells. */
const LAYERS = [
  { s: 7.1, low: 70, high: 240, share: 0.75, swells: 0.043, by: 0.16 },   // the air of the building
  { s: 11.3, low: 220, high: 900, share: 0.25, swells: 0.029, by: 0.22 }, // the room itself; nothing above it, that would be a hiss
];
const RATE = 24000;

/** One round of soft noise. Its end goes over into its beginning without a seam: the filters go round twice, and the second round is kept. */
export function noise(n: number, rate: number, low: number, high: number, db: number, random: () => number = Math.random): Float32Array<ArrayBuffer> {
  const x = new Float32Array(n), up = 1 - Math.exp((-2 * Math.PI * high) / rate), down = 1 - Math.exp((-2 * Math.PI * low) / rate);
  for (let i = 0; i < n; i++) x[i] = random() * 2 - 1;
  const out = new Float32Array(n);
  let a = 0, b = 0, slow = 0, slower = 0, sum = 0;
  for (let i = 0; i < 2 * n; i++) {
    a += up * (x[i % n] - a);
    b += up * (a - b);
    slow += down * (b - slow);
    slower += down * (b - slow - slower);
    if (i < n) continue;
    const y = b - slow - slower;
    out[i - n] = y;
    sum += y * y;
  }
  const loud = 10 ** (db / 20) / Math.sqrt(sum / n);
  for (let i = 0; i < n; i++) out[i] *= loud;
  return out;
}

export class RoomSound {
  private readonly ctx: BaseAudioContext;
  private readonly out: GainNode;

  /** Silent until set(true). It hangs on the sound of the page: where that is stopped, by a phone call for instance, this stops too. */
  constructor(ctx: BaseAudioContext, random: () => number = Math.random) {
    this.ctx = ctx;
    this.out = ctx.createGain();
    this.out.gain.value = 0;
    this.out.connect(ctx.destination);
    for (const { s, low, high, share, swells, by } of LAYERS) {
      const n = Math.round(s * RATE), round = ctx.createBuffer(2, n, RATE), own = ctx.createGain(), swell = ctx.createOscillator(), much = ctx.createGain(), node = ctx.createBufferSource();
      for (const side of [0, 1]) round.copyToChannel(noise(n, RATE, low, high, ROOM_DB + 10 * Math.log10(share), random), side); // two sides: it is around him, not in him
      node.buffer = round;
      node.loop = true;
      swell.frequency.value = swells;
      much.gain.value = by;
      swell.connect(much).connect(own.gain);
      node.connect(own).connect(this.out);
      swell.start();
      node.start();
    }
  }

  set(on: boolean): void {
    this.out.gain.setTargetAtTime(on ? 1 : 0, this.ctx.currentTime, (on ? ROOM_BEGINS_S : ROOM_ENDS_S) / 5);
  }
}
