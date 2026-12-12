import { useEffect, useRef, useState } from "react";

interface Props {
  stream: MediaStream | null;
  /** Called once when sound above the speech threshold is first detected. */
  onHeard?: () => void;
  variant?: "light" | "dark";
  label?: string;
}

type AudioContextCtor = typeof AudioContext;

function getAudioContextCtor(): AudioContextCtor | null {
  const w = window as unknown as { AudioContext?: AudioContextCtor; webkitAudioContext?: AudioContextCtor };
  return w.AudioContext ?? w.webkitAudioContext ?? null;
}

export function levelMeterSupported(): boolean {
  return getAudioContextCtor() !== null;
}

/**
 * Live input level from a MediaStream via an AnalyserNode. Updates the DOM directly
 * each animation frame (no React re-render per frame) and exposes role="meter".
 */
export function LevelMeter({ stream, onHeard, variant = "light", label = "Microphone input level" }: Props) {
  const barRef = useRef<HTMLDivElement>(null);
  const meterRef = useRef<HTMLDivElement>(null);
  const heardRef = useRef(false);
  const onHeardRef = useRef(onHeard);
  onHeardRef.current = onHeard;
  const [unsupported] = useState(() => !levelMeterSupported());

  useEffect(() => {
    if (!stream || unsupported || stream.getAudioTracks().length === 0) return;
    const Ctor = getAudioContextCtor()!;
    const ctx = new Ctor();
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const data = new Float32Array(analyser.fftSize);
    let raf = 0;
    let smoothed = 0;
    let lastAria = 0;
    void ctx.resume().catch(() => undefined);

    const tick = (now: number) => {
      analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      const rms = Math.sqrt(sum / data.length);
      const db = 20 * Math.log10(Math.max(rms, 1e-8));
      const level = Math.min(1, Math.max(0, (db + 60) / 50)); // -60 dBFS..-10 dBFS -> 0..1
      smoothed = level > smoothed ? level : smoothed * 0.85 + level * 0.15;
      if (barRef.current) barRef.current.style.transform = `scaleX(${smoothed.toFixed(3)})`;
      if (meterRef.current && now - lastAria > 250) {
        lastAria = now;
        meterRef.current.setAttribute("aria-valuenow", String(Math.round(smoothed * 100)));
        meterRef.current.dataset.level = smoothed.toFixed(2);
      }
      if (!heardRef.current && level > 0.3) {
        heardRef.current = true;
        onHeardRef.current?.();
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      source.disconnect();
      void ctx.close().catch(() => undefined);
    };
  }, [stream, unsupported]);

  if (unsupported) {
    return <p className="uav-note">This browser can't show an input level, but your microphone can still be used.</p>;
  }
  return (
    <div
      ref={meterRef}
      className={`uav-meter uav-meter--${variant}`}
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={0}
      data-level="0"
    >
      <div ref={barRef} className="uav-meter__bar" />
    </div>
  );
}
