"""מי שמתאר מה לא בסדר, אצל עסק שזה בדיוק מה שהוא מתקן, מקבל תשובה מיד: מילה אנושית, ומה שעוד חסר כדי לטפל."""

import pytest
from conftest import Call, says
from kinds_kit import filled

from sochen.brain.discovery import WRONG
from sochen.brain.phrases import predictable

SAID = {
    "home": ["קצר בחשמל, קפץ לי כל הבית", "התפוצץ לי צינור", "יש לי נזילה מתחת לכיור", "אין לי מים חמים", "הדוד לא מחמם", "הכיור סתום", "נפל לי החשמל", "השירותים עולים על גדותיהם", "הברז במטבח מטפטף", "צריך להחליף שקע"],
    "garage": ["נורת מנוע דולקת לי", "נדלקה לי נורה בלוח", "האוטו עושה רעש מוזר כשאני בולם", "הרכב רועד בנסיעה", "הבלמים חורקים", "המזגן באוטו לא מקרר", "האוטו מושך ימינה", "דולף שמן מהאוטו", "יש ריח שרוף מהמנוע", "המנוע עושה רעש"],
    "vet": ["הכלב שלי צולע", "הכלבה מקיאה מהבוקר", "החתול לא אוכל כבר יומיים", "לכלב יש פצע ברגל", "החתולה משתינה בכל הבית", "הכלב מתגרד בלי הפסקה", "נפל לה הפרווה", "אימצנו גור"],
    "clinic": ["כואב לי הגב כבר חודש", "נתפס לי הצוואר", "קשה לי לישון מהכאבים", "סובבתי את הקרסול", "יש לי נימול ביד", "עברתי ניתוח בכתף לפני חודש"],
    "dental": ["כואבת לי השן", "נפלה לי סתימה", "נשברה לי שן", "החניכיים שלי מדממות", "יש לי נפיחות בלחי", "הגשר זז לי", "השן רגישה לקר"],
    "office": ["פיטרו אותי בלי שימוע", "אני צריך צוואה", "קיבלתי כתב תביעה", "אני מתגרשת", "הבוס שלי לא משלם לי שעות נוספות"],
}


@pytest.mark.parametrize("kind, said", [(k, x) for k, xs in SAID.items() for x in xs])
def test_what_is_wrong_is_answered_at_once(kind, said):
    c = Call(filled(kind))
    reply = c.say(said)
    assert not c.llm.calls and reply.rstrip().endswith(("?", ".")) and "איך אני" not in reply and "מה קרה" not in reply and "במה מדובר" not in reply
    assert c.s.mode == "sales" and not c.store.tickets()


@pytest.mark.parametrize("said, poor", [("הכלב שלי צולע", "מסכן"), ("הכלבה מקיאה מהבוקר", "מסכנה")])
def test_the_animal_gets_a_word_too(said, poor):
    reply = Call(filled("vet")).say(said)
    assert poor in reply.replace(",", " ").replace(".", " ").split() and "בדיקה" in reply and "חיסון" not in reply


def test_a_new_puppy_is_good_news_and_starts_where_the_owner_said():
    reply = Call(filled("vet")).say("אימצנו גור")
    assert "מזל טוב" in reply and "בבדיקה, 250 ₪" in reply


def test_a_broken_tooth_is_not_asked_about_the_last_checkup():
    c = Call(filled("dental"))
    assert "האחרונה" not in c.say("נשברה לי שן")
    assert c.s.recommended


def test_what_the_owner_wrote_about_exactly_this():
    assert "בלי תור" in Call(filled("garage")).say("יש לי פנצ'ר")


def test_with_no_checkup_on_the_list_the_visit_itself_is_offered():
    c = Call(filled("garage"))
    c.c.director.b.products[:] = [p for p in c.c.director.b.products if "אבחון" not in p.name]
    c.talk("הבלמים חורקים")
    assert says(reply := c.say("מאזדה 3, 2019"), "see_it") and "טיפול קטן" not in reply


def test_a_word_in_common_is_not_the_same_fault():
    d = Call(filled("garage")).c.director
    assert not d._find_problem("נורת מנוע לא נכבית") and not d._find_problem("יש ריח שרוף מהמנוע")
    assert all(d._find_problem(x) for x in ("האוטו פשוט לא מתניע", "הרכב לא מצליח להניע", "הוא מסרב להניע"))


@pytest.mark.parametrize("kind, said", [("garage", "הוא מסרב להניע"), ("garage", "המצבר מת"), ("software", "קשה לי להתחבר"), ("software", "שכחתי את הסיסמה"), ("software", "המערכת לא נפתחת לי מהבוקר")])
def test_a_fault_with_written_steps_starts_them(kind, said):
    c = Call(filled(kind))
    c.say(said)
    assert c.s.mode == "support" and c.s.stage == "steps" and not c.llm.calls


@pytest.mark.parametrize("said", ["אני רוצה לקבוע תור", "כמה עולה טיפול?", "אתם פתוחים בשישי?", "יש לי שאלה", "מעולה, תודה"])
def test_not_everything_is_a_fault(said):
    assert not WRONG.search(said)


# ---- בטיחות

@pytest.mark.parametrize("said", ["יש ריח של שרוף מהשקע", "יוצאים ניצוצות מהשקע", "הלוח חשמל מפצפץ"])
def test_a_burning_socket_is_safety_first_and_then_the_repair(said):
    c = Call(filled("home"))
    assert says(reply := c.say(said), "emergency_electric") and "102" not in reply and reply.endswith("ובאיזו עיר זה?")
    assert len(c.store.tickets()) == 1
    assert says(Call(filled("restaurant")).say(said), "emergency_electric")


@pytest.mark.parametrize("said", ["הכלב בלע רעל עכברים", "הכלבה נדרסה", "החתול נפל מהמרפסת", "הוא אכל שוקולד, זה מסוכן?", "הכלב לא נושם טוב"])
def test_an_animal_in_danger_does_not_wait_for_an_appointment(said):
    c = Call(filled("vet"))
    assert says(reply := c.say(said), "pet_now") and "דחופים בלי תור" in reply and "₪" not in reply
    assert c.s.waiting == "name" and c.store.tickets()


@pytest.mark.parametrize("said", ["לפני שנה הוא נדרס", "כמה עולה טיפול בנדרס?", "הוא אוכל רק שוקולית"])
def test_but_a_story_about_the_past_is_not_an_emergency(said):
    c = Call(filled("vet"))
    c.say(said)
    assert not c.store.tickets()


def test_only_a_vet_records_the_words_for_animals():
    has = {k: {p.text for p in predictable(filled(k))} for k in ("vet", "shop", "insurance")}
    assert any("מסכנה" in x or "לא מחכים לתור" in x for x in has["vet"]) and not any("לא מחכים לתור" in x for x in has["shop"])
    assert any("איזה בהלה" in x for x in has["insurance"]) and not any("איזה בהלה" in x for x in has["shop"])
