import type { SessionEvent, TurnMetrics } from "../session/types";

/**
 * For the test calls only: with ?measure in the address the page after a call shows its times, ready for the sheet of the testers.
 * Numbers alone: no word, no sound; they stay in this tab, and nothing is sent.
 */
export const measuring = (search = location.search) => new URLSearchParams(search).has("measure");

/** The kind of machine and the browser, no more. */
export function device(ua: string): string {
  const what = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows" : /Mac OS/.test(ua) ? "Mac" : "other";
  const browser = /Edg/.test(ua) ? "Edge" : /SamsungBrowser/.test(ua) ? "Samsung" : /Firefox|FxiOS/.test(ua) ? "Firefox" : /Chrome|CriOS/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "other";
  return `${what} ${browser}`;
}

/** What the server adds to the times of a turn (finish_metrics in conversation.py) and the type does not name. */
type Told = TurnMetrics & { playback_gap_ms?: number; playback_gap_count?: number; live_avatar?: { client?: { late_draws?: number } | null } };

const s1 = (ms: number | null | undefined) => (ms == null ? "-" : (ms / 1000).toFixed(1));

export class Measure {
  private readonly avatar: string;
  private readonly machine: string;
  private readonly at: string;
  private readonly now: () => number;
  private readonly asked: number;
  private picture: number | null = null;
  private voice: number | null = null;
  private clock: number | null = null;
  private bye: number | null = null;
  private end: number | null = null;
  private reason = "";
  private lost = false;
  private answers: number[] = [];
  private quiet: number[] = [];
  private gaps = 0;
  private gapMs = 0;
  private late = 0;
  private fps: number[] = [];

  /** Made at the moment in which the visitor starts the call. */
  constructor(avatar: string, machine: string, at: string, now = () => performance.now()) {
    this.avatar = avatar;
    this.machine = machine;
    this.at = at;
    this.now = now;
    this.asked = now();
  }

  on(e: SessionEvent): void {
    if (e.type === "live-status") {
      if (e.state === "ready") this.picture ??= this.now();
      if (e.state === "voice" && e.code === "lost") this.lost = true;
    } else if (e.type === "state") {
      if (e.state === "speaking") this.voice ??= this.now();
      if ((e.state === "ended" || e.state === "failed") && this.end === null) {
        this.end = this.now();
        this.reason = e.reason ?? "";
      }
    } else if (e.type === "clock") this.clock ??= this.now();
    else if (e.type === "goodbye") this.bye ??= this.now();
    else if (e.type === "metrics") this.turn(e.metrics);
  }

  private turn(m: Told): void {
    if (m.eos_to_first_audible_ms != null) this.answers.push(m.eos_to_first_audible_ms);
    if (m.barge_onset_to_playback_stop_ms != null) this.quiet.push(m.barge_onset_to_playback_stop_ms);
    this.gaps += m.playback_gap_count ?? 0;
    this.gapMs += m.playback_gap_ms ?? 0;
    const seen = m.live_avatar?.client;
    this.late += seen?.late_draws ?? 0;
    if (seen?.fps_delivered != null) this.fps.push(seen.fps_delivered);
  }

  /** In the order of the columns of the sheet. */
  rows(): [string, string][] {
    const since = (t: number | null, from: number | null) => (t === null || from === null ? "-" : s1(t - from));
    const answers = [...this.answers].sort((a, b) => a - b);
    return [
      ["Time", this.at],
      ["Avatar", this.avatar],
      ["Device", this.machine],
      ["Kind", this.lost ? "video, then voice" : this.picture !== null ? "video" : "voice"],
      ["First picture after (s)", since(this.picture, this.asked)],
      ["First word after (s)", since(this.voice, this.asked)],
      ["First answer after (s)", s1(this.answers[0])],
      ["Answers, the middle one (s)", s1(answers[Math.floor((answers.length - 1) / 2)])],
      ["Answers, the slowest (s)", s1(answers.at(-1))],
      ["Answers", String(answers.length)],
      ["Quiet after an interruption, the slowest (s)", s1(this.quiet.length ? Math.max(...this.quiet) : null)],
      ["Gaps in the sound", String(this.gaps)],
      ["Gaps in the sound (s)", s1(this.gapMs)],
      ["Pictures a second, the fewest", this.fps.length ? Math.min(...this.fps).toFixed(1) : "-"],
      ["Late pictures", this.fps.length ? String(this.late) : "-"],
      ["Goodbye after (s)", since(this.bye, this.clock)],
      ["End after (s)", since(this.end, this.clock)],
      ["Why it ended", this.reason || "-"],
    ];
  }
}

/** One line for each call of this tab, the way a spreadsheet takes it. */
export const asLines = (calls: Measure[]) => calls.map((c) => c.rows().map(([, v]) => v).join("\t")).join("\n");
