/**
 * What keeps the still picture of an avatar alive while he listens: breath, blinks, a head that settles now and then, a rare nod, and hands that
 * move a little while he speaks. Only numbers here; AlivePicture.tsx draws them. All lengths are pixels of the picture.
 * Nothing repeats: a loop of a few seconds, forwards and then backwards, is what made the listening face look false (owner, 29 Dec 2026).
 */

/** Where things are in the picture, measured by hand. Only for avatars that are no real person. */
export interface AliveMap {
  size: [number, number];
  head: { x: number; y: number; rx: number; ry: number; chin: number; pivot: [number, number] };
  /** From corner to corner, at seven places equally far apart: the fold above the eye, the lower edge of the upper lashes, and where they lie when the eye is closed. */
  eyes: { left: number; right: number; lines: [number, number, number][] }[];
  /** Half the width of head and body at six heights, from the top; from `still` downwards nothing breathes. */
  body: { x: number; outline: [number, number][]; still: number };
  hands: { x: number; y: number; rx: number; ry: number; wrist: [number, number] }[];
}

export interface Pose {
  breath: number;
  roll: number; // radians
  x: number;
  y: number;
  yaw: number; // the middle of the face goes further than its edge
  pitch: number;
  blink: number; // 0 open, 1 closed
  hands: { roll: number; x: number; y: number }[];
}

export interface Now {
  speaking: boolean;
  /** The live face lies over the head: the head below it waits upright, so that one goes over into the other without a jump. */
  covered: boolean;
}

const ease = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (10 + u * (6 * u - 15))); // starts and ends without a jerk
const RAD = Math.PI / 180;

/** Goes to a new place, stays, goes on. A new goal in the middle of the way starts from where it is. */
class Settle {
  at = 0;
  private from = 0;
  private to = 0;
  private start = 0;
  private time = 1;
  go(to: number, t: number, time: number): void {
    this.from = this.at;
    this.to = to;
    this.start = t;
    this.time = time;
  }
  step(t: number): number {
    return (this.at = this.from + (this.to - this.from) * ease((t - this.start) / this.time));
  }
}

export class Life {
  private last: number | null = null;
  private phase: number;
  private period = 4.2;
  private free = 1; // of the head: 0 below the live face
  private head = { roll: new Settle(), x: new Settle(), yaw: new Settle(), pitch: new Settle() };
  private nextHead = 1;
  private nodAt = Infinity;
  private blinkAt: number;
  private again = false;
  private hands = [0, 1].map(() => ({ roll: new Settle(), x: new Settle(), y: new Settle(), next: 0 }));
  private spoke = false;
  private readonly drift: number[];
  private readonly random: () => number;

  constructor(random: () => number = Math.random) {
    this.random = random;
    this.phase = random();
    this.blinkAt = 1 + random() * 2;
    this.drift = [random(), random(), random(), random(), random(), random()].map((x) => x * 2 * Math.PI);
  }

  private between = (a: number, b: number) => a + (b - a) * this.random();

  step(t: number, now: Now): Pose {
    const dt = this.last === null ? 0 : Math.min(0.1, Math.max(0, t - this.last));
    if (this.last === null) {
      this.nodAt = t + this.between(5, 10);
      this.blinkAt += t;
      this.nextHead += t;
    }
    this.last = t;
    const { between } = this;

    this.phase += dt / this.period;
    if (this.phase >= 1) {
      this.phase -= 1;
      this.period = between(3.7, 4.9);
    }
    const p = this.phase;
    const breath = p < 0.42 ? ease(p / 0.42) : 1 - ease((p - 0.42) / 0.5);

    this.free += ((now.covered ? 0 : 1) - this.free) * (1 - Math.exp(-dt / 0.35));
    if (t >= this.nextHead) {
      const time = between(0.9, 1.7);
      this.head.roll.go(between(-0.6, 0.6) * RAD, t, time);
      this.head.x.go(between(-2.6, 2.6), t, time);
      this.head.yaw.go(between(-4, 4), t, time * 0.9);
      this.head.pitch.go(between(-1.6, 2), t, time);
      this.nextHead = t + time + between(1.2, 4.5);
    }
    let nod = 0;
    if (now.speaking) this.nodAt = Math.max(this.nodAt, t + 3);
    else if (t >= this.nodAt) {
      const u = (t - this.nodAt) / 0.95;
      nod = u < 1 ? 5 * Math.sin(Math.PI * u) ** 2 : 0;
      if (u >= 1) this.nodAt = t + between(8, 16);
    }
    const slow = (period: number, i: number) => Math.sin((2 * Math.PI * t) / period + this.drift[i]) + 0.5 * Math.sin((2 * Math.PI * t) / (period * 0.43) + this.drift[i + 1]);

    let blink = 0;
    const since = t - this.blinkAt;
    if (since >= 0) {
      blink = since < 0.08 ? ease(since / 0.08) : since < 0.115 ? 1 : 1 - ease((since - 0.115) / 0.17);
      if (since >= 0.285) {
        this.again = !this.again && this.random() < 0.15;
        this.blinkAt = t + (this.again ? 0.1 : between(2.2, 6.2));
      }
    }

    for (const h of this.hands) {
      if (now.speaking !== this.spoke) h.next = t + (now.speaking ? between(0.1, 0.5) : 0);
      if (t < h.next) continue;
      const time = between(0.5, 0.9), much = now.speaking ? 1 : 0;
      h.roll.go(much * between(-1.3, 1.3) * RAD, t, time);
      h.x.go(much * between(-7, 7), t, time);
      h.y.go(much * between(-4, 0.5), t, time);
      h.next = now.speaking ? t + time + between(0.2, 1.4) : Infinity;
    }
    this.spoke = now.speaking;

    const f = this.free;
    return {
      breath: 3.6 * breath * (0.25 + 0.75 * f),
      roll: f * (this.head.roll.step(t) + 0.1 * RAD * slow(6.7, 0)),
      x: f * (this.head.x.step(t) + 0.45 * slow(8.3, 2)),
      y: 0,
      yaw: f * (this.head.yaw.step(t) + 0.5 * slow(5.9, 4)),
      pitch: f * (this.head.pitch.step(t) + nod),
      blink,
      hands: this.hands.map((h) => ({ roll: h.roll.step(t), x: h.x.step(t), y: h.y.step(t) })),
    };
  }
}
