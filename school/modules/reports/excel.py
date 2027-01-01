"""The reports as files for Excel, in the language of the page. The words are the same as on the pages (texts/*.json of the pages) and in
school/modules/languages/words.json; Hebrew and Arabic are a first version that native speakers still check (task 7.6)."""
from __future__ import annotations

from datetime import date

from school.languages import RIGHT_TO_LEFT
from . import xlsx

WORDS = {
    "en": {"student": "Report of a student", "class": "Report of a class", "subject": "Report of a subject", "school": "Report of the school",
           "trustee": "Totals for the trustee", "day": "Report of the day", "summary": "Summary", "topics": "Topics", "lessons": "Lessons", "weeks": "Weeks",
           "students": "Students", "classes": "Classes", "subjects": "Subjects", "what": "What", "value": "Number", "name": "Name", "subject_": "Subject",
           "topic": "Topic", "answers": "Answers", "right": "Right", "wrong": "Wrong", "waiting": "Waiting for a mark", "paper": "On paper, without a mark here", "share": "Share right (%)", "level": "Level (%)",
           "state": "State", "date": "Date", "lesson": "Lesson", "class_": "Class", "teacher": "Teacher", "present": "Present", "there": "There", "held": "Lessons held",
           "expected": "Places in lessons", "enrolled": "Students in the class", "hands": "Hands raised", "questions": "Questions asked", "homework": "Homework done",
           "week": "Week from", "starts": "Starts", "minutes": "Minutes", "missing": "Not there", "explain": "Needs another explanation", "attendance": "Attendance (%)",
           "sure": "Sure", "on_the_way": "On the way", "more_practice": "More practice", "too_few": "Too few to say", "reached": "Goal reached", "yes": "Yes", "no": "No", "at_home": "Quizzes at home", "own_practice": "Practice of his own (only in this report)",
           "hidden": "Fewer than 10 students: not shown", "practice": "Practice data: invented names and answers", "rule": "The level of a topic is the share of right answers among the last 10 marked answers in it. With fewer than 5 answers we say: too few to say.",
           "more_practice_n": "Topics with more practice", "sure_n": "Topics sure", "period": "Time", "all": "All",
           "made": "Made", "by": "By", "about": "Report on", "level_": "Level", "all_until": "Everything up to {end}", "counted": "Lessons counted", "left": "Left the school on",
           "level.teacher": "My lessons", "level.class": "Class in charge", "level.school": "Principal", "level.trustee": "Trustee", "zone": "time of the school",
           "trustee_rule": "Only days that are over, only answers in lessons. A lesson with fewer than 10 students counts only together with others of its day; a day with fewer than 10 is left out."},
    "he": {"student": "דוח תלמיד", "class": "דוח כיתה", "subject": "דוח מקצוע", "school": "דוח בית הספר",
           "trustee": "סיכומים לנאמן בית הספר", "day": "דוח יומי", "summary": "סיכום", "topics": "נושאים", "lessons": "שיעורים", "weeks": "שבועות",
           "students": "תלמידים", "classes": "כיתות", "subjects": "מקצועות", "what": "מה", "value": "מספר", "name": "שם", "subject_": "מקצוע",
           "topic": "נושא", "answers": "תשובות", "right": "נכונות", "wrong": "שגויות", "waiting": "מחכות לציון", "paper": "על נייר, בלי ציון כאן", "share": "נכונות (%)", "level": "רמה (%)",
           "state": "מצב", "date": "תאריך", "lesson": "שיעור", "class_": "כיתה", "teacher": "מורה", "present": "נוכחים", "there": "נוכחות", "held": "שיעורים שהתקיימו",
           "expected": "מקומות בשיעורים", "enrolled": "תלמידים בכיתה", "hands": "הצבעות", "questions": "שאלות שנשאלו", "homework": "שיעורי בית שהוגשו",
           "week": "שבוע מתאריך", "starts": "התחלה", "minutes": "דקות", "missing": "לא נכחו", "explain": "צריך הסבר נוסף", "attendance": "נוכחות (%)",
           "sure": "בשליטה", "on_the_way": "בדרך", "more_practice": "צריך עוד תרגול", "too_few": "מוקדם לומר", "reached": "היעד הושג", "yes": "כן", "no": "לא", "at_home": "בחנים בבית", "own_practice": "תרגול עצמי (רק בדוח הזה)",
           "hidden": "פחות מ־10 תלמידים: לא מוצג", "practice": "נתוני תרגול: שמות ותשובות מומצאים", "rule": "רמת נושא היא חלק התשובות הנכונות מתוך 10 התשובות הבדוקות האחרונות בו. עם פחות מ־5 תשובות אנחנו אומרים: מוקדם לומר.",
           "more_practice_n": "נושאים לתרגול נוסף", "sure_n": "נושאים בשליטה", "period": "זמן", "all": "הכול",
           "made": "הופק", "by": "על ידי", "about": "דוח על", "level_": "רמה", "all_until": "הכול עד {end}", "counted": "שיעורים שנספרו", "left": "עזב את בית הספר ב־",
           "level.teacher": "השיעורים שלי", "level.class": "מחנך הכיתה", "level.school": "מנהל בית הספר", "level.trustee": "נאמן", "zone": "שעון בית הספר",
           "trustee_rule": "רק ימים שהסתיימו, רק תשובות בשיעורים. שיעור עם פחות מ־10 תלמידים נספר רק יחד עם שיעורים אחרים של אותו יום; יום עם פחות מ־10 לא נספר."},
    "ar": {"student": "تقرير طالب", "class": "تقرير صف", "subject": "تقرير مادة", "school": "تقرير المدرسة",
           "trustee": "مجاميع لأمين المدرسة", "day": "التقرير اليومي", "summary": "ملخص", "topics": "المواضيع", "lessons": "الدروس", "weeks": "الأسابيع",
           "students": "الطلاب", "classes": "الصفوف", "subjects": "المواد", "what": "ماذا", "value": "العدد", "name": "الاسم", "subject_": "المادة",
           "topic": "الموضوع", "answers": "الإجابات", "right": "صحيحة", "wrong": "خاطئة", "waiting": "تنتظر الدرجة", "paper": "على الورق، بلا درجة هنا", "share": "الصحيحة (%)", "level": "المستوى (%)",
           "state": "الحالة", "date": "التاريخ", "lesson": "الدرس", "class_": "الصف", "teacher": "المعلّم", "present": "الحاضرون", "there": "الحضور", "held": "الدروس المنعقدة",
           "expected": "المقاعد في الدروس", "enrolled": "طلاب الصف", "hands": "رفع اليد", "questions": "الأسئلة المطروحة", "homework": "الواجبات المنجزة",
           "week": "الأسبوع من", "starts": "البداية", "minutes": "الدقائق", "missing": "الغائبون", "explain": "يحتاج إلى شرح إضافي", "attendance": "الحضور (%)",
           "sure": "متمكّن", "on_the_way": "في الطريق", "more_practice": "يحتاج إلى تمرين أكثر", "too_few": "من المبكر القول", "reached": "تحقّق الهدف", "yes": "نعم", "no": "لا", "at_home": "اختبارات في البيت", "own_practice": "تمرين ذاتي (في هذا التقرير فقط)",
           "hidden": "أقل من 10 طلاب: لا يُعرض", "practice": "بيانات تدريبية: أسماء وإجابات مختلَقة", "rule": "مستوى الموضوع هو نسبة الإجابات الصحيحة من آخر 10 إجابات مصحَّحة فيه. مع أقل من 5 إجابات نقول: من المبكر القول.",
           "more_practice_n": "مواضيع لتمرين أكثر", "sure_n": "مواضيع متمكّن منها", "period": "الفترة", "all": "الكل",
           "made": "أُعدّ في", "by": "بواسطة", "about": "تقرير عن", "level_": "المستوى", "all_until": "الكل حتى {end}", "counted": "الدروس المحسوبة", "left": "غادر المدرسة في",
           "level.teacher": "دروسي", "level.class": "مربّي الصف", "level.school": "مدير المدرسة", "level.trustee": "أمين المدرسة", "zone": "بتوقيت المدرسة",
           "trustee_rule": "الأيام المنتهية فقط، والإجابات في الدروس فقط. الدرس الذي فيه أقل من 10 طلاب يُحسب فقط مع دروس أخرى من يومه؛ واليوم الذي فيه أقل من 10 لا يُحسب."},
}


# The names of the topics of the practice lesson, as on the pages; other topics keep the name that module 5 gave them.
TOPICS = {"he": {"equations.balance": "שמירה על איזון במשוואה", "equations.one_step": "משוואות בצעד אחד", "equations.two_step": "משוואות בשני צעדים"},
          "ar": {"equations.balance": "الحفاظ على توازن المعادلة", "equations.one_step": "معادلات بخطوة واحدة", "equations.two_step": "معادلات بخطوتين"}}


def _pct(share: float | None) -> int | None:
    return None if share is None else round(share * 100)


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def _state(w: dict, topic: dict) -> str:
    return w["explain"] if topic.get("explain_again") else w["reached"] if topic.get("reached") else ""


def _period(w: dict, p: dict) -> str:
    """The period in words: one day, from - to, or everything up to a day."""
    end = p["until"] or p["made_local"][:10]
    if p["since"] and p["since"] == end:
        return end
    return f"{p['since']} – {end}" if p["since"] else w["all_until"].format(end=end)


def sheets(kind: str, report: dict, language: str, who: str = "") -> tuple[str, bytes]:
    """The file name and the bytes of the .xlsx for one report. The first lines of the first sheet, and the file name, say what it is about, which level,
    which period and when it was made (at the school's clock)."""
    w = WORDS.get(language, WORDS["en"])
    own = TOPICS.get(language, {})
    named = lambda x: own.get(x.get("code", ""), x["name"])  # noqa: E731
    t = report.get("totals", {})
    p = report["period"]
    out: list[tuple[str, list[list]]] = []
    if kind == "student":
        s = report["student"]
        out.append((w["summary"], [[w["what"], w["value"]], [w["name"], s["name"]], [w["class_"], s["classes"]], *([[w["left"], _day(s["left_on"])]] if s.get("left_on") else []),
                                   [w["answers"], t["answers"]], [w["right"], t["right"]], [w["wrong"], t["wrong"]], [w["waiting"], t["waiting"]], [w["paper"], t["paper"]], [w["share"], _pct(t["share"])],
                                   [w["held"], t["held"]], [w["present"], t["present"]], [w["hands"], t["hands"]], [w["questions"], t["questions"]], *([[w["homework"], t["homework"]]] if t["homework"] is not None else [])]))
        out.append((w["topics"], [[w["subject_"], w["topic"], w["answers"], w["right"], w["wrong"], w["waiting"], w["paper"], w["level"], w["state"]],
                                  *[[sub["name"], named(x), x["answers"], x["right"], x["wrong"], x["waiting"], x["paper"], _pct(x["level"]), w[x["word"]]] for sub in report["subjects"] for x in sub["topics"]]]))
        out.append((w["lessons"], [[w["date"], w["subject_"], w["lesson"], w["there"], w["answers"], w["right"], w["wrong"]],
                                   *[[_day(x["day"]), x["subject"], x["lesson"], w["yes"] if x["present"] else w["no"], x["answers"], x["right"], x["wrong"]] for x in report["lessons"]],
                                   *[[w[key], "", "", "", x["answers"], x["right"], x["wrong"]] for key, x in (("at_home", report["home"]), ("own_practice", report["own"])) if x["answers"]]]))
        name = s["name"]
    elif kind == "class":
        k, given = report["class"], t["homework"] is not None  # homework: only where some was given
        out.append((w["summary"], [[w["what"], w["value"]], [w["class_"], k["name"]], [w["enrolled"], k["students"]], [w["answers"], t["answers"]], [w["right"], t["right"]],
                                   [w["wrong"], t["wrong"]], [w["share"], _pct(t["share"])], [w["held"], t["held"]], [w["present"], t["present"]], [w["expected"], t["expected"]],
                                   [w["hands"], t["hands"]], [w["questions"], t["questions"]], *([[w["homework"], t["homework"]]] if given else [])]))
        out.append((w["students"], [[w["name"], w["present"], w["held"], w["answers"], w["right"], w["wrong"], w["share"], w["hands"], w["questions"], *([w["homework"]] if given else []), w["sure_n"],
                                     w["more_practice_n"], w["left"]],
                                    *[[x["name"], x["present"], x["held"], x["answers"], x["right"], x["wrong"], _pct(x["share"]), x["hands"], x["questions"], *([x["homework"]] if given else []), x["sure"],
                                       x["more_practice"], _day(x.get("left_on"))] for x in report["students"]]]))
        out.append(_topics(w, report["topics"], named))
        out.append(_lessons(w, report["lessons"], report["home"]))
        name = k["name"]
    elif kind == "subject":
        out.append((w["classes"], [[w["class_"], w["enrolled"], w["held"], w["present"], w["expected"], w["answers"], w["right"], w["wrong"], w["share"]],
                                   *[[x["name"], x["students"], x["held"], x["present"], x["expected"], x["answers"], x["right"], x["wrong"], _pct(x["share"])] for x in report["classes"]]]))
        out.append(_topics(w, report["topics"], named))
        name = report["subject"]["name"]
    elif kind == "school":
        out.append((w["classes"], [[w["class_"], w["enrolled"], w["held"], w["present"], w["expected"], w["answers"], w["right"], w["wrong"], w["share"], w["explain"], w["reached"]],
                                   *[[x["name"], x["students"], x["held"], x["present"], x["expected"], x["answers"], x["right"], x["wrong"], _pct(x["share"]), x["explain_again"], x["reached"]]
                                     for x in report["classes"]]]))
        out.append((w["subjects"], [[w["subject_"], w["students"], w["answers"], w["right"], w["wrong"], w["share"]],
                                    *[[x["name"], x["students"], x["answers"], x["right"], x["wrong"], _pct(x["share"])] for x in report["subjects"]]]))
        out.append(_topics(w, report["topics"], named))
        name = report["school"]
    elif kind == "trustee":
        out.append((w["summary"], [[w["what"], w["students"], w["held"], *_guarded_head(w)], [report["school"], t["students"], t["held"], *_guarded(w, t)]]))
        out.append((w["classes"], [[w["class_"], w["enrolled"], w["held"], *_guarded_head(w)], *[[x["name"], x["students"], x["held"], *_guarded(w, x)] for x in report["classes"]]]))
        out.append((w["subjects"], [[w["subject_"], w["held"], *_guarded_head(w)], *[[x["name"], x["held"], *_guarded(w, x)] for x in report["subjects"]]]))
        out.append((w["topics"], [[w["topic"], w["subject_"], w["share"], w["state"]], *[[named(x), x["subject"], _pct(x["share"]), _state(w, x)] for x in report["topics"]]]))
        name = report["school"]
    elif report["level"] == "trustee":  # the day, totals only
        out.append((w["summary"], [[w["what"], w["lessons"], *_guarded_head(w)], [_day(report["day"]), t["lessons"], *_guarded(w, t)]]))
        out.append((w["classes"], [[w["class_"], w["lessons"], *_guarded_head(w)], *[[x["name"], x["lessons"], *_guarded(w, x)] for x in report["classes"]]]))
        name = report["school"]
    else:  # the day
        out.append((w["summary"], [[w["what"], w["value"]], [w["date"], _day(report["day"])], [w["lessons"], t["lessons"]],
                                   *[[w[k], t[k]] for k in ("enrolled", "present", "answers", "right", "wrong")], [w["share"], _pct(t["share"])]]))
        out.append((w["classes"], [[w["class_"], w["lessons"], w["enrolled"], w["present"], w["answers"], w["right"], w["wrong"], w["share"], w["explain"]],
                                   *[[x["name"], x["lessons"], x["enrolled"], x["present"], x["answers"], x["right"], x["wrong"], _pct(x["share"]),
                                      ", ".join(named(e) for e in x["explain_again"])] for x in report["classes"]]]))
        if report.get("lessons"):
            out.append((w["lessons"], [[w["class_"], w["subject_"], w["lesson"], w["teacher"], w["starts"], w["minutes"], w["enrolled"], w["present"], w["answers"], w["right"], w["wrong"],
                                        w["hands"], w["questions"], w["explain"], *([w["missing"]] if "missing" in report["lessons"][0] else [])],
                                       *[[x["class"], x["subject"], x["lesson"], x["teacher"], x["starts"], x["minutes"], x["enrolled"], x["present"], x["answers"], x["right"], x["wrong"],
                                          x["hands"], x["questions"], ", ".join(named(e) for e in x["explain_again"]), *([", ".join(x["missing"])] if "missing" in x else [])]
                                         for x in report["lessons"]]]))
        name = who if report["level"] in ("teacher", "class") else report["school"]
    if kind != "day" and report.get("weeks"):
        out.append((w["weeks"], [[w["week"], w["answers"], w["right"], w["wrong"], w["share"]],
                                 *[[_day(x["week"]), x["answers"], x["right"], x["wrong"], _pct(x["share"])] for x in report["weeks"]]]))
    level = w[f"level.{report['level']}"] if kind == "day" else ""
    period = _period(w, p)
    made = f"{p['made_local']} ({w['zone']}, {p.get('offset') or p['zone']})"
    info = [[w[kind]], [w["about"], name], *([[w["level_"], level]] if level else []), [w["period"], period], [w["made"], made], [w["by"], who],
            *([[w["practice"]]] if report.get("practice") else []), [w["trustee_rule"] if kind == "trustee" or report.get("level") == "trustee" else w["rule"]]]
    stem = " - ".join(x for x in (w[kind], name, level, period, f"{w['made']} {p['made_local'].replace(':', '.')}") if x)
    return f"{stem}.xlsx", xlsx.workbook(out, rtl=language in RIGHT_TO_LEFT, info=info)


def _guarded_head(w: dict) -> list[str]:
    return [w["state"], w["counted"], w["attendance"], w["answers"], w["right"], w["wrong"], w["share"]]


def _guarded(w: dict, x: dict) -> list:
    """A block of the trustee: its numbers, or under "State" only the words "fewer than 10"."""
    if not x.get("shown"):
        return [w["hidden"]]
    return ["", x["counted"], _pct(x["attendance"]), x["answers"], x["right"], x["wrong"], _pct(x["share"])]


def _topics(w: dict, topics: list[dict], named) -> tuple[str, list[list]]:
    return (w["topics"], [[w["subject_"], w["topic"], w["students"], w["answers"], w["right"], w["wrong"], w["share"], w["sure"], w["on_the_way"], w["more_practice"], w["too_few"], w["state"]],
                          *[[x["subject"], named(x), x["students"], x["answers"], x["right"], x["wrong"], _pct(x["share"]), x["sure"], x["on_the_way"], x["more_practice"], x["too_few"],
                             _state(w, x)] for x in topics]])


def _lessons(w: dict, lessons: list[dict], home: dict) -> tuple[str, list[list]]:
    """The lessons of a class, and under them one line for the quizzes at home: together they are the total of the summary."""
    return (w["lessons"], [[w["date"], w["subject_"], w["lesson"], w["teacher"], w["present"], w["enrolled"], w["answers"], w["right"], w["wrong"]],
                           *[[_day(x["day"]), x["subject"], x["lesson"], x["teacher"], x["present"], x["enrolled"], x["answers"], x["right"], x["wrong"]] for x in lessons],
                           *([[w["at_home"], "", "", "", "", "", home["answers"], home["right"], home["wrong"]]] if home["answers"] else [])])
