"""משפטים שנשמעים כמו תשובה, והם בעצם רצון, כעס או שאלה על דבר אחר."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from conftest import says

from sochen.brain import signals
from sochen.brain.calendar import next_open
from sochen.hebrew.names import name_gender
from sochen.hebrew.parse import find_name

HOURS = {"ראשון": "08:00-20:00", "שני": "08:00-20:00", "שלישי": "08:00-20:00", "רביעי": "08:00-20:00", "חמישי": "08:00-20:00"}


@pytest.fixture
def broken(isp):
    def start(*said):
        c = isp()
        c.talk("שלום, יש לי בעיה, אין אינטרנט בכלל", *said)
        return c
    return start


# ------------------------------------------------------------ "אני צריך אינטרנט עובד!" זה לא "הסתדר"


@pytest.mark.parametrize("text", ["אני לא צריך הבטחות, אני צריך אינטרנט עובד!", "אני רק רוצה שיהיה לי אינטרנט", "רק שזה יחזור כבר", "אני צריכה שהאינטרנט יעבוד",
                                  "תפתרו לי את הבעיה הזו סוף סוף", "מגיע לי אינטרנט תקין", "שהאינטרנט יחזור לעבוד, זה מה שאני רוצה"])
def test_what_he_wants_is_not_what_happened(broken, text):
    assert signals.fixed(text) is None and signals.wants_it(text)
    c = broken()
    said = c.say(text)
    assert says(said, "support_want") and "הנורה הראשית דולקת?" in said and c.s.step == 0 and not c.llm.calls


@pytest.mark.parametrize("text", ["עכשיו זה עובד", "רק רציתי להגיד לך שזה עובד", "אה הנה, האינטרנט חזר", "זה עובד, רק שזה יישאר ככה"])
def test_it_really_works(text):
    assert signals.fixed(text) is True and not signals.wants_it(text)


def test_after_the_ticket_is_open(broken):
    c = broken("די, אין לי כוח לזה, תשלחו מישהו")
    said = c.say("אני לא צריך הבטחות, אני צריך אינטרנט עובד!")
    assert says(said, "urgent_noted") and c.s.waiting == "name" and c.s.outcome != "solved" and "דחוף" in c.store.tickets("galnet")[0]["details"]


# ------------------------------------------------------------ כועס, ובכל זאת ענה


def test_the_answer_inside_the_anger(broken):
    said = broken().say("לא, היא לא דולקת! תגידו מה עושים עם הלקוחות?")
    assert "שקע אחר" in said


def test_only_anger(broken):
    c = broken()
    said = c.say("תגידו, ככה מתייחסים ללקוחות?")
    assert says(said, "agree_angry") and "הנורה הראשית דולקת?" in said and not c.llm.calls


def test_send_someone_from_the_first_sentence(isp):
    said = isp().say("אין אינטרנט בכלל, תשלחו מישהו")
    assert says(said, "support_first") and "הנורה הראשית דולקת?" in said


# ------------------------------------------------------------ שואל על מה שכבר יש לו


def test_what_is_going_on_with_my_internet(isp):
    c = isp()
    assert says(c.say("מה קורה עם האינטרנט שלי?"), "support_what") and c.s.mode == "support"
    assert "איטי בכל הבית" in c.say("הוא נורא איטי")


def test_what_is_going_on_with_my_plan(studio):
    c = studio()
    assert says(c.say("מה קורה עם המנוי שלי?"), "what_about_it") and not c.llm.calls


def test_where_is_the_technician(isp):
    c = isp()
    said = c.say("תגיד מה קורה עם הטכנאי שלי")
    assert says(said, "where_is") and c.s.did("ticket") and c.s.waiting == "name"


# ------------------------------------------------------------ "החבילה הבסיסית"


@pytest.mark.parametrize("text, price", [("כמה עולה החבילה הבסיסית?", "99 ₪"), ("וכמה עולה החבילה היקרה?", "119 ₪"), ("כמה זה המסלול הכי מהיר?", "119 ₪")])
def test_a_package_by_its_size(isp, text, price):
    c = isp()
    said = c.say(text)
    assert price in said and ("99 ₪" in said) == (price == "99 ₪") and not c.llm.calls


def test_what_the_basic_plan_includes(isp, studio):
    assert "נתב" in isp().say("מה בדיוק כלול בחבילה הבסיסית שאתם מציעים?")
    assert "52.5 ₪ לשיעור" in studio().say("מה כולל המנוי הבסיסי?")


def test_expensive_is_still_a_complaint():
    assert "obj:price" in signals.detect("החבילה יקרה לי") and "obj:price" not in signals.detect("כמה עולה החבילה היקרה?")


def test_best_you_have(isp):
    c = isp()
    said = c.say("תגיד לי, מה הכי טוב שאתם מציעים כרגע?")
    assert says(said, "how_sounds") and "₪" in said and not c.llm.calls


# ------------------------------------------------------------ רוצה תשובה עכשיו


def test_wants_the_answer_now(isp):
    c = isp()
    c.talk("יש לכם שירות גם באנטרקטיקה?")
    c.s.owed = "יש לכם שירות גם באנטרקטיקה?"
    assert says(c.say("לא, אני רוצה את התשובה עכשיו"), "answer_now")


def test_leaving_the_service_in_other_words(isp):
    c = isp()
    said = c.say("ומה קורה אם אני מחליטה להסיר את השירות הזה בעוד חודש?")
    assert "אין התחייבות" in said and not c.s.leaving


# ------------------------------------------------------------ מתי יש עם מי לדבר


@pytest.mark.parametrize("day, hour, back", [(23, 11, "מחר בשמונה בבוקר"), (24, 6, "היום בשמונה בבוקר"), (24, 21, "ביום ראשון בשמונה בבוקר"), (26, 12, "מחר בשמונה בבוקר")])
def test_when_the_team_is_back(day, hour, back):
    assert next_open(HOURS, datetime(2026, 12, day, hour, 20, tzinfo=ZoneInfo("Asia/Jerusalem"))) == back


def test_a_person_when_the_team_works_now(isp):
    c = isp()
    assert says(c.say("תעביר אותי לבן אדם"), "transfer_callback")
    assert says(c.say("אז אין אף אחד היום?"), "nobody_free") and c.s.waiting == "phone"


def test_a_person_at_night(isp):
    c = isp(now=datetime(2026, 12, 23, 22, 10, tzinfo=ZoneInfo("Asia/Jerusalem")))
    said = c.say("תעביר אותי לבן אדם")
    assert "הצוות חוזר מחר בשמונה בבוקר" in said
    again = c.say("אז אין אף אחד עכשיו?")
    assert says(again, "nobody_now") and "מחר בשמונה בבוקר" in again and c.s.waiting == "phone"


# ------------------------------------------------------------ שמות


def test_a_name_and_a_request(broken):
    c = broken("די, אין לי כוח לזה, תשלחו מישהו")
    said = c.say("דודי חזן. ותדאגו שזה באמת יקרה!")
    assert c.s.name == "דודי חזן" and says(said, "wont_slip") and c.s.waiting == "phone" and not c.llm.calls


@pytest.mark.parametrize("name, gender", [("דודי", "m"), ("שושי", "f"), ("ולאד", "m"), ("סמדר", "f"), ("ספיר", None)])
def test_more_names(name, gender):
    assert name_gender(name) == gender and find_name(f"זה {name}") == name
