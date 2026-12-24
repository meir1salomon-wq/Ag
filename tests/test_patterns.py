"""ביטוי כמו "מעוניינת?" לא מזהה "מעוניין" בגלל האות הסופית. הבדיקה מוודאת שכל ביטוי כזה עובר דרך rx."""

import re
from pathlib import Path

import pytest

from sochen.brain.signals import detect
from sochen.hebrew.parse import find_name
from sochen.hebrew.patterns import rx

SOURCE = Path(__file__).parent.parent / "sochen"
RISKY = re.compile(r"[א-ת]*[כמנפצ](?:[א-ת]\?|\[[א-ת]+\]\?)")


def test_final_letters():
    assert rx("מעוניינת?").search("לא מעוניין תודה") and rx("מעוניינת?").search("מעוניינת")
    assert not rx("ראשונה?(?![א-ת])").search("ראשוני")
    assert rx("תמשיכי?ו?").search("טוב תמשיך") and rx("תמשיכי?ו?").search("תמשיכו")


def test_no_pattern_skips_the_helper():
    wrong = []
    for f in SOURCE.rglob("*.py"):
        for i, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
            if RISKY.search(line) and re.search(r"re\.(compile|search|match|sub|findall)\(", line):
                wrong.append(f"{f.name}:{i}: {line.strip()[:90]}")
    assert not wrong


@pytest.mark.parametrize("said", ["מה אתה מציע?", "מה את מציעה?", "מה אתם מוכרים?", "מה אתה מוכר?", "מה אתם נותנים?"])
def test_what_do_you_offer(said):
    assert "what_offer" in detect(said)


@pytest.mark.parametrize("said,name", [
    ("לא, פשוט תבטלי", None), ("לא, דנה", "דנה"), ("פשוט תבטלי", None), ("יעל מזרחי", "יעל מזרחי"), ("כן, זוהר.", "זוהר"), ("אה, שמי רועי לב", "רועי לב"),
    ("תרשמי יוסי", "יוסי"), ("לא רוצה", None), ("זוהרה, כן", "זוהרה")])
def test_name_when_asked(said, name):
    assert find_name(said, asked=True) == name


def test_a_letter_in_the_middle_of_a_word_is_left_alone():
    assert rx("הכו?ל").search("זה הכל") and rx("הכו?ל").search("זה הכול")
    assert rx("צריכה? לדעת").search("אני צריך לדעת") and rx("צריכה? לדעת").search("אני צריכה לדעת")


def test_no_two_skills_share_a_method_name():
    """כל המיומנויות מתחברות למנהל שיחה אחד. שם זהה בשתיים מהן היה מחליף בשקט את ההתנהגות של אחת בשנייה."""
    from collections import Counter

    from sochen.brain.director import Director
    names = Counter(n for skill in Director.__mro__[1:-1] for n, v in vars(skill).items() if callable(v) or isinstance(v, (staticmethod, classmethod, property)) if not n.startswith("__"))
    assert {n for n, times in names.items() if times > 1} == set()
    assert not {n for n in names if n in vars(Director)}
