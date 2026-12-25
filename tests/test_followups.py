"""שאלות המשך, כללי העסק, ומה שלא אומרים ללקוח. הכול בלי לחכות למודל."""

import pytest
from conftest import Call, says

from sochen.brain.sense import read
from sochen.hebrew.parse import find_name


def quiet(c, *texts):
    before = len(c.llm.calls)
    for text in texts:
        said = c.say(text)
    assert len(c.llm.calls) == before, said
    return said


# ---- שעות

def test_and_on_friday(studio):
    c = studio()
    first = quiet(c, "מה השעות שלכם?")
    assert "משמונה בבוקר עד תשע בערב" in first and "בשישי עד אחת בצהריים" in first
    assert quiet(c, "וביום שישי עד מתי?").startswith("עד אחת בצהריים") and not c.s.slots
    assert quiet(c, "ובשבת?").startswith("בשבת אנחנו סגורים, וביום שישי פתוחים")


# ---- הכללים של העסק

@pytest.mark.parametrize("text,has", [("מה קורה אם אני מבטלת באמצע החודש?", "14 יום"), ("מתי מתקינים?", "חמישה ימי עסקים")])
def test_the_rules_of_the_business(studio, isp, text, has):
    assert has in quiet(studio() if "14" in has else isp(), text)


def test_is_that_ok(studio):
    said = quiet(studio(), "אני בהיריון, חודש חמישי, זה בסדר?")
    assert "אישור רופא" in said


# ---- עוד סניף

def test_another_branch(studio):
    c = studio()
    said = quiet(c, "יש לכם עוד סניף?")
    assert says(said, "one_place") and c.s.owed
    assert not says(quiet(c, "אז אין לכם סניף בחיפה?"), "one_place")


# ---- שומרים מקום בינתיים

def test_a_place_is_kept_while_she_checks_her_diary(studio):
    c = studio()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    assert says(quiet(c, "אני אבדוק את השעות, תודה"), "slot_hold") and not c.s.booked
    quiet(c, "כן")
    assert c.s.booked


def test_whoever_does_not_want_a_place_kept_is_called_back(studio):
    c = studio()
    c.talk("אני רוצה לקבוע שיעור ניסיון", "אני אבדוק ביומן ואחזור אליכם")
    quiet(c, "לא, עזבי")
    assert c.s.waiting == "callback" and not c.s.booked


# ---- "להתייעץ" רק כשיש עם מי

def test_consulting_needs_someone():
    assert all(m.key != "consult" for m in read("אני אבדוק את השעות, תודה", "sales").options)


# ---- לא מדברים על המערכת

@pytest.mark.parametrize("text", ["השעות הפנויות מגיעות מהמערכת.", "זה לא מופיע אצלי במאגר.", "אין לי מידע על תוכניות גדולות יותר."])
def test_nobody_hears_about_the_system(studio, text):
    c = studio()
    c.say("מה השעות שלכם?")
    found = c.c.guard.check(text, c.s, "מה השעות שלכם?")
    assert found and found.kind == "machine" and "מערכת" not in found.fix


# ---- לשדרג, ולקנות מתנה

def test_a_bigger_one(studio):
    c = studio()
    quiet(c, "היי, אני כבר לקוחה שלכם ואני רוצה לשדרג")
    said = quiet(c, "יש לכם תוכניות גדולות יותר?")
    assert says(said, "choice_biggest") and "540 ₪" in said and "420" not in said
    assert says(quiet(c, "זה יקר מדי, האם יש משהו סביר יותר?"), "choice_smaller") and c.s.focus


def test_the_next_step_up_is_not_the_biggest(isp):
    c = isp()
    quiet(c, "היי, אני כבר לקוחה שלכם ואני רוצה לשדרג")
    assert says(quiet(c, "יש משהו מהיר יותר?"), "choice_biggest", "choice_bigger")


def test_a_gift_that_costs_less(studio):
    c = studio()
    quiet(c, "היי, אני רוצה לקנות לאחותי מתנה ליום הולדת")
    assert "60 ₪" in quiet(c, "אוף, אני לא יודעת, זה קצת הרבה... מה יש עוד?")
    assert "650 ₪" in quiet(c, "אולי הכרטיסיה של עשרה? זה נראה הכי טוב.")
    assert c.s.did("ticket") is False
    quiet(c, "כן, אני חושבת שכן, אבל איפה אפשר להשאיר את הפרטים?")
    assert c.s.did("ticket") and c.s.waiting == "name"


# ---- "נשמע סביר", ו"איפה משאירים פרטים?"

def test_sounds_reasonable_is_a_yes(studio):
    c = studio()
    quiet(c, "כמה זה עולה?")
    quiet(c, "נשמע סביר")
    assert c.s.waiting == "slot"


def test_where_do_i_leave_my_details(studio, isp):
    c, d = studio(), isp()
    quiet(c, "איפה אפשר להשאיר פרטים?")
    quiet(d, "איפה אפשר להשאיר פרטים?")
    assert c.s.waiting == "slot" and d.s.waiting in ("name", "phone")


# ---- אחרי שכבר הבטחנו לחזור

def test_they_already_know(studio):
    c = studio()
    c.talk("היי, אני לקוח שלכם כבר שלוש שנים, ואני משלם יותר ממי שמצטרף עכשיו", "משה אלבז, 0525556677")
    assert says(quiet(c, "כן, נכון. אז מתי אני יכול לקבל תשובה?"), "when_call") and c.s.phone_confirmed
    c.s.waiting = None
    assert says(quiet(c, "תתקשרו אליי, אני מחכה לתשובה."), "they_know") and "דחוף" in str(c.store.tickets()[0])


# ---- מילות מילוי הן לא שם

@pytest.mark.parametrize("text,name", [("אה, ואפשר להביא גם חברה?", None), ("אמממ, דנה", "דנה"), ("ועד מתי זה?", None), ("נו נו", None), ("אה, רועי שגב", "רועי שגב"), ("רגע, יש לי שאלה", None)])
def test_a_hum_is_not_a_name(text, name):
    assert find_name(text, asked=True) == name


def test_the_fair_price_of_a_loyal_customer_is_for_the_team(businesses):
    c = Call(businesses["studio-liba"])
    said = quiet(c, "היי, אני לקוח שלכם כבר שלוש שנים, ואני משלם יותר ממי שמצטרף עכשיו")
    assert says(said, "loyal_first") and "המחיר" in c.store.tickets()[0]["title"] and "כרטיסייה" not in said


# ---- "לא צריך צוות, תגידו לי עכשיו"

def test_whoever_wants_it_explained_now_gets_it_now(isp):
    c = isp()
    quiet(c, "כמה זה עולה?", "מה זה אני מקבל בדיוק?")
    assert says(quiet(c, "ומה זה כולל בדיוק? תגידו לי מה אני קונה."), "inside_again")
    said = quiet(c, "לא צריך צוות, אני רוצה שתגידו לי עכשיו.")
    assert says(said, "explain_lead") and says(said, "explain_more") and "99 ₪" in said and "להתנתק בכל רגע" in said
    again = quiet(c, "לא מעניין אותי צוות, אני רוצה את ההסבר.")
    assert again != said and not c.c.ended and not says(again, "advance_lead")


def test_nobody_is_offered_a_call_he_already_refused(isp):
    c = isp()
    quiet(c, "כמה זה עולה?")
    assert "99 ₪" in quiet(c, "לא צריך מישהו אחר, תגיד לי את המחיר שוב.")
    for text in ("יש התחייבות?", "ומה עם הנתב הישן?", "כמה זמן לוקחת ההתקנה?"):
        assert not says(c.say(text), "advance_lead")


def test_only_the_call_is_refused(isp):
    c = isp()
    quiet(c, "כמה זה עולה?")
    assert says(quiet(c, "לא צריך שיחזרו אליי"), "no_team") and not c.c.ended and not c.s.refusals


def test_the_question_inside_tell_me(isp):
    c = isp()
    quiet(c, "אני רוצה להתחיל")
    assert "חמישה ימי עסקים" in quiet(c, "לא צריך שיחזרו אליי, תגידי לי עכשיו מתי אפשר להתקין")


# ---- הוא יחזור אלינו

def test_whoever_calls_back_himself_is_let_go(isp):
    c = isp()
    quiet(c, "היי, רציתי לשמוע פרטים על מה שאתם מציעים", "אני רוצה לספר לבעלי")
    said = quiet(c, "אוקיי, אני אדבר איתו ואחזור אליכם. תודה רבה.")
    assert says(said, "will_return_talk") and c.c.ended and c.s.outcome == "undecided"


def test_he_will_send_the_number(isp):
    c = isp()
    quiet(c, "אני רוצה להצטרף", "אנחנו שניים")
    c.s.waiting = "phone"
    assert says(quiet(c, "אני אשלח לכם את מספר הטלפון"), "phone_here") and c.s.waiting == "phone"


def test_you_explained_enough(isp):
    c = isp()
    quiet(c, "כמה זה עולה?")
    quiet(c, "לא, הסברת לי מספיק, תודה.")
    assert c.c.ended


# ---- תוספת, רק למי שתיאר שהוא צריך אותה, והסכום הכולל מחושב

def test_an_addon_for_whoever_needs_it(isp):
    c = isp()
    quiet(c, "היי, רציתי לשמוע פרטים על מה שאתם מציעים", "אנחנו שלושה בבית, זה בערך.")
    said = quiet(c, "כן, יש חדר אחד שמשם זה ממש קופץ.")
    assert "מגדיל טווח, 15 ₪ לחודש" in said and "סיב 600 מגה" in said
    assert "114 ₪ לחודש" in quiet(c, "אני צריכה לדעת את המחיר המדויק ואת כל הפרטים.")


def test_no_addon_for_whoever_does_not(isp):
    c = isp()
    quiet(c, "היי, רציתי לשמוע פרטים על מה שאתם מציעים", "אנחנו שלושה")
    assert "מגדיל" not in c.say("לא, הכול תקין")


def test_three_people_are_not_three_years(isp):
    c = isp()
    quiet(c, "היי, רציתי לשמוע פרטים על מה שאתם מציעים")
    assert "זמן" not in quiet(c, "אנחנו שלושה בבית, זה בערך.").split("?")[0]


def test_what_a_whole_year_costs(isp):
    c = isp()
    assert "1,188 ₪" in quiet(c, "כמה זה באמת יעלה לי במשך כל תקופת ההתקשרות?")


def test_what_is_in_the_package_before_any_price(isp):
    said = quiet(isp(), "מה בדיוק כלול בחבילה הזו?")
    assert "סיב 600 מגה" in said and "99 ₪" in said and "נתב" in said


# ---- קודם כול מקשיבים

def test_listen_to_me(isp):
    c = isp()
    quiet(c, "אהלן, מה שלומך?")
    assert says(quiet(c, "אני ממש צריך שתקשיבו לי רגע"), "listening")


def test_a_loyal_customer_asks_to_be_considered(isp):
    c = isp()
    assert "79 ₪" in quiet(c, "היי, אני לקוחה כבר חמש שנים ואני משלמת יותר ממי שמצטרף היום")
    assert says(quiet(c, "שיתחשבו במקרה שלי"), "my_case") and c.store.tickets()
