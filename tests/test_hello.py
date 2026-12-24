"""הרגע הראשון של השיחה. כל משפט כאן הוא דרך שבה אנשים באמת מתחילים שיחת טלפון, ועל כולם עונים מיד."""

import re
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import NOW, Call, says
from sochen.brain import manners
from sochen.brain.business import load_all
from sochen.hebrew.parse import asks_for, find_name, introduces
from sochen.store import Store

HERE = Path(__file__).parent


@pytest.fixture(scope="session")
def everyone():
    return {**load_all(HERE.parent / "businesses"), **load_all(HERE / "businesses")}


def tickets(c):
    return c.store.tickets(c.c.b.id)


OPENINGS = """היי, מדברת מיכל
שלום מדבר יוסי, אני צריך עזרה
אני צריכה עזרה במשהו
יש לי בעיה
יש לי איזה עניין איתכם
תוכלי לעזור לי?
רציתי להתייעץ
אני מתקשר לגבי משהו
אני רוצה לברר פרטים
אשמח לפרטים
ראיתי את הפרסומת שלכם
ראיתי אתכם בפייסבוק
חברה המליצה לי עליכם
קיבלתי מכם הודעה
התקשרתם אליי
יש לי שיחה שלא נענתה מהמספר הזה
הלו, שומעים אותי?
הלו, יש שם מישהו?
לא יודע אם הגעתי למקום הנכון
אפשר לדבר עם מישהו?
עם מי אני מדברת?
לאן הגעתי?
תגידי, אתם עדיין עובדים?
רציתי לדעת מה אתם עושים
אפשר עזרה?
שלום, אני לקוח שלכם
אני לקוחה חדשה
בוקר טוב, מה שלומך?
אה, חשבתי שזה מישהו אחר
רגע, שנייה, אני עוצר בצד
סליחה, התקשרתי בטעות
אני מתקשרת בשביל אמא שלי
קיבלתי את המספר שלכם מחבר
ראיתי באינטרנט שיש לכם מבצע
היי, מדברת מיכל, רציתי לשאול כמה זה עולה
שלום מדבר משה כהן, יש לי תקלה
היי זה אבי, קבעתי אצלכם ואני צריך לשנות
מדבר אבי מחברת הביטוח
היי, אפשר לשאול משהו?
יש לי שאלה על החשבונית
שלום, האם הגעתי לשירות הלקוחות?
אני מציע לכם שירותי ניקיון
רציתי לדבר עם המנהל
אפשר לדבר עם דנה?
אני מתקשר בפעם השלישית היום
סוף סוף מישהו עונה
וואי, כמה זמן חיכיתי על הקו
שלום, אני רוצה להתלונן
הייתי אצלכם אתמול ושכחתי את המטרייה
היי, אני מתקשרת לבטל
היי, זה בקשר למודעה
שלום, השארתי פרטים באתר
השארתי לכם הודעה ולא חזרתם אליי
היי, מישהו היה אמור לחזור אליי
אפשר לקבל הצעת מחיר?
שלום, אני צריך טכנאי
אני מחפש עבודה
זאת המרפאה של דוקטור לוי?""".splitlines()


@pytest.mark.parametrize("business", ["studio-liba", "galnet", "bistro", "garage", "mattress", "dental", "phones"])
def test_nobody_waits_for_the_model_to_be_greeted(everyone, business):
    """המודל הוא החלק האיטי. שיחה שנפתחת בשתיקה כבר נשמעת כמו מכונה."""
    slow = []
    for text in OPENINGS:
        c = Call(everyone[business])
        said = c.say(text)
        if c.llm.calls or len(said) < 4 or re.search(r"[$<>{}]", said):
            slow.append((text, said))
    assert not slow


# ------------------------------------------------------------ מציגים את עצמם

@pytest.mark.parametrize("text,name,rest", [
    ("היי, מדברת מיכל", "מיכל", ""), ("שלום מדבר משה כהן, יש לי תקלה", "משה כהן", "יש לי תקלה"), ("זה אבי", "אבי", ""),
    ("שמי רונית, אני מחפשת מידע", "רונית", "אני מחפשת מידע"), ("אני דנה", "דנה", ""), ("כאן יוסי מחולון", "יוסי", "מחולון")])
def test_who_is_speaking(text, name, rest):
    assert introduces(text) == (name, rest)


@pytest.mark.parametrize("text", ["אני חיה לבד", "זה יוסי?", "אני מתקשרת לגבי משהו", "זה יקר", "מדבר כבר שעה בטלפון", "אני רעבה", "זה המספר הנכון?"])
def test_not_an_introduction(text):
    assert introduces(text) is None


def test_hello_by_name_and_then_what_she_asked(studio):
    c = studio()
    said = c.say("היי, מדברת מיכל")
    assert says(said, "met") and "מיכל" in said and c.s.name == "מיכל"
    assert "60" in c.say("רציתי לדעת כמה זה עולה")
    c = studio()
    said = c.say("היי, מדברת מיכל, רציתי לשאול כמה זה עולה")
    assert says(said, "met_short") and "60" in said and said.count("מיכל") == 1


def test_her_name_and_how_are_you(studio):
    said = studio().say("שלום, מדברת מיכל, מה שלומך?")
    assert says(said, "how_are_you") and "מיכל" in said


def test_personal_is_not_a_name():
    assert find_name("זה אישי", asked=True) is None


# ------------------------------------------------------------ עוד לא אמרו כלום

@pytest.mark.parametrize("text,key", [("אני צריכה עזרה במשהו", "help_any"), ("יש לי בעיה", "help_trouble"), ("רציתי להתייעץ", "help_advice"),
                                      ("סוף סוף מישהו עונה", "long_wait"), ("אני מתקשרת בפעם השלישית היום", "called_again"),
                                      ("יש לי שאלה על החשבונית", "ask_away"), ("רציתי לשאול משהו על השיעורים", "ask_away")])
def test_there_is_something_and_we_ask_what(studio, text, key):
    c = studio()
    assert says(c.say(text), key) and not c.llm.calls


@pytest.mark.parametrize("text", ["יש לי בעיה עם הגב", "אני צריכה עזרה לבחור מנוי", "חיכיתי שעה לשיעור ואף מדריכה לא הגיעה", "יש לי שאלה על המחיר",
                                  "אני רוצה להתייעץ עם אשתי"])
def test_what_was_already_said_comes_first(studio, text):
    said = studio().say(text)
    assert not says(said, "help_any", "help_trouble", "help_advice", "long_wait", "called_again", "ask_away")


# ------------------------------------------------------------ התקשרו אליו, או שהוא טעה

def test_we_called_and_we_know_why(studio):
    store = Store()
    item = store.queue_call("studio-liba", "0501234567", "מיכל", "רציתי להזכיר לך את השיעור של מחר.", NOW - timedelta(hours=2))
    store.update_outbox(item, tries=1, status="failed")
    store._run("update outbox set created=?", ((NOW - timedelta(hours=2)).isoformat(timespec="seconds"),))
    said = studio(phone="0501234567", store=store).say("התקשרתם אליי")
    assert says(said, "we_called") and "להזכיר לך את השיעור של מחר" in said


def test_we_do_not_guess_who_called(studio):
    c = studio()
    said = c.say("מישהו התקשר אליי מהמספר הזה")
    assert says(said, "who_called") and "סטודיו ליבה" in said and c.c.b.outbound_reason not in said
    said = c.say("לא יודע")
    assert says(said, "who_called_ask") and c.s.waiting == "phone" and tickets(c)[0]["kind"] == "callback"


def test_he_was_waiting_for_an_answer(studio, isp):
    c = studio()
    said = c.talk("מישהו התקשר אליי מהמספר הזה", "כן, חיכיתי לתשובה על המחיר")
    assert says(said, "waited") and "60" in said
    c = isp()
    said = c.talk("יש לי שיחה שלא נענתה מכם", "כן", "ביקשתי שתבדקו אם אפשר להעביר את הנתב לחדר השני")
    assert says(said, "waited_take") and "להעביר את הנתב" in tickets(c)[0]["details"] and c.s.waiting == "name"


@pytest.mark.parametrize("text", ["השארתי לכם הודעה ולא חזרתם אליי", "היי, מישהו היה אמור לחזור אליי", "אמרתם שתתקשרו אליי ולא התקשרתם", "חיכיתי לטלפון מכם"])
def test_nobody_called_back(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "no_call") and not says(said, "ask_callback") and not c.s.callback


def test_nobody_called_so_please_call(studio):
    c = studio()
    said = c.say("אף אחד לא חזר אליי, תתקשרו אליי היום בשש")
    assert says(said, "no_call_short") and c.s.callback == "היום בשש בערב" and c.s.waiting == "phone"


def test_a_mistake_ends_kindly(studio):
    c = studio()
    assert says(c.say("אה, סליחה, טעות"), "your_mistake") and c.c.ended and c.s.outcome == "wrong_number"
    c = studio()
    c.say("לאן הגעתי?")
    assert says(c.say("לא"), "your_mistake") and c.c.ended
    c = studio()
    c.say("לאן הגעתי?")
    assert says(c.say("כן"), "yes_here") and not c.c.ended


# ------------------------------------------------------------ זה לא אנחנו, או שמחפשים מישהו מסוים

@pytest.mark.parametrize("text", ["שלום, זה המשרד של עורך דין כהן?", "זאת המרפאה של דוקטור לוי?", "הגעתי לפיצה האט?", "זה הבנק?"])
def test_we_say_who_we_are(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "not_that_place") and "סטודיו ליבה" in said and "מרגיז" not in said
    assert says(c.say("אה, אז טעות"), "your_mistake")


@pytest.mark.parametrize("text", ["זה הסטודיו?", "זה המחיר הסופי?", "זאת החברה הכי טובה?", "זה המקום הכי זול?", "הגעתי לסטודיו ליבה?"])
def test_not_another_place(text):
    assert not manners.other_place(text, "סטודיו ליבה", "סטודיו פילאטיס")


@pytest.mark.parametrize("text,who", [
    ("אפשר לדבר עם דנה?", ("דנה", False)), ("דנה נמצאת?", ("דנה", False)), ("זה דני?", ("דני", True)), ("תעבירי אותי לרמי בבקשה", ("רמי", False)),
    ("אפשר לדבר עם רותם כהן מהמכירות?", ("רותם כהן", False)), ("אני מחפש את רמי", ("רמי", False)), ("אפשר לדבר עם דוקטור דוד?", ("דוקטור דוד", False)),
    ("אני מתקשר לגבי משהו", None), ("יש לכם בר?", None), ("אפשר לדבר עם מישהו?", None), ("תעבירי לי את הפרטים", None), ("אני רוצה לדבר עם אשתי", None)])
def test_whom_he_wants(text, who):
    assert asks_for(text) == who


def test_someone_by_name(studio):
    c = studio()
    said = c.say("אפשר לדבר עם דנה?")
    assert says(said, "person_callback") and "דנה" in said and "דנה" in tickets(c)[0]["title"] and c.s.waiting == "phone"
    c = studio()
    assert says(c.say("זה דני?"), "is_it_person") and not tickets(c)
    assert says(c.say("כן, זה אישי"), "person_callback") and "דני" in tickets(c)[0]["title"]
    c = studio()
    c.say("זה דני?")
    assert "60" in c.say("לא משנה, כמה עולה אצלכם?") and not tickets(c)
    c = studio()
    assert says(c.say(f"אפשר לדבר עם {c.c.b.agent.name}?"), "its_me")


def test_pass_a_message(studio):
    c = studio()
    assert says(c.say("תמסרי לדנה שהתקשרתי"), "pass_on") and tickets(c)[0]["title"] == "הודעה לדנה"


def test_someone_or_us(studio):
    c = studio()
    assert says(c.say("אפשר לדבר עם מישהו?"), "talk_to_me") and not tickets(c)
    assert "60" in c.say("כן, רציתי לשאול על המחיר")
    c = studio()
    c.say("יש שם מישהו שיכול לעזור?")
    assert says(c.say("עדיף לי מישהו מהצוות"), "transfer_callback") and tickets(c)


# ------------------------------------------------------------ לא לקוחות

@pytest.mark.parametrize("text", ["אתם מחפשים עובדים?", "אני מחפשת עבודה", "אפשר לשלוח קורות חיים?", "ראיתי שאתם מגייסים", "אני מתקשר לגבי המשרה"])
def test_looking_for_work(everyone, text):
    c = Call(everyone["bistro"])
    assert says(c.say(text), "job_take") and tickets(c)[0]["title"] == "מחפש עבודה" and not c.s.pitched


@pytest.mark.parametrize("text", ["אתם עובדים מחר?", "אני עובדת עד מאוחר", "אני מחפש משהו אחרי העבודה", "הטכנאי שלכם עשה עבודה טובה"])
def test_work_is_not_always_a_job(studio, text):
    c = studio()
    c.say(text)
    assert not tickets(c)


def test_someone_who_sells_to_us(studio):
    c = studio()
    said = c.say("שלום, אני מציע לכם שירותי ניקיון למשרדים")
    assert says(said, "vendor_take") and tickets(c)[0]["title"] == "הודעה לצוות" and not c.s.pitched
    c = studio()
    c.say("מדבר אבי מחברת הביטוח")
    assert says(c.say("רציתי להציע לכם ביטוח לעסק"), "vendor_take") and c.s.name == "אבי"


# ------------------------------------------------------------ מבצע שהוא ראה, ולנו לא סיפרו

@pytest.mark.parametrize("text", ["ראיתי באינטרנט שיש לכם מבצע", "כתוב באתר שיש הנחה", "אמרו לי שיש לכם מבצע"])
def test_we_never_deny_a_sale_he_saw(studio, text):
    c = studio()
    said = c.say(text)
    assert says(said, "promo_claim") and not says(said, "no_promo") and c.s.owed


def test_is_there_a_sale(studio):
    assert says(studio().say("יש לכם מבצעים?"), "no_promo")


# ------------------------------------------------------------ "אני רוצה לבטל", ולא אמר מה

def test_cancel_what(studio):
    c = studio()
    assert says(c.say("אני רוצה לבטל"), "cancel_which") and c.s.mode != "retention"
    assert says(c.say("את השיעור של מחר"), "visit_phone") and c.s.visit == "cancel"
    c = studio()
    c.say("אני רוצה לבטל")
    c.say("את המנוי")
    assert c.s.mode == "retention" and c.s.leaving
    c = studio()
    c.say("אני רוצה לבטל")
    assert says(c.say("מה זה משנה?"), "cancel_which_why")


def test_where_there_is_nothing_but_visits(everyone):
    c = Call(everyone["bistro"])
    assert says(c.say("היי, אני מתקשרת לבטל"), "visit_phone") and c.s.visit == "cancel"


def test_a_reason_instead_of_an_answer(studio):
    c = studio()
    c.say("אני רוצה לבטל")
    c.say("מצאתי מקום אחר יותר זול")
    assert c.s.mode == "retention" and c.s.offers_used and not c.s.visit


@pytest.mark.parametrize("text,visit", [("קבעתי אצלכם ואני צריך לשנות", "move"), ("קבעתי ליום חמישי ואני רוצה לדחות", "move"), ("קבעתי למחר ואני צריכה לבטל", "cancel"),
                                        ("קבעתי לחמישי ואני לא יכולה להגיע", "move")])
def test_he_made_an_appointment(studio, text, visit):
    c = studio()
    assert says(c.say(text), "visit_phone") and c.s.visit == visit


def test_a_technician(isp, everyone):
    c = isp()
    assert says(c.say("שלום, אני צריך טכנאי"), "technician") and c.s.mode == "support"
    c = Call(everyone["bistro"])
    assert says(c.say("שלום, אני צריך טכנאי"), "looking_for_us")


def test_late_in_the_call_it_means_something_else(studio):
    c = studio()
    c.talk("כמה זה עולה?", "כואב לי הגב")
    assert not says(c.say("יש לי בעיה"), "help_trouble")
