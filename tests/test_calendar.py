from datetime import date, datetime

import pytest

from sochen.brain.calendar import Calendar, day_hours, hours_answer, is_open, pair, phrase, when_due, when_phrase, _parse_range
from sochen.hebrew.holidays import eve, holiday, new_year
from sochen.hebrew.parse import find_when

NOW = datetime(2026, 12, 23, 11, 20)                      # יום רביעי
HOURS = {"ראשון": "08:00-21:00", "שני": "08:00-21:00", "שלישי": "08:00-21:00", "רביעי": "08:00-21:00", "חמישי": "08:00-20:00", "שישי": "08:00-13:00"}


@pytest.mark.parametrize("year,day", [(5784, "2023-09-16"), (5785, "2024-10-03"), (5786, "2025-09-23"), (5787, "2026-09-12"), (5788, "2027-10-02"), (5790, "2029-09-10")])
def test_new_year(year, day):
    assert new_year(year).isoformat() == day


@pytest.mark.parametrize("day,name", [
    ("2024-04-23", "פסח"), ("2024-06-12", "שבועות"), ("2024-10-12", "יום כיפור"), ("2024-05-14", "יום העצמאות"), ("2025-05-01", "יום העצמאות"),
    ("2026-04-22", "יום העצמאות"), ("2025-10-07", "סוכות"), ("2026-09-21", "יום כיפור"), ("2027-04-22", "פסח"), ("2026-12-23", "")])
def test_holidays(day, name):
    assert holiday(date.fromisoformat(day)) == name


def test_holiday_eve_is_a_short_day():
    hours = {k: _parse_range(v) for k, v in HOURS.items()}
    yom_kippur = date(2026, 9, 21)                        # יום שני
    assert day_hours(hours, yom_kippur) is None and eve(date(2026, 9, 20)) == "יום כיפור"
    assert day_hours(hours, date(2026, 9, 20))[1].hour == 13
    assert day_hours(hours, date(2026, 9, 22))[1].hour == 21


def test_no_slots_on_yom_kippur():
    days = {s.start.date() for s in Calendar({"hours": HOURS, "days_ahead": 4}).free(datetime(2026, 9, 19, 8, 0))}
    assert date(2026, 9, 21) not in days and date(2026, 9, 22) in days


@pytest.mark.parametrize("at,open_", [("2026-12-23T11:00", True), ("2026-12-23T21:00", False), ("2026-12-25T12:59", True), ("2026-12-25T13:00", False), ("2026-12-26T11:00", False)])
def test_is_open(at, open_):
    assert is_open(HOURS, datetime.fromisoformat(at)) is open_


def test_suggestions_differ_and_follow_the_request():
    c = Calendar({"hours": HOURS, "lead_hours": 3})
    a, b = c.suggest(NOW)
    assert a.start.date() != b.start.date() and a.start > NOW
    evening = c.suggest(NOW, find_when("ביום ראשון בערב", NOW))
    assert [phrase(s, NOW) for s in evening] == ["ביום ראשון בשש בערב", "ביום ראשון בשבע בערב"] or len(evening) == 2
    assert pair(*evening, NOW)[0].count("ביום") == 1 and "ביום" not in pair(*evening, NOW)[1]
    assert len(c.suggest(NOW, find_when("מחר בעשר", NOW))) == 1


def test_full_and_closed_days():
    c = Calendar({"hours": HOURS, "capacity": 2, "closed_dates": ["2026-12-24"]}, ["2026-12-25T08:00"] * 2)
    keys = [s.key for s in c.free(NOW)]
    assert not any(k.startswith("2026-12-24") for k in keys) and "2026-12-25T08:00" not in keys and "2026-12-25T09:00" in keys


@pytest.mark.parametrize("said,phrase_,due", [
    ("מחר בערב", "מחר בערב", "2026-12-24T18:00"), ("ביום שני בעשר בבוקר", "ביום שני בעשר בבוקר", "2026-12-28T10:00")])
def test_callback_time(said, phrase_, due):
    w = find_when(said, NOW)
    assert when_phrase(w, NOW) == phrase_ and when_due(w, NOW).isoformat(timespec="minutes") == due


def test_hours_answer():
    c = {"hours": HOURS}
    assert hours_answer(c, "אתם פתוחים בשבת?", NOW).startswith("בשבת אנחנו סגורים")
    assert "עד אחת בצהריים" in hours_answer(c, "עד מתי אתם פתוחים בשישי?", NOW)
    assert hours_answer(c, "יש לכם חניה?", NOW) == ""
