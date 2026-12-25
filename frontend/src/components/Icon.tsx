/** Inline stroke icons (24px grid). Decorative by default: label the parent control. */
const PATHS = {
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z M5 11a7 7 0 0 0 14 0 M12 18v3",
  micOff: "M3 3l18 18 M9 9v3a3 3 0 0 0 5.1 2.1 M15 9.3V6a3 3 0 0 0-5.7-1.3 M5 11a7 7 0 0 0 11.2 5.6 M19 11a7 7 0 0 1-.6 2.8 M12 18v3",
  camera: "M3 7.5A1.5 1.5 0 0 1 4.5 6h10A1.5 1.5 0 0 1 16 7.5v9a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 3 16.5Z M16 10.5l5-3v9l-5-3",
  cameraOff: "M3 3l18 18 M10.5 6h4A1.5 1.5 0 0 1 16 7.5v4 M16 10.5l5-3v9 M14.5 18h-10A1.5 1.5 0 0 1 3 16.5v-9A1.5 1.5 0 0 1 4.2 6",
  captions: "M3 6.5A1.5 1.5 0 0 1 4.5 5h15A1.5 1.5 0 0 1 21 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5Z M10 10.5a2 2 0 1 0 0 3 M17 10.5a2 2 0 1 0 0 3",
  layout: "M3 5h18v14H3z M15 5v14 M15 12h6",
  fullscreen: "M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5",
  fullscreenExit: "M9 4v5H4 M20 9h-5V4 M15 20v-5h5 M4 15h5v5",
  phoneEnd: "M3.6 14.4c4.7-4.7 12.1-4.7 16.8 0l-1.9 2.6a1 1 0 0 1-1.3.3l-2.6-1.3a1 1 0 0 1-.5-1v-1.7a10 10 0 0 0-4.2 0V15a1 1 0 0 1-.5 1l-2.6 1.3a1 1 0 0 1-1.3-.3Z",
  check: "M5 12.5l4.5 4.5L19 7.5",
  alert: "M12 9v4 M12 17h.01 M10.3 4.2 2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0Z",
  arrowLeft: "M15 5l-7 7 7 7",
  signal: "M5 18v-2 M9 18v-5 M13 18V9 M17 18V5",
  sparkle: "M12 3l1.8 4.9L19 9.7l-5.2 1.8L12 16.5l-1.8-5L5 9.7l5.2-1.8Z M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 22 }: { name: IconName; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.9}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
