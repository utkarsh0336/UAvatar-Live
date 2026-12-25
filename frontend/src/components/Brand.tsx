import type { AvatarProfile } from "../avatars";
import { useId, useState } from "react";

/** Original UAvatar-Live wordmark: a rounded "face + signal" mark and the exact brand name. */
export function Brand({ tone = "light" }: { tone?: "light" | "dark" }) {
  const mark = `uav-mark${useId().replace(/\W/g, "")}`; // a page can show the mark more than once
  return (
    <span className={`uav-brand uav-brand--${tone}`}>
      <svg className="uav-brand__mark" width="34" height="34" viewBox="0 0 34 34" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={mark} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={tone === "light" ? "#ffffff" : "#7c3aed"} />
            <stop offset="1" stopColor={tone === "light" ? "#c4b5fd" : "#4c1d95"} />
          </linearGradient>
        </defs>
        <rect x="1" y="1" width="32" height="32" rx="10" fill={`url(#${mark})`} opacity={tone === "light" ? 0.95 : 1} />
        <circle cx="15" cy="14" r="5" fill={tone === "light" ? "#5b21b6" : "#ffffff"} />
        <path d="M7.5 26c1.4-4.2 4.3-6.2 7.5-6.2s6.1 2 7.5 6.2" fill={tone === "light" ? "#5b21b6" : "#ffffff"} />
        <path d="M24 9.5c1.3 1.2 2 2.8 2 4.5s-.7 3.3-2 4.5" stroke={tone === "light" ? "#5b21b6" : "#ffffff"} strokeWidth="2" fill="none" strokeLinecap="round" />
      </svg>
      <span className="uav-brand__name">UAvatar-Live</span>
    </span>
  );
}

/** Portrait with a graceful fallback when the private portrait has not been linked locally. */
export function Portrait({
  avatar,
  className = "",
  alt,
  eager = false,
  position,
}: {
  avatar: AvatarProfile;
  className?: string;
  alt?: string;
  eager?: boolean;
  position?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [pilotUnavailable, setPilotUnavailable] = useState(false);
  const usePrivatePilot = import.meta.env.DEV && avatar.id === "nancy" && !pilotUnavailable;
  if (failed) {
    return (
      <div className={`uav-portrait uav-portrait--missing ${className}`} role="img" aria-label={`${avatar.name} (portrait not available)`}>
        <span className="uav-portrait__initial" aria-hidden="true">
          {avatar.name.charAt(0)}
        </span>
        <span className="uav-portrait__hint">Portrait not linked. Run npm run link-media.</span>
      </div>
    );
  }
  return (
    <img
      className={`uav-portrait ${className}`}
      src={usePrivatePilot ? "/api/local-pilot/portrait.png" : avatar.portraitUrl}
      alt={alt ?? `Portrait of ${avatar.name}`}
      style={{ objectPosition: position ?? avatar.portraitPosition }}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      onError={() => usePrivatePilot ? setPilotUnavailable(true) : setFailed(true)}
    />
  );
}
