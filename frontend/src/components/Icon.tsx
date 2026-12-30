/** Inline stroke icons (24px grid). Decorative by default: label the parent control. */
const PATHS = {
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z M5 11a7 7 0 0 0 14 0 M12 18v3",
  micOff: "M3 3l18 18 M9 9v3a3 3 0 0 0 5.1 2.1 M15 9.3V6a3 3 0 0 0-5.7-1.3 M5 11a7 7 0 0 0 11.2 5.6 M19 11a7 7 0 0 1-.6 2.8 M12 18v3",
  camera: "M3 7.5A1.5 1.5 0 0 1 4.5 6h10A1.5 1.5 0 0 1 16 7.5v9a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 3 16.5Z M16 10.5l5-3v9l-5-3",
  cameraOff: "M3 3l18 18 M10.5 6h4A1.5 1.5 0 0 1 16 7.5v4 M16 10.5l5-3v9 M14.5 18h-10A1.5 1.5 0 0 1 3 16.5v-9A1.5 1.5 0 0 1 4.2 6",
  captions: "M3 6.5A1.5 1.5 0 0 1 4.5 5h15A1.5 1.5 0 0 1 21 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5Z M10 10.5a2 2 0 1 0 0 3 M17 10.5a2 2 0 1 0 0 3",
  room: "M4 9.5v5h3.5l4.5 4v-13l-4.5 4Z M15.5 9.5a3.6 3.6 0 0 1 0 5 M18 7a7.2 7.2 0 0 1 0 10",
  layout: "M3 5h18v14H3z M15 5v14 M15 12h6",
  fullscreen: "M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5",
  fullscreenExit: "M9 4v5H4 M20 9h-5V4 M15 20v-5h5 M4 15h5v5",
  phoneEnd: "M3.6 14.4c4.7-4.7 12.1-4.7 16.8 0l-1.9 2.6a1 1 0 0 1-1.3.3l-2.6-1.3a1 1 0 0 1-.5-1v-1.7a10 10 0 0 0-4.2 0V15a1 1 0 0 1-.5 1l-2.6 1.3a1 1 0 0 1-1.3-.3Z",
  check: "M5 12.5l4.5 4.5L19 7.5",
  alert: "M12 9v4 M12 17h.01 M10.3 4.2 2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0Z",
  arrowLeft: "M15 5l-7 7 7 7",
  signal: "M5 18v-2 M9 18v-5 M13 18V9 M17 18V5",
  sparkle: "M12 3l1.8 4.9L19 9.7l-5.2 1.8L12 16.5l-1.8-5L5 9.7l5.2-1.8Z M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z",
  arrowRight: "M5 12h14 M13 6l6 6-6 6",
  chevronDown: "M6 9l6 6 6-6",
  close: "M6 6l12 12 M18 6 6 18",
  menu: "M4 7h16 M4 12h16 M4 17h16",
  expand: "M14 4h6v6 M20 4l-7 7 M10 20H4v-6 M4 20l7-7",
  shrink: "M20 4l-6 6 M14 5v5h5 M4 20l6-6 M10 19v-5H5",
  keyboard: "M3 7.5A1.5 1.5 0 0 1 4.5 6h15A1.5 1.5 0 0 1 21 7.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 16.5Z M7 10h.01 M10.5 10h.01 M14 10h.01 M17.5 10h.01 M8 14h8",
  phone: "M6.6 3.5h2.6l1.5 4-2 1.5a12 12 0 0 0 6.3 6.3l1.5-2 4 1.5v2.6a2 2 0 0 1-2.2 2A16.5 16.5 0 0 1 4.6 5.7a2 2 0 0 1 2-2.2Z",
  play: "M8 5.5v13l10.5-6.5Z",
  voice: "M4 10v4 M8 6.5v11 M12 3.5v17 M16 7.5v9 M20 10.5v3",
  hand: "M8 12.5V6.5a1.5 1.5 0 0 1 3 0V11 M11 11V4.8a1.5 1.5 0 0 1 3 0V11 M14 11V6.5a1.5 1.5 0 0 1 3 0V14a6.5 6.5 0 0 1-6.5 6.5c-2.6 0-4-1.2-5.3-3.4L3.4 13.8a1.5 1.5 0 0 1 2.6-1.5L8 15",
  compass: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z M15.5 8.5l-2 5-5 2 2-5Z",
  shield: "M12 3l7.5 2.8v5.4c0 4.6-3 8-7.5 9.8-4.5-1.8-7.5-5.2-7.5-9.8V5.8Z M8.8 12l2.3 2.3 4.2-4.4",
  browser: "M3 6.5A1.5 1.5 0 0 1 4.5 5h15A1.5 1.5 0 0 1 21 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5Z M3 9.5h18 M6.2 7.2h.01 M8.8 7.2h.01",
  smile: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z M8.5 14a4.3 4.3 0 0 0 7 0 M9 9.5h.01 M15 9.5h.01",
  code: "M8.5 7.5 4 12l4.5 4.5 M15.5 7.5 20 12l-4.5 4.5",
  chat: "M4 5.5h16V16H9.5l-4 3.5V16H4Z",
  user: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z M4.5 20c1-3.9 4-5.8 7.5-5.8s6.5 1.9 7.5 5.8",
  upload: "M12 16V5 M7.5 9.5 12 5l4.5 4.5 M4.5 16v2A1.5 1.5 0 0 0 6 19.5h12a1.5 1.5 0 0 0 1.5-1.5v-2",
  pause: "M8.5 5.5v13 M15.5 5.5v13",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z M12 11v5 M12 8h.01",
  again: "M19.5 12a7.5 7.5 0 1 1-2.2-5.3 M19.5 4v4.5H15",
  plus: "M12 5v14 M5 12h14",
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
