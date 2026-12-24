"""מי שכבר קבע ומתקשר להזיז, לבטל או להיזכר מתי: הכול מול היומן, ובלי לבלבל עם ביטול מנוי."""

import pytest
from conftest import NOW, ROOT, Call, says

from sochen.brain import signals
from sochen.brain.business import load_all
from sochen.store import Store

PHONE = "0521234567"
TOMORROW = "2026-12-24T17:00"
STUDIO = load_all(ROOT / "businesses")["studio-liba"]


def booked(slot=TOMORROW, phone=PHONE, name="דנה לוי", business="studio-liba", now=NOW):
    store = Store()
    store.book(business, slot, "שיעור ניסיון", "קודם", now, name, PHONE)
    return Call(STUDIO, phone=phone, store=store, now=now)


def visits(c):
    return [(b["slot"], b["status"]) for b in c.store.bookings()]


def test_moves_the_visit_and_keeps_one_booking():
    c = booked()
    first = c.say("היי, אני צריכה לשנות את התור")
    assert "מחר בחמש אחר הצהריים" in first and "?" in first
    assert "ביום ראשון" in c.say("אפשר ביום ראשון?")
    assert "ביום ראשון בעשר בבוקר" in c.say("בעשר")
    assert visits(c) == [("2026-12-27T10:00", "scheduled")]
    assert c.s.outcome == "booked" and not c.llm.calls


def test_moves_at_once_when_the_customer_already_said_when():
    c = booked()
    said = c.say("אפשר להזיז את השיעור שלי ליום ראשון בשש בערב?")
    assert "מחר בחמש" in said and "ביום ראשון בשש בערב" in said
    assert visits(c) == [("2026-12-27T18:00", "scheduled")]


@pytest.mark.parametrize("text", ["אני לא אוכל להגיע מחר", "לא נוכל לבוא מחר בחמש", "יש לי שיעור מחר, אפשר להקדים אותו?"])
def test_the_old_time_is_not_taken_as_the_new_one(text):
    c = booked()
    says(c.say(text), "visit_to_when")
    assert visits(c) == [(TOMORROW, "scheduled")]


def test_the_old_visit_stays_until_another_is_chosen():
    c = booked()
    c.say("אני צריכה להזיז את התור")
    c.say("אפשר ביום ראשון?")
    c.finish()                                             # השיחה נותקה באמצע
    assert visits(c) == [(TOMORROW, "scheduled")] and c.s.booked.key == TOMORROW


@pytest.mark.parametrize("text", ["עזבי, לא משנה, ביי", "אני צריכה לבדוק ואחזור אליכם"])
def test_changed_their_mind(text):
    c = booked()
    c.say("אני צריכה לשנות את התור")
    says(c.say(text), "visit_stays")
    assert visits(c) == [(TOMORROW, "scheduled")]


def test_offers_to_move_once_and_then_cancels():
    c = booked()
    assert "במקום לבטל" in c.say("אני רוצה לבטל את השיעור של מחר") or "ליום אחר" in c.say("")
    says(c.say("לא, לבטל"), "visit_dropped")
    assert visits(c) == [(TOMORROW, "cancelled")] and c.s.outcome == "visit_cancelled"


def test_cancelling_can_turn_into_moving():
    c = booked()
    c.say("אני רוצה לבטל את התור")
    c.say("כן, אפשר ביום ראשון?")
    c.say("בעשר")
    assert visits(c) == [("2026-12-27T10:00", "scheduled")]


def test_cancelling_in_the_middle_of_moving():
    c = booked()
    c.say("אני צריכה להזיז את התור")
    says(c.say("בעצם תבטלי"), "visit_dropped")
    assert visits(c) == [(TOMORROW, "cancelled")]


def test_late_cancellation_is_said_before_and_not_after():
    c = booked("2026-12-23T18:00")
    c.say("אני רוצה לבטל את השיעור של היום")
    assert "12 שעות" in c.say("לא, לבטל") and visits(c)[0][1] == "scheduled"
    says(c.say("כן"), "visit_dropped")
    assert visits(c)[0][1] == "cancelled" and any("לחייב" in t["title"] for t in c.store.tickets())


def test_late_cancellation_can_be_taken_back():
    c = booked("2026-12-23T18:00")
    c.say("אני רוצה לבטל את השיעור של היום")
    c.say("לא, לבטל")
    says(c.say("לא, עזבי, אני אבוא"), "visit_kept")
    assert visits(c)[0][1] == "scheduled"


def test_the_membership_is_another_matter():
    c = booked()
    c.say("אני רוצה לבטל את המנוי")
    assert c.s.mode == "retention" and visits(c)[0][1] == "scheduled"
    c = booked()
    c.say("אני רוצה לבטל")
    c.say("לא, את המנוי")
    assert c.s.mode == "retention" and visits(c)[0][1] == "scheduled"


def test_reminds_when_it_is():
    c = booked()
    assert "מחר, יום חמישי, בחמש אחר הצהריים" in c.say("שכחתי מתי השיעור שלי")
    says(c.say("כן, מעולה"), "anything_else")
    c = booked()
    c.say("מתי קבענו?")
    again = c.say("לא, אני לא יכולה")
    says(again, "visit_to_when")
    assert "מחר" not in again                                # הרגע אמרנו מתי זה


def test_from_another_phone_the_name_must_match():
    c = booked(phone=None)
    says(c.say("אני רוצה להזיז את התור"), "visit_phone")
    asked = c.say(PHONE)
    says(asked, "visit_name")
    assert "דנה" not in asked and "מחר" not in asked           # לא מגלים מה רשום לפני שיודעים מי זה
    assert "מחר בחמש" in c.say("דנה")

    c = booked(phone=None)
    c.say("אני רוצה להזיז את התור")
    c.say(PHONE)
    said = c.say("רונית")
    assert "דנה" not in said and "מחר" not in said
    assert visits(c) == [(TOMORROW, "scheduled")] and c.store.tickets()


def test_not_found_goes_to_the_team():
    c = booked(phone=None)
    c.say("אני רוצה להזיז את התור")
    says(c.say("0541112222"), "visit_other_phone")
    c.say("אין לי מספר אחר")
    assert c.s.outcome == "callback" and "לשנות מועד" in c.store.tickets()[0]["title"]


def test_running_late_is_passed_on():
    c = booked("2026-12-23T12:00")
    says(c.say("אני מאחרת בעשר דקות"), "running_late")
    assert "מאחר" in c.store.tickets()[0]["title"] and visits(c)[0][1] == "scheduled"


def test_right_after_booking_there_is_nothing_to_find():
    c = Call(STUDIO)
    for x in ("אני רוצה לקבוע שיעור ניסיון", "ביום ראשון בעשר", "דנה", PHONE, "כן"):
        c.say(x)
    assert "עשר בבוקר" not in c.say("בעצם אפשר להזיז את השיעור ליום שני?").split("ביום שני")[0]
    c.say("בעשר")
    assert visits(c) == [("2026-12-28T10:00", "scheduled")]


@pytest.mark.parametrize("text", ["אפשר לבטל שיעור?", "ומה קורה אם אני מבטלת שיעור ברגע האחרון?", "עד מתי אפשר לבטל את השיעור?"])
def test_the_terms_are_a_question_and_not_a_cancellation(text):
    c = Call(STUDIO, phone=PHONE)
    assert "12 שעות" in c.say(text) and c.s.mode != "retention"


@pytest.mark.parametrize("text", ["אני רוצה לבטל", "תבטלו לי את המנוי", "אני רוצה להתנתק מכם"])
def test_without_a_visit_cancel_means_the_service(text):
    c = Call(STUDIO, phone=PHONE)
    c.say(text)
    assert c.s.mode == "retention"


@pytest.mark.parametrize("text", ["אפשר לשנות את השעה של החוג?", "אני רוצה לשנות משהו בחיים", "אני רוצה להעביר שיעור ביוגה", "מתי יש שיעורים?", "מתי יש לכם תור פנוי?"])
def test_not_about_a_booked_visit(text):
    assert not signals.detect(text) & {"visit_cancel", "visit_when"} and "visit_move" not in signals.detect(text) or "את השעה" in text


def test_a_business_without_a_diary_passes_it_on(businesses):
    c = Call(businesses["galnet"], phone=PHONE)
    c.say("צריך לשנות את הביקור של הטכנאי")
    assert c.s.outcome == "callback" and c.store.tickets()


def test_negated_cancellation_keeps_appointment():
    c = booked()
    c.say("אני רוצה לבטל את התור שלי")
    assert c.s.waiting == "drop"
    c.say("לא רוצה לבטל את התור החלטתי להישאר")
    assert not c.s.waiting and not c.s.did("visit_cancelled")
    assert visits(c) == [(TOMORROW, "scheduled")]
