"""לקוח ששואל משהו ברור ומקבל תשובה לדבר אחר. כל המקרים כאן קרו בשיחות של לקוחות מדומים."""

import pytest
from conftest import NOW, says

from sochen.brain import signals
from sochen.brain.calendar import hours_answer
from sochen.brain.signals import detect
from sochen.hebrew.parse import find_when


def quiet(c, text):
    """אומר משהו, ומוודא שהמודל לא נדרש."""
    before = len(c.llm.calls)
    said = c.say(text)
    assert len(c.llm.calls) == before, said
    return said


# ------------------------------------------------------------ מי שלא שאל על זה


@pytest.mark.parametrize("text, left", [
    ("אני צריך להבין על מה אני משלם, לא איפה אתם", "אני צריך להבין על מה אני משלם"),
    ("השאלה היא לא כמה זה עולה אלא מה מקבלים", "השאלה היא מה מקבלים"),
    ("אני לא מבין מה זה כולל", "אני לא מבין מה זה כולל"),
    ("זה לא מה שביקשתי", "זה לא מה שביקשתי"),
    ("לא, מה המחיר", "לא, מה המחיר"),
])
def test_what_he_says_he_is_not_asking(text, left):
    assert signals.without_denied(text) == left


def test_not_where_but_what_for(studio):
    c = studio()
    c.talk("כמה זה עולה", "מה בדיוק אני משלם על ה-420 האלה")
    said = quiet(c, "אני צריך להבין על מה אני משלם, לא איפה אתם")
    assert "גבעתיים" not in said and "שני שיעורים" in said


# ------------------------------------------------------------ מחיר


def test_the_price_of_everything(studio):
    c = studio()
    said = quiet(c, "אני רק רוצה לדעת את המחיר המדויק לכל מה שאתם מציעים")
    assert "60" in said and "420" in said and "540" in said and "כרטיסייה" in said


@pytest.mark.parametrize("text", ["המחיר נשמע לי סביר", "המחיר קצת גבוה"])
def test_a_remark_about_the_price_is_not_a_question(text):
    assert "question" not in detect(text)


def test_there_is_nothing_cheaper(studio):
    c = studio()
    c.say("שלום כמה עולה אצלכם")
    said = quiet(c, "תראו אם יש תוכניות זולות יותר")
    assert says(said, "cheapest_told") and "45 ₪ לשיעור" in said
    again = quiet(c, "ומשהו זול יותר מזה")
    assert says(again, "cheapest_told") and "45" not in again


# ------------------------------------------------------------ שאלה על דבר אחד


def test_refunds_are_not_a_reason_to_pitch(studio):
    c = studio()
    said = quiet(c, "אני צריכה לדעת על המדיניות של ההחזר במקרה של פציעה")
    assert says(said, "fallback_unknown") and "מתאמנים בקבוצה" not in said and c.s.owed


@pytest.mark.parametrize("text, about", [
    ("ומה לגבי משהו מעשי על המקום, כמו חניה?", "חניון"),
    ("יש לכם משהו לגבי תוכנית למתחילים?", "מתחילים"),
    ("אני צריכה לדעת מה לגבי שיעור ניסיון, זה תמיד משהו שאני רוצה לדעת.", "שיעור מלא של שעה"),
])
def test_a_question_wrapped_in_words(studio, text, about):
    c = studio()
    c.say("אני רוצה לדעת מה קורה אם אני צריכה לבטל שיעור מראש")
    assert about in quiet(c, text)


def test_small_groups_right(studio):
    c = studio()
    c.say("כמה זה עולה")
    assert says(quiet(c, "רק קבוצות קטנות, לא? זה מה שמעניין אותי"), "right")


def test_why_not_is_not_a_check():
    from sochen.brain.director import _RIGHT
    assert not _RIGHT.search("למה לא?") and not _RIGHT.search("זה קבוע או לא?") and _RIGHT.search("זה כולל נתב, לא?")


def test_something_more_specific(studio):
    c = studio()
    c.say("כמה זה עולה")
    assert says(quiet(c, "תודה, זה נשמע טוב, אבל רציתי לשמוע דברים קצת יותר ממוקדים"), "be_specific")


# ------------------------------------------------------------ על מה הוא מדבר


def test_he_only_names_the_thing(studio, isp):
    c = studio()
    c.say("הלו, אני מדבר עם בן אדם בכלל?")
    said = quiet(c, "אוקיי, אז בואי נגיד על פילאטיס מכשירים")
    assert "מתאמנים בקבוצה" in said and c.s.mode == "sales"
    g = isp()
    assert says(quiet(g, "כן זה בקשר לאינטרנט"), "which_side")


def test_it_sounds_interesting(studio):
    c = studio()
    c.say("היי, רציתי לשמוע פרטים על מה שאתם מציעים")
    said = quiet(c, "זה נשמע ממש מעניין, אני באמת חושבת על זה")
    assert says(said, "glad") and said.endswith("?")


# ------------------------------------------------------------ מתי


@pytest.mark.parametrize("text, hour", [("אז שלוש אחר הצהריים היום, נכון?", 15), ("אחת בצהריים מחר", 13), ("שמונה בערב", 20), ("שמונה וחצי בבוקר", 8), ("היום בשלוש", 15)])
def test_an_hour_without_its_letter(text, hour):
    assert find_when(text, NOW).hour == hour


@pytest.mark.parametrize("text", ["שעה אחת בערב", "פעם אחת בערב", "שלוש פעמים בערב"])
def test_not_every_number_is_an_hour(text):
    assert find_when(text, NOW).hour is None


def test_a_day_and_an_hour_is_a_booking(studio):
    c = studio()
    c.say("כמה זה עולה")
    quiet(c, "אז שלוש אחר הצהריים היום, נכון?")
    assert c.s.waiting in ("name", "slot")


@pytest.mark.parametrize("text", ["תגידי, מתי אתן פנויות בדרך כלל?", "מתי הסטודיו פתוח", "עד מתי אתם פתוחים היום", "באילו שעות אתן עובדות"])
def test_when_are_you_open(studio, text):
    c = studio()
    said = quiet(c, text)
    assert ("פתוחים" in said or said.startswith("עד ")) and c.s.tries["hours"] == 1


def test_when_are_you_free_to_talk_is_about_the_call():
    assert not hours_answer({"hours": {"ראשון": "08:00-20:00"}}, "מתי אתם פנויים לדבר שוב", NOW)


def test_she_asks_when_we_can_call_back(studio):
    c = studio()
    c.talk("כמה זה עולה", "אני צריכה לדבר עם בעלי קודם", "חשוב לו שזה לא יקר")
    assert c.s.waiting == "callback"
    assert says(quiet(c, "אולי אפשר לקבוע מתי את יכולה לחזור אליי?"), "callback_your_time") and not c.s.slots
    assert says(quiet(c, "אני צריכה לבדוק מתי יהיה לי זמן פנוי השבוע"), "callback_tomorrow")
    quiet(c, "כן בסדר")
    assert c.s.callback == "מחר" and c.s.waiting in ("name", "phone")


def test_he_asks_for_more_before_he_talks_to_her(studio):
    c = studio()
    c.talk("כמה זה עולה", "אני צריכה לדבר עם בעלי קודם")
    said = quiet(c, "מה הוא מחפש? את יכולה לתת לי עוד פרטים?")
    assert says(said, "consult_take") and len(said) > 60


# ------------------------------------------------------------ את בן אדם?


@pytest.mark.parametrize("text", ["אתה בטוח שאת אדם?", "מה את באמת?", "יש מצב שאת מכונה", "את בכלל קיימת", "רגע את לא בן אדם נכון", "יש שם בן אדם?", "זה לא נשמע כמו בן אדם", "בינה מלאכותית?"])
def test_never_leaves_it_open(studio, text):
    c = studio()
    said = quiet(c, text)
    assert "דיגיטלי" in said and not said.startswith("ברור.")
    assert not c.s.did("transfer") and c.s.waiting is None


@pytest.mark.parametrize("text", ["אפשר לדבר עם בן אדם", "תעבירי אותי לבן אדם", "אני רוצה בן אדם אמיתי"])
def test_asking_for_a_person_is_not_asking_what_we_are(text):
    assert "want_human" in detect(text) and "ask_bot" not in detect(text)


@pytest.mark.parametrize("text", ["אתה אדם נחמד", "זה מתאים לאדם מבוגר", "כל אדם שמתחיל צריך זמן"])
def test_a_person_in_passing(text):
    assert "ask_bot" not in detect(text)


# ------------------------------------------------------------ כבר החליט


def test_he_decided_after_we_have_his_details(isp):
    c = isp()
    c.talk("אני רוצה להצטרף", "שניים", "כן בואו נעשה את זה", "דנה לוי", "0521234567", "כן", "מה זה כולל?")
    said = c.say("נשמע טוב, בוא נסגור")
    assert says(said, "close_done") and "בהודעה" not in said


def test_is_it_enough_for_two(isp):
    c = isp()
    c.say("היי, חברה המליצה לי עליכם ואני רוצה להתחיל")
    assert "99" in quiet(c, "אנחנו שניים, מה מספיק לנו?")


def test_which_plan_are_we_talking_about(isp):
    c = isp()
    c.say("כמה זה עולה")
    said = quiet(c, "זה נשמע סביר, אבל אני צריך לדעת על איזה תוכנית מדברים")
    assert "סיב 600" in said and "נתב" in said


def test_price_beats_tell_me_more(isp):
    c = isp()
    c.talk("ספר לי מה אתם מציעים", "כמה זה עולה")
    assert "₪" in quiet(c, "אז אני צריך לתת כתובת כדי שתסביר לי את המחיר?")
