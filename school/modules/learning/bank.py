"""The practice topics and questions of mathematics, class 8, in English, Hebrew and Arabic. Written by UAvatar for practice; every key was worked out
with SymPy in the tests. The source is the practice chapter of module 4 ("Solving equations", written by UAvatar)."""
from __future__ import annotations

TOPICS = {
    "equations.balance": {"en": "Balance and equality", "he": "מאזניים ושוויון", "ar": "الميزان والمساواة"},
    "equations.one_step": {"en": "One-step equations", "he": "משוואות בצעד אחד", "ar": "معادلات بخطوة واحدة"},
    "equations.two_step": {"en": "Two-step equations", "he": "משוואות בשני צעדים", "ar": "معادلات بخطوتين"},
    "equations.words": {"en": "Word problems", "he": "בעיות מילוליות", "ar": "مسائل كلامية"},
}
SOURCE = {"en": "Practice chapter “Solving equations”, page 1", "he": "פרק התרגול „פתרון משוואות”, עמוד 1", "ar": "فصل التدريب «حل المعادلات»، صفحة 1"}

# (topic, kind, level, marks, key that is the same in every language, {language: (text, what the student sees besides the text, key of this language)})
QUESTIONS: list[tuple[str, str, int, int, dict, dict]] = [
    ("equations.balance", "one", 1, 1, {"right": 1}, {
        "en": ("A balance has 3 kg on the left and x + 1 kg on the right. It is level. What is x?", {"options": ["1", "2", "3", "4"]}, {}),
        "he": ("על מאזניים יש 3 ק״ג משמאל ו־x + 1 ק״ג מימין. המאזניים מאוזנים. מה x?", {"options": ["1", "2", "3", "4"]}, {}),
        "ar": ("على الميزان 3 كغ في اليسار و x + 1 كغ في اليمين. الميزان متوازن. ما قيمة x؟", {"options": ["1", "2", "3", "4"]}, {})}),
    ("equations.balance", "picture", 1, 1, {"right": 1}, {
        "en": ("Which picture shows a balance that is level?", {"options": ["balance_left", "balance_level", "balance_right"]}, {}),
        "he": ("באיזו תמונה המאזניים מאוזנים?", {"options": ["balance_left", "balance_level", "balance_right"]}, {}),
        "ar": ("أي صورة تُظهر ميزانًا متوازنًا؟", {"options": ["balance_left", "balance_level", "balance_right"]}, {})}),
    ("equations.one_step", "number", 1, 1, {"value": "5"}, {
        "en": ("Solve: x + 7 = 12", {}, {}), "he": ("פתרו: x + 7 = 12", {}, {}), "ar": ("حُلّ: x + 7 = 12", {}, {})}),
    ("equations.one_step", "number", 1, 1, {"value": "7"}, {
        "en": ("Solve: 4x = 28", {}, {}), "he": ("פתרו: 4x = 28", {}, {}), "ar": ("حُلّ: 4x = 28", {}, {})}),
    ("equations.one_step", "one", 2, 1, {"right": 0}, {
        "en": ("What do you do to both sides to solve x − 9 = 4?", {"options": ["Add 9", "Subtract 9", "Multiply by 9", "Divide by 9"]}, {}),
        "he": ("מה עושים לשני האגפים כדי לפתור x − 9 = 4?", {"options": ["מוסיפים 9", "מחסירים 9", "כופלים ב־9", "מחלקים ב־9"]}, {}),
        "ar": ("ماذا نفعل بطرفي المعادلة لنحلّ x − 9 = 4؟", {"options": ["نضيف 9", "نطرح 9", "نضرب في 9", "نقسم على 9"]}, {})}),
    ("equations.two_step", "number", 2, 1, {"value": "5"}, {
        "en": ("Solve: 3x + 5 = 20", {}, {}), "he": ("פתרו: 3x + 5 = 20", {}, {}), "ar": ("حُلّ: 3x + 5 = 20", {}, {})}),
    ("equations.two_step", "number", 2, 1, {"value": "7"}, {
        "en": ("Solve: 2x − 3 = 11", {}, {}), "he": ("פתרו: 2x − 3 = 11", {}, {}), "ar": ("حُلّ: 2x − 3 = 11", {}, {})}),
    ("equations.two_step", "many", 2, 1, {"right": [0, 1, 3]}, {
        "en": ("Which equations have the solution x = 4? Choose all of them.", {"options": ["2x + 1 = 9", "3x − 2 = 10", "x + 4 = 9", "5x = 20"]}, {}),
        "he": ("לאילו משוואות הפתרון הוא x = 4? בחרו את כולן.", {"options": ["2x + 1 = 9", "3x − 2 = 10", "x + 4 = 9", "5x = 20"]}, {}),
        "ar": ("أيّ المعادلات حلّها x = 4؟ اختر كلّها.", {"options": ["2x + 1 = 9", "3x − 2 = 10", "x + 4 = 9", "5x = 20"]}, {})}),
    ("equations.one_step", "match", 2, 3, {"pairs": [1, 2, 0]}, {
        "en": ("Match each equation with its solution.", {"left": ["x + 3 = 10", "x − 2 = 6", "5x = 15"], "right": ["3", "7", "8"]}, {}),
        "he": ("התאימו כל משוואה לפתרון שלה.", {"left": ["x + 3 = 10", "x − 2 = 6", "5x = 15"], "right": ["3", "7", "8"]}, {}),
        "ar": ("صِل كل معادلة بحلّها.", {"left": ["x + 3 = 10", "x − 2 = 6", "5x = 15"], "right": ["3", "7", "8"]}, {})}),
    ("equations.two_step", "text", 3, 2, {}, {
        "en": ("Explain in one or two sentences how you solve 3x + 5 = 20.", {}, {"ideas": [
            {"says": "Subtract 5 from both sides", "words": ["subtract 5", "subtracted 5", "subtracting 5", "minus 5", "take away 5", "take 5 away", "- 5", "− 5"]},
            {"says": "Divide both sides by 3", "words": ["divide by 3", "divided by 3", "divide both sides by 3", "/ 3", "÷ 3"]}]}),
        "he": ("הסבירו במשפט או שניים איך פותרים 3x + 5 = 20.", {}, {"ideas": [
            {"says": "מחסירים 5 משני האגפים", "words": ["מחסירים 5", "נחסר 5", "מורידים 5", "פחות 5", "- 5", "− 5"]},
            {"says": "מחלקים את שני האגפים ב־3", "words": ["מחלקים ב־3", "מחלקים ב-3", "מחלקים ב3", "מחלקים ב 3", "נחלק ב־3", "נחלק ב-3", "חלקי 3", "/ 3", "÷ 3"]}]}),
        "ar": ("اشرح في جملة أو جملتين كيف تحلّ 3x + 5 = 20.", {}, {"ideas": [
            {"says": "نطرح 5 من الطرفين", "words": ["نطرح 5", "اطرح 5", "طرح 5", "ناقص 5", "- 5", "− 5"]},
            {"says": "نقسم الطرفين على 3", "words": ["نقسم على 3", "اقسم على 3", "نقسم الطرفين على 3", "قسمة على 3", "/ 3", "÷ 3"]}]})}),
    ("equations.words", "number", 3, 2, {"value": "5"}, {
        "en": ("Dana buys 3 notebooks and a pen. The pen costs 4 coins, and she pays 19 coins in all. How many coins does one notebook cost?", {}, {}),
        "he": ("דנה קונה 3 מחברות ועט. העט עולה 4 מטבעות, ובסך הכול היא משלמת 19 מטבעות. כמה מטבעות עולה מחברת אחת?", {}, {}),
        "ar": ("تشتري دانة 3 دفاتر وقلمًا. ثمن القلم 4 قطع نقدية، وتدفع 19 قطعة نقدية في المجموع. كم قطعة نقدية ثمن الدفتر الواحد؟", {}, {})}),
    ("equations.two_step", "number", 3, 2, {"value": "5"}, {
        "en": ("Solve: 5(x − 2) = 15", {}, {}), "he": ("פתרו: 5(x − 2) = 15", {}, {}), "ar": ("حُلّ: 5(x − 2) = 15", {}, {})}),
    ("equations.words", "one", 2, 1, {"right": 0}, {
        "en": ("A number times 4, plus 6, is 30. Which equation shows this?", {"options": ["4x + 6 = 30", "4(x + 6) = 30", "x + 4 + 6 = 30", "6x + 4 = 30"]}, {}),
        "he": ("מספר כפול 4, ועוד 6, שווה 30. איזו משוואה מתארת זאת?", {"options": ["4x + 6 = 30", "4(x + 6) = 30", "x + 4 + 6 = 30", "6x + 4 = 30"]}, {}),
        "ar": ("عدد مضروب في 4، زائد 6، يساوي 30. أيّ معادلة تُعبّر عن ذلك؟", {"options": ["4x + 6 = 30", "4(x + 6) = 30", "x + 4 + 6 = 30", "6x + 4 = 30"]}, {})}),
    ("equations.balance", "number", 2, 1, {"value": "2x + 3"}, {
        "en": ("Write the left side as a formula: two bags of x, and three more.", {}, {}),
        "he": ("כתבו את הצד השמאלי כביטוי: שתי שקיות של x, ועוד שלוש.", {}, {}),
        "ar": ("اكتب الطرف الأيسر كتعبير: كيسان في كلٍّ منهما x، وثلاثة أخرى.", {}, {})}),
]


def seed(c, school_id: str, subject_id: str, made_by: str | None, grade: int = 8) -> dict[str, str]:
    """Puts the practice topics and the approved practice questions into one school, once. Returns {topic code: topic id}."""
    from psycopg.types.json import Jsonb

    ids = {}
    for code, names in TOPICS.items():
        row = c.execute("""insert into learning.topic (school_id, subject_id, code, grade, names) values (%s, %s, %s, %s, %s)
                           on conflict (school_id, subject_id, code) do update set names = excluded.names returning id""",
                        (school_id, subject_id, code, grade, Jsonb(names))).fetchone()
        ids[code] = str(row["id"])
    if c.execute("select 1 from learning.question where made_how = 'practice' limit 1").fetchone():
        return ids
    for topic, kind, level, marks, key, languages in QUESTIONS:
        for language, (text, body, own_key) in languages.items():
            c.execute("""insert into learning.question (school_id, topic_id, kind, level, language, text, body, key, marks, source, state, made_how, made_by, approved_by, approved_at)
                         values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'approved', 'practice', %s, %s, now())""",
                      (school_id, ids[topic], kind, level, language, text, Jsonb(body), Jsonb(key | own_key), marks, SOURCE[language], made_by, made_by))
    return ids
