/** The small words of the talk window in the four languages to talk in (the part "languages" of SOFIA_INTERACTION). Written by the AI; no native reader has seen them yet. */
export const TONGUES = [
  ["en", "English"],
  ["hi", "हिन्दी"],
  ["he", "עברית"],
  ["es", "Español"],
] as const;
export type Tongue = (typeof TONGUES)[number][0];

interface Words {
  listening: string;
  thinking: string;
  speaking: string;
  /** Her answer stands in writing: there is no voice for this language here. */
  writing: string;
  micOff: string;
  type: string;
  typeOr: string;
  language: string;
}
export const WORDS: Record<Tongue, Words> = {
  en: { listening: "Listening", thinking: "Thinking", speaking: "Speaking", writing: "In writing", micOff: "Microphone off", type: "Type to me", typeOr: "Or type here", language: "Language of the talk" },
  hi: { listening: "Sun rahi hoon", thinking: "Soch rahi hoon", speaking: "Bol rahi hoon", writing: "Likhkar", micOff: "Microphone band", type: "Yahan likhiye", typeOr: "Ya yahan likhiye", language: "Baatcheet ki bhasha" },
  he: { listening: "מקשיבה", thinking: "חושבת", speaking: "מדברת", writing: "בכתב", micOff: "המיקרופון כבוי", type: "אפשר לכתוב כאן", typeOr: "או לכתוב כאן", language: "שפת השיחה" },
  es: { listening: "Escuchando", thinking: "Pensando", speaking: "Hablando", writing: "Por escrito", micOff: "Micrófono apagado", type: "Escriba aquí", typeOr: "O escriba aquí", language: "Idioma de la conversación" },
};
/** Which way a caption runs, and in which language a screen reader says it. Names in Latin letters keep their own way inside a Hebrew line. */
export const wayOf = (text: string, tongue: Tongue) => (/[\u05d0-\u05ea]/.test(text) ? { dir: "rtl" as const, lang: "he" } : { dir: "ltr" as const, lang: tongue === "he" ? "en" : tongue === "hi" ? "hi-Latn" : tongue });
