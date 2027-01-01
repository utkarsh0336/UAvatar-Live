# English, Hebrew, Arabic: what there is, what is missing

State of 1 January 2027. **Nobody who speaks Hebrew or Arabic as a mother tongue has read anything of this yet.** Every lesson in these languages carries that mark until somebody has (page `/languages/lessons`).

| | English | Hebrew | Arabic |
|---|---|---|---|
| Texts of the pages | written | written, not read by a native speaker | written, not read by a native speaker |
| The ten lessons of class 8, their questions and answers | the original | written, not read | written, not read |
| What he says between ("Good question", "Let us look at the board") | yes | written, not read | written, not read |
| Numbers and mathematics as spoken words | yes | 70 examples, 19 of them with a question for the reader | 68 examples, 13 of them with a question for the reader |
| The ear | there | chosen, **not downloaded** | chosen, **not downloaded** |
| His voice | there | the way is built, never heard | the way is built, never heard |
| Questions of a class as text | understood | understood | understood |

Without an ear and a voice a class in Hebrew or Arabic still runs: the board is written, the class reads his words, and students write their questions. The page says so. UMaster sees the same table, made from what is really on the computer: `GET /languages/state`.

## One list

- The service: `trainer/data/languages.json`, read through `school/languages.py` (`CODES`, `Language`, `RIGHT_TO_LEFT`, `direction`). The pages: `LANGUAGES` in `frontend/src/school/kit/texts-core.ts`.
- A new language is a row in each of the two, the texts, the number words (`trainer/live/aloud.py`), and a migration for the tables that hold a language. Migrations that have run are never changed.
- `school/modules/languages/tests/test_one_list.py` finds every second list. Those that still stand in files of others are in its `LEFT`. What to write there instead:

| File | Instead of the list |
|---|---|
| a check in Python, such as `in ("en", "he", "ar")` | `from school.languages import CODES`, then `in CODES` |
| a form of pydantic, `Literal["en", "he", "ar"]` | `from school.languages import Language`, then `Language` |
| a page, `["en", "he", "ar"]` or `"en" \| "he" \| "ar"` | `import { LANGUAGES, type Language } from "../../kit/texts-core"`, then `LANGUAGES.map((l) => l.code)` or `Language` |

`trainer/checks/tongues.py` keeps its own: it says for which languages there are tables of number words, not which languages there are.

## For the two readers

One person for Hebrew and one for Arabic, a teacher of mathematics if possible.

1. **The lessons.** `/languages/lessons`, signed in as a teacher whose language it is: every lesson beside the original. "I have read it" takes the mark away, with name and day. When the English lesson is changed afterwards, its words in the other languages are not offered any more until they are written anew.
2. **The texts of the pages.** UMaster, or here: `python -m school.modules.languages export he texts-he.xlsx`. The file has the English text, the text now and an empty column. Words in `{…}` are filled in by the program and have to stay. Back: `check he texts-he.xlsx` says what is wrong, `import he texts-he.xlsx` writes it, and only when nothing is wrong.
3. **Mathematics aloud.** `trainer/data/aloud_examples.json`: written, and how he says it. `for_the_reader` names what the program is not certain of. The questions, in short:

| | Hebrew | Arabic |
|---|---|---|
| 3.14 | שלוש נקודה אחת ארבע: the figures one by one? | ثلاثة فاصلة واحد أربعة: the figures one by one? |
| 7/12 | שבע חלקי שתים עשרה, or a form with "parts"? | سبعة على اثني عشر, or a form with "parts"? |
| 2 1/2 | שתיים וחצי | اثنان ونصف |
| 3(x + 4) | "פותחים סוגריים … סוגרים סוגריים": is that how a teacher says it? | "نفتح القوس … نغلق القوس": is that how a teacher says it? |
| 2x | שתיים איקס or שני איקס? | |
| a, b, c, m | איי, בי, סי, אם | إيه, بي, سي, إم |
| x | איקס | إكس; many schoolbooks write س instead of x. Does the board have to follow? |
| 12 cm, 120 ₪ | one or many behind a number above ten: סנטימטר, שקל? | |
| the 3, A to B, a time of day | השלוש; עשר עד שתים עשרה; שמונה וחמש עשרה | عشرة إلى اثني عشر; الثامنة وخمس عشرة دقيقة |
| the number 2 | | العدد اثنان or العدد اثنين inside a sentence? |
| two of something | | the form for two is made only for the units that the program knows; otherwise "اثنتان معادلة" comes out, which is wrong and is marked |

4. **The 100 questions** of `school/modules/languages/spoken_questions.json`: would a pupil of class 8 say it so? More ways to say the same are welcome.

## Recording the questions and measuring the ear

Not done yet: there is no recording of a person. The program is ready.

1. Who speaks gives a written yes: what is recorded, for what, who hears it, and the day on which it is deleted. For a child the parents give it. No name in a file name; a number is enough.
2. `python -m trainer.checks.hear sheet he school/modules/languages/spoken_questions.json D:/recordings` writes the sheet to read aloud and `recordings.csv`. Into it go the file, the number of the question, the accent and the noise, in words of your own. At least ten voices for each language; for Hebrew and Arabic also pupils who speak another language at home.
3. `python -m trainer.checks.hear measure D:/recordings`, then the same with `--noise 10`. Then `python -m school.modules.languages meaning D:/recordings/heard.json`: did the class know what was asked.
4. The recordings are deleted on the promised day. They never come into this repository.

The measure that counts is the second one. A word may be wrong and the question is still understood; a question taken for **another** one is the worst fault.

## The voice that speaks a lesson

`python -m school.modules.languages lesson he class8-01-adding-integers lesson-he.json`, then `python -m trainer.checks.speak_school lay he lesson-he.json D:/he --voice voice.wav`. That makes two jobs for the card: first the 20 test sentences of this language (`trainer/data/test_sentences.json`), then the lesson. `… read D:/he` says what came back.

The check compares what was ordered with what an ear of that language heard. Without that ear it says "not checked" and never a share. (Until 1 January 2027 it kept only the letters a to z and gave every Hebrew or Arabic sentence 100 percent.)

The card costs money: it is started only after a yes for that one run.

## One microphone for the whole class

On the big screen, when his ear is there: a button that is held or pressed, or the space bar. The page knows the steady noise of the room. Before the ear hears anything, `trainer/live/room.py` looks at the sound: nobody, too loud, or two voices at the same time; then the class is asked kindly to speak one after the other. The sound is never stored. The teacher sees how many students have no yes for their voice (a number, no names) and decides who speaks.

## Measured on 1 January 2027, on the laptop

| What | Result | What it does not say |
|---|---|---|
| 100 questions for each language, as **text** | understood: English 99, Hebrew 99, Arabic 98; taken for another question: 0 | the program was repaired with these same questions (before: 84, 93, 87, and 3 taken for another one), so this is no independent measure; nobody spoke |
| The measuring program, English, 10 questions, voice and ear of **Windows** | 57.8 word faults in 100 words; 2 of 10 understood, 0 taken for another question | only that the program works: a machine voice and a weak ear, both stand-ins |
| One voice, 231 recordings of three made voices, four kinds of noise | 0 refused as two voices | no real room, no child |
| Two made voices at once, equally loud, 60 mixtures | 35 noticed | two voices of nearly the same pitch are often missed (5 of 20 with the hardest pair); then the ear hears nonsense and the answer is "please say that again" |
| One look at the sound | 50 to 120 ms | |
| The big screen with a sound file in place of a microphone, 5 ways | one voice goes on, two are refused, silence is noticed | Chrome's made microphone; the real one was not used |

## Needs a yes

| What | Where from | Size | Licence as it stands there | For |
|---|---|---|---|---|
| The Hebrew ear | `ivrit-ai/whisper-large-v3-turbo-ct2` | 1.6 GB | Apache 2.0 | questions of a class in Hebrew, and the check of his voice |
| The Arabic ear | `deepdml/faster-whisper-large-v3-turbo-ct2` | 1.6 GB | MIT | the same in Arabic |
| One run on the card for each language | | | | the 20 sentences and one lesson in his own voice |

After a yes: `"yes": true`, the version and the sums of the files go into `trainer/data/languages.json`; then `python -m trainer voice he`. Until then that command refuses. Both ears are large for a laptop without a card; whether they are quick enough there is not known.

## Not there

- Dialects. The Arabic is Modern Standard Arabic; what pupils say at home is not in the questions.
- Lessons of other grades or subjects in Hebrew and Arabic. A teacher's own lesson is in the language in which it was written.
- A real class. Everything above was tried with made voices, made schools and stand-ins.
