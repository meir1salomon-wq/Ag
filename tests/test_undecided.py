"""מי שעוד לא החליט, מי שמתלונן, ומי שכבר לקוח. שיחות שהלקוחות המדומים נכשלו בהן."""

import re
from collections import Counter

import pytest
from conftest import NOW, ROOT, says

from sochen.brain.calendar import hours_answer
from sochen.brain.signals import detect, fixed

# ------------------------------------------------------------ ביטול נרשם רק כשאומרים אותו


@pytest.mark.parametrize("text", [
    "אני עדיין מחליט", "אני עוד לא החלטתי", "לא החלטתי עדיין", "אני עוד מתלבטת", "תן לי לחשוב", "תני לי רגע לחשוב", "אני צריך לחשוב על זה",
    "אראה ואגיד לך", "אני אחזור אליכם", "אני אחליט אחר כך", "צריכה עוד קצת זמן להחליט"])
def test_whoever_has_not_decided_is_never_cancelled(isp, text):
    c = isp()
    c.talk("שלום אני רוצה לבטל", "מצאתי יותר זול")
    for said in (text, text, text):
        c.say(said)
        assert not c.s.did("cancel"), said
    assert not [t for t in c.store.tickets("galnet") if t["kind"] == "cancel"]
    assert c.s.outcome == "undecided"


@pytest.mark.parametrize("text", ["החלטתי", "לא תודה, תבטלי", "פשוט תבטל לי", "לא, אני רוצה לבטל"])
def test_and_whoever_has_decided_is_cancelled_at_once(isp, text):
    c = isp()
    c.talk("שלום אני רוצה לבטל", "מצאתי יותר זול")
    assert says(c.say(text), "cancel_done") and c.s.did("cancel")


def test_send_it_and_i_will_tell_you(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "זה יקר לי")
    assert says(c.say("אני צריך לחשוב על זה"), "retention_think")
    assert says(c.say("תשלח, אראה ואגיד לך"), "retention_written") and c.s.did("send_info") and c.s.waiting == "phone"
    assert says(c.say("אני עדיין מחליט"), "no_rush") and not c.s.did("cancel")
    c.say("0506667788")
    assert c.s.waiting == "phone_ok"


def test_after_two_unclear_answers_we_ask_plainly_before_cancelling(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "זה יקר לי", "נו", "נו", "נו")
    said = c.say("נו")
    assert says(said, "cancel_sure") and not c.s.did("cancel")
    assert says(c.say("כן"), "cancel_done") and c.s.did("cancel")


def test_he_thought_about_it_and_left_after_all(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "זה יקר לי", "תן לי לחשוב", "אני עוד חושב")
    assert c.s.outcome == "undecided" and not c.s.did("cancel")
    assert says(c.say("טוב תבטל לי"), "cancel_done") and c.s.did("cancel")


@pytest.mark.parametrize("text", ["ומה קורה אם אני פשוט מחליטה להזמין ופתאום רוצה לבטל?", "ואם אני עוזבת באמצע השנה?", "ואם אני מתחרטת אחרי שבוע"])
def test_a_buyer_who_asks_what_if_i_leave_is_still_a_buyer(isp, text):
    c = isp()
    c.talk("שלום, יש לי כמה שאלות לפני שאני מחליטה", "כמה עולה החבילה?")
    said = c.say(text)
    assert c.s.mode == "sales" and "אין התחייבות" in said and not c.s.did("cancel")


@pytest.mark.parametrize("text", ["אם אני לא מקבל תשובה היום אני מבטל", "אם לא תורידו לי את המחיר אני מבטלת", "רציתי לשאול אם תוכלו לבטל לי את המנוי"])
def test_and_a_threat_to_leave_is_a_real_one(text):
    assert "cancel" in detect(text)


# ------------------------------------------------------------ "מתי יחזרו אליי?"


def test_when_will_they_call_me_back(isp):
    c = isp()
    c.talk("אני רוצה לבטל", "זה יקר לי", "79 שקל זה לא מספיק לי")
    said = c.say("תגידו לי מתי יחזרו אליי")
    assert "נציגים זמינים בימים ראשון עד חמישי" in said and says(said, "when_call") and c.s.waiting == "callback"
    c.say("לא, אני רוצה לדעת מה ההבדל")
    assert c.s.waiting != "phone" and not c.s.did("cancel")


def test_the_time_we_already_agreed_on(studio):
    c = studio()
    c.say("תתקשרו אליי מחר בעשר")
    assert c.s.callback == "מחר בעשר בבוקר" and c.s.waiting == "phone"
    said = c.say("ומתי תחזרו אליי")
    assert "מחר בעשר בבוקר" in said and says(said, "ask_phone") and c.s.waiting == "phone"


# ------------------------------------------------------------ תלונות


def test_a_complaint_is_heard_out_and_then_written_down(studio):
    c = studio()
    assert says(c.say("אני רוצה להתלונן"), "complaint_open")
    assert says(c.say("המקלחות מלוכלכות"), "support_complaint") and c.s.waiting == "name"
    assert says(c.say("זה כבר פעם שנייה שאני אומרת לכם"), "agree_angry")
    ticket, = c.store.tickets("studio-liba")
    assert ticket["kind"] == "complaint" and "המקלחות מלוכלכות" in ticket["details"] and "פעם שנייה" in ticket["details"]


@pytest.mark.parametrize("text", ["המדריכה הייתה ממש לא נעימה אליי", "היה מטונף בסטודיו", "הנציג שלכם צעק עליי בטלפון"])
def test_a_complaint_said_in_one_breath(studio, text):
    c = studio()
    assert says(c.say(text), "support_complaint") and c.store.tickets("studio-liba")[0]["kind"] == "complaint"


@pytest.mark.parametrize("text", ["יש לכם מקלחות נקיות?", "במקום הקודם שלי היה מלוכלך", "אני רוצה להתחיל"])
def test_not_everything_is_a_complaint(studio, text):
    c = studio()
    c.say(text)
    assert not c.store.tickets("studio-liba") or c.store.tickets("studio-liba")[0]["kind"] != "complaint"


# ------------------------------------------------------------ מי שכבר קבע


def test_i_have_a_class_tomorrow(studio):
    c = studio()
    assert says(c.say("אני מנויה אצלכם ויש לי שיעור מחר בשש"), "visit_what") and c.s.mode == "service"
    assert says(c.say("אני לא אוכל להגיע"), "visit_phone") and c.s.waiting == "phone"


def test_late_for_class_hears_the_rule_of_the_place(studio):
    c = studio()
    said = c.say("היי תקשיבי אני מאחרת לשיעור אני תקועה בפקק")
    assert "נכנסים בשקט" in said and says(said, "running_late_told") and c.store.tickets("studio-liba")


def test_i_did_not_call_you(studio):
    c = studio()
    assert says(c.say("לא התקשרתי אליכם"), "introduce", "how_help") and "המלצה" not in c.c.director.last_reply


# ------------------------------------------------------------ בן אדם


@pytest.mark.parametrize("text", ["לא, בן אדם אמיתי", "אני צריכה לדבר עם מישהי מהמשרד", "אז תעביר למישהו", "תעבירי אותי לנציגה", "אפשר לדבר עם המזכירה"])
def test_a_person_please(text):
    assert "want_human" in detect(text) and "ask_bot" not in detect(text)


def test_but_are_you_a_person_is_a_question():
    assert "ask_bot" in detect("את בן אדם או רובוט") and "want_human" not in detect("את בן אדם או רובוט")


# ------------------------------------------------------------ שעות


def test_classes_in_the_evening():
    hours = {"hours": {"ראשון": "8:00-21:00", "שני": "8:00-21:00", "שלישי": "8:00-20:00", "שישי": "8:00-13:00"}}
    assert hours_answer(hours, "יש לכם שיעורים בערב", NOW) == "כן, בימים ראשון ושני עד תשע בערב, וביום שלישי עד שמונה בערב."
    assert hours_answer({"hours": {"ראשון": "9:00-16:00"}}, "אפשר לבוא בערב?", NOW).startswith("לא, אנחנו פתוחים")
    assert hours_answer(hours, "יש לכם מנוי מתנה", NOW) == ""


# ------------------------------------------------------------ תקלה: מחכים יחד


def _restarting(isp):
    c = isp()
    c.talk("אין לי אינטרנט בכלל", "כן דולקת", "אדום", "כבוי")
    said = c.say("אוקיי מחברת חזרה ועכשיו אני מחכה")
    assert "שתי דקות" in said
    return c


def test_what_is_going_on_with_the_lights(isp):
    c = _restarting(isp)
    assert says(c.say("אז מה קורה עכשיו עם הנורות האלה?"), "support_wait") and c.s.step == 2


def test_other_lights_are_on_is_that_good(isp):
    c = _restarting(isp)
    said = c.say("נורות אחרות דולקות עכשיו, זה טוב?")
    assert says(said, "support_sign") and says(said, "support_try") and c.s.outcome != "solved"
    assert says(c.say("אז זה עובד עכשיו?"), "support_only_you") and c.s.outcome != "solved"
    assert says(c.say("כן עכשיו עובד"), "support_solved") and c.s.outcome == "solved"


def test_asking_whether_it_works_is_not_telling_that_it_works():
    assert fixed("אז זה עובד עכשיו?") is None and fixed("זה עובד עכשיו") is True and fixed("זה עדיין לא עובד") is False


# ------------------------------------------------------------ קובצי המשפטים


@pytest.mark.parametrize("path", sorted((ROOT / "sochen/brain/playbooks").glob("*.yaml")), ids=lambda p: p.stem)
def test_no_key_is_written_twice(path):
    """מפתח שנכתב פעמיים דורס בשקט את הראשון, והסוכן אומר משפט שלא קשור."""
    keys = re.findall(r"^([\w-]+):", path.read_text(encoding="utf-8"), re.M)
    assert not [k for k, n in Counter(keys).items() if n > 1]
