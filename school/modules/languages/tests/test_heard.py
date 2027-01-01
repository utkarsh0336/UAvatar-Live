"""100 questions for each language: what they mean is found by the functions of the class. The list was used to repair these functions, so its numbers are no measure for real students."""
from __future__ import annotations

import re

import pytest

from school.languages import CODES
from school.modules.classroom import says, tongue
from school.modules.knowledge import sums
from school.modules.languages import heard
from school.modules.lessons.sample import class8_words as ten


@pytest.mark.parametrize("language", CODES)
def test_the_hundred_questions(language):
    asked = heard.questions(language)
    assert [q["n"] for q in asked] == list(range(1, 101)) and len({q["say"] for q in asked}) == 100
    assert [{k: v for k, v in q.items() if k != "say"} for q in asked] == [{k: v for k, v in q.items() if k != "say"} for q in heard.questions("en")], "the same questions in every language"
    found = heard.count([{"language": language, "n": q["n"], "heard": q["say"]} for q in asked])[language, "", ""]
    assert found.right >= 98 and found.wrong == 0
    assert not [q["say"] for q in asked if q["means"] == "sum" and not heard.right(q, q["say"], language)]


@pytest.mark.parametrize("language", CODES)
def test_a_question_of_another_lesson_gets_no_answer_of_this_one(language):
    for q in heard.questions(language):
        if "lesson" in q or q["means"] == "pass_on":
            assert {heard.meaning(q["say"], language, id) for id in ten.ids() if id != q.get("lesson")} == {"pass_on"}, q["say"]


@pytest.mark.parametrize("language, text, figures, value", [
    ("en", "How much is minus five minus minus three?", "-5 - (-3)", "-2"), ("en", "Solve three x plus five equals twenty", "3x + 5 = 20", "5"), ("en", "What is two hundred and six divided by two?", "206 ÷ 2", "103"),
    ("he", "כמה זה שלוש וחצי?", "", ""), ("he", "פתרו שלוש איקס ועוד חמש שווה עשרים", "3x + 5 = 20", "5"), ("he", "כמה זה 3 כפול 5?", "3 × 5", "15"),
    ("ar", "كم يساوي ثلاثة فاصلة خمسة ضرب اثنين؟", "3.5 × 2", "7"), ("ar", "حل ثلاثة إكس زائد خمسة يساوي عشرين", "3x + 5 = 20", "5")])
def test_a_spoken_sum_in_figures(language, text, figures, value):
    found = tongue.sum_in_figures(text, language)
    assert figures in found if figures else found == text
    assert not value or sums.work_out(found, language)[1].endswith(f"= {value}")


@pytest.mark.parametrize("text", ["2 · (3 + 4)", "What is x squared minus three plus five?", "How much do three books cost?", "Why is three plus five eight?", "What is five?"])
def test_what_is_no_plain_sum_stays_as_it_was_asked(text):
    assert tongue.sum_in_figures(text, "en") == text


def test_the_answer_is_not_again():
    assert not says.wants_again("איך בודקים את התשובה?", "he")  # “התשובה” has “שוב” in it
    assert says.wants_again("אפשר להגיד את זה שוב?", "he") and says.wants_again("كرّر ذلك من فضلك.", "ar") and says.wants_again("كرر ذلك", "ar")


def test_nobody_has_read_the_list_yet_and_it_says_so():
    import json
    assert json.loads(heard.FILE.read_text("utf-8"))["read_by"] == {"he": "", "ar": ""}
    assert not [q["say"] for code in ("he", "ar") for q in heard.questions(code) if re.search("[A-Za-z]", q["say"])]
