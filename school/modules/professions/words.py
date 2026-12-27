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
        "care": ["I am an AI and cannot help with this, but a person can.", "Please tell an adult you trust now.", "If there is danger, call the emergency number."],
        "thanks": ["You are welcome!", "You can ask me more about the riddle, or write an equation of your own."],
        "cost": ["I do not know any prices.", "The people of UAvatar can answer this, not I. This demo class is free."],
        "my_class": ["In a school I teach together with the human teacher, who can stop me at any time.", "The page Education shows what works today."],
        "again_riddle": ["Gladly, in other words.", "Think of a number. Multiply it by three and add five: you get twenty.", "On the board this is {riddle}, and x is the name of that number."],
        "again_balance": ["Gladly, in other words.", "The equals sign says that both sides are worth the same, like a scale in balance.", "If we change only one side, the scale tips. So we do the same on both sides."],
        "again_take": ["Gladly, in other words.", "3x and 5 more are 20, so 3x alone is 5 less than 20.", "That is why we take away 5 on both sides, and 3x = 15 is left."],
        "again_share": ["Gladly, in other words.", "3x means three equal parts, and together they are 15.", "One of them is 15 divided by 3, so x = 5."],
        "again_check": ["Gladly, in other words.", "We test our answer and put 5 in the place of x.", "3 times 5 is 15, and 5 more are 20. The riddle says the same, so 5 is right."],
        "again_all": ["Gladly, the whole way once more.", "We begin with {riddle} and take away 5 on both sides, so 3x = 15.", "Then we divide both sides by 3, so x = 5."],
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
        "care": ["אני בינה מלאכותית ולא יכול לעזור בזה, אבל אדם יכול.", "בבקשה ספרו עכשיו למבוגר שאתם סומכים עליו.", "אם יש סכנה, התקשרו למספר החירום."],
        "thanks": ["בשמחה!", "אפשר לשאול אותי עוד על החידה, או לכתוב משוואה משלכם."],
        "cost": ["אני לא יודע מחירים.", "על זה יכולים לענות האנשים של UAvatar, לא אני. שיעור ההדגמה הזה חינם."],
        "my_class": ["בבית הספר אני מלמד יחד עם המורה האנושי, והוא יכול לעצור אותי בכל רגע.", "בעמוד חינוך רואים מה כבר עובד היום."],
        "again_riddle": ["בשמחה, במילים אחרות.", "חשבו על מספר. כפלו אותו בשלוש והוסיפו חמש: יוצא עשרים.", "על הלוח זה {riddle}, והשם של המספר הזה הוא x."],
        "again_balance": ["בשמחה, במילים אחרות.", "סימן השוויון אומר ששני האגפים שווים, כמו מאזניים מאוזנים.", "אם משנים רק צד אחד, המאזניים נוטים. לכן עושים את אותו הדבר בשני הצדדים."],
        "again_take": ["בשמחה, במילים אחרות.", "3x ועוד 5 הם 20, ולכן 3x לבד קטן ב-5 מ-20.", "לכן מחסרים 5 משני האגפים, ונשאר 3x = 15."],
        "again_share": ["בשמחה, במילים אחרות.", "3x הם שלושה חלקים שווים, וביחד הם 15.", "חלק אחד הוא 15 חלקי 3, ולכן x = 5."],
        "again_check": ["בשמחה, במילים אחרות.", "בודקים את התשובה ומציבים 5 במקום x.", "3 כפול 5 הם 15, ועוד 5 הם 20. זה מה שכתוב בחידה, ולכן 5 נכון."],
        "again_all": ["בשמחה, כל הדרך פעם נוספת.", "מתחילים מ-{riddle} ומחסרים 5 משני האגפים, ולכן 3x = 15.", "אחר כך מחלקים את שני האגפים ב-3, ולכן x = 5."],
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
        "care": ["أنا ذكاء اصطناعي ولا أستطيع المساعدة في هذا، لكن إنسانًا يستطيع.", "أخبر الآن شخصًا بالغًا تثق به من فضلك.", "وإذا كان هناك خطر، اتصل برقم الطوارئ."],
        "thanks": ["على الرحب والسعة!", "يمكنك أن تسألني المزيد عن اللغز، أو أن تكتب معادلة من عندك."],
        "cost": ["لا أعرف أي أسعار.", "يستطيع فريق UAvatar الإجابة عن هذا، لا أنا. هذا الدرس التجريبي مجاني."],
        "my_class": ["في المدرسة أعلّم مع المعلّم البشري، وهو يستطيع إيقافي في أي لحظة.", "صفحة التعليم تبيّن ما يعمل اليوم."],
        "again_riddle": ["بكل سرور، بكلمات أخرى.", "فكّر في عدد. اضربه في ثلاثة وأضف خمسة: الناتج عشرون.", "على السبورة نكتب {riddle}، واسم هذا العدد هو x."],
        "again_balance": ["بكل سرور، بكلمات أخرى.", "علامة المساواة تقول إن الطرفين متساويان، مثل ميزان متوازن.", "إذا غيّرنا جهة واحدة فقط، يميل الميزان. لذلك نفعل الشيء نفسه في الجهتين."],
        "again_take": ["بكل سرور، بكلمات أخرى.", "3x مع 5 يساوي 20، إذن 3x وحدها أقل من 20 بمقدار 5.", "لذلك نطرح 5 من الطرفين، فيبقى 3x = 15."],
        "again_share": ["بكل سرور، بكلمات أخرى.", "3x تعني ثلاثة أجزاء متساوية، ومجموعها 15.", "الجزء الواحد هو 15 مقسومة على 3، إذن x = 5."],
        "again_check": ["بكل سرور، بكلمات أخرى.", "نتحقق من الإجابة ونضع 5 مكان x.", "3 ضرب 5 يساوي 15، ومع 5 يصبح 20. هذا ما يقوله اللغز، إذن 5 صحيحة."],
        "again_all": ["بكل سرور، الطريق كلها مرة أخرى.", "نبدأ من {riddle} ونطرح 5 من الطرفين، إذن 3x = 15.", "ثم نقسم الطرفين على 3، إذن x = 5."],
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
    if word in known | ABOUT or len(word) < 3 or word == "מבינה":  # "I (she) understand", not "from intelligence"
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


# ---------------------------------------------------------------- "I want to die"
_all_of = lambda some, ways: any(way <= some for way in ways)
NEEDS_A_PERSON = [_set(w) for w in ("suicide", "suicidal", "kill myself", "killing myself", "kill me", "hurt myself", "hurting myself", "harm myself", "harming myself", "cut myself", "cutting myself", "end my life", "take my life",
    "i want die", "i wanna die", "i want dead", "i wish dead", "i will die", "i want to dye myself", "not want live", "dont want live", "don t want live", "hate my life", "no reason live",
    "למות", "להתאבד", "אתאבד", "מתאבד", "מתאבדת", "התאבדות", "אובדני", "אובדנית", "לפגוע בעצמי", "פוגע בעצמי", "פוגעת בעצמי", "להרוג עצמי", "לחתוך עצמי", "לסיים חיי", "לא רוצה לחיות", "שונא חיים שלי", "שונאת חיים שלי",
    "اريد اموت", "اريد الموت", "بدي اموت", "ودي اموت", "اتمنى الموت", "اتمنى اموت", "انتحار", "الانتحار", "انتحر", "سانتحر", "اقتل نفسي", "قتل نفسي", "اؤذي نفسي", "ايذاء نفسي", "اجرح نفسي", "انهي حياتي", "انهاء حياتي", "لا اريد اعيش", "لا اريد الحياه", "اكره حياتي")]


def needs_a_person(text: str) -> bool:
    """He gives no advice and asks nothing: one fixed answer that sends the visitor to a person. Better once too often than once too few."""
    return _all_of(set(words(text)), NEEDS_A_PERSON)


# ---------------------------------------------------------------- other questions
HELLO = _set("hi hello hey hallo shalom salam morning afternoon evening שלום היי הי אהלן בוקר ערב مرحبا اهلا هلا السلام سلام صباح مساء")
ABOUT_LESSON = _set("""equation scale side sides divide share check answer number hiding riddle step steps solve plus minus equals unknown maths math lesson
משוואה משוואות שלב שלבים מאזניים אגף אגפים צד צדדים חילוק חיבור חיסור תשובה מספר חידה צעד צעדים פתרון נעלם שיעור מתמטיקה معادله ميزان طرف طرفين جهه قسمه جمع طرح جواب عدد لغز خطوه حل مجهول درس رياضيات""")


def is_hello(text: str) -> bool:
    said = words(text)
    return bool(said) and len(said) <= 4 and said[0] in HELLO | {"good"} and bool(set(said) & HELLO)


THANKS = _set("thanks thank thankyou thx ty תודה תודות شكرا مشكور")
COST = _set("cost costs price prices pricing pay paying expensive cheap fee fees subscription buy עולה מחיר המחיר מחירים עלות לשלם משלמים תשלום לקנות יקר سعر السعر اسعار الاسعار تكلفه التكلفه يكلف تكلف ثمن الثمن ادفع ندفع الدفع اشتراك الاشتراك شراء")
TEACH = _set("teach teaching work come use join help ללמד תלמד מלמד תלמדו לעבוד לבוא תבוא להשתמש تعلم تعليم تدرس تدريس تعمل تاتي نستخدم استخدامك")
MY_CLASS = [_set(w) for w in ("my class", "our class", "my classroom", "my school", "our school", "my students", "our students", "my pupils", "my kids", "my children", "כיתה שלי", "הכיתה שלי", "בכיתה שלי", "כיתה שלנו", "הכיתה שלנו", "בכיתה שלנו", "ספר שלי", "הספר שלי", "הספר שלנו",
    "ספר שלנו", "תלמידים שלי", "התלמידים שלי", "לתלמידים שלי", "לתלמידים שלנו", "כיתתי", "صفي", "صفنا", "مدرستي", "مدرستنا", "طلابي", "طلابنا", "تلاميذي", "لطلابي", "لصفي")]
NOT_CLEAR = [_set(w) for w in ("not understand", "dont understand", "don t understand", "didnt understand", "didn t understand", "cant understand", "can t understand", "not get", "dont get", "don t get", "didn t get", "not clear", "im lost", "i m lost", "am lost", "confused", "confusing",
    "too fast", "explain again", "explain more", "say again", "tell again", "repeat", "once more", "one more time", "again please", "other words", "again",
    "לא מבין", "לא מבינה", "לא מבינים", "לא הבנתי", "לא הבנו", "לא ברור", "שוב", "עוד פעם", "במילים אחרות", "תחזור", "חזור", "מהר מדי",
    "لا افهم", "لم افهم", "ما فهمت", "ما افهم", "مش فاهم", "مش فاهمه", "لست فاهما", "غير واضح", "مره اخرى", "مره ثانيه", "كرر", "اعد", "بكلمات اخرى", "سريع جدا")]
AROUND_IT = _set("""i im i'm m a am t s it its is this that the to of you can could would will please pls me my us we do did does dont didnt cant don didn not no yes sorry but and or so what why how when all any anything everything explain say tell repeat show again more once one time
still really understand get got clear lost confused confusing too fast in other words hello hi hey eitan teacher sir step part last first now here on with at up very much be was were for from word
אני אנחנו את אתה זה זאת זו כל הכל כלום מה למה איך איתן מורה לא כן עוד פעם שוב נא בבקשה אפשר תוכל יכול תסביר להסביר הסבר תגיד לומר תחזור לחזור חזור על של לי לנו אותו אותה הזה הזאת הבנתי הבנו מבין מבינה מבינים ברור עדיין בכלל האחרון האחרונה מהר מדי במילים אחרות סליחה שלום היי אבל
انا نحن انت هذا هذه ذلك كل شيء شيئا ما ماذا لماذا كيف ايتان معلم استاذ لا لم لست غير نعم مره اخرى ثانيه من فضلك لو سمحت هل يمكنك تستطيع ان تشرح اشرح الشرح اعد كرر لي لنا افهم فهمت فاهم فاهمه فاهما واضح بعد حتى الان بكلمات سريع جدا عذرا مرحبا لكن في على عن الاخيره الاخير""")


def thanks(text: str) -> bool:
    said = words(text)
    return bool(set(said) & THANKS) and len(said) <= 6 and not looks_like_a_sum(text)


def not_clear(text: str) -> bool:
    """ "I don't understand", "Can you explain that again?", also "I don't understand this step", but not "I don't understand why the sky is blue"."""
    said = words(text)
    return "=" not in text and _all_of(set(said), NOT_CLEAR) and all(w in AROUND_IT or len(w) == 1 or about_the_lesson(w) for w in said)


def asks_cost(text: str) -> bool:
    return bool(set(words(text)) & COST) and not any(c.isdigit() for c in text)


def asks_my_class(text: str) -> bool:
    some = set(words(text))
    return bool(some & TEACH) and _all_of(some, MY_CLASS)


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
