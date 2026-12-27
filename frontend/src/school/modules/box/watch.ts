/**
 * How the line is, from the last probes of /box/ping: there and back, losses, speed (PDF A5). Pure, so that node --test can try it.
 * The limits are a first guess and count only until they are measured in a real school (docs/BENCHMARK_PLAN.md).
 */
export type Mode = "online" | "weak" | "offline";
export const MODES: Mode[] = ["online", "weak", "offline"];

export interface Probe {
  ok: boolean;
  /** there and back, in milliseconds */
  ms: number;
  /** speed of a probe with a filling, in kilobits a second */
  kbps?: number;
}

export const LIMITS = {
  /** this many probes in a row lost: offline */
  gone: 2,
  /** of the last ten, this share lost: weak */
  lost: 0.3,
  /** the middle of the last five there-and-backs from this many ms on: weak */
  slow: 700,
  /** below this speed: weak */
  kbps: 300,
  /** a new mode is shown only when it has held this long, so that the sign does not jump */
  hold: 3000,
};

export function judge(probes: Probe[], onLine = true): Mode {
  if (!onLine) return "offline";
  const last = probes.slice(-LIMITS.gone);
  if (last.length >= LIMITS.gone && last.every((p) => !p.ok)) return "offline";
  const recent = probes.slice(-10);
  if (!recent.length) return "online";
  const lost = recent.filter((p) => !p.ok).length / recent.length;
  const times = recent.filter((p) => p.ok).slice(-5).map((p) => p.ms).sort((a, b) => a - b);
  const middle = times.length ? times[Math.floor(times.length / 2)] : 0;
  const speed = [...recent].reverse().find((p) => p.ok && p.kbps !== undefined)?.kbps;
  return lost >= LIMITS.lost || middle >= LIMITS.slow || (speed !== undefined && speed < LIMITS.kbps) ? "weak" : "online";
}

/** The mode that is shown. It follows `judge` only when the new mode has held for `hold` ms. */
export class Hold {
  shown: Mode;
  next: Mode;
  since = 0;
  constructor(first: Mode = "online") {
    this.shown = first;
    this.next = first;
  }
  /** true when the shown mode changed now */
  see(raw: Mode, now: number, hold = LIMITS.hold): boolean {
    if (raw === this.shown) {
      this.next = raw;
      return false;
    }
    if (raw !== this.next) {
      this.next = raw;
      this.since = now;
    }
    if (now - this.since < hold) return false;
    this.shown = raw;
    return true;
  }
}

/** The middle there-and-back, the share lost and the last speed, for the page. */
export function measure(probes: Probe[]): { ms?: number; loss: number; kbps?: number } {
  const recent = probes.slice(-10), times = recent.filter((p) => p.ok).map((p) => p.ms).sort((a, b) => a - b);
  return {
    ms: times.length ? Math.round(times[Math.floor(times.length / 2)]) : undefined,
    loss: recent.length ? recent.filter((p) => !p.ok).length / recent.length : 0,
    kbps: [...recent].reverse().find((p) => p.ok && p.kbps !== undefined)?.kbps,
  };
}
