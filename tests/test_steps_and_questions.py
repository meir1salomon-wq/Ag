"""מי שמתקדם ושואל באותו משפט מקבל את שניהם, ומי שרוצה לקבוע מובן בכל דרך שבה אומרים את זה."""

from pathlib import Path

import pytest

from conftest import Call, says
from sochen.brain.business import load_all
from sochen.brain.director import Director
from sochen.brain.knowledge import stem

HERE = Path(__file__).parent


@pytest.fixture(scope="session")
def everyone():
    return {**load_all(HERE.parent / "businesses"), **load_all(HERE / "businesses")}


# ------------------------------------------------------------ "אני רוצה להצטרף, כמה עולה?"

@pytest.mark.parametrize("text,answer", [
    ("אני רוצה להצטרף, כמה עולה?", "60 ₪"), ("בוא נתקדם, מה המחיר?", "60 ₪"), ("אני רוצה להירשם, איפה אתם נמצאים?", "גבעתיים"),
    ("אני רוצה לקבוע תור, יש חניה?", "חניון"), ("אשמח להתחיל. מה צריך להביא?", "בגדים נוחים")])
def test_buying_and_asking_in_one_breath(studio, text, answer):
    c = studio()
    said = c.say(text)
    assert answer in said and c.s.waiting == "slot" and c.s.slots and not c.llm.calls
    assert said.index(answer) < said.rindex("שמונה")          # קודם התשובה, ואז המועדים


def test_the_price_of_what_he_named(studio):
    said = studio().say("רוצה לקבוע שיעור ניסיון, כמה זה עולה?")
    assert "60 ₪" in said and "420" not in said


@pytest.mark.parametrize("text,answer", [("מחר בשמונה, יש אצלכם חניה?", "חניון"), ("מחר בשמונה. איפה אתם נמצאים?", "הרכבת הקלה"), ("מחר בשמונה וכמה זה עולה?", "60 ₪")])
def test_a_question_together_with_the_hour(studio, text, answer):
    c = studio()
    said = c.talk("אני רוצה לקבוע", text)
    assert c.s.booked and answer in said and c.s.waiting == "name"
    assert said.index("שמונה") < said.index(answer) < said.rindex("?")      # הזמן נרשם, התשובה, ואז השם


def test_a_question_together_with_the_number(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "מחר בשמונה", "דנה כהן", "0501234567. מה צריך להביא?")
    assert "גרביים" in said and "אפס חמש אפס" in said and c.s.waiting == "phone_ok"


def test_unknown_is_said_and_the_step_goes_on(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "מחר בשמונה", "דנה כהן", "אפשר לשלם במזומן?")
    assert says(said, "topic_unknown") and "מזומן" in said and c.s.waiting == "phone" and c.store.gaps("studio-liba")


def test_is_it_right_for_beginners(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "מחר בשמונה, זה מתאים למתחילים?")
    assert c.s.booked and "הסבר אישי" in said and c.s.waiting == "name"


@pytest.mark.parametrize("text", ["מחר בשמונה, בסדר?", "אפשר מחר בשמונה?", "יש מחר בשמונה?", "מחר בשמונה, מתאים לכם?", "מחר בשמונה, זה יהיה נוח לכם?"])
def test_not_every_question_mark_is_a_question(studio, text):
    c = studio()
    c.talk("אני רוצה לקבוע", text)
    assert c.s.booked and not c.store.gaps("studio-liba")


def test_whoever_asks_about_the_question_itself_gets_one_answer(everyone):
    c = Call(everyone["bistro"])
    assert says(c.say("אפשר לבוא בלי להזמין?"), "walk_in") and not c.store.gaps("bistro")


def test_the_team_will_say_when_and_we_do_not_add_that_we_do_not_know(isp):
    c = isp()
    said = c.talk("אנחנו עוברים דירה בחודש הבא, מה עושים?", "כן, בבקשה", "דנה כהן", "אז זה בטוח יהיה מוכן לפני המעבר?")
    assert says(said, "deadline_noted") and not says(said, "fallback_unknown")


def test_the_visit_and_not_the_membership(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "מחר בשמונה", "מיכל. אפשר לבטל אם משהו קורה?")
    assert says(said, "visit_terms") and "14 יום" not in said


# ------------------------------------------------------------ "לכמה אנשים?"

def test_an_hour_is_not_a_number_of_people(everyone):
    c = Call(everyone["bistro"])
    said = c.talk("אני רוצה לשמור שולחן", "מחר בשמונה")
    assert says(said, "and_people") and "בערב" in said and c.s.people == 1 and c.s.waiting == "people"
    said = c.say("ארבעה")
    assert c.s.people == 4 and c.s.booked and "לארבעה" in said


def test_still_need_to_know_how_many(everyone):
    c = Call(everyone["bistro"])
    c.say("אני רוצה לשמור שולחן")
    assert says(c.say("רונית לוי"), "and_people") and c.s.name == "רונית לוי"
    said = c.say("יש חניה?")
    assert "חניה חינם" in said and says(said, "and_people") and c.s.waiting == "people"


# ------------------------------------------------------------ כל הדרכים לבקש מועד

@pytest.mark.parametrize("text", """אני רוצה לשריין מקום
אפשר לשריין מקום?
רציתי להזמין מקום
אשמח לתור
תכניסי אותי ליומן
בא לי לבוא מחר
קבעי לי תור
תני לי תור
אני רוצה לתאם
אפשר לתאם הגעה?
אני צריך להגיע אליכם השבוע
מתי אתם יכולים לקבל אותי?
איך קובעים?
יש לך משהו פנוי מחר בבוקר?
צריכה תור דחוף""".splitlines())
def test_ways_to_ask_for_a_time(studio, text):
    c = studio()
    c.say(text)
    assert c.s.waiting == "slot" and c.s.slots and not c.llm.calls


@pytest.mark.parametrize("text", ["אני רוצה לשמור שולחן", "תשמרי לי שולחן למחר בערב", "אשמח לשולחן", "אפשר לשריין שולחן?", "יש סיכוי לשולחן הערב?"])
def test_a_table_is_a_booking_too(everyone, text):
    c = Call(everyone["bistro"])
    c.say(text)
    assert c.s.waiting == "people" and not c.llm.calls


def test_a_table_for_four_is_normal(everyone):
    said = Call(everyone["bistro"]).say("אפשר שולחן לארבעה?")
    assert says(said, "table_for") and "ארבעה מקומות" not in said


# ------------------------------------------------------------ חנות: הוא רוצה לבוא בעצמו

@pytest.mark.parametrize("text", ["אני רוצה לבוא", "אפשר לבוא לנסות?", "אפשר לראות את המכשיר לפני?"])
def test_he_wants_to_come_to_the_shop(everyone, text):
    c = Call(everyone["phones"])
    said = c.say(text)
    assert "ברחוב רוטשילד" in said and "₪" not in said and not c.llm.calls


def test_when_can_i_come_to_the_shop(everyone):
    c = Call(everyone["phones"])
    said = c.say("בא לי לקפוץ אליכם מחר")
    assert "שעות הפתיחה" in said and "ברחוב רוטשילד" in said and c.s.owed


@pytest.mark.parametrize("text", ["אפשר לבוא לראות?", "מתי אפשר לבוא?", "איפה החנות?"])
def test_there_is_no_shop(everyone, text):
    assert "אין אולם תצוגה" in Call(everyone["mattress"]).say(text)


# ------------------------------------------------------------ כבר סיפר למה הוא כאן

@pytest.mark.parametrize("text", ["כואב לי הגב כבר שנה, כמה זה עולה?", "הרופא שלי המליץ לי על פילאטיס, כמה עולה מנוי?", "אני רוצה לחזק את הרגליים, כמה עולה?", "יש לי פריצת דיסק, כמה עולה אצלכם?"])
def test_he_already_said_why(studio, text):
    said = studio().say(text)
    assert "₪" in said and "מה מביא אותך" not in said and "הפעם הראשונה" in said


@pytest.mark.parametrize("text", ["כמה זה עולה?", "אני רוצה לדעת כמה עולה מנוי"])
def test_and_whoever_did_not_is_asked(studio, text):
    assert "מה מביא אותך" in studio().say(text)


@pytest.mark.parametrize("word,root", [("הגב", "גב"), ("מהגב", "גב"), ("לגב", "גב"), ("השן", "שנ"), ("כלב", "כלב"), ("מיד", "מיד"), ("בקר", "בקר"), ("לחם", "לחמ"), ("ליד", "ליד")])
def test_two_letter_nouns(word, root):
    assert stem(word) == root


def test_my_back_is_a_need():
    assert Director._means("כואב לי הגב כבר שנה", "גב") and not Director._means("יש לי כלב", "לב")


# ------------------------------------------------------------ "השיעור הראשון" הוא לא "האפשרות הראשונה"

@pytest.mark.parametrize("text", ["כמה עולה השיעור הראשון?", "זה השיעור הראשון שלי, אני קצת לחוצה", "השיעור הראשון זה עם מדריכה?", "זאת פעם ראשונה שלי"])
def test_the_first_lesson_is_not_a_choice(studio, text):
    c = studio()
    c.talk("אני רוצה לקבוע", text)
    assert not c.s.booked and c.s.waiting == "slot"


@pytest.mark.parametrize("text", ["הראשון", "האפשרות הראשונה", "הראשונה מתאימה לי", "השעה הראשונה"])
def test_the_first_option_is(studio, text):
    c = studio()
    c.talk("אני רוצה לקבוע", text)
    assert c.s.booked


# ------------------------------------------------------------ בחינם או לא

@pytest.fixture
def free_trial(studio):
    """אותו סטודיו, ושיעור הניסיון בו בלי תשלום."""
    from dataclasses import replace

    def make(*replies):
        c = studio(*replies)
        b = c.c.director.b
        return Call(replace(b, products=[replace(p, price=0, per="", say="") if p.id == "trial" else p for p in b.products]), *replies)
    return make


@pytest.mark.parametrize("text", ["השיעור הראשון חינם?", "יש שיעור ניסיון חינם?", "הפעם הראשונה בחינם?"])
def test_is_the_first_one_free(studio, free_trial, text):
    assert studio().say(text).startswith("לא, שיעור ניסיון עולה 60 ₪")
    assert free_trial().say(text).startswith("כן, שיעור ניסיון זה בלי תשלום")


def test_do_i_have_to_pay(studio, free_trial):
    assert studio().say("צריך לשלם על שיעור ניסיון?").startswith("כן, שיעור ניסיון עולה 60 ₪")
    assert free_trial().say("צריך לשלם על שיעור ניסיון?").startswith("לא, שיעור ניסיון זה בלי תשלום")


@pytest.mark.parametrize("text", ["כמה זה עולה?", "כמה עולה השיעור הראשון?", "אני רוצה שיעור ניסיון", "זה בחינם?"])
def test_a_free_trial_is_said_and_never_costs_zero(free_trial, text):
    c = free_trial()
    said = c.say(text)
    assert "שיעור ניסיון זה בלי תשלום" in said and "0 ₪." not in said.replace("420 ₪", "") and not c.llm.calls


def test_what_do_i_pay_after_booking_a_free_one(free_trial):
    c = free_trial()
    said = c.talk("אני רוצה לקבוע", "מחר בשמונה", "דנה כהן", "0501234567", "כן", "כמה אני צריכה לשלם?")
    assert "בלי תשלום" in said and "420" not in said


def test_discount_in_the_middle_of_booking(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "יש אצלכם הנחה?")
    assert says(said, "no_discount") and c.s.waiting == "slot" and not c.llm.calls


# ------------------------------------------------------------ מתרגש, ממהר

@pytest.mark.parametrize("text", ["זה השיעור הראשון שלי, אני קצת לחוצה", "אני קצת מתרגשת, זאת פעם ראשונה"])
def test_nervous_before_the_first_time(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "nervous_first") and "תפסתי" not in said and not c.s.waiting


def test_nervous_while_choosing_a_time(studio):
    c = studio()
    said = c.talk("אני רוצה לקבוע", "זה השיעור הראשון שלי, אני קצת לחוצה")
    assert says(said, "nervous_first") and "שמונה" in said and c.s.waiting == "slot"


def test_the_business_knows_what_calms(everyone):
    said = Call(everyone["dental"]).say("יש לי פחד מרופאי שיניים")
    assert "בהרמת יד" in said


@pytest.mark.parametrize("text", ["אני ממהר", "יש לי רק דקה", "אפשר קצר?", "אני קצת לחוץ עכשיו, אפשר מהר?"])
def test_he_called_us_and_he_is_in_a_hurry(everyone, text):
    for b in ("studio-liba", "galnet", "bistro"):
        c = Call(everyone[b])
        said = c.say(text)
        assert says(said, "hurry") and "תפסתי" not in said and not c.llm.calls


def test_in_a_hurry_nobody_asks_him_about_himself(studio):
    c = studio()
    said = c.say("אין לי הרבה זמן, כמה זה עולה?")
    assert "60 ₪" in said and "מה מביא אותך" not in said and not c.s.asked


def test_he_has_to_go(studio):
    c = studio()
    said = c.talk("כמה זה עולה?", "אני באמצע ישיבה, לא יכולה לדבר")
    assert says(said, "must_run") and c.s.waiting == "callback"
