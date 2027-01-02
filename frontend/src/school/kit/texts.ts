import { useSyncExternalStore } from "react";
import { LANGUAGES, inOneLine, text, type Language, type Texts, type Values } from "./texts-core";

/** Every module brings its own texts: modules/<name>/texts/en.json, he.json and ar.json. Every key begins with the name of the module. */
const files = { ...import.meta.glob<Texts>("./texts/*.json", { eager: true, import: "default" }), ...import.meta.glob<Texts>("../modules/*/texts/*.json", { eager: true, import: "default" }) };
const all = Object.fromEntries(LANGUAGES.map((l) => [l.code, {}])) as Record<Language, Texts>;
for (const [file, texts] of Object.entries(files)) Object.assign(all[file.match(/(\w+)\.json$/)![1] as Language], texts);

const KEPT = "uav-school-language";
const known = (code: string | null | undefined): code is Language => LANGUAGES.some((l) => l.code === code);
function first(): Language {
  try {
    const kept = localStorage.getItem(KEPT);
    if (known(kept)) return kept;
  } catch {
    // a browser that keeps nothing
  }
  const wanted = navigator.language.slice(0, 2);
  return known(wanted) ? wanted : "en";
}
let language = first();
const listeners = new Set<() => void>();
function show() {
  const { code, dir } = LANGUAGES.find((l) => l.code === language)!;
  document.documentElement.lang = code;
  document.documentElement.dir = dir;
}
show();

export function setLanguage(code: Language) {
  language = code;
  try {
    localStorage.setItem(KEPT, code);
  } catch {
    // then it holds until the page is closed
  }
  show();
  listeners.forEach((l) => l());
}

/** Between two parts of a row of names or facts: "8A, Monday", and in Arabic "8A، الاثنين". */
export const comma = () => (language === "ar" ? "، " : ", ");
/** Several parts in one line, for example the name of a school, a role and a day: see inOneLine. */
export const row = (parts: (string | false | null | undefined)[], between?: string) => inOneLine(LANGUAGES.find((l) => l.code === language)!.dir, parts, between);

/** The simple mode of module 8 (PDF A1.4): simpler words wherever a module has given them, as `<key>.simple` in its texts. */
let simple = false;
export function setSimpleWords(on: boolean) {
  if (simple === on) return;
  simple = on;
  listeners.forEach((l) => l());
}

/** `const { t, language } = useTexts();  t("quizzes.left", { n: 3 })`. `simple`: the person chose the simple mode of module 8 (fewer things on the page). */
export function useTexts() {
  const [now, plain] = useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), () => (simple ? `${language} simple` : language)).split(" ") as [Language, string?];
  return { language: now, simple: !!plain, t: (key: string, values?: Values) => text(all, now, key, values, !!plain), date: (at: string | Date, form: Intl.DateTimeFormatOptions = { dateStyle: "medium" }) => new Intl.DateTimeFormat(now, form).format(new Date(at)) };
}

/** The name of a subject in the language of the page. One that we have no word for stays as the school wrote it. */
export function subjectName(t: (key: string) => string, name: string): string {
  const key = `home.subject.${/^maths?$/i.test(name) ? "Mathematics" : name}`;
  return t(key) === key ? name : t(key);
}
