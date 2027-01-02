/** The part of the texts that needs no browser, so that the tests can use it. */
export type Texts = Record<string, string>;
export type Values = Record<string, string | number>;

export const LANGUAGES = [
  { code: "en", name: "English", dir: "ltr" },
  { code: "he", name: "עברית", dir: "rtl" },
  { code: "ar", name: "العربية", dir: "rtl" },
] as const;
export type Language = (typeof LANGUAGES)[number]["code"];

/**
 * One text. `{name}` is filled in. A number `n` chooses the form of the language: `quiz.left.one`, `.two`, `.few`, `.many`, `.other`.
 * What is missing in a language is shown in English, and what is missing there too shows its key: so nothing is ever empty.
 * simple: the simple mode of module 8 (PDF A1.4). Where a module gives `<key>.simple` in simpler words, that one is shown; else the text itself.
 */
/** Names and words of the page in one line: the line runs as the page does, each part in the direction of its own letters. Without the first sign a browser takes the
    direction of the whole line from its first letter, and "עברית, 2 minutes" is shown as "minutes 2 ,עברית". */
export function inOneLine(dir: "ltr" | "rtl", parts: (string | false | null | undefined)[], between = " \u00b7 "): string {
  const said = parts.filter(Boolean).map((x) => `\u2068${x}\u2069`);
  return said.length ? `${dir === "rtl" ? "\u200f" : "\u200e"}${said.join(between)}` : "";
}

export function text(all: Record<Language, Texts>, language: Language, key: string, values: Values = {}, simple = false): string {
  if (simple) {
    const plain = `${key}.simple`;
    if ([all[language], all.en].some((texts) => plain in texts || `${plain}.other` in texts)) key = plain;
  }
  const forms = "n" in values ? [`${key}.${new Intl.PluralRules(language).select(Number(values.n))}`, `${key}.other`, key] : [key];
  const found = [all[language], all.en].flatMap((texts) => forms.map((f) => texts[f])).find((t) => t !== undefined);
  const said = (found ?? key).replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = values[name];
    if (value === undefined) return whole;
    return typeof value === "number" ? new Intl.NumberFormat(language).format(value) : value;
  });
  // Hebrew joins its article to "AI" with a hyphen, and a line must not break there: a word joiner, which nobody sees, holds the two together
  return said.replace(/([\u05d0-\u05ea]-)(?=AI\b)/g, "$1\u2060");
}
