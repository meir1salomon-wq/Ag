from datetime import date, datetime

import pytest

from sochen.hebrew.parse import find_email, find_name, find_phone, find_when
from sochen.hebrew.turns import COMPLETE, INCOMPLETE, completeness, is_backchannel, is_noise

NOW = datetime(2026, 12, 23, 11, 0)     # יום רביעי


@pytest.mark.parametrize("text,expected", [
    ("המספר שלי 054-1234567", "0541234567"),
    ("זה 052 345 6789", "0523456789"),
    ("אפס חמש ארבע אחת שתיים שלוש ארבע חמש שש שבע", "0541234567"),
    ("אפס חמישים וארבע שלוש שתיים אחת, ארבעים וחמש, שישים ושבע", "0543214567"),
    ("אפס חמישים, שלוש שלוש ארבע, חמש חמש שש שש", "0503345566"),
    ("+972 54 123 4567", "0541234567"),
    ("אני צריך 3 חדרים", None),
    ("גרתי שם 20 שנה", None),
])
def test_phone(text, expected):
    assert find_phone(text) == expected


@pytest.mark.parametrize("text,asked,expected", [
    ("קוראים לי דנה כהן", False, "דנה כהן"),
    ("שמי יוסי ואני גר בחיפה", False, "יוסי"),
    ("דנה", True, "דנה"),
    ("כן, מיכל לוי", True, "מיכל לוי"),
    ("לא רוצה להגיד", True, None),
    ("אני מעוניין במנוי", False, None),
    ("זה יקר", False, None),
    ("מדברת רונית", False, "רונית"),
    ("היי, זה יוסי", False, "יוסי"),
    ("זה בסדר", False, None),
])
def test_name(text, asked, expected):
    assert find_name(text, asked) == expected


@pytest.mark.parametrize("text,name", [("אז אני טל", "טל"), ("טוב, תרשמי דנה כהן", "דנה כהן"), ("על שם רונית", "רונית"), ("תכתוב לי אבי", "אבי"), ("טוב", None), ("אז אני אחשוב", None),
                                       ("אוקיי תודה", None), ("יאללה ביי", None)])
def test_a_name_after_small_words(text, name):
    assert find_name(text, asked=True) == name


def test_email():
    assert find_email("המייל שלי dana@gmail.com") == "dana@gmail.com"
    assert find_email("dana שטרודל gmail נקודה com") == "dana@gmail.com"


@pytest.mark.parametrize("text,day,hour,minute", [
    ("מחר בעשר בבוקר", date(2026, 12, 24), 10, 0),
    ("ביום ראשון בחמש וחצי", date(2026, 12, 27), 17, 30),
    ("ביום שלישי בשעה 16:00", date(2026, 12, 29), 16, 0),
    ("מחרתיים בערב", date(2026, 12, 25), None, 0),
    ("יום שני בשבוע הבא ב-9 בבוקר", date(2026, 12, 28), 9, 0),
    ("ב-5/1 בשמונה בערב", date(2027, 1, 5), 20, 0),
])
def test_when(text, day, hour, minute):
    w = find_when(text, NOW)
    assert (w.day, w.hour, w.minute) == (day, hour, minute)


def test_when_ignores_prices():
    assert not find_when("זה עולה ב-10 שקלים יותר", NOW)
    assert not find_when("כמה זה עולה?", NOW)


@pytest.mark.parametrize("text,expected", [
    ("כמה זה עולה", COMPLETE),
    ("אני רוצה לדעת כמה עולה מנוי", COMPLETE),
    ("אני רוצה לדעת אם", INCOMPLETE),
    ("אז אני", INCOMPLETE),
    ("אפס חמש ארבע", INCOMPLETE),
    ("המספר הוא 054-1234567", COMPLETE),
    ("כן", COMPLETE),
    ("אממ", INCOMPLETE),
])
def test_completeness(text, expected):
    assert completeness(text) == expected


def test_backchannel_and_noise():
    assert is_backchannel("כן כן") and is_backchannel("אהה, הבנתי") and is_backchannel("אוקיי.")
    assert not is_backchannel("כן אבל כמה זה עולה") and not is_backchannel("לא")
    assert is_noise("תודה שצפיתם!") and is_noise("...") and is_noise("כתוביות על ידי")
    assert not is_noise("תודה רבה") and not is_noise("כמה זה עולה")


@pytest.mark.parametrize("text,days,never", [
    ("מה לגבי סוף השבוע", {4, 5}, set()), ("בימי שני וחמישי", {0, 3}, set()), ("כל יום חוץ מרביעי", set(), {2}),
    ("רק לא ביום שני", set(), {0}), ("אני לא יכולה בראשון", set(), {6}), ("באמצע השבוע", {0, 1, 2}, set()),
])
def test_several_possible_days(text, days, never):
    w = find_when(text, NOW)
    assert (set(w.days), set(w.never)) == (days, never) and w


def test_loose_ways_to_name_an_hour():
    assert find_when("אחרי העבודה, משהו כמו שש", NOW).hour == 18
    assert find_when("לקראת חמש", NOW).hour == 17
    assert find_when("אחרי העבודה", NOW).part == (17, 21)
    assert set(find_when("שני או חמישי בערב", NOW, bare=True).days) == {0, 3}
    assert find_when("אני פנויה רק בימי שלישי", NOW).day.weekday() == 1


def test_i_will_read_is_not_a_name():
    assert find_name("אני אקרא ואחזור אליכם", asked=True) is None and find_name("אני אחשוב", asked=True) is None
    assert find_name("אני אורן", asked=True) == "אורן" and find_name("אבינועם", asked=True) == "אבינועם"


def test_the_arava_is_not_an_evening():
    assert not find_when("אתם מגיעים גם לקיבוצים בערבה?", NOW) and find_when("בערב", NOW).part and find_when("בערבים", NOW).part
