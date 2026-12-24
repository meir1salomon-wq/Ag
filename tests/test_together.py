"""באים ביחד: כמה מקומות שומרים, ומה אומרים כשאין מקום לכולם."""

import copy
from datetime import datetime

import pytest
from conftest import NOW, says

from sochen.brain.calendar import Calendar
from sochen.brain.skills.company import how_many, seats
from sochen.hebrew.parse import find_when


@pytest.mark.parametrize("text,n", [
    ("אפשר לבוא לשיעור ניסיון עם חברה?", 2), ("אני ואשתי רוצים להתחיל פילאטיס", 2), ("שולחן לארבעה, מחר בשמונה בערב", 4), ("יש לכם מקום לשניים מחר?", 2),
    ("נהיה שישה אנשים", 6), ("בעצם נהיה שלוש, זה בסדר?", 3), ("אפשר להביא גם חברה?", 2), ("אבוא עם שתי חברות", 3), ("כמה זה לשתינו?", 2), ("שלושה מקומות בבקשה", 3),
    ("אני רוצה לבוא עם בעלי", 2), ("שולחן ל-5", 5), ("אנחנו זוג", 2),
    # לא מדברים על מי בא
    ("אני מתאמנת עם חברה אחרת", 0), ("חברה המליצה לי עליכם", 0), ("אני צריכה להתייעץ עם בעלי", 0), ("אנחנו שמונה שעות ביום מול מחשב", 0), ("שלוש פעמים בשבוע", 0),
    ("מחר בארבע", 0), ("אני מגיעה עם הילדים, יש איפה לשבת?", 0), ("אני ובעלי דיברנו על זה", 0), ("יש לכם שיעור בשמונה?", 0)])
def test_how_many_are_coming(text, n):
    assert how_many(text) == n


def test_two_places_are_kept(studio):
    c = studio()
    said = c.say("היי, אפשר לבוא לשיעור ניסיון עם חברה?")
    assert says(said, "together") and "שני מקומות" in said and c.s.slots and not c.llm.calls
    c.talk("מחר בשמונה", "דנה לוי", "0521234567")
    done = c.say("כן")
    assert "שני מקומות לשיעור ניסיון" in done
    [row] = c.store.bookings("studio-liba")
    assert row["people"] == 2 and row["name"] == "דנה לוי"
    assert c.store.taken("studio-liba") == [(row["slot"], 60, 2)]


def test_a_friend_joins_after_booking(studio):
    c = studio()
    c.talk("אני רוצה לקבוע שיעור ניסיון", "מחר בשמונה")
    said = c.say("אה, ואפשר להביא גם חברה?")
    assert says(said, "seats_added") and "שם" in said and c.store.bookings()[0]["people"] == 2


def test_no_room_for_both_at_that_hour(studio):
    c = studio()
    for i in range(7):
        c.store.book("studio-liba", "2026-12-24T08:00", "שיעור ניסיון", f"x{i}", NOW)
    c.talk("אני רוצה לקבוע שיעור ניסיון", "מחר בשמונה")
    said = c.say("אפשר להביא גם חברה?")
    assert says(said, "seats_full") and c.s.moving and all(s.key != "2026-12-24T08:00" for s in c.s.slots)
    assert [b["people"] for b in c.store.bookings() if b["call_id"] == c.c.id] == [1]      # המקום שלו לא הלך לאיבוד


def test_only_hours_with_room_for_all_are_offered(studio):
    c = studio()
    for i in range(7):
        c.store.book("studio-liba", "2026-12-24T08:00", "שיעור ניסיון", f"x{i}", NOW)
    c.say("אני ואשתי רוצים להתחיל פילאטיס")
    said = c.say("מחר בבוקר")
    assert "בשמונה" not in said and c.s.people == 2


def test_a_whole_group_goes_to_the_team(studio):
    c = studio()
    assert says(c.say("יש לכם מקום לעשרה אנשים?"), "support_group")
    assert c.store.tickets("studio-liba")[0]["title"].startswith("קבוצה גדולה")


def test_the_price_for_two(studio):
    c = studio()
    said = c.say("כמה עולה שיעור לשני אנשים?")
    assert "60 ₪" in said and "120 ₪" in said and says(said, "price_each") and not c.llm.calls


def one_on_one(businesses):
    b = copy.deepcopy(businesses["studio-liba"])
    b.calendar["capacity"] = 1
    return b


def test_an_appointment_for_one_at_a_time(businesses):
    from conftest import Call
    c = Call(one_on_one(businesses))
    assert says(c.say("אפשר לבוא עם חברה?"), "one_each") and c.s.slots and c.s.people == 1
    assert "צמודים" in c.store.tickets()[0]["title"]


def restaurant(businesses):
    b = copy.deepcopy(businesses["studio-liba"])
    b.calendar = {"what": "שולחן", "minutes": 60, "lead_hours": 1, "days_ahead": 10, "capacity": 3, "people": True, "max_people": 12,
                  "hours": {d: "12:00-23:00" for d in ("ראשון", "שני", "שלישי", "רביעי", "חמישי")}}
    return b


def test_a_table_is_one_table(businesses):
    from conftest import Call
    c = Call(restaurant(businesses))
    said = c.say("היי, אני רוצה להזמין שולחן לארבעה מחר בשמונה")
    assert c.s.booked and c.s.booked.start.hour == 20 and c.s.people == 4, said          # במסעדה שנפתחת בצהריים "בשמונה" הוא בערב
    c.talk("דנה לוי", "0521234567")
    assert "שולחן לארבעה" in c.say("כן")
    assert c.store.bookings()[0]["people"] == 4 and Calendar(c.c.b.calendar, c.store.taken("studio-liba", heads=False)).load(datetime(2026, 12, 24, 20)) == 1


def test_a_restaurant_asks_how_many(businesses):
    from conftest import Call
    c = Call(restaurant(businesses))
    assert says(c.say("אני רוצה להזמין שולחן למחר בשמונה בערב"), "ask_people")
    c.say("אנחנו חמישה")
    assert c.s.people == 5 and c.s.booked.start.hour == 20
    c2 = Call(restaurant(businesses))
    c2.say("אפשר להזמין שולחן?")
    c2.say("לשלושים איש")
    assert c2.store.tickets()[0]["title"].startswith("קבוצה גדולה")


@pytest.mark.parametrize("text,hour", [("מחר בשמונה", 20), ("מחר בשמונה בבוקר", 8), ("מחר באחת", 13), ("מחר בשבע וחצי", 19)])
def test_the_likely_hour(businesses, text, hour):
    cal = Calendar(restaurant(businesses).calendar)
    assert cal.likely(find_when(text, NOW)).hour == hour


def test_seats_are_spoken():
    assert seats(1) == "מקום אחד" and seats(2) == "שני מקומות" and seats(12) == "12 מקומות"
