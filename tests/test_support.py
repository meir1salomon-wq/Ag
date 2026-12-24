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


# ------------------------------------------------------------ מה שמבטיחים צריך להיות נכון


def test_a_technician_at_once_was_not_everything_we_could_do(isp):
    c = isp()
    c.say("שוב אין אינטרנט כל יום אותו סיפור איתכם")
    said = c.say("אני רוצה טכנאי")
    assert says(said, "support_send") and "טכנאי יתקשר אליך היום" in said
    assert not says(said, "support_all_done") and not says(said, "support_enough")
    assert says(c.say("לא רוצה לנתק שום דבר, תשלחו מישהו"), "already_open")
    assert len(c.store.tickets("galnet")) == 1


def test_after_every_step_it_is(isp):
    c = isp()
    c.talk("אין אינטרנט", "אדום", "ניתקתי", "חיברתי", "לא", "לחצתי", "לחצתי גם שם")
    said = c.say("אין שום שינוי")
    assert says(said, "support_all_done") and "טכנאי" in said


def test_a_rhetorical_question_does_not_wait_for_the_model(isp):
    c = isp()
    said = c.say("תגידו, מה זה השירות הזה? שוב אין אינטרנט בכלל")
    assert "שוב?" in said and "דולקת" in said and not c.llm.calls


def test_the_third_time_this_month(isp):
    c = isp()
    c.say("אין אינטרנט")
    said = c.say("זו כבר הפעם השלישית החודש")
    assert "פעם השלישית" in said or "שלישית" in said
    assert "דולקת" in said


def test_when_will_he_call(isp):
    c = isp()
    c.talk("אין אינטרנט", "תשלחו טכנאי")
    said = c.say("דודי חזן. מתי הוא יתקשר?")
    assert said.startswith("עוד היום.") and c.s.name == "דודי חזן"
    said = c.say("אתה לא יכול להגיד לי מתי")
    assert "מעולה" not in said and "יופי" not in said and c.s.waiting == "phone"
    c.say("0501234567")
    said = c.say("כן")
    assert "עוד היום" in said and "מעולה" not in said


def test_he_cannot_wait(isp):
    c = isp()
    c.talk("אין אינטרנט", "תשלחו טכנאי", "דודי חזן", "0501234567", "כן")
    assert says(c.say("אני לא יכול לחכות יומיים"), "urgent_noted")
    assert "דחוף ללקוח" in c.store.tickets("galnet")[0]["details"]


def test_need_to_move_is_not_goodbye(studio):
    c = studio()
    c.say("כמה זה עולה")
    c.say("אני צריך לזוז")
    assert not c.c.ended and c.s.mode == "sales"
    d = studio()
    d.talk("כמה זה עולה", "כואב לי הגב")
    d.say("טוב אני חייב לזוז")
    assert d.c.ended


def test_what_is_included_twice_is_not_an_invitation_to_pitch(studio):
    c = studio()
    c.say("מה בדיוק כלול במנוי שלכם?")
    assert "מתאמנים בקבוצה" not in c.say("אני רוצה לדעת בדיוק מה כלול, לא רק את זה")
