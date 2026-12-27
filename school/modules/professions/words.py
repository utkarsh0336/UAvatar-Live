"""What the AI teacher of the demo class says, in English, Hebrew and Arabic, and how he hears that somebody asks who he is.

First version of 27 December 2026, not yet checked by native speakers (docs/school/GLOSSARY.md). Every sentence with a sum is filled from sums.py, never by hand.
"""
from __future__ import annotations

import re
import unicodedata

SAY: dict[str, dict[str, list[str]]] = {
    "en": {
        "hello": ["Hello! I am Eitan, an AI teacher.", "Ask me about today's riddle: {riddle}."],
        "ai": ["I am an AI teacher, not a person.", "My face, my voice and my movements are made by a computer.", "In a real class, the human teacher always has the last word."],
        "x": ["x is the name of the number that is hiding.", "We look for it step by step, until x stands alone."],
        "unsure": ["I am not sure about that.", "In a real class I pass such a question on to the teacher."],
        "unsure_sum": ["I did not understand this for sure, and I do not guess.", "Write one equation with one unknown, for example 2x + 3 = 11.", "To check your own answer, write both: 2x + 3 = 11, x = 4."],
        "solve": ["Let us solve {equation}."], "tidy": ["First we tidy up both sides: {now}."], "turn": ["We let the two sides change places: {now}."],
        "take": ["We take away {by} on both sides: {now}."], "add": ["We add {by} on both sides: {now}."],
        "divide": ["We divide both sides by {by}: {now}."], "multiply": ["We multiply both sides by {by}: {now}."],
        "check": ["Check: we put {v} in the place of {x}. Both sides are {left}. It fits!"],
        "every": ["Both sides are always the same: every number fits."], "none": ["The two sides can never be the same: no number fits."],
        "claim_yes": ["Yes, that is right: {claim} fits {equation}.", "Put {v} in the place of {x}: both sides are {left}."],
        "claim_no": ["No, {claim} does not fit {equation}: the left side is {left}, the right side is {right}."],
        "riddle_yes": ["Yes! {claim} is right for today's riddle, {equation}.", "Put {v} in the place of {x}: both sides are {left}."],
        "riddle_no": ["No. In today's riddle, {equation}, the answer {claim} does not fit: the left side is {left}, the right side is {right}.",
                      "Do you mean another equation? Write it together with your answer: 2x + 3 = 11, x = 4."],
        "same": ["All these lines have the same answer: {value}."], "differ": ["These lines do not have the same answer.", "{equation}: {value}.", "{other}: {second}."],
        "number_yes": ["Yes, that is right: both sides are {left}."], "number_no": ["No, that is not right: the left side is {left}, the right side is {right}."],
        "value": ["The answer: {equation} = {value}."], "put": ["When {claim}, then {equation} is {value}."],
        "meaning": ["{equation} means {n} times {x}."], "sum_of": ["It is {many}."], "letter": ["I write {x} for {arabic}."],
        "every_word": ["every number fits"], "none_word": ["no number fits"],
        "tries": ["What does 3x mean?", "Why do we do it on both sides?", "Solve 2x + 3 = 11", "2x + 3 = 11, x = 5", "Are you a real person?"],
    },
    "he": {
        "hello": ["שלום! אני איתן, מורה של בינה מלאכותית.", "אפשר לשאול אותי על החידה של היום: {riddle}."],
        "ai": ["אני מורה של בינה מלאכותית, לא אדם.", "הפנים, הקול והתנועות שלי נוצרים במחשב.", "בכיתה אמיתית, המילה האחרונה היא תמיד של המורה האנושי."],
        "x": ["x הוא השם של המספר שמסתתר.", "מחפשים אותו צעד אחר צעד, עד שהוא נשאר לבד."],
        "both": ["חשבו שוב על המאזניים.", "אם נוריד חמש רק מצד אחד, המאזניים ייטו.", "אם נוריד חמש משני הצדדים, הם יישארו מאוזנים."],
        "unsure": ["אני לא בטוח לגבי זה.", "בכיתה אמיתית אני מעביר שאלה כזאת למורה."],
        "unsure_sum": ["לא הבנתי את זה בוודאות, ואני לא מנחש.", "כתבו משוואה אחת עם נעלם אחד, למשל 2x + 3 = 11.", "כדי לבדוק את התשובה שלכם, כתבו גם אותה: 2x + 3 = 11, x = 4."],
        "other": ["זה לא חלק מהשיעור שלנו, ולכן אני לא יכול לענות על זה כאן.", "אפשר לשאול את המורה שלכם אחרי השיעור."],
        "solve": ["נפתור את {equation}."], "tidy": ["קודם נסדר את שני האגפים: {now}."], "turn": ["נחליף בין האגפים: {now}."],
        "take": ["נחסר {by} משני האגפים: {now}."], "add": ["נוסיף {by} לשני האגפים: {now}."],
        "divide": ["נחלק את שני האגפים ב-{by}: {now}."], "multiply": ["נכפול את שני האגפים ב-{by}: {now}."],
        "check": ["בדיקה: נציב {v} במקום {x}. בשני האגפים יוצא {left}. זה מתאים!"],
        "every": ["שני האגפים תמיד שווים: כל מספר מתאים."], "none": ["שני האגפים לעולם לא יהיו שווים: אף מספר לא מתאים."],
        "claim_yes": ["כן, נכון: {claim} הוא הפתרון של {equation}.", "נציב {v} במקום {x}: בשני האגפים יוצא {left}."],
        "claim_no": ["לא, {claim} הוא לא הפתרון של {equation}: באגף שמאל יוצא {left}, ובאגף ימין יוצא {right}."],
        "riddle_yes": ["כן! {claim} הוא הפתרון של החידה של היום, {equation}.", "נציב {v} במקום {x}: בשני האגפים יוצא {left}."],
        "riddle_no": ["לא. בחידה של היום, {equation}, התשובה {claim} לא מתאימה: באגף שמאל יוצא {left}, ובאגף ימין יוצא {right}.",
                      "התכוונתם למשוואה אחרת? כתבו אותה יחד עם התשובה: 2x + 3 = 11, x = 4."],
        "same": ["לכל השורות האלה יש אותו פתרון: {value}."], "differ": ["לשורות האלה אין אותו פתרון.", "{equation}: {value}.", "{other}: {second}."],
        "number_yes": ["כן, נכון: בשני האגפים יוצא {left}."], "number_no": ["לא, זה לא נכון: באגף שמאל יוצא {left}, ובאגף ימין יוצא {right}."],
        "value": ["התשובה: {equation} = {value}."], "put": ["כאשר {claim}, הערך של {equation} הוא {value}."],
        "meaning": ["הפירוש של {equation} הוא {n} כפול {x}."], "sum_of": ["כלומר {many}."], "letter": ["אני כותב {x} במקום {arabic}."],
        "every_word": ["כל מספר מתאים"], "none_word": ["אף מספר לא מתאים"],
        "tries": ["מה הפירוש של 3x?", "למה עושים את זה בשני הצדדים?", "פתרו 2x + 3 = 11", "2x + 3 = 11, x = 5", "האם אתה אדם אמיתי?"],
    },
    "ar": {
        "hello": ["مرحبًا! أنا إيتان، معلّم بالذكاء الاصطناعي.", "اسألني عن لغز اليوم: {riddle}."],
        "ai": ["أنا معلّم بالذكاء الاصطناعي ولست إنسانًا.", "وجهي وصوتي وحركاتي من صنع الحاسوب.", "في الصف الحقيقي تكون الكلمة الأخيرة دائمًا للمعلّم البشري."],
        "x": ["x هو اسم العدد المختبئ.", "نبحث عنه خطوة بعد خطوة، حتى يبقى وحده."],
        "both": ["فكّر في الميزان مرة أخرى.", "إذا أخذنا خمسة من جهة واحدة فقط، يميل الميزان.", "وإذا أخذنا خمسة من الجهتين، يبقى متوازنًا."],
        "unsure": ["لست متأكدًا من ذلك.", "في الصف الحقيقي أنقل مثل هذا السؤال إلى المعلّم."],
        "unsure_sum": ["لم أفهم هذا بشكل مؤكد، وأنا لا أخمّن.", "اكتب معادلة واحدة فيها مجهول واحد، مثل 2x + 3 = 11.", "للتحقق من إجابتك اكتبها أيضًا: 2x + 3 = 11, x = 4."],
        "other": ["هذا ليس جزءًا من درسنا، لذلك لا أستطيع الإجابة عنه هنا.", "يمكنك أن تسأل معلّمك بعد الدرس."],
        "solve": ["لنحلّ المعادلة {equation}."], "tidy": ["أولًا نرتّب الطرفين: {now}."], "turn": ["نبدّل مكان الطرفين: {now}."],
        "take": ["نطرح {by} من الطرفين: {now}."], "add": ["نضيف {by} إلى الطرفين: {now}."],
        "divide": ["نقسم الطرفين على {by}: {now}."], "multiply": ["نضرب الطرفين في {by}: {now}."],
        "check": ["التحقق: نضع {v} مكان {x}، فيصبح كل طرف {left}. الإجابة صحيحة!"],
        "every": ["الطرفان متساويان دائمًا: كل عدد يصلح."], "none": ["لا يمكن أن يتساوى الطرفان: لا يوجد عدد يصلح."],
        "claim_yes": ["نعم، صحيح: {claim} هو حل المعادلة {equation}.", "نضع {v} مكان {x}، فيصبح كل طرف {left}."],
        "claim_no": ["لا، {claim} ليس حل المعادلة {equation}: الطرف الأيسر {left}، والطرف الأيمن {right}."],
        "riddle_yes": ["نعم! {claim} هو حل لغز اليوم {equation}.", "نضع {v} مكان {x}، فيصبح كل طرف {left}."],
        "riddle_no": ["لا. في لغز اليوم {equation} لا تصلح الإجابة {claim}: الطرف الأيسر {left}، والطرف الأيمن {right}.",
                      "هل تقصد معادلة أخرى؟ اكتبها مع إجابتك: 2x + 3 = 11, x = 4."],
        "same": ["لكل هذه الأسطر الحل نفسه: {value}."], "differ": ["ليس لهذه الأسطر الحل نفسه.", "{equation}: {value}.", "{other}: {second}."],
        "number_yes": ["نعم، صحيح: كل طرف يساوي {left}."], "number_no": ["لا، هذا غير صحيح: الطرف الأيسر {left}، والطرف الأيمن {right}."],
        "value": ["الإجابة: {equation} = {value}."], "put": ["عندما {claim} تكون قيمة {equation} هي {value}."],
        "meaning": ["معنى {equation} هو {n} ضرب {x}."], "sum_of": ["أي {many}."], "letter": ["أكتب {x} بدلًا من {arabic}."],
        "every_word": ["كل عدد يصلح"], "none_word": ["لا يوجد عدد يصلح"],
        "tries": ["ما معنى 3x؟", "لماذا نفعل ذلك في الطرفين؟", "حل 2x + 3 = 11", "2x + 3 = 11, x = 5", "هل أنت إنسان حقيقي؟"],
    },
}


def words(text: str) -> list[str]:
    """The words of a text in small letters, without vowel marks, the Arabic alef always the same: "أنتَ" is "انت"."""
    text = "".join(c for c in unicodedata.normalize("NFKC", text.lower()) if unicodedata.category(c) not in ("Mn", "Cf") and c != "\u0640")
    for a, b in (("a.i.", "ai "), ("a.i", "ai "), ("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه")):
        text = text.replace(a, b)
    return re.findall(r"[^\W\d_]+", text)


def language_of(text: str, page: str) -> str:
    """The language of the question: its letters say it. A sum alone has none: then the language of the page."""
    if any("\u05d0" <= c <= "\u05ea" for c in text):
        return "he"
    if any("\u0600" <= c <= "\u06ff" and c.isalpha() for c in text):
        return "ar"
    return "en" if any(len(w) > 1 for w in words(text)) else page


# ---------------------------------------------------------------- "are you real?"
_set = lambda text: set(text.split())
YOU = _set("you your u ur youre yourself he his him she her eitan teacher אתה את אתם הוא היא שלך המורה מורה איתן انت انتي انتم هو هي المعلم معلم المدرس مدرس الاستاذ استاذ ايتان")
ABOUT = YOU | _set("this that it these who זה זו זאת מי האם هذا هذه ذلك من هل")
STRONG = _set("ai human humans robot robots bot chatbot chatgpt gpt artificial avatar deepfake android alive אדם בנאדם אנושי אנושית רובוט בוט בינה מלאכותית מלאכותי אווטאר انسان انسانا بشر بشري بشريا بشرا روبوت روبوتا ربوت بوت اصطناعي اصطناعيا ذكاء")
WEAK = _set("""real really person people machine computer program software fake actor man woman living made generated animated recorded filmed film flesh
אמיתי אמיתית אמתי באמת מחשב מכונה תוכנה תוכנית שחקן מזויף מזוייף חי איש בשר הקלטה מוקלט حقيقي حقيقيه حقيقيا حاسوب كمبيوتر اله برنامج ممثل مزيف حي شخص شخصا رجل مسجل""")
TALK = _set("""am i me talking talk speaking speak chatting chat answers answering replies writes here אני לי איתי מדבר מדברת מדברים לדבר עונה עונים כותב כאן פה
انا معي اتحدث اتكلم التحدث يجيبني يرد يكتب هنا يوجد هناك""")  # "am I talking to a human?", "is there a person here?"
NOT_HIM = _set("number numbers life example world x מספר מספרים חיים עדד عدد اعداد حياه مثال")
WHO = [_set(p) for p in ("who are you", "what are you", "who r u", "who is this", "who is he", "who is that", "who is eitan", "what is your name", "whats your name", "who made you", "who answers me", "who is answering", "is anybody there", "is anyone there", "is someone there", "is somebody there", "מי עונה", "מי כותב", "יש כאן מישהו", "من يجيبني", "من يجيب",
                         "מי אתה", "מה אתה", "מי זה", "מי הוא", "מה שמך", "איך קוראים לך", "מה השם שלך", "מי המורה", "من انت", "ما انت", "من هذا", "من هو", "ما اسمك", "من المعلم", "من صنعك")]


def _bare(word: str) -> str:
    """Without the small words that Hebrew and Arabic write together with the next one: "המורה", "بالذكاء"."""
    known = STRONG | WEAK | NOT_HIM
    if word in known | ABOUT or len(word) < 3:
        return word
    for cut in (1, 2, 3):
        if word[:cut] in ("ה", "ו", "ש", "ב", "ל", "כ", "מ", "וה", "שה", "כש", "ال", "و", "ب", "ل", "ف", "وال", "بال", "لل") and word[cut:] in known:
            return word[cut:]
    return word


def asks_who(text: str) -> bool:
    """ "Are you a real person?", "Is this an AI?", "?האם אתה רובוט", "هل هذا ذكاء اصطناعي؟": he always answers that he is an AI."""
    said = [_bare(w) for w in words(text)]
    some = set(said)
    if len(said) <= 5 and any(p <= some for p in WHO):
        return True
    if some & NOT_HIM or "=" in text:
        return False
    strong, weak = some & STRONG, some & WEAK
    return bool(strong and (some & (ABOUT | TALK) or len(said) <= 3) or weak - {"computer", "program", "מחשב", "תוכנית"} and some & TALK or weak and (some & YOU or some & ABOUT and len(said) <= 4) or len(weak) > 1)


# ---------------------------------------------------------------- other questions
HELLO = _set("hi hello hey hallo shalom salam morning afternoon evening שלום היי הי אהלן בוקר ערב مرحبا اهلا هلا السلام سلام صباح مساء")
ABOUT_LESSON = _set("""equation scale side sides divide share check answer number hiding riddle step steps solve plus minus equals unknown maths math lesson
משוואה משוואות מאזניים אגף אגפים צד צדדים חילוק חיבור חיסור תשובה מספר חידה צעד צעדים פתרון נעלם שיעור מתמטיקה معادله ميزان طرف طرفين جهه قسمه جمع طرح جواب عدد لغز خطوه حل مجهول درس رياضيات""")


def is_hello(text: str) -> bool:
    said = words(text)
    return bool(said) and len(said) <= 4 and said[0] in HELLO | {"good"} and bool(set(said) & HELLO)


def asks_both_sides(text: str) -> bool:
    some = {_bare(w) for w in words(text)} | set(words(text))
    return bool(some & {"why"} and (some & {"both", "sides"} or "side" in some and some & {"one", "only"})
                or some & _set("למה מדוע") and some & _set("צדדים הצדדים אגפים האגפים צד")
                or some & _set("لماذا ليش لم") and some & _set("طرفين الطرفين الجهتين جهتين الجانبين جانبين"))


def asks_x(text: str) -> bool:
    said = words(text)
    return "x" in said and len(said) <= 6 and bool(set(said) & _set("what whats who מה מהו מי ما هو")) and not any(c.isdigit() or c in "=+-*/" for c in text)


def about_the_lesson(text: str) -> bool:
    some = set(words(text))
    return bool(some & ABOUT_LESSON or {w[1:] for w in some if w[:1] in "הבלמוש"} & ABOUT_LESSON or {w[2:] for w in some if w.startswith("ال")} & ABOUT_LESSON)


def looks_like_a_sum(text: str) -> bool:
    """For the choice between "I did not understand this sum" and "that is not part of our lesson"."""
    some = set(words(text))
    letter = any(len(w) == 1 for w in some) or any(c in "+*/^×÷·²³½√<>−" for c in text)
    return "=" in text or any(c.isdigit() for c in text) and (letter or bool(some & ABOUT_LESSON)) or bool(some & _set("solve equation פתרו פתור משוואה معادله"))
