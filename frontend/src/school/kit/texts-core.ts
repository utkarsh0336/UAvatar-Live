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
 */
export function text(all: Record<Language, Texts>, language: Language, key: string, values: Values = {}): string {
  const forms = "n" in values ? [`${key}.${new Intl.PluralRules(language).select(Number(values.n))}`, `${key}.other`, key] : [key];
  const found = [all[language], all.en].flatMap((texts) => forms.map((f) => texts[f])).find((t) => t !== undefined);
  return (found ?? key).replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = values[name];
    if (value === undefined) return whole;
    return typeof value === "number" ? new Intl.NumberFormat(language).format(value) : value;
  });
}
