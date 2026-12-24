"""מה הלקוח אמר על המוצרים: איזה, כמה, ומה לעשות איתם. טעות כאן היא הזמנה לא נכונה."""

import pytest
from conftest import ROOT, Call

from sochen.brain.business import load
from sochen.brain.catalog import amount, mentions, only
from sochen.hebrew.parse import find_name, find_when
from sochen.hebrew.places import address_lacks, find_address

from datetime import datetime

PHONES = load(ROOT / "tests/businesses/phones").products
MATTRESS = load(ROOT / "tests/businesses/mattress").products
HEADPHONES = load(ROOT / "examples/headphones").products
STUDIO = load(ROOT / "businesses/studio-liba").products


def read(products, text, picking=False):
    """[("set", "a15", 1), ...]. כמה מוצרים אפשריים: "a15/a15p"."""
    return [(m.op, "/".join(p.id for p in m.items), m.count) for m in mentions(products, text, picking)]


@pytest.mark.parametrize("text,expected", [
    ("היי, אני רוצה להזמין אייפון 15", [("set", "a15", None)]),
    ("אני רוצה אייפון 15 פרו", [("set", "a15p", None)]),
    ("אייפון חמש עשרה פרו", [("set", "a15p", None)]),              # כך זה נשמע, וכך מתומלל לפעמים
    ("גלקסי עשרים וארבע", [("set", "s24", None)]),
    ("איפון 15", [("set", "a15", None)]),                          # שגיאת כתיב של התמלול
    ("תביא לי שני גלקסי 24", [("set", "s24", 2)]),
    ("2 גלקסי", [("set", "s24", 2)]),                              # שתי יחידות, ולא דגם 2
    ("שלוש יחידות של אייפון 15 פרו", [("set", "a15p", 3)]),
    ("אייפון 15 ב-2990 שקל", [("set", "a15", None)]),              # מחיר הוא לא כמות
    ("אפשר להוסיף גם כיסוי?", [("add", "cover", None)]),
    ("ועוד שני כיסויים", [("add", "cover", 2)]),
    ("בלי הכיסוי", [("remove", "cover", None)]),
    ("תוריד את המטען", [("remove", "charger", None)]),
    ("הכיסוי לא צריך", [("remove", "cover", None)]),
    ("הטלפון שלי נשבר", []),
])
def test_what_was_asked_for(text, expected):
    assert read(PHONES, text) == expected


def test_a_name_that_fits_two():
    (op, ids, _), = read(PHONES, "אני לוקח את האייפון")
    assert op == "set" and set(ids.split("/")) == {"a15", "a15p"}


@pytest.mark.parametrize("text", ["יש לכם אייפון 14?", "אייפון 14 פרו"])
def test_a_model_nobody_sells(text):
    m, = mentions(PHONES, text)
    assert m.model and m.one is None


@pytest.mark.parametrize("text,ids", [("15", "a15"), ("פרו", "a15p"), ("הגלקסי", "s24")])
def test_a_short_answer_to_which_one(text, ids):
    assert [x[1] for x in read(PHONES, text, picking=True)] == [ids]


@pytest.mark.parametrize("text,expected", [
    ("אני רוצה להזמין שני מזרני יחיד וכרית", [("set", "single", 2), ("add", "pillow", None)]),
    ("בעצם בלי הכרית", [("remove", "pillow", None)]),
    ("מזרון זוגי", [("set", "double", None)]),
    ("אני רוצה להזמין 1000 מזרני יחיד", [("set", "single", 1000)]),
])
def test_other_words_same_rules(text, expected):
    assert read(MATTRESS, text) == expected


def test_a_pair_of_headphones_is_one():
    assert read(HEADPHONES, "זוג אוזניות נסיעה") in ([("set", "travel", None)], [("set", "travel", 1)])


def test_a_number_in_the_name():
    assert [x[1] for x in read(STUDIO, "מה ההבדל בין שמונה שיעורים לשנים עשר?", picking=True)] == ["m8", "m12"]


@pytest.mark.parametrize("text,n", [("בעצם שניים", 2), ("רק אחד", 1), ("תעשי שלוש יחידות", 3), ("תוך שלושה ימים", None), ("ב-300 שקל", None)])
def test_only_a_count(text, n):
    got = amount(text)
    assert (got[1] if got else None) == n


def test_only_this_one():
    text = "בעצם רק את הגלקסי"
    assert only(text[:mentions(PHONES, text)[0].start]) and not only("אני רק רוצה את ה")


# ---- כתובת ושם, כמו שאומרים אותם

@pytest.mark.parametrize("text,expected,lacks", [
    ("הרצל 5 חולון", "הרצל 5 חולון", ""), ("רחוב ויצמן 12, כפר סבא", "ויצמן 12, כפר סבא", ""), ("הרצל 5", "הרצל 5", "city"), ("רמת גן", "רמת גן", "street"),
    ("שדרות ירושלים 40 דירה 3 תל אביב", "ירושלים 40 דירה 3 תל אביב", "")])
def test_an_address(text, expected, lacks):
    found = find_address(text, asked=True)
    assert found.replace("רחוב ", "").replace("שדרות ", "") == expected and address_lacks(found) == lacks


@pytest.mark.parametrize("text", ["כן", "מה זאת אומרת?", "רגע, אני בודק", "0521234567", "תוך כמה זמן זה מגיע?", "לא יודע עדיין", "תוסיף גם כיסוי"])
def test_not_an_address(text):
    c = Call(load(ROOT / "tests/businesses/phones"))
    c.talk("אני רוצה להזמין גלקסי 24", "משלוח", text)
    assert not c.s.ship_to and c.s.basket


def test_only_this_one_drops_the_rest():
    c = Call(load(ROOT / "tests/businesses/phones"))
    c.talk("אני רוצה להזמין גלקסי 24 עם כיסוי ומטען", "בעצם רק את הגלקסי")
    assert c.s.basket == {"s24": 1}


@pytest.mark.parametrize("text,name", [("טוב, תרשמי. משה פרץ", "משה פרץ"), ("דנה, דנה כהן", "דנה כהן"), ("תרשום לי אייפון 15, על שם נטע ברק, 0521234567", "נטע ברק"),
                                       ("אבי לוי, 0541112233", "אבי לוי"), ("ועד מתי זה?", None), ("תשלחו לי את זה", None), ("תוסיפי גם כרית", None)])
def test_a_name(text, name):
    assert find_name(text, asked=True) == name


@pytest.mark.parametrize("text,hour", [("להרצל 5 חולון", None), ("בשביל 5 אנשים", None), ("שולחן ל-5 אנשים", None), ("מחר ב-5", 17), ("ב5", 17), ("ובשעה 7", 19), ("מחר בשמונה בבוקר", 8)])
def test_a_house_number_is_not_an_hour(text, hour):
    assert find_when(text, datetime(2026, 12, 23, 11, 20)).hour == hour
