/**
 * The small words of the call page in the language of the talk, and a line in it. Only with the part "languages" of the offer: a caption without `lang` is shown as it always was.
 * Hindi stands in Latin letters here, as the avatar writes it. No word guesses whether the caller or the avatar is a man or a woman.
 * Written by the AI; nobody who speaks Hindi, Hebrew or Spanish from home has read them yet.
 */
import type { CallState, Tongue } from "../session/types";

interface Words {
  state: Record<CallState, string>;
  goodbye: string;
  you: string;
  onlyYou: string;
  /** The answer has no voice. */
  written: string;
  left: [before: string, after: string];
  mute: string;
  unmute: string;
  cameraOn: string;
  cameraOff: string;
  end: string;
  room: string;
  captions: string;
}

const states = (joins: string, listening: string, thinking: string, speaking: string, ended: string, failed: string): Record<CallState, string> => ({ idle: joins, connecting: joins, reconnecting: joins, listening, thinking, speaking, ended, failed });

export const WORDS: Record<Tongue, Words> = {
  en: {
    state: states("Connecting…", "Listening", "Thinking…", "Speaking", "Call ended", "Call ended"),
    goodbye: "Goodbye", you: "You", onlyYou: "Only you see this", written: "In writing only", left: ["", " left"],
    mute: "Mute", unmute: "Unmute", cameraOn: "Turn camera on", cameraOff: "Turn camera off", end: "End", room: "Room sound", captions: "Captions",
  },
  hi: {
    state: states("Call jud rahi hai…", "Aap boliye", "Ek pal…", "Jawab", "Call khatam", "Call khatam"),
    goodbye: "Namaste", you: "Aap", onlyYou: "Sirf aapko dikhta hai", written: "Sirf likhkar", left: ["", " baaki"],
    mute: "Mic band karein", unmute: "Mic chalu karein", cameraOn: "Camera chalu karein", cameraOff: "Camera band karein", end: "Call khatam karein", room: "Kamre ki awaaz", captions: "Subtitles",
  },
  he: {
    state: states("מתחברים…", "בהקשבה", "רק רגע…", "תשובה", "השיחה הסתיימה", "השיחה הסתיימה"),
    goodbye: "להתראות", you: "אני", onlyYou: "מוצג רק לך", written: "בכתב בלבד", left: ["נותרו ", ""],
    mute: "השתקת המיקרופון", unmute: "הפעלת המיקרופון", cameraOn: "הפעלת המצלמה", cameraOff: "כיבוי המצלמה", end: "סיום השיחה", room: "צלילי החדר", captions: "כתוביות",
  },
  es: {
    state: states("Conectando…", "Escuchando", "Pensando…", "Hablando", "Llamada terminada", "Llamada terminada"),
    goodbye: "Hasta luego", you: "Usted", onlyYou: "Solo usted ve esto", written: "Solo por escrito", left: ["Quedan ", ""],
    mute: "Silenciar", unmute: "Activar el micrófono", cameraOn: "Encender la cámara", cameraOff: "Apagar la cámara", end: "Terminar", room: "Sonido de la sala", captions: "Subtítulos",
  },
};

const HEBREW = /[\u05d0-\u05ea]/, DEVANAGARI = /[\u0900-\u097f]/;
/** For the element: the direction comes from the language and the letters, not from the first letter, which may be that of a product name. */
export function looks(lang: Tongue | undefined, text: string): { lang?: string; dir?: "ltr" | "rtl" } {
  if (!lang) return {};
  return { lang: lang === "hi" && !DEVANAGARI.test(text) ? "hi-Latn" : lang, dir: HEBREW.test(text) ? "rtl" : "ltr" };
}

const PART = "[+$€£₹₪]?[A-Za-z0-9]+(?:[.,:/+\\-–×°'&@][A-Za-z0-9]+)*[%°]?", RUN = new RegExp(`${PART}(?: ${PART})*`, "g");
/** A line from right to left in pieces: a name, a price or a telephone number of several groups stays together and is read from left to right. Odd places are such pieces. */
export function pieces(text: string): string[] {
  const all: string[] = [];
  let at = 0;
  for (const m of text.matchAll(RUN)) all.push(text.slice(at, m.index), m[0]), at = m.index + m[0].length;
  return [...all, text.slice(at)];
}
