import { useId } from "react";

/** For the avatar that does not exist yet: the visitor's own. */
export function OwnArt() {
  const id = useId();
  return (
    <svg className="hm-art" viewBox="0 0 640 480" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id={`${id}a`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ddd6fe" />
          <stop offset="1" stopColor="#8b5cf6" />
        </linearGradient>
        <linearGradient id={`${id}b`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6d28d9" />
          <stop offset="1" stopColor="#2e1065" />
        </linearGradient>
      </defs>
      <rect width="640" height="480" fill={`url(#${id}a)`} />
      <circle cx="320" cy="190" r="150" fill="#fff" fillOpacity="0.28" />
      <g fill={`url(#${id}b)`}>
        <circle cx="320" cy="178" r="62" />
        <path d="M188 420c6-96 56-146 132-146s126 50 132 146v80H188Z" />
      </g>
      <g fill="none" stroke="#fff" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M196 116V92a18 18 0 0 1 18-18h26" />
        <path d="M400 74h26a18 18 0 0 1 18 18v24" />
        <path d="M444 250v24a18 18 0 0 1-18 18h-14" />
        <path d="M196 250v24a18 18 0 0 0 18 18h14" />
      </g>
      <circle cx="426" cy="116" r="27" fill="#fff" />
      <path d="M426 104v24M414 116h24" stroke="#6d28d9" strokeWidth="6" strokeLinecap="round" />
    </svg>
  );
}

/** Two rows of sound: the visitor's words, and her answer a moment later. Decoration for the measured number beside it. */
export function WaveArt() {
  const bars = (seed: number) => Array.from({ length: 26 }, (_, i) => 5 + Math.round(17 * Math.abs(Math.sin(i * 1.7 + seed) * Math.cos(i * 0.6 + seed * 2))));
  return (
    <svg className="hm-waves" viewBox="0 0 360 128" aria-hidden="true" focusable="false">
      <g fontSize="12" fill="#4b5563">
        <text x="0" y="32">You</text>
        <text x="0" y="88">Sofia</text>
      </g>
      <g strokeWidth="4" strokeLinecap="round">
        {bars(1.3).map((h, i) => (
          <path key={i} d={`M${52 + i * 5.6} ${28 - h}v${2 * h}`} stroke="#d1d5db" />
        ))}
        {bars(2.1).map((h, i) => (
          <path key={i} d={`M${212 + i * 5.6} ${84 - h}v${2 * h}`} stroke={i % 3 ? "#7c3aed" : "#a78bfa"} />
        ))}
      </g>
      <g stroke="#c4b5fd" strokeWidth="1.5" strokeDasharray="3 4">
        <path d="M198 6v104M206.5 60v50" />
      </g>
      <path d="M198 116v8M198 120h8.5M206.5 116v8" stroke="#6d28d9" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
