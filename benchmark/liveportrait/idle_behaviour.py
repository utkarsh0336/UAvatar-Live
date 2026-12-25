"""Behaviour engine for Nancy's silent states: per-frame control tracks (25 fps) for the LivePortrait renderer.

Design rules (owner brief 2026-12-12):
  * every movement is small, smooth (minimum-jerk) and at human speed; long periods of relative stillness;
  * nothing is periodic: breathing, blinks, gaze shifts, head adjustments and smiles each have their own random
    timing (gamma / log-normal), so no two of them lock together and no sequence repeats;
  * eye contact is the default; glances away are brief and come back;
  * lips stay closed (no mouth control is ever used); smiles are soft and closed-lipped;
  * a segment starts and ends at the neutral anchor pose, so cached segments chain without a jump, and the player
    can return to neutral before Nancy speaks (MuseTalk speech starts from the anchor pose).

States: "idle" (waiting), "listening" (caller is talking), "thinking" (short: caller finished, reply coming).
Units are those of lp_face.Pose (degrees for the head; LivePortrait editor units for gaze / smile / brow).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields

import numpy as np

FPS = 25
CHANNELS = ("pitch", "yaw", "roll", "tx", "ty", "eye_open", "gaze_x", "gaze_y", "smile", "brow")


def min_jerk(n: int) -> np.ndarray:
    """0 -> 1 over n frames with zero velocity and acceleration at both ends."""
    if n <= 1:
        return np.ones(max(n, 1))
    s = np.linspace(0.0, 1.0, n)
    return 10 * s**3 - 15 * s**4 + 6 * s**5


@dataclass
class StateStyle:
    head_gap_s: tuple = (4.0, 0.55)        # log-normal median, sigma: time between head adjustments
    head_move_s: tuple = (0.55, 1.15)      # duration range of one adjustment
    yaw_sd: float = 0.9
    pitch_sd: float = 0.6
    roll_sd: float = 0.7
    tilt_p: float = 0.15                   # chance an adjustment is a held head tilt
    blink_mean_s: float = 3.8
    blink_min_s: float = 1.1
    double_blink_p: float = 0.1
    gaze_gap_s: tuple = (3.2, 0.5)
    glance_p: float = 0.25                 # chance a gaze event is a short glance away (else a micro-shift)
    smile_gap_s: tuple = (22.0, 0.45)
    smile_amp: tuple = (0.12, 0.3)
    smile_rest: float = 0.04               # relaxed, approachable resting expression
    brow_rest: float = 0.0
    brow_smile_lift: float = 0.35
    nod_gap_s: tuple | None = None         # listening acknowledgement (rare, never tied to mic events)
    nod_depth: tuple = (0.55, 1.05)         # degrees; acknowledgment, not an exaggerated agreement
    breath_period: tuple = (3.5, 5.0)
    deep_breath_p: float = 0.12


STYLES = {
    "idle": StateStyle(),
    "listening": StateStyle(head_gap_s=(5.0, 0.5), yaw_sd=0.6, pitch_sd=0.45, roll_sd=0.6, tilt_p=0.25,
                            blink_mean_s=4.4, gaze_gap_s=(4.5, 0.5), glance_p=0.08, smile_gap_s=(17.0, 0.4),
                            smile_amp=(0.09, 0.22), smile_rest=0.05, brow_rest=0.28, nod_gap_s=(15.0, 0.4)),
    "thinking": StateStyle(head_gap_s=(1.0, 0.3), yaw_sd=0.6, pitch_sd=0.4, roll_sd=0.4, tilt_p=0.0,
                           blink_mean_s=3.6, gaze_gap_s=(2.0, 0.25), glance_p=0.35, smile_gap_s=(99.0, 0.1),
                           smile_rest=0.02, brow_rest=0.18),
}


@dataclass
class Tracks:
    n: int
    ch: dict = field(default_factory=dict)

    def __post_init__(self):
        base = {"eye_open": 1.0}
        for c in CHANNELS:
            self.ch.setdefault(c, np.full(self.n, base.get(c, 0.0), dtype=np.float64))

    def poses(self):
        from lp_face import Pose  # local import: the engine itself has no GPU / LivePortrait dependency
        for i in range(self.n):
            yield Pose(**{c: float(self.ch[c][i]) for c in CHANNELS})

    def neutral_frames(self, tol: float = 0.35) -> np.ndarray:
        """Frames close enough to the anchor pose to hand over to speech (head, gaze, eyes, smile)."""
        d = (np.abs(self.ch["pitch"]) + np.abs(self.ch["yaw"]) + np.abs(self.ch["roll"])
             + 0.15 * np.abs(self.ch["gaze_x"]) + 0.15 * np.abs(self.ch["gaze_y"])
             + 2.0 * np.abs(self.ch["smile"]) + 2.0 * np.abs(1 - self.ch["eye_open"]))
        return d <= tol


def _lognormal(rng, median_sigma) -> float:
    m, s = median_sigma
    return float(m * math.exp(rng.normal(0, s)))


def _place(track: np.ndarray, start: int, n: int, a: float, b: float) -> None:
    """Move track from value a to b over frames [start, start+n) and hold b afterwards."""
    end = min(len(track), start + n)
    if end <= start:
        return
    w = min_jerk(n)[: end - start]
    track[start:end] = a + (b - a) * w
    track[end:] = b


def _breath(n: int, rng, st: StateStyle) -> np.ndarray:
    """Asymmetric breathing (inhale ~40 %, exhale ~60 %), varying cycle length, occasional deeper breath."""
    out = np.zeros(n)
    i = int(rng.integers(0, FPS * 2))
    while i < n:
        period = rng.uniform(*st.breath_period)
        amp = rng.uniform(0.8, 1.05)
        if rng.random() < st.deep_breath_p:
            period *= 1.3
            amp *= 1.8
        k_in, k_out = int(period * 0.4 * FPS), int(period * 0.6 * FPS)
        seg = np.concatenate([min_jerk(k_in), 1 - min_jerk(k_out)]) * amp
        out[i:i + len(seg)] = seg[: max(0, min(len(seg), n - i))]
        i += len(seg) + int(rng.uniform(0.0, 0.6) * FPS)  # short natural pause after exhaling
    return out


def generate(state: str, seconds: float, seed: int, settle_s: float = 1.2) -> Tracks:
    """Tracks for one cached segment: starts and ends at the neutral anchor pose."""
    st = STYLES[state]
    rng = np.random.default_rng(seed)
    n = int(round(seconds * FPS))
    if n < 2:
        raise ValueError("an idle segment needs at least two frames")
    T = Tracks(n)
    c = T.ch
    end_free = n - int(settle_s * FPS)  # last stretch is reserved for settling back to neutral

    # resting expression fades in from the anchor in the first second
    _place(c["smile"], 0, FPS, 0.0, st.smile_rest)
    _place(c["brow"], 0, FPS, 0.0, st.brow_rest)

    # head adjustments: hold, move, hold ... (state-dependent sizes); tilts are held longer
    i = int(_lognormal(rng, st.head_gap_s) * FPS * 0.6)
    hp = {"pitch": 0.0, "yaw": 0.0, "roll": 0.0, "tx": 0.0, "ty": 0.0}
    while i < end_free - FPS:
        dur = int(rng.uniform(*st.head_move_s) * FPS)
        if rng.random() < st.tilt_p:
            tgt = {"roll": float(rng.choice([-1, 1]) * rng.uniform(1.3, 2.3)),
                   "yaw": float(rng.normal(0, st.yaw_sd * 0.5)), "pitch": float(rng.normal(0.3, st.pitch_sd * 0.5))}
        else:
            tgt = {"yaw": float(np.clip(rng.normal(0, st.yaw_sd), -2.2, 2.2)),
                   "pitch": float(np.clip(rng.normal(0, st.pitch_sd), -1.5, 1.5)),
                   "roll": float(np.clip(rng.normal(0, st.roll_sd), -1.8, 1.8))}
            if rng.random() < 0.3:  # small posture correction (head re-centres slightly)
                tgt["tx"] = float(rng.normal(0, 0.003))
                tgt["ty"] = float(rng.normal(0, 0.002))
            if rng.random() < 0.35:  # comfortable return towards the resting pose
                tgt = {k: v * 0.25 for k, v in tgt.items()}
        for k, v in tgt.items():
            _place(c[k], i, dur, hp[k], v)
            hp[k] = v
        i += dur + int(_lognormal(rng, st.head_gap_s) * FPS)

    # listening acknowledgement: a small, slow nod at random times (never per sentence or per mic event)
    if st.nod_gap_s:
        j = int(_lognormal(rng, st.nod_gap_s) * FPS)
        while j < end_free - 2 * FPS:
            depth, d1, d2 = rng.uniform(*st.nod_depth), int(0.35 * FPS), int(0.5 * FPS)
            base = c["pitch"][j]
            c["pitch"][j:j + d1] += depth * min_jerk(d1)
            c["pitch"][j + d1:j + d1 + d2] += depth * (1 - min_jerk(d2))
            j += d1 + d2 + int(_lognormal(rng, st.nod_gap_s) * FPS)
            del base

    # micro-sway: slow band-limited noise so the head is never mechanically frozen during holds
    for k, amp in (("yaw", 0.12), ("pitch", 0.09), ("roll", 0.08)):
        w = rng.normal(0, 1, n + 200)
        kern = np.hanning(int(1.6 * FPS))
        sway = np.convolve(w, kern / kern.sum(), mode="same")[100:100 + n]
        c[k] += amp * sway / (np.std(sway) + 1e-9)

    # breathing: the head rides slightly up and back on the inhale (the only visible part in a face-only render)
    b = _breath(n, rng, st)
    c["ty"] += -0.0016 * b
    c["pitch"] += -0.12 * b

    # gaze: eye contact by default; micro-shifts and brief glances that come back; fast saccades (3 frames)
    g = int(_lognormal(rng, st.gaze_gap_s) * FPS)
    gx = gy = 0.0
    while g < end_free - FPS:
        if rng.random() < st.glance_p:
            ax = float(rng.choice([-1, 1]) * rng.uniform(3.5, 6.5))
            ay = float(rng.uniform(-1.0, 2.5))
            hold = int(rng.uniform(0.35, 1.0) * FPS)
            _place(c["gaze_x"], g, 3, gx, ax)
            _place(c["gaze_y"], g, 3, gy, ay)
            _place(c["gaze_x"], g + 3 + hold, 4, ax, 0.0)
            _place(c["gaze_y"], g + 3 + hold, 4, ay, 0.0)
            gx = gy = 0.0
            g += 7 + hold
        else:
            nx, ny = float(rng.normal(0, 0.9)), float(rng.normal(0, 0.5))
            _place(c["gaze_x"], g, 3, gx, nx)
            _place(c["gaze_y"], g, 3, gy, ny)
            gx, gy = nx, ny
            g += 3
        g += int(_lognormal(rng, st.gaze_gap_s) * FPS)

    # smiles: soft, closed-lipped, slow onset and offset
    s = int(_lognormal(rng, st.smile_gap_s) * FPS * 0.5)
    while s < end_free - 3 * FPS:
        amp = st.smile_rest + rng.uniform(*st.smile_amp)
        on, hold, off = int(rng.uniform(0.8, 1.4) * FPS), int(rng.uniform(1.5, 4.0) * FPS), int(rng.uniform(1.2, 2.0) * FPS)
        _place(c["smile"], s, on, st.smile_rest, amp)
        _place(c["smile"], s + on + hold, off, amp, st.smile_rest)
        if st.brow_rest > 0:  # engaged listening: brows lift a touch with the smile
            brow_up = st.brow_rest + st.brow_smile_lift
            _place(c["brow"], s, on, st.brow_rest, brow_up)
            _place(c["brow"], s + on + hold, off, brow_up, st.brow_rest)
        s += on + hold + off + int(_lognormal(rng, st.smile_gap_s) * FPS)

    # blinks: gamma intervals, asymmetric lid motion (fast close, slower open), occasional double blink
    t = rng.uniform(0.3, 1.5)
    while True:
        t += max(st.blink_min_s, rng.gamma(4.0, st.blink_mean_s / 4.0))
        f = int(t * FPS)
        if f >= end_free:
            break
        for rep in range(2 if rng.random() < st.double_blink_p else 1):
            f0 = f + rep * int(0.32 * FPS)
            prof = np.concatenate([1 - min_jerk(3), [0.0], min_jerk(5)])  # ~120 ms close, 40 ms shut, 200 ms open
            e = min(n, f0 + len(prof))
            c["eye_open"][f0:e] = np.minimum(c["eye_open"][f0:e], prof[: e - f0])

    # settle back to the exact neutral anchor at the end (so segments chain and speech can start)
    m = min(n, max(2, int(settle_s * FPS)))
    w = min_jerk(m)
    entry = min(n, FPS // 2)
    rise = min_jerk(entry)
    for k in CHANNELS:
        tgt = 1.0 if k == "eye_open" else 0.0
        c[k][:entry] = tgt + (c[k][:entry] - tgt) * rise
        tail = c[k][n - m:].copy()
        c[k][n - m:] = tail + (tgt - tail) * w
    c["eye_open"][:] = np.clip(c["eye_open"], 0.0, 1.0)
    return T


def stats(T: Tracks) -> dict:
    """Numbers for the acceptance notes: amplitudes, event counts, autocorrelation (no loop structure)."""
    c = T.ch
    blinks = int(np.sum((c["eye_open"][1:] < 0.5) & (c["eye_open"][:-1] >= 0.5)))
    yaw = c["yaw"] - c["yaw"].mean()
    ac = [float(np.corrcoef(yaw[:-L], yaw[L:])[0, 1]) for L in (FPS * 5, FPS * 10, FPS * 20) if len(yaw) > L + 10]
    return {"seconds": T.n / FPS, "blinks_per_min": round(blinks / (T.n / FPS / 60), 1),
            "yaw_range": round(float(np.ptp(c["yaw"])), 2), "pitch_range": round(float(np.ptp(c["pitch"])), 2),
            "roll_range": round(float(np.ptp(c["roll"])), 2), "gaze_x_abs_p95": round(float(np.percentile(np.abs(c["gaze_x"]), 95)), 2),
            "eye_contact_share": round(float(np.mean(np.abs(c["gaze_x"]) < 2.0)), 2),
            "smile_max": round(float(c["smile"].max()), 2), "yaw_autocorr_5_10_20s": [round(a, 2) for a in ac],
            "neutral_share": round(float(T.neutral_frames().mean()), 2)}


if __name__ == "__main__":
    import json
    for state, secs in (("idle", 60), ("listening", 30), ("thinking", 3)):
        for seed in (1, 2):
            print(state, seed, json.dumps(stats(generate(state, secs, seed))))
