# Glossary and rules of language (module 7, first version)

The school speaks English, Hebrew and Arabic (requirements, section 12). This page says how we write in each of them, and where the one word for each thing stands. First version of 27 December 2026: written with care, **not yet checked by native speakers** (task 7.6). Until then Hebrew and Arabic are marked "first version" on the page "Languages".

## The words

One word for each thing, in the three languages: `school/modules/languages/words.json`. It is the only list: the service gives it out (`GET /languages/words`), and the page "Languages", tab "Glossary", shows it with search and pages. A module that needs a word for a thing looks there first; a missing word goes into that file, with `key`, `en`, `he`, `ar` and, where needed, a `note`.

## How we address people

| | English | Hebrew | Arabic |
|---|---|---|---|
| A person | "you" | plural for everybody, never only the masculine: בחרו, שמרו, נסו שוב | modern standard Arabic, the usual masculine singular of software: اختر، احفظ، حاول مرة أخرى |
| Buttons | a verb: Save, Delete | a noun of action: שמירה, מחיקה | a noun of action: حفظ، حذف |
| Tone | short, warm, plain; say what happened and what to do next | the same | the same |
| The avatar | always "AI teacher" / "AI avatar" (PDF 9.3) | מורה של בינה מלאכותית, אווטאר של בינה מלאכותית | معلّم بالذكاء الاصطناعي، شخصية رمزية بالذكاء الاصطناعي |

## Direction, numbers, mathematics

- Hebrew and Arabic pages run from right to left: the kit sets `dir` on the page. CSS uses only `inline-start` and `inline-end` (the tests refuse `left` and `right`).
- Mathematics, a number with its unit, a code, an ID stay **left to right** inside Hebrew and Arabic: `<Formula>2x + 3 = 11</Formula>` in a page, `ltr("2x + 3 = 11")` in a plain string (a title, an option), and `keepMath(text)` for a whole sentence from texts or data with mathematics inside (a caption, a sentence of the teacher): it finds each piece of mathematics and keeps it whole.
- Text that a person typed or a book holds: `dir="auto"`, so it finds its own direction.
- Numbers and dates go through `Intl` (`t("...", { n })`, `date()`): every language writes them in its own way. A text with a number has all forms of the language: Hebrew `one`, `two`, `other`; Arabic `zero`, `one`, `two`, `few`, `many`, `other`.
- Arrows that mean "next" or "back" turn round: `className="ks-flip"`.
- Arabic letters are joined: no letter spacing in Arabic (the kit takes it away).

## Letters

Latin letters: Cal Sans, as on the website. Hebrew and Arabic: Rubik (SIL Open Font License), lying in `frontend/src/school/kit/fonts`, so the pages look the same without internet. No other font.

## The parts of the kit for languages

| Part | For |
|---|---|
| `useTexts()`: `t`, `date`, `language` | every text, number and date |
| `<Formula>`, `ltr()`, `keepMath()` | mathematics left to right, also inside a sentence from data |
| `<Tabs>` | the arrows follow the eye in both directions |
| `<Pager>`, `pageCount`, `pageOf` | long lists, numbers in the digits of the language |
| `<BarChart>` | bars grow from the start of the line, also from the right |
| `languages.of(c, person_id)` (offer) | the language in which the avatar speaks with this person and in which he gets messages |
