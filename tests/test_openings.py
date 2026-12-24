"""איך שיחות באמת מתחילות: "מה נשמע?", "אפשר לשאול משהו?", "אני מדבר עם בן אדם?". על כל אלה עונים מיד, בלי המודל."""

import re

import pytest
from conftest import says

from sochen.brain import manners
from sochen.brain.playbook import LINES
from sochen.brain.signals import detect


@pytest.mark.parametrize("text", ["היי, מה נשמע?", "מה שלומך?", "היי נועה, מה קורה?", "שלום, מדברת מיכל, מה שלומך היום?", "אהלן, איך הולך?", "בוקר טוב, מה שלומך הבוקר?"])
def test_how_are_you_gets_a_human_answer(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "how_are_you") and said.endswith("?") and not c.llm.calls and not c.s.topic


def test_all_good_thanks_is_not_a_goodbye(studio):
    c = studio()
    c.say("היי, מה נשמע?")
    said = c.say("הכול טוב, תודה")
    assert says(said, "fine_back") and said.endswith("?") and not c.c.ended
    assert "60" in c.say("כמה זה עולה?")


def test_the_matter_that_follows_the_pleasantry_is_answered(studio):
    c = studio()
    said = c.say("היי, מה נשמע? רציתי לשאול כמה עולה מנוי")
    assert says(said, "how_are_you") and "420" in said and not c.llm.calls
    assert c.s.topic == "רציתי לשאול כמה עולה מנוי"


@pytest.mark.parametrize("text", ["מה קורה עם ההזמנה שלי?", "מה המצב עם השיעור של מחר?", "איך הולך שיעור ניסיון?", "מה קורה אם אני חולה ביום של השיעור?"])
def test_a_real_question_is_not_small_talk(text):
    assert manners.how_are_you(text) is None and manners.matter(text) == text


def test_whats_going_on_in_the_middle_of_a_call_is_not_small_talk(isp):
    c = isp()
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת", "אדום")
    assert not says(c.say("מה קורה?"), "how_are_you")


@pytest.mark.parametrize("text", ["היי, רציתי לשאול משהו", "שלום, יש לי כמה שאלות לפני שאני מחליטה", "רגע, אפשר עוד שאלה?", "אפשר לשאול אותך משהו?"])
def test_may_i_ask(studio, text):
    c = studio()
    assert says(c.say(text), "ask_away") and not c.llm.calls and not c.s.topic


def test_a_question_that_was_already_asked_is_answered_at_once(studio):
    c = studio()
    assert "60" in c.say("יש לי שאלה, כמה זה עולה?")


@pytest.mark.parametrize("text", ["היי, הגעתי לסטודיו ליבה?", "זה הסטודיו?", "אני מדברת עם סטודיו ליבה?"])
def test_right_place(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "right_place") and "סטודיו ליבה" in said and not c.llm.calls


def test_another_place_is_not_confirmed(studio):
    c = studio("כאן סטודיו לפילאטיס.")
    assert not says(c.say("הגעתי למרפאת שיניים?"), "right_place")


@pytest.mark.parametrize("text,key", [("הלו, אני מדבר עם בן אדם בכלל?", "bot_no"), ("אני מדברת עם מישהי אמיתית?", "bot_no"), ("את מוקלטת?", "bot_yes"), ("זאת הקלטה?", "bot_yes")])
def test_am_i_talking_to_a_person(studio, text, key):
    c = studio()
    assert says(c.say(text), key) and not c.s.did("ticket")


@pytest.mark.parametrize("text", ["אפשר לדבר עם בן אדם?", "אני רוצה לדבר עם בן אדם אמיתי", "תני לי נציג אנושי"])
def test_asking_for_a_person_still_gets_one(studio, text):
    c = studio()
    c.say(text)
    assert c.s.did("ticket") or c.s.did("transfer")


def test_recording_is_admitted_and_can_be_refused(studio):
    c = studio()
    assert says(c.say("השיחה מוקלטת?"), "record_yes") and not c.s.off_record
    assert says(c.say("אני לא רוצה שתקליטו אותי"), "record_off") and c.s.off_record


@pytest.mark.parametrize("text", ["אל תקליטו אותי בבקשה", "אני לא מסכימה להקלטה", "תמחקו את ההקלטה", "תפסיקי להקליט", "לא מאשר שיקליטו"])
def test_every_way_to_refuse_a_recording(text):
    assert "no_record" in detect(text)


@pytest.mark.parametrize("text", ["מה קורה אם אני רוצה לבטל?", "ומה אם אני מחליטה להפסיק באמצע?", "ואם ארצה לבטל אחרי חודש?"])
def test_what_if_i_leave_is_asked_by_someone_who_considers_buying(studio, text):
    c = studio()
    assert "14 יום" in c.say(text) and c.s.mode != "retention"


@pytest.mark.parametrize("text", ["אם אתם לא מורידים לי במחיר אני מבטל", "אני פשוט עוזבת", "אני מנויה אצלכם, ואם אני רוצה לבטל?"])
def test_who_really_leaves_is_a_customer_who_leaves(text):
    assert "cancel" in detect(text)


@pytest.mark.parametrize("gender", [None, "m", "f"])
def test_one_person_is_never_addressed_as_many(studio, gender):
    """"תגידו לי" לאדם אחד נשמע כמו הודעה מוקלטת. כשלא יודעים את מין הלקוח, הניסוח ניטרלי."""
    c = studio()
    c.s.gender = gender
    for key, options in LINES.items():
        for x in [options] if isinstance(options, str) else options:
            text = c.c.director.fill(x)
            assert not re.search(r"(?<![א-ת])(?:תגידו|תרצו|תוכלו|בואו|קחו|תנו|שתדעו|תרשמו)(?![א-ת])", text), (key, text)
