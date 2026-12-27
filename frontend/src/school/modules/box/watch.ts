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

/** How long to rest after a sending that broke: two seconds, then longer and longer, at most a minute; a little different on each device, so that a whole class
 * does not come at the same moment. A sending that works, or a line that comes back, begins again. */
export class Pause {
  n = 0;
  until = 0;
  failed(now: number, chance = Math.random()) {
    this.n++;
    this.until = now + Math.min(60_000, 1000 * 2 ** this.n) * (0.8 + 0.4 * chance);
  }
  good() {
    this.n = this.until = 0;
  }
}

/** A practised cut or slow line, as it stands in the browser for all pages of one person. It ends by itself: a forgotten one would look like an outage. */
export const PRACTISED = 15 * 60_000;
export type Practice = "" | "cut" | "slow";
export function practised(text: string | null, now: number): { what: Practice; until: number } {
  try {
    const { what, until } = JSON.parse(text ?? "{}");
    if ((what === "cut" || what === "slow") && until > now && until <= now + PRACTISED) return { what, until };
  } catch {
    // written by something else
  }
  return { what: "", until: 0 };
}

/** The sign of a page follows the probes; when the line comes back after a cut, what was lost in the cut no longer counts. */
export function add(probes: Probe[], probe: Probe, shown: Mode) {
  if (probe.ok && shown === "offline") probes.length = 0;
  probes.push(probe);
  if (probes.length > 20) probes.shift();
}
