"""פתרון תקלות עם מי שלא מוצא, לא מבין, או באמצע. הצעדים וההסברים כתובים בקובץ של העסק."""

import pytest

from conftest import says


@pytest.fixture
def down(isp):
    def start(*replies, **kw):
        c = isp(*replies, **kw)
        c.say("אין לי אינטרנט")
        return c
    return start


def test_whoever_cannot_find_it_hears_what_it_looks_like(down):
    c = down()
    said = c.say("איזה נתב? איפה זה? אני לא מוצא משהו כזה.")
    assert "הקופסה הקטנה" in said and said.endswith("?") and not c.llm.calls


def test_nobody_is_dragged_through_a_step(down):
    c = down()
    c.say("מה זה נתב?")
    said = c.say("לא יודעת, יש פה כמה קופסאות")
    assert says(said, "support_skip") and "מנתקים את הנתב" in said
    said = c.say("אני לא מוצאת כלום")                          # לא מוצאת את המכשיר עצמו. מעבירים לאדם
    assert c.s.stage == "escalate" and "טכנאי" in said


def test_every_part_has_its_own_explanation(down):
    c = down()
    c.say("כן")
    c.say("אדום")
    assert "מהשקע בקיר" in c.say("לנתק? איך עושים את זה?")
    c.say("אוקיי, כבה")
    assert "מחזירים לשקע" in c.say("להחזיר לאן? איזה כבל?")
    assert not c.llm.calls


def test_still_doing_it_is_not_done(down):
    c = down()
    c.say("כן")
    c.say("אדום")
    assert says(c.say("אני מנתקת אותו עכשיו, אומר לך כשזה כבה"), "hold") and c.plan.wait
    assert "סופרים" in c.say("אוקיי, כבה. עכשיו מה עושים?")
    said = c.say("חיברתי אותו חזרה")                            # "חזרה" ולא "חזר האינטרנט"
    assert "שתי דקות" in said and c.s.stage == "steps"
    assert says(c.say("עוד לא, זה עדיין מהבהב"), "hold")
    assert says(c.say("כן! יש אינטרנט"), "support_solved")


def test_arriving_is_not_an_answer(down):
    c = down()
    said = c.say("הגעתי")
    assert said.endswith("הנורה הראשית דולקת?") and says(said, "support_part")


def test_a_hesitant_answer_is_still_an_answer(down):
    c = down()
    c.say("כן, יש שם אור")
    assert "הוויי פיי" in c.say("אפור, נראה לי, או אולי כזה ירוק? קשה לראות.")


def test_solved_after_the_ticket_does_not_ask_for_details(down):
    c = down()
    c.say("מה זה נתב?")
    c.say("לא יודעת")
    c.say("לא מוצאת כלום")
    assert c.s.waiting == "name"
    said = c.say("רגע, הנה זה חזר! יש אינטרנט")
    assert says(said, "support_solved") and not c.s.waiting and c.s.outcome == "solved"


def test_the_price_of_what_we_just_offered(isp):
    c = isp()
    c.talk("האינטרנט איטי", "רק בחדר של הילדים", "כן, לידו הוא טס")
    said = c.say("כמה זה עולה?")
    assert "15 ₪" in said and "99" not in said


@pytest.mark.parametrize("text,fixed", [("חיברתי אותו בחזרה", None), ("החזרתי את הכבל חזרה", None), ("זה עבד אתמול", None), ("הגלישה חזרה", True), ("זה עובד", True), ("עכשיו זה עובד", True),
                                        ("לא עובד", False), ("זה חזר", True)])
def test_what_counts_as_fixed(text, fixed):
    from sochen.brain.signals import fixed as f
    assert f(text) is fixed
