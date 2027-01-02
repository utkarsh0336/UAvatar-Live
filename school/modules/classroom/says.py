"""What the AI teacher says around a lesson, in the three languages. All of it is spoken together with the lesson (voice.py), so in a class it comes at once and in his voice.
Sentences with {name} are spoken live, and only for a student whose name he may say (PDF 6.2)."""
from __future__ import annotations

import re

# What he says before an answer. With a name only when the student signed in or the teacher said yes (PDF 6.2); otherwise in a friendly form without a name.
GREETING = {"en": ("Good question, {name}.", "Good question, thank you for asking."), "he": ("שאלה טובה, {name}.", "שאלה טובה, תודה ששאלת."),
            "ar": ("سؤال جيد يا {name}.", "سؤال جيد، شكرًا لأنك سألت.")}
AGAIN = {"en": "Of course, once more.", "he": "בטח, עוד פעם.", "ar": "بالتأكيد، مرة أخرى."}
# What he says before an answer when he may not say a name: a sentence that he has a sound for. Without a sound: GREETING.
HELLO = {"en": ("That is an important question.", "Let us look at that together."), "he": ("זו שאלה חשובה.", "בואו נסתכל על זה יחד."), "ar": ("هذا سؤال مهم.", "لننظر إلى ذلك معًا.")}
# A question came in another language than the lesson: he stays in that of the lesson, and the answer in the student's own stands on the student's page.
STAYS = {"en": "I answer in English, the language of our lesson.", "he": "אענה בעברית, השפה של השיעור שלנו.", "ar": "سأجيب بالعربية، لغة درسنا."}
# The answer is only there in another language than the lesson: nobody hears a second language in the middle of it.
ON_YOUR_PAGE = {"en": "The answer is on your page, in the language of the book.", "he": "התשובה מופיעה בדף שלך, בשפה של הספר.", "ar": "الجواب موجود في صفحتك، بلغة الكتاب."}
NOT_SURE = {"en": "I am not sure about that. I will pass your question on to your teacher.", "he": "אני לא בטוח בזה. אעביר את השאלה שלך למורה.",
            "ar": "لست متأكدًا من ذلك. سأنقل سؤالك إلى معلمك."}
# After an answer of a student to his own question (answers.py). Right: praise. Not right: never "wrong", he helps. Not judged: he thanks.
RIGHT = {"en": ("Yes, {name}, that is right.", "Yes, that is right."), "he": ("נכון מאוד, {name}.", "נכון מאוד."), "ar": ("نعم يا {name}، هذا صحيح.", "نعم، هذا صحيح.")}
NOT_YET = {"en": ("Good try, {name}. Let us look at it together.", "Good try. Let us look at it together."), "he": ("ניסיון טוב, {name}. בואו נבדוק יחד.", "ניסיון טוב. בואו נבדוק יחד."),
           "ar": ("محاولة جيدة يا {name}. لننظر إليها معًا.", "محاولة جيدة. لننظر إليها معًا.")}
THANKS = {"en": ("Thank you, {name}. Let us see.", "Thank you. Let us see."), "he": ("תודה, {name}. בואו נראה.", "תודה. בואו נראה."), "ar": ("شكرًا يا {name}. لنرَ معًا.", "شكرًا. لنرَ معًا.")}
# Before he explains something once more for the human teacher: in simpler words, or with one more example.
SIMPLER = {"en": "Let me say that in simpler words.", "he": "אסביר את זה במילים פשוטות יותר.", "ar": "سأشرح ذلك بكلمات أبسط."}
EXAMPLE = {"en": "Here is one more example.", "he": "הנה עוד דוגמה.", "ar": "إليكم مثالًا آخر."}
# The assistant (assistant.py), when the teacher hands over: the same answer of three students or more, and a question that is still open. Nobody is named and nothing is called wrong.
# Hebrew and Arabic: no native speaker has read them yet.
MANY_THINK = {"en": "Some of you wrote: {text}. Many think so at first. Listen to this once more: {again}", "he": "כמה מכם כתבו: {text}. רבים חושבים כך בהתחלה. הקשיבו לזה עוד פעם: {again}",
              "ar": "كتب بعضكم: {text}. كثيرون يظنون ذلك في البداية. استمعوا إلى هذا مرة أخرى: {again}"}
STILL_OPEN = {"en": "One question is still open: {text} Your teacher answers it now.", "he": "עוד שאלה אחת פתוחה: {text} המורה עונה עליה עכשיו.", "ar": "ما زال هناك سؤال مفتوح: {text} يجيب عنه معلمكم الآن."}
SLOWER = {"en": "All right, I will go a little slower.", "he": "בסדר, אדבר קצת יותר לאט.", "ar": "حسنًا، سأتحدث أبطأ قليلًا."}


# What a picture on the phone of a student asks, in words: it stands on the big screen over his answer, and the books are searched with it. The English ones are PICTURES in api.py
ASKED = {"he": {"again": "אפשר לשמוע את זה שוב?", "example": "אפשר לקבל דוגמה?", "not_understood": "לא הבנתי את זה.", "slower": "אפשר לדבר לאט יותר?", "help": "אפשר לקבל עזרה?"},
         "ar": {"again": "هل يمكن أن أسمع ذلك مرة أخرى؟", "example": "هل يمكن أن تعطينا مثالًا؟", "not_understood": "لم أفهم ذلك.", "slower": "هل يمكن التحدث أبطأ؟", "help": "هل يمكن أن أحصل على مساعدة؟"}}


def asked_by(picture: str, language: str) -> str:
    from .api import PICTURES  # noqa: PLC0415
    return ASKED.get(language, PICTURES).get(picture, "")


ONCE_MORE = {"en": r"\b(say|explain|repeat|tell|show)\b.*\b(again|once more|one more time)\b|\brepeat (that|it|this)\b|^(again|once more|one more time|pardon)\b",
             "he": r"(?<!\w)(שוב|עוד פעם|פעם נוספת|לחזור על זה)(?!\w)", "ar": r"(مرة أخرى|مرة اخرى|مرة ثانية|مجدد|كرر|أعد|اعد)"}


def wants_again(text: str, language: str) -> bool:
    """A student only wants to hear the sentence once more ("Can you explain that again, please?"). A longer question with "again" in it is about something: it is answered."""
    text = re.sub("[\u064b-\u0652\u0640]", "", text)  # the short vowels of Arabic: “كرّر” is “كرر”
    return len(text.split()) <= 7 and not any(c.isdigit() or c in "=+" for c in text) and bool(re.search(ONCE_MORE.get(language, ONCE_MORE["en"]), text.lower().strip()))


def one(texts: dict, language: str, name: str = "") -> str:
    """The sentence in the language of the lesson, with the name where he may say it."""
    said = texts.get(language, texts["en"])
    return said if isinstance(said, str) else said[0].format(name=name) if name else said[1]


def always(language: str) -> list[str]:
    """Every sentence without a name, to be spoken together with the lesson."""
    return [*HELLO.get(language, ()), *(one(texts, language) for texts in (GREETING, AGAIN, NOT_SURE, RIGHT, NOT_YET, THANKS, SIMPLER, EXAMPLE, SLOWER))] + (
        [] if language == "en" else [STAYS[language], ON_YOUR_PAGE[language]] if language in STAYS else [])  # in English he says these two live: what was spoken for the English lessons before stays as it is
