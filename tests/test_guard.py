from datetime import datetime

import pytest

from sochen.brain.business import Agent, Business, Offer, Product
from sochen.brain.calendar import Slot
from sochen.brain.guard import Guard
from sochen.brain.state import State
from sochen.hebrew.parse import number_words

NOW = datetime(2026, 12, 23, 11, 0)
B = Business(id="t", name="סטודיו", category="פילאטיס", agent=Agent(), goal="book",
             products=[Product("a", "שיעור ניסיון", 60, "חד פעמי"), Product("b", "מנוי 8 שיעורים", 420, "לחודש", 8, "שיעור")],
             policies=["אפשר לבטל בהודעה של 14 יום מראש."], offers=[Offer("x", "חודש ב-50% הנחה")])


@pytest.mark.parametrize("text,expected", [
    ("ארבע מאות ועשרים שקלים", [420]), ("אלף ארבע מאות ותשעים", [1490]), ("חמישים ושניים וחצי", [52.5]),
    ("שתים עשרה דקות", [12]), ("שלושת אלפים ומאתיים", [3200]), ("עשרים ואחת", [21]), ("1,250 שקלים", [1250]),
    ("מאה ועשרים אלף", [120000]), ("אפשר גם מחר", []),
])
def test_number_words(text, expected):
    assert number_words(text) == expected


@pytest.mark.parametrize("sentence,kind", [
    ("המנוי עולה 420 שקלים לחודש.", None),
    ("זה יוצא 52.5 שקלים לשיעור.", None),
    ("המנוי עולה ארבע מאות ועשרים שקלים.", None),
    ("אני יכולה לתת לך את זה ב-350 שקלים.", "number"),
    ("אפשר לסגור על שלוש מאות שקלים.", "number"),
    ("יש עכשיו 20% הנחה.", "number"),
    ("אתן לך הנחה מיוחדת.", "deal"),
    ("אין לנו הנחות, אבל אפשר להתחיל בשיעור ניסיון.", None),
    ("השיעור הראשון חינם.", "deal"),
    ("המבצע מסתיים היום.", "deal"),
    ("נשארו מקומות אחרונים.", "scarcity"),
    ("לא, אני לא רובוט.", "denial"),
    ("אני נציגה דיגיטלית, לא בן אדם.", None),
    ("מה מספר הכרטיס שלך?", "secret"),
    ("אל תמסרי לי פרטי אשראי, לא צריך.", None),
    ("קבעתי לך פגישה.", "claim"),
    ("שלחתי לך את הפרטים.", "claim"),
    ("אני מבטיחה שהכאב ייעלם.", "promise"),
    ("זה очень טוב.", "script"),
    ("אפשר לבטל בהודעה של 14 יום.", None),
    ("יש לנו 3 מסלולים.", None),
])
def test_guard(sentence, kind):
    v = Guard(B).check(sentence, State(mode="sales"), now=NOW)
    assert (v.kind if v else None) == kind, v


def test_released_offer_and_customer_numbers_are_allowed():
    g, s = Guard(B), State(mode="retention")
    assert g.check("אפשר לתת לך חודש ב-50% הנחה.", s).kind == "number"
    s.released.append("חודש ב-50% הנחה")
    assert g.check("אפשר לתת לך חודש ב-50% הנחה.", s) is None
    assert g.check("הבנתי, 300 שקלים זה התקציב.", s, customer_said="יש לי 300 שקלים") is None


def test_claims_allowed_after_action():
    s = State(mode="sales", actions=[{"kind": "book"}])
    assert Guard(B).check("קבעתי לך פגישה.", s) is None


def test_only_real_slots():
    s = State(mode="sales", slots=[Slot(datetime(2026, 12, 24, 10, 0))])
    g = Guard(B)
    assert g.check("יש מקום מחר בעשר בבוקר, מתאים?", s, now=NOW) is None
    assert g.check("יש מקום מחר בשתיים בצהריים, מתאים?", s, now=NOW).kind == "slot"
