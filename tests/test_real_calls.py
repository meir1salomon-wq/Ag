"""מה שהתגלה רק בשיחות עם מודל אמיתי: כל בדיקה כאן היא רגע שבו הסוכן נשמע לא טבעי, או שלא הקשיב."""

import re

import pytest
from conftest import says

from sochen.brain.guard import Guard, unwritten, written
from sochen.brain.state import State
from sochen.hebrew.register import robotic

# ---- תמיכה: לא מדלגים על צעדים, ולא חוזרים על מה שכבר נעשה


def test_whoever_did_the_whole_step_is_not_asked_to_do_it_again(isp):
    c = isp()
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת", "אדום")
    said = c.say("כבר עשיתי את כל זה, ניתקתי וחיברתי")
    assert "מנתקים את הנתב" not in said and not c.llm.calls


def test_not_working_yet_in_the_middle_of_a_step_is_not_a_failure(isp):
    c = isp()
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת", "אדום", "כיביתי", "חיברתי", "לא, אין אינטרנט")
    said = c.say("עדיין לא עובד")
    assert says(said, "support_more") and "בצד של הנתב" in said and not c.s.did("ticket")


def test_so_what_do_we_do_repeats_only_the_request(isp):
    c = isp()
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת")
    asked = c.say("אדום")
    again = c.say("אז מה עושים?")
    assert again.split(".")[-2] in asked and len(again) < len(asked) and not c.llm.calls


def test_the_model_never_invents_a_step(isp):
    c = isp("ננסה רגע לחבר את המחשב בכבל. זה קטן, ליד החשמל.", "זה הכפתור הקטן מאחור.")
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת", "אדום")
    said = c.say("איך אני יודעת איזה כבל זה?")
    assert "מחשב" not in said and [v["kind"] for v in c.c.violations] == ["step"]


def test_the_model_does_not_ask_the_customer_the_customers_questions(studio):
    guard = Guard(studio().c.b)
    assert all(guard.check(x, State()).kind == "question" for x in ("אז מה צריך להביא?", "ומה צריך להביא?", "אפשר להתאמן בהריון?"))
    assert not any(guard.check(x, State()) for x in ("מה הכי מציק לך?", "ואיפה את גרה?", "יש לך כאבי גב?"))


# ---- "אז מה עושים?" הוא לקוח שמחכה שנוביל

def test_so_what_do_we_do_gets_the_next_step(studio, isp):
    c = studio()
    c.talk("כמה זה עולה?", "אני מרמת גן, זה רחוק?")
    assert says(c.say("אז מה עושים?"), "recommend_first", "slot_two") and not c.llm.calls
    c = isp()
    c.talk("אני רוצה להתנתק", "זה יקר לי")
    assert says(c.say("אז מה עושים?"), "retention_activate") and not c.llm.calls


# ---- שאלות שהעסק לא כתב עליהן

@pytest.mark.parametrize("question", ["ואם אני רוצה לקבל את הכסף בחזרה באמצע?", "יש על זה אחריות?", "הביטוח מכסה את זה?"])
def test_a_delicate_question_with_no_answer_is_never_improvised(studio, question):
    c = studio("כן, בטח, אין שום בעיה.")
    c.say("כמה זה עולה?")
    said = c.say(question)
    assert "אין שום בעיה" not in said and not c.llm.calls and re.search("אברר|אבדוק|לברר|לא יודע", said) and c.s.owed
    assert c.store.gaps("studio-liba")


def test_a_written_answer_is_not_a_gap(studio):
    text = written(studio().c.b)
    assert unwritten("יש דמי ביטול?", text) == "קנס"
    assert unwritten("יש דמי ביטול?", text + " אין דמי ביטול.") == ""


@pytest.mark.parametrize("group", ["לסטודנטים", "לחיילים", "לגמלאים"])
def test_a_discount_for_a_group_is_answered_about_that_group(studio, group):
    c = studio()
    said = c.say(f"יש לכם הנחה {group}?")
    assert says(said, "discount_group") and group in said and c.s.owed and not c.s.objections


# ---- מתלבט עם עוד מישהו

def test_the_customer_gets_something_to_tell_at_home(studio):
    c = studio()
    c.say("כמה זה עולה?")
    assert "אשתך" in c.say("אני חייב להתייעץ עם אשתי")
    said = c.say("היא תשאל כמה זה עולה")
    assert "60 ₪" in said and "420 ₪" in said and says(said, "consult_take")
    assert "בעוד יומיים" in c.say("בעוד יומיים") and c.store.tickets("studio-liba")[0]["due"].startswith("2026-12-25")


# ---- לא מגיבים פעמיים, לא חוזרים פעמיים

def test_one_reaction_is_enough(studio):
    c = studio("אוי, זה באמת מתיש. ומה הכי בא לך לעשות עכשיו?")
    said = c.say("פיטרו אותי אתמול, אז יש לי פתאום זמן לעצמי")
    assert says(said, "lead_hard") and "מתיש" not in said and said.endswith("לעשות עכשיו?") and "לא לנחם" in c.note


def test_a_reaction_about_what_was_told_is_kept(studio):
    c = studio("אחרי מכה כזאת, לא פלא שבא לך לזוז. ומה הכי חסר לך?")
    assert "לא פלא" in c.say("פיטרו אותי אתמול, אז יש לי פתאום זמן לעצמי")


def test_an_objection_asked_as_a_question_is_answered(studio):
    c = studio()
    said = c.say("אני מרמת גן, זה רחוק?")
    assert "הרכבת הקלה" in said and not c.llm.calls and not said.startswith(("הבנתי", "אני מבינה"))


def test_best_value_says_something_new(studio):
    said = studio().say("מה הכי משתלם אצלכם?")
    assert "45 ₪ לשיעור" in said and said.count("פעמים בשבוע") == 1


# ---- חיובים: הסוכן לא רואה אותם, ולא מתחקר

def test_a_billing_complaint_opens_a_ticket_at_once(isp):
    c = isp()
    assert says(c.say("למה חייבתם אותי פעמיים החודש?"), "support_billing") and not c.llm.calls
    assert c.store.tickets("galnet")[0]["title"] == "בירור חיוב"


@pytest.mark.parametrize("text", ["ואם אני רוצה לקבל החזר באמצע?", "אתם נותנים חשבונית?", "אפשר לקבל החזר?"])
def test_a_buyer_asking_about_refunds_is_not_a_complaint(isp, text):
    c = isp()
    c.say("כמה עולה אינטרנט אצלכם?")
    c.say(text)
    assert c.s.mode == "sales" and not c.store.tickets("galnet")


# ---- זמן, כמו שאנשים מדברים עליו

def test_the_agent_echoes_the_time_and_does_not_say_it_twice(studio):
    c = studio()
    c.say("בואי נקבע שיעור")
    said = c.say("אפשר ביום ראשון?")
    assert says(said, "slot_heard") and said.count("ראשון") == 1
    said = c.say("רק בערב")
    assert said.count("בערב") == 1


def test_the_customers_word_for_the_day_is_used(studio):
    said = studio().say("יש משהו פנוי בשישי?")
    assert "שישי" in said and "מחרתיים" not in said


@pytest.mark.parametrize("text", ["ובשבת?", "ואולי בעשר בלילה?"])
def test_closed_is_not_the_same_as_taken(studio, text):
    c = studio()
    c.say("יש משהו פנוי מחר?")
    assert says(c.say(text), "slot_closed")


def test_a_day_taken_back_is_not_offered_again(studio):
    c = studio()
    c.say("בואי נקבע ליום ראשון")
    said = c.say("בעצם לא בראשון")
    assert "ראשון" not in said and says(said, "slot_again", "slot_missed")


def test_an_hour_after_booking_is_not_a_name(studio):
    c = studio()
    c.talk("בואי נקבע", "מחר בעשר")
    c.say("בשש")
    assert c.s.name is None and c.s.booked.start.hour == 18


def test_too_far_ahead_offers_to_call_back(studio):
    c = studio()
    c.say("יש משהו פנוי מחר?")
    assert says(c.say("בעוד חודשיים"), "slot_too_far")
    assert "בעוד חודשיים" in c.say("כן") and c.s.callback == "בעוד חודשיים"
    c = studio()
    c.say("בואי נקבע לתחילת פברואר")
    assert says(c.say("לא, עדיף משהו קרוב"), "slot_two") and c.s.slots


@pytest.mark.parametrize("text,when", [("תחזרו אליי אחרי החגים", "אחרי החגים"), ("עכשיו לא, תתקשרי אליי מחר בערב", "מחר בערב"), ("נדבר בשבוע הבא", "בשבוע הבא"),
                                       ("תנסו אותי שוב בעוד שעה", "בעוד שעה")])
def test_call_me_later_is_simply_written_down(studio, text, when):
    c = studio(direction="outbound", phone="0501234567")
    said = c.say(text)
    assert when in said and c.s.callback == when and c.c.ended and not c.s.objections and not c.llm.calls


def test_when_will_you_call_back_is_not_a_request(studio):
    c = studio()
    c.say("מתי תחזרו אליי? אני מחכה כבר יומיים")
    assert not c.s.callback


# ---- תקלה אצלנו לא משאירה לקוח מול שתיקה

def test_a_bug_never_means_silence(studio, monkeypatch):
    c = studio()
    monkeypatch.setattr(type(c.c), "strict", False)
    monkeypatch.setattr(c.c.director, "plan", lambda text: 1 / 0)
    assert says(c.say("כמה זה עולה?"), "not_heard") and not c.c.ended


# ---- השומר

@pytest.mark.parametrize("sentence,kind", [
    ("כדאי לבדוק שהכבל מחובר.", "step"), ("ננסה להחליף את הכבל.", "step"), ("צריך להוריד את האפליקציה.", "step"),
    ("מנתקים אותו ואומרים לי כשהוא כבוי.", None), ("זה הכבל השחור, מאחור.", None)])
def test_steps_are_only_the_written_ones(isp, sentence, kind):
    b = isp().c.b
    problem = b.problems[0]
    reset = next(i for i, st in enumerate(problem.steps) if "מנתקים" in st.parts[0])
    v = Guard(b).check(sentence, State(mode="support", stage="steps", problem=problem.id, step=reset))
    assert (v.kind if v else None) == kind


@pytest.mark.parametrize("text", ["אנחנו כאן בשביל זה.", "אנחנו כאן כדי לעזור."])
def test_the_brochure_voice(text):
    assert robotic(text)


# ---- שיחות עם לקוחות מדומים: מה ששאלו שוב ושוב, ולא קיבל תשובה


def test_what_do_i_get_for_the_money(studio):
    c = studio()
    c.say("כמה זה עולה?")
    said = c.say("אני רוצה לדעת מה אני מקבל ב-420 האלה")
    assert "שני שיעורים של שעה" in said and "52.5" in said and not c.llm.calls


def test_whats_included_is_about_what_was_just_priced(isp):
    c = isp()
    c.say("כמה זה עולה?")
    assert "נתב" in c.say("ומה זה כולל?") and not c.llm.calls


def test_what_else_do_you_have(studio):
    c = studio()
    c.say("כמה זה עולה?")
    assert "כרטיסייה" in c.say("מה עוד יש לכם?") and not c.llm.calls
    assert says(c.say("ומה עוד יש?"), "options_done")


def test_the_options_are_listed_for_whoever_asks(studio, isp):
    assert "60" in studio().say("איזה מסלולים יש לכם?") and "99" in isp().say("מה החבילות שלכם?")


def test_several_months_is_not_about_the_range_extender(isp):
    c = isp()
    c.say("כמה זה עולה?")
    assert "מגדיל" not in c.say("אבל כמה זה אם אני אקח כמה חודשים?")


@pytest.mark.parametrize("text", ["מצאתי מקום אחר זול יותר", "במקום אחר זה חצי מחיר", "אצל המתחרים שלכם זה עולה פחות", "הציעו לי יותר בזול", "יש מקום ליד הבית שעולה פחות"])
def test_cheaper_elsewhere_is_compared_and_not_brushed_off(studio, text):
    c = studio()
    c.say("כמה זה עולה?")
    said = c.say(text)
    assert "עד 8 מתאמנים" in said and said.endswith("?") and c.s.objections == {"cheaper": 1} and not c.llm.calls


@pytest.mark.parametrize("text", ["יש לכם משהו יותר זול?", "מה הכי זול אצלכם?"])
def test_asking_for_something_cheaper_here_is_a_question(studio, text):
    c = studio()
    assert says(c.say(text), "cheapest_is") and not c.s.objections


@pytest.mark.parametrize("text", ["טוב, תגידי מתי את יכולה להתקשר שוב", "מתי אפשר לדבר שוב?", "באיזו שעה נוח לך לחזור אליי?"])
def test_when_can_you_call_me_is_an_agreement(studio, text):
    c = studio()
    c.say("כמה זה עולה?")
    assert says(c.say(text), "callback_your_time") and not c.llm.calls
    c.say("מחר בחמש")
    assert c.s.callback


def test_a_name_given_instead_of_a_number_is_kept(studio):
    c = studio()
    asked = c.talk("כמה זה עולה?", "תשלח לי פרטים", "מחירים")
    assert says(asked, "send_ok") and says(asked, "ask_phone") and "מחירים" in c.store.tickets()[0]["details"]
    said = c.say("רועי שגב")
    assert c.s.name == "רועי שגב" and says(said, "got_name") and says(said, "ask_phone")
    c.talk("0509876543", "כן")
    assert c.s.phone == "0509876543" and c.s.phone_confirmed


def test_no_need_after_offering_a_person_is_about_the_person(studio):
    c = studio()
    c.say("אתה רובוט?")
    assert says(c.say("לא צריך"), "okay") and not c.s.objections
    c = studio()
    c.say("אתה רובוט?")
    assert "פילאטיס מכשירים" in c.say("לא צריך. תגיד לי על הפילאטיס")


def test_the_question_is_not_read_back_to_the_customer():
    assert robotic("הבנתי, אתה רוצה לדעת מה כלול במנוי.") and robotic("אתה שואל על השירות, כולל היכרות אישית.")
    assert not robotic("אתה רוצה בבוקר או בערב?")
