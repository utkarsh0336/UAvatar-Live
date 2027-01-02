// What her face does while somebody speaks to her. Two things: she is attentive from the first loud sound on, and she answers in her face what the words say.
// The words are read in clauses.js; here is only how it comes, stays and goes. Everything is added to her breathing and her quiet movement, nothing replaces it,
// and nothing of it lies on top of a movement of speaking: when she speaks, it has gone within a fifth of a second. Only her eyes look up at once when somebody cuts in.
const clamp = (x, a, b) => Math.max(a, Math.min(b, x)), ease = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const quick = (x) => 1 - (1 - clamp(x, 0, 1)) ** 3;    // at once, then slower: an eye that opens

// Looks: one at a time, a new one takes over from the one before. At full strength, in the controls of her face.
const LOOKS = {
  warm_smile: { smile: .5, xEyeSmile: .42, browUp: .1 },
  focused: { furrow: .6, browUp: -.13, xEyeSmile: .2, smile: -.1, z: 16, pitch: -.9 },
  soft_concern: { furrow: .3, xSad: .42, browUp: .1, smile: -.1, pitch: -1.1, roll: .9 },
  firm: { furrow: .4, smile: -.12, pitch: .5 },
  brief_surprise: { browUp: .6, xEyesWide: .55, pitch: .9 },
};
// The attentive look: the eyes at once, the head a little later, because it has weight.
const EYES = { xEyesWide: .42, browUp: .26 }, HEAD = { roll: 1.1, z: 13, pitch: .35 }, STAYS = .5;
const KEYS = ['smile', 'xEyeSmile', 'browUp', 'furrow', 'xSad', 'xEyesWide', 'pitch', 'roll', 'z'], LARGE = new Set(['nod', 'double_nod', 'head_tilt', 'brief_surprise']);
const BACK = 320;                                      // taken back: so softly, ms

/** From one look to the next without a jump: each change starts where the face is now. */
class Look {
  constructor() { this.at = this.from = this.to = null; this.t = 0; this.ms = 1; this.who = null; this.curve = ease; }
  go(to, ms, now, who = null, curve = ease) { this.from = this.value(now); this.to = to; this.t = now; this.ms = Math.max(1, ms); this.who = who; this.curve = curve; }
  value(now) { const u = this.curve((now - this.t) / this.ms), v = {}; for (const k of KEYS) { const a = this.from?.[k] ?? 0, b = this.to?.[k] ?? 0; v[k] = a + (b - a) * u; } return v; }
}
const times = (pose, x) => Object.fromEntries(Object.entries(pose).map(([k, v]) => [k, v * x]));

export class Listening {
  /** now(): milliseconds. side(): -1 or 1, to which side she bends her head. */
  constructor(now = () => performance.now(), side = () => (Math.random() < .5 ? -1 : 1)) {
    this.now = now; this.side = side; this.eyes = new Look(); this.head = new Look(); this.look = new Look(); this.moves = []; this.waits = []; this.awake = 0; this.calmFrom = Infinity; this.speaks = false; this.t = -1e9; this.ends = Infinity; this.still = 0; this.out = {};
  }
  /** Somebody begins to speak. `sure`: it is a voice; before that only her eyes move. */
  attend(sure = false) {
    const t = this.now(); if (this.awake < 1) { this.awake = 1; this.eyes.go(EYES, 150, t, null, quick); this.settle = t + 900; }
    if (sure && this.awake < 2) { this.awake = 2; const s = this.side(); this.head.go({ ...HEAD, roll: HEAD.roll * s }, 420, t); }
  }
  /** It was nothing, or the person has finished. */
  calm(ms = 900) { if (!this.awake) return; const t = this.now(); this.awake = 0; this.settle = Infinity; this.eyes.go(null, ms, t); this.head.go(null, ms * 1.3, t); }
  /** A reaction as clauses.js gives it, and how long until it begins (ms; less than 0: it is late already). */
  react(r, wait = 0) {
    if (this.speaks || wait < -r.expires_ms) return;
    this.waits.push({ r, t: this.now() + Math.max(0, wait) });
  }
  /** The words were corrected: what was shown from this clause on goes softly. */
  takeBack(line, from = 0) {
    const t = this.now(), mine = (r) => r && r.line === line && r.clause_id >= from;
    this.waits = this.waits.filter((w) => !mine(w.r)); if (mine(this.look.who)) { this.look.go(null, BACK, t); this.ends = Infinity; }
    for (const m of this.moves) if (mine(m.r)) m.gone ??= t;
  }
  /** Everything of this turn ends: a new turn, a call that ends. */
  drop(ms = BACK) { const t = this.now(); this.waits = []; for (const m of this.moves) m.gone ??= t; this.look.go(null, ms, t); this.ends = Infinity; this.still = 0; }
  /** She speaks herself, or no longer. */
  speaking(on) { if (this.speaks === on) return; this.speaks = on; this.t = this.now(); if (on) { this.waits = []; this.calm(200); } }

  begin({ r }, t) {
    const i = clamp(r.intensity ?? .4, 0, 1), name = r.reaction;
    if (name === 'still') { this.still = t + r.hold_ms; return; }
    if (LARGE.has(name) && this.moves.some((m) => LARGE.has(m.r.reaction) && t < m.t + m.ms)) return;                      // one large movement at a time
    if (LOOKS[name]) { this.look.go(times(LOOKS[name], .45 + .55 * i), r.attack_ms, t, r); this.ends = t + r.attack_ms + r.hold_ms; this.goes = r.release_ms; return; }
    const ms = name === 'double_nod' ? clamp(r.attack_ms + r.hold_ms + r.release_ms, 800, 1200) : name === 'nod' ? clamp(r.attack_ms + r.hold_ms + r.release_ms, 480, 850) : r.attack_ms + r.hold_ms + r.release_ms;
    this.moves.push({ r, t, ms, i, side: this.side() });
  }
  move(m, t, o) {
    const u = (t - m.t) / m.ms, r = m.r, x = t - m.t, w = m.gone === undefined ? 1 : 1 - ease((t - m.gone) / BACK);
    const comes = ease(x / r.attack_ms) * (1 - ease((x - r.attack_ms - r.hold_ms) / r.release_ms)) * w;
    if (r.reaction === 'nod') o.pitch -= w * (1.3 + 2 * m.i) * Math.sin(Math.PI * clamp(u, 0, 1) ** .8) ** 2;
    else if (r.reaction === 'double_nod') o.pitch -= w * (1.2 + 1.7 * m.i) * Math.sin(2 * Math.PI * clamp(u, 0, 1)) ** 2 * (1 - .35 * u);
    else if (r.reaction === 'head_tilt') { o.roll += comes * (1.2 + 1.6 * m.i) * m.side; o.browUp += comes * .08; }
    else if (r.reaction === 'brow_raise') { o.browUp += comes * (.2 + .3 * m.i); o.xEyesWide += comes * .12; }
    else if (r.reaction === 'slow_lids') o.blink = Math.max(o.blink, w * (.6 + .35 * m.i) * ease(x / 170) * (1 - ease((x - 230) / 330)));
  }
  /** For each picture: what is added. Degrees, parts of a control, and millimetres towards the person. */
  frame() {
    const t = this.now(), o = { blink: 0 }; for (const k of KEYS) o[k] = 0;
    if (t > this.settle) { this.settle = Infinity; this.eyes.go(times(EYES, STAYS), 700, t, null, ease); }                    // nobody keeps his eyes wide
    if (t > this.ends) { this.ends = Infinity; this.look.go(null, this.goes, t); }
    for (const w of this.waits.filter((w) => w.t <= t)) { if (!this.speaks && t - w.t <= w.r.expires_ms) this.begin(w, t); } this.waits = this.waits.filter((w) => w.t > t);
    this.moves = this.moves.filter((m) => t < m.t + m.ms && (m.gone === undefined || t < m.gone + BACK));
    const eyes = this.eyes.value(t), head = this.head.value(t), look = this.look.value(t), calm = 1 - clamp((Math.abs(look.furrow) + Math.abs(look.smile)) * 1.6, 0, .8);       // a smile or a serious look takes the place of the wide eyes
    for (const k of KEYS) o[k] = head[k] + look[k];
    for (const m of this.moves) this.move(m, t, o);
    const own = this.speaks ? 1 - ease((t - this.t) / 200) : ease((t - this.t) / 160); for (const k in o) o[k] *= own;
    for (const k of KEYS) o[k] += eyes[k] * calm;         // the eyes may look up while she still speaks: somebody begins to say something
    o.awake = this.awake; return (this.out = o);
  }
}
