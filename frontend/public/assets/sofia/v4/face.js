// The drawn face is the one of v3, unchanged. Here is only what comes on top of it while somebody speaks to her (listen.js).
export * from '../v3/face.js';
import { MotionPlayer } from '../v3/apply_motion.js';
const whole = MotionPlayer.prototype.whole; let now = null;

/** Puts the movements of `listening` on the face. Returns how to take them off again. drawn(): after each picture that has them. */
export function wears(face, listening, drawn = () => {}) {
  // Head, neck and shoulders lean together, so the lean goes where the whole figure is moved.
  MotionPlayer.prototype.whole = function (m, entrance) { return whole.call(this, now?.out.z ? { ...m, z: m.z + now.out.z } : m, entrance); };
  now = listening;
  const off = face.v.addLayer(() => {
    const { pitch: pitchDeg, roll: rollDeg, z, awake, ...controls } = listening.frame(); drawn(listening.out);
    return { controls, pitchDeg, rollDeg };
  });
  return () => { if (now === listening) now = null; off(); };
}
