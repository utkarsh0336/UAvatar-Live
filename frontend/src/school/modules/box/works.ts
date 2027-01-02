import type { Mode } from "./watch.ts";

/** What works in which mode (docs/school/papers/MODES.md). The last one: no internet, and a classroom box in the room. */
export const WORKS: { what: string; in: Record<Mode | "box", ["good" | "warning" | "bad" | "info", string]> }[] = [
  { what: "begin", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["bad", "needs_line"], box: ["good", "works"] } },
  { what: "lesson", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["info", "goes_on"], box: ["good", "works"] } },
  { what: "voice", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["info", "goes_on"], box: ["good", "works"] } },
  { what: "answers", in: { online: ["good", "at_once"], weak: ["good", "kept"], offline: ["good", "kept"], box: ["good", "at_once"] } },
  { what: "ai", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["info", "kept"], box: ["info", "prepared_only"] } },
  { what: "aloud", in: { online: ["info", "if_ear"], weak: ["info", "if_ear"], offline: ["info", "typed"], box: ["info", "if_ear"] } },
  { what: "teacher", in: { online: ["info", "prepared"], weak: ["warning", "slower"], offline: ["bad", "needs_line"], box: ["bad", "needs_line"] } },
  { what: "log", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["warning", "afterwards"], box: ["warning", "afterwards"] } },
];
