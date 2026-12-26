/**
 * The microphone while the button "Ask" is held: 16 bit, 16 kHz, in pieces of 20 ms. It is opened with the press and closed with the release, so nothing is
 * heard outside a question, and nothing is stored. The filter is copied from src/session/voiceSession.ts.
 */
const WORKLET = `
class Capture extends AudioWorkletProcessor {
  constructor() {
    super(); this.ratio = sampleRate / 16000; this.pos = 0; this.out = new Int16Array(320); this.n = 0; this.prev = 0;
    // 63-tap Blackman-windowed sinc low-pass at 7.2 kHz before decimation, so 8-24 kHz content
    // (sibilants, hiss) does not alias into the speech band.
    const N = 63, fc = 7200 / sampleRate; this.N = N; this.h = new Float32Array(N); let sum = 0;
    for (let k = 0; k < N; k++) {
      const t = k - (N - 1) / 2;
      const sinc = t === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * t) / (Math.PI * t);
      const w = 0.42 - 0.5 * Math.cos(2 * Math.PI * k / (N - 1)) + 0.08 * Math.cos(4 * Math.PI * k / (N - 1));
      this.h[k] = sinc * w; sum += this.h[k];
    }
    for (let k = 0; k < N; k++) this.h[k] /= sum;
    this.z = new Float32Array(2 * N); this.zi = 0; this.buf = new Float32Array(128);
  }
  process(inputs) {
    const raw = inputs[0] && inputs[0][0];
    if (!raw) return true;
    if (this.buf.length !== raw.length) this.buf = new Float32Array(raw.length);
    const N = this.N, h = this.h, z = this.z, ch = this.buf;
    for (let j = 0; j < raw.length; j++) {
      z[this.zi] = z[this.zi + N] = raw[j];
      this.zi = (this.zi + 1) % N;
      let acc = 0;
      for (let k = 0; k < N; k++) acc += h[k] * z[this.zi + k];
      ch[j] = acc;
    }
    // Linear-interpolation resampler to 16 kHz, emitted in 20 ms frames.
    while (this.pos < ch.length) {
      const i = Math.floor(this.pos), f = this.pos - i;
      const a = i === 0 ? this.prev : ch[i - 1], b = ch[i];
      const s = a + (b - a) * f;
      this.out[this.n++] = Math.max(-32768, Math.min(32767, Math.round(s * 32767)));
      if (this.n === 320) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = new Int16Array(320); this.n = 0; }
      this.pos += this.ratio;
    }
    this.pos -= ch.length;
    this.prev = ch[ch.length - 1];
    return true;
  }
}
registerProcessor("trainer-microphone", Capture);
`;

export class Microphone {
  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private gone = false;

  /** Opens it; the browser may ask for permission. False: closed again in the meantime. */
  async open(piece: (sound: ArrayBuffer) => void): Promise<boolean> {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    this.stream = stream;
    if (this.gone) return this.stop(), false;
    const ctx = (this.ctx = new AudioContext()), url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
    try {
      await ctx.audioWorklet.addModule(url);
    } finally {
      URL.revokeObjectURL(url);
    }
    if (this.gone) return this.stop(), false;
    const node = new AudioWorkletNode(ctx, "trainer-microphone", { numberOfInputs: 1, numberOfOutputs: 0 });
    node.port.onmessage = (e) => !this.gone && piece(e.data as ArrayBuffer);
    ctx.createMediaStreamSource(stream).connect(node);
    return true;
  }

  /** Closes it, a moment later when it was heard: the last word is still on its way. */
  async close(after = 0) {
    if (after) await new Promise((r) => setTimeout(r, after));
    this.gone = true;
    this.stop();
  }

  private stop() {
    this.stream?.getTracks().forEach((t) => t.stop());
    if (this.ctx && this.ctx.state !== "closed") void this.ctx.close();
  }
}
