// Puts the movement from face_motion.py on Sofia: head, face, and the whole upper body. For the viewer of frontend/public/assets/sofia/v1, with the patch in lips/.
//
//   quietViewer(v);                                   v = the viewer (face.v): its own swaying, glances, blinks and nods go off, otherwise two movements fight each other
//   const body = new MotionPlayer(v, idle, img);      idle = face.silence(60) from face_motion.py, made once and stored as a file; img = the picture sofia_body.png over the face
//   body.play(motion, () => seconds since the start of this sentence);        when she begins a sentence
//   body.rest();                                      when she stops, is cut off, listens or waits
//
// From one movement to the next her head never jumps: the difference at the moment of the change fades away within half a second.
// The head may turn further than the viewer allows by itself. In face.js: V.create(canvas, { limits: { pitchDownDeg: 5, pitchUpDeg: 4, rollDeg: [-3, 4] }, model, ... })

export function quietViewer(v) {
  const p = v.getPreset(), render = v.getRender();
  p.idle.sway.enabled = false; p.idle.gaze.enabled = false; p.idle.gaze.aversion.enabled = false; p.idle.blink.enabled = false;
  if (p.speech && p.speech.beat) p.speech.beat.enabled = false;
  v.setPreset(p); v.setRender(render);
}

const KEYS = ['yaw', 'pitch', 'roll', 'brow', 'gx', 'gy', 'smile', 'squint', 'x', 'y', 'z', 'turn', 'tilt'], HAND_OVER = .5;
const MM = .00193, NEAR = 720, CHEST = .38;            // one millimetre in heights of the picture; she sits 720 mm from the camera; from her eyes to her chest
const BREATH = { every: 4.1, up: 2.6, head: .6 };      // a breath each 4 seconds lifts the shoulders by 2.6 mm to each side of the middle, the head by a little less
const clamp = (x, a, b) => Math.max(a, Math.min(b, x)), ease = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
// The value between the 25 pictures a second, as a smooth curve (Catmull-Rom): no steps, also at 60 pictures a second.
const smooth = (a, x) => {
  const n = a.length, i = Math.floor(x), u = x - i, g = (k) => a[clamp(k, 0, n - 1)], p0 = g(i - 1), p1 = g(i), p2 = g(i + 1), p3 = g(i + 2);
  return .5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (3 * p1 - p0 - 3 * p2 + p3) * u * u * u);
};

export class MotionPlayer {
  constructor(v, idle, img = null, now = () => performance.now() / 1000) {
    this.v = v; this.img = img; this.idle = idle; this.now = now; this.last = Object.fromEntries(KEYS.map((k) => [k, 0])); this.jump = { ...this.last }; this.entered = now(); this.nextBlink = now() + 2 + Math.random() * 2;
    this.rest(); this.stop = v.addLayer(() => this.frame());
  }
  sample(m, t) {
    const x = clamp(t * m.fps, 0, Math.max(0, m.yaw.length - 1.001));
    const o = { blink: smooth(m.blink, x) };
    for (const k of KEYS) o[k] = smooth(m[k], x);
    // A turn of the torso and a turn of the head in the same direction
    // reinforce one another. Limit their combined excursion at the extremes.
    const idle = m === this.idle;
    const reach = idle ? 2 : 5;
    o.yaw = reach * Math.tanh(o.yaw * (idle ? .55 : .70) / reach);
    o.pitch *= idle ? .65 : .58;
    o.x *= idle ? .86 : 1.04;
    o.tilt *= idle ? .78 : .34;
    if (idle) o.y *= 1.19;
    o.z *= idle ? .80 : .11;
    if (!idle) {
      // The head can roll independently. A deep turn of the flat torso
      // would make one shoulder travel much farther than the other.
      o.roll *= .76;
      o.turn *= .23;
    }
    return o;
  }
  play(motion, clock) { if (motion !== this.idle) this.entered = -Infinity; const s = this.sample(motion, clock()); for (const k of KEYS) this.jump[k] = this.last[k] - s[k]; this.motion = motion; this.clock = clock; this.t0 = this.now(); this.quiet = motion === this.idle; }
  rest() {
    const n = this.idle.yaw.length / this.idle.fps, from = Math.random() * (n - 12), t0 = this.now();                     // another place each time, so that nothing repeats
    this.until = t0 + n - from - 1; this.play(this.idle, () => this.now() - t0 + from);
  }
  // The whole figure sways, leans and breathes: the face in its canvas and the picture of her body move together, so that the neck stays in the collar.
  whole(m, entrance) {
    const w = this.now() / BREATH.every * 2 * Math.PI, breath = entrance * Math.sin(w + .35 * Math.sin(w * .23)) * BREATH.up * MM, r = m.tilt * Math.PI / 180, turn = m.turn * Math.PI / 180;
    const f = this.figure = { x: m.x * MM + CHEST * Math.sin(r), y: .135 + m.y * MM - breath * BREATH.head, s: 1 + m.z / NEAR, r };       // the size changes about her eyes, the tilt about her chest
    this.v.setFigure(f); if (!this.img) return;
    const h = this.img.parentElement.clientHeight, st = this.img.style, px = (a) => `${(a * h).toFixed(2)}px`;
    st.transformOrigin = `50% ${px(this.v.figureY)}`;                                                                             // her chest turns too: one shoulder comes nearer, and the front moves a little to that side
    // Slight foreshortening balances the shoulders as the torso moves sideways.
    const width = 1 - clamp(.45 * f.x, -.012, .012);
    st.transform = `translate(${px(f.x + Math.sin(turn) * 26 * MM)},${px(f.y - breath * (1 - BREATH.head))}) rotate(${r.toFixed(5)}rad) scale(${f.s.toFixed(5)}) scaleX(${width.toFixed(5)}) perspective(${px(2.6)}) rotateY(${m.turn.toFixed(3)}deg)`;
  }
  // The model can leave long stretches without a blink. Keep one clock across
  // pauses and cuts. A learned blink near the next one can start it sooner.
  eyelids(signal) {
    const now = this.now();
    if (now >= this.nextBlink || (signal > .38 && now > this.nextBlink - .7)) {
      this.blinked = now;
      this.nextBlink = now + 3.5 + Math.random() * 1.8;
    }
    const t = now - (this.blinked ?? -1);
    const shut = ease(t / .073) * (1 - ease((t - .19) / .13));
    return Math.max(shut, clamp((signal - .12) * .28, 0, .13));
  }
  glance(side) {
    this.look = { side, start: this.now() };
  }
  frame() {
    if (this.quiet ? this.now() > this.until : this.clock() > this.motion.yaw.length / this.motion.fps + .1) this.rest();     // the end of a sentence or of the quiet minute
    const s = this.sample(this.motion, this.clock()), d = 1 - ease((this.now() - this.t0) / HAND_OVER);
    // Match the poster during the crossfade, including its breathing phase.
    // A spoken reply still takes over immediately.
    const entrance = this.quiet ? ease((this.now() - this.entered - .82) / 1.6) : 1;
    for (const k of KEYS) this.last[k] = (s[k] + this.jump[k] * d) * entrance;
    const m = this.last;
    this.whole(m, entrance);
    // A quick glance down and back, with the head following the eyes.
    const t = this.look ? this.now() - this.look.start : Infinity;
    const glance = t < .59 ? this.look.side * ease(t / .105) * (1 - ease((t - .34) / .25)) : 0;
    const follow = t < .78 ? this.look.side * ease((t - .08) / .24) * (1 - ease((t - .37) / .41)) : 0;
    return {
      yawDeg: m.yaw + follow * .62, pitchDeg: m.pitch - Math.abs(follow) * .46, rollDeg: m.roll,
      controls: { browUp: m.brow * 1.5, blink: entrance * this.eyelids(s.blink), smile: .1 + m.smile * .6, xEyeSmile: .12 + m.squint * .5 },
      gaze: { x: m.gx * .5 + glance * 2.4, y: -m.gy * .4 - Math.abs(glance) * 1.6 },
    };
  }
}
