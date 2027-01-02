import type { HmCall } from "./interaction.ts";

/**
 * A small sound of listening ("hm"), ready before it is needed. The server says in which gap it fits; the page still looks itself, for it hears the caller earlier: if he goes on, it is not
 * begun, and if it has begun it ends at once.
 */
const FADE_S = 0.008, GONE_S = 0.03;

export interface Player {
  /** Plays it now. -> how it is ended softly. */
  play(sound: string): { end(): void; until: number } | null;
}

export class Hm {
  private readonly player: Player;
  private call: HmCall | null = null;
  private running: { end(): void; until: number } | null = null;
  constructor(player: Player) {
    this.player = player;
  }
  take(call: HmCall | null, line: number): void {
    if (call && call.line >= line) this.call = call;
  }
  /** With each piece of the microphone. `quiet`: nobody speaks, he neither. -> true: one begins now. */
  tick(spoken: number, quiet: boolean, line: number, now: number): boolean {
    if (this.running && now >= this.running.until) this.running = null;
    const c = this.call;
    if (!c || spoken < c.at) return false;
    this.call = null;
    if (c.line !== line || spoken >= c.until || !quiet || this.running) return false;
    this.running = this.player.play(c.sound);
    return !!this.running;
  }
  /** Somebody speaks, mute, an answer begins, the end. */
  stop(): void {
    this.call = null;
    this.running?.end();
    this.running = null;
  }
  get sounds(): boolean {
    return this.running !== null;
  }
}

/** The sounds of this call: fetched once, kept decoded. One that is missing is silence. */
export function hmPlayer(ctx: AudioContext, list: [name: string, url: string][], heard: (at: number, pcm: Float32Array, rate: number) => void, cut: (at: number) => void): Player {
  const ready = new Map<string, AudioBuffer>();
  for (const [name, url] of list) void fetch(url, { credentials: "same-origin" }).then(async (r) => r.ok && ready.set(name, await ctx.decodeAudioData(await r.arrayBuffer()))).catch(() => undefined);
  return {
    play(sound) {
      const buffer = ready.get(sound);
      if (!buffer || ctx.state !== "running" || buffer.duration > 1.5) return null;
      const node = ctx.createBufferSource(), gain = ctx.createGain(), at = ctx.currentTime + 0.005;
      node.buffer = buffer;
      node.connect(gain).connect(ctx.destination);
      node.start(at);
      node.onended = () => gain.disconnect();
      heard(at, buffer.getChannelData(0), buffer.sampleRate);
      return {
        until: at + buffer.duration,
        end() {
          const now = ctx.currentTime;
          gain.gain.setTargetAtTime(0, now, FADE_S);
          node.stop(now + GONE_S);
          cut(now + GONE_S);
        },
      };
    },
  };
}
