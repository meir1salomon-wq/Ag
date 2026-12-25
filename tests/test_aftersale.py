"""מי שכבר קנה, ומשהו השתבש. לא מוכרים לו: מצטערים, פותחים פנייה, ולוקחים לאן לחזור אליו."""

import pytest
from conftest import Call, says
from kinds_kit import filled

CASES = [
    ("shop", "הזמנתי אצלכם לפני שבוע ועוד לא הגיע", "late_order", "sorry_waiting"),
    ("shop", "המשלוח עדיין לא הגיע", "late_order", "sorry_waiting"),
    ("shop", "איפה ההזמנה שלי?", "late_order", "sorry_waiting"),
    ("bakery", "איפה העוגה שלי?", "late_order", "sorry_waiting"),
    ("shop", "האוזניות שקניתי לא נטענות", "faulty", "sorry_faulty"),
    ("shop", "קניתי אצלכם אוזניות והן הפסיקו לעבוד", "faulty", "sorry_faulty"),
    ("shop", "הגיע לי צבע אחר ממה שהזמנתי", "faulty", "sorry_faulty"),
    ("bakery", "העוגה שהזמנתי הגיעה מעוכה", "faulty", "sorry_faulty"),
    ("beauty", "נשבר לי ציפורן אחרי יומיים", "faulty", "sorry_faulty"),
    ("insurance", "עשיתי תאונה, מה אני צריך לעשות?", "claim", "sorry_claim"),
    ("insurance", "נכנסו בי הרגע מאחור", "claim", "sorry_claim"),
    ("garage", "היי, רציתי לשאול אם הרכב מוכן", "status", None),
    ("garage", "האוטו מוכן?", "status", None),
    ("vet", "הגיעו התוצאות של הכלבה?", "status", None),
    ("office", "מה קורה עם התיק שלי?", "status", None),
]


@pytest.mark.parametrize("kind, said, about, sorry", CASES)
def test_a_customer_with_a_problem_is_not_sold_to(kind, said, about, sorry):
    c = Call(filled(kind))
    reply = c.say(said)
    assert not c.llm.calls and says(reply, f"support_{about}") and (not sorry or says(reply, sorry))
    assert "₪" not in reply and c.s.waiting == "name" and len(c.store.tickets()) == 1


def test_the_warranty_is_the_first_thing_to_hear():
    assert "אחריות של שנה" in Call(filled("shop")).say("האוזניות שקניתי לא נטענות")


def test_a_shop_looks_for_the_order_by_its_name():
    c = Call(filled("shop"))
    assert says(c.say("הזמנתי אצלכם לפני שבוע ועוד לא הגיע"), "ask_name_order")
    c.talk("דנה לוי", "0541234567", "כן")
    c.finish()
    ticket, = c.store.tickets()
    assert ticket["name"] == "דנה לוי" and "לפני שבוע" in ticket["details"] and ticket["phone"].endswith("41234567")


@pytest.mark.parametrize("kind, said", [
    ("shop", "קניתי מכם פעם והכול היה מעולה"), ("shop", "אני רוצה לקנות אוזניות"), ("insurance", "הייתה לי תאונה לפני שנתיים, זה משנה למחיר?"),
    ("garage", "מתי הרכב מוכן?"), ("shop", "תוך כמה זמן המשלוח מגיע?"), ("bakery", "אני צריכה עוגה מוכנה לשישי")])
def test_and_the_others_are_not_complaints(kind, said):
    c = Call(filled(kind))
    c.say(said)
    assert not c.store.tickets()


def test_running_late_to_a_table_is_only_told():
    c = Call(filled("restaurant"))
    assert "רבע שעה" in c.say("הזמנתי שולחן להיום ואנחנו מאחרים") and not c.llm.calls


def test_the_cleaner_who_did_not_come():
    assert says(Call(filled("cleaning")).say("המנקה לא הגיעה היום"), "support_no_show")
