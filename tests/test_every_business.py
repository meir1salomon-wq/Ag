"""לא רק סטודיו וספק אינטרנט: מסעדה, מוסך, חנות מזרנים ומרפאת שיניים. כל שיחה כאן נכשלה פעם."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from conftest import Call, says
from sochen.brain.business import load_all


@pytest.fixture(scope="session")
def kinds():
    return load_all(Path(__file__).parent / "businesses")


@pytest.fixture
def bistro(kinds):
    return lambda *a, **k: Call(kinds["bistro"], *a, **k)


@pytest.fixture
def garage(kinds):
    return lambda *a, **k: Call(kinds["garage"], *a, **k)


@pytest.fixture
def shop(kinds):
    return lambda *a, **k: Call(kinds["mattress"], *a, **k)


@pytest.fixture
def dentist(kinds):
    return lambda *a, **k: Call(kinds["dental"], *a, **k)


def tickets(c):
    return c.store.tickets(c.c.b.id)


# ------------------------------------------------------------ מסעדה


def test_a_table_is_ordered_like_an_appointment(bistro):
    c = bistro()
    assert says(c.say("היי, אפשר להזמין שולחן להערב?"), "ask_people")
    c.say("לארבעה")
    assert "שולחן לארבעה" in c.say("בשמונה") and c.s.people == 4 and c.s.booked.start.hour == 20 and not c.llm.calls


@pytest.mark.parametrize("text,people", [("היי, אנחנו רוצים לבוא היום בשמונה, שלושה מבוגרים ושני ילדים", 5), ("אפשר שולחן לי ולאשתי מחר בשמונה בערב?", 2),
                                         ("יש לכם מקום לזוג וילד מחר בשמונה בערב?", 3), ("שולחן לשישה אנשים מחר בשמונה בערב", 6)])
def test_everybody_gets_a_seat(bistro, text, people):
    c = bistro()
    said = c.say(text)
    assert c.s.people == people and c.s.booked and ("שניים" if people == 2 else {3: "שלושה", 5: "חמישה", 6: "שישה"}[people]) in said


@pytest.mark.parametrize("text", ["אפשר להזמין שולחן לעשרים וחמישה איש?", "היי, אני רוצה לחגוג יום הולדת לאמא, נהיה חמישה עשר איש"])
def test_a_big_group_goes_to_the_team(bistro, text):
    c = bistro()
    said = c.say(text)
    assert says(said, "support_group") and c.s.waiting == "name" and tickets(c)[0]["title"].startswith("קבוצה גדולה")
    assert says(said, "feast") == ("הולדת" in text)


def test_can_we_just_walk_in(bistro):
    c = bistro()
    assert says(c.say("אפשר לבוא בלי להזמין?"), "walk_in")
    assert says(c.say("כן"), "ask_people")
    c = bistro()
    c.say("צריך להזמין מקום מראש?")
    assert says(c.say("לא תודה, ננסה את מזלנו"), "walk_in_ok") and c.c.ended


def test_i_ordered_a_table_and_i_want_to_cancel(bistro):
    c = bistro()
    assert says(c.say("שלום, הזמנתי שולחן להיום ואני רוצה לבטל"), "visit_phone") and c.s.mode != "retention"


def test_we_will_be_late(bistro):
    c = bistro()
    assert says(c.say("היי, קבעתי שולחן לשמונה ואנחנו נאחר בחצי שעה"), "ask_name_order")      # בלי שם אין את מי לעדכן
    assert says(c.say("דנה לוי"), "running_late_told") and c.plan.end and tickets(c)


@pytest.mark.parametrize("text", ["האוכל הגיע קר והמלצר התעלם מאיתנו", "חיכינו שעה לאוכל", "מצאתי שערה בסלט", "יצאנו מאוכזבים, חיכינו שעה לשולחן"])
def test_a_bad_evening(bistro, text):
    c = bistro()
    assert says(c.say(text), "support_complaint") and "complaint" in tickets(c)[0]["kind"] and not c.llm.calls


def test_first_what_happened(bistro):
    c = bistro()
    assert says(c.say("היינו אצלכם אתמול והשירות היה נוראי"), "complaint_open") and not tickets(c)
    assert says(c.say("חיכינו שעה לאוכל והמלצרית התעלמה מאיתנו"), "support_complaint")


@pytest.mark.parametrize("hour,opening", [(11, "עוד לא, פותחים היום"), (19, "כן, אנחנו פתוחים עד")])
def test_are_you_open_right_now(bistro, hour, opening):
    assert bistro(now=datetime(2026, 12, 23, hour, 20)).say("אתם פתוחים עכשיו?").startswith(opening)


def test_a_table_is_offered_and_not_a_time(bistro):
    assert says(bistro().say("כמה עולה אצלכם?"), "advance_seat")


# ------------------------------------------------------------ מוסך


def test_a_question_that_was_answered_is_not_asked_again(garage):
    c = garage()
    first = c.say("היי, אני צריך לעשות טיפול לאוטו")
    assert "איזה רכב זה" in first and not c.llm.calls
    assert "איזה רכב זה" not in c.say("מאזדה 3, 2018")


def test_the_business_wrote_what_a_problem_sounds_like(garage):
    c = garage()
    assert "האורות בלוח דולקים" in c.say("האוטו לא מניע")
    assert "מצבר ריק" in c.say("לא")
    assert "גרר" in c.say("אין לי כבלים")


def test_do_you_do_this(garage):
    c = garage()
    said = c.say("היי, אני רוצה לקנות רכב יד שנייה, אתם בודקים?")
    assert said.startswith("כן, בדיקה לפני קנייה זה 350 ₪") and not c.s.slots and not c.llm.calls


def test_nobody_guesses_whether_it_is_safe(garage):
    c = garage()
    c.say("יש לי נורה אדומה בלוח מחוונים")
    said = c.say("אפשר להמשיך לנסוע?")
    assert says(said, "risk_check") and c.s.slots and "מעולה" not in said and "יופי" not in said


def test_whoever_was_just_here_is_not_sold_another_one(garage):
    c = garage()
    said = c.say("היי, עשיתי אצלכם טיפול לפני שבוע ועכשיו האוטו עושה רעש")
    assert says(said, "sorry_again") and "אחריות של חצי שנה" in said and says(said, "support_again") and c.s.client and len(tickets(c)) == 1


@pytest.mark.parametrize("text", ["אתם יקרים, המוסך השני אמר לי 400 שקל", "חבר שלי שילם 350 על אותו טיפול", "ראיתי את זה באינטרנט ב-300"])
def test_a_price_he_heard_elsewhere(garage, text):
    c = garage()
    assert "זול יותר" in c.say(text) and "cheaper" in c.s.objections and not c.llm.calls


@pytest.mark.parametrize("text", ["מתי אפשר לאסוף את הרכב?", "האוטו שלי אצלכם מאתמול, הוא מוכן?"])
def test_is_it_ready(garage, text):
    c = garage()
    assert says(c.say(text), "support_status") and tickets(c)[0]["title"] == "לקוח שואל אם זה מוכן"


@pytest.mark.parametrize("text", ["יש לי נורה אדומה בלוח מחוונים", "הבלמים חורקים לי"])
def test_no_how_can_i_help_after_he_said_it(garage, text):
    c = garage("אוי, לא נעים.")
    said = c.say(text)
    assert "איזה רכב זה" in said and not says(said, "how_help")


def test_each_job_has_its_own_length(garage):
    c = garage()
    c.say("אני רוצה לקבוע טיפול גדול")
    c.say("כן")
    c.say("כן")
    row = c.store.bookings("garage")[0]
    assert row["what"] == "טיפול גדול" and row["minutes"] == 240


# ------------------------------------------------------------ חנות באינטרנט


def test_what_if_it_does_not_fit(shop):
    c = shop()
    c.say("כמה עולה מזרן זוגי?")
    assert "מאה לילות" in c.say("ומה אם הוא לא יתאים?") and not c.llm.calls


def test_not_without_trying_it_first(shop):
    c = shop()
    said = c.say("אני לא קונה מזרן בלי לשכב עליו")
    assert "מאה לילות" in said and not said.startswith("שאלה") and "trust" in c.s.objections


def test_he_wants_to_send_it_back(shop):
    c = shop()
    said = c.say("אני רוצה להחזיר את המזרן, הוא קשה לי")
    assert "לוקחים אותו בחזרה" in said and says(said, "support_return") and tickets(c)[0]["title"] == "החזרה או החלפה"


def test_can_i_return_it_is_only_a_question(shop):
    c = shop()
    assert "לוקחים אותו בחזרה" in c.say("אפשר להחזיר אותו אם לא מתאים?") and not tickets(c)


def test_a_size_that_is_not_on_the_list(shop):
    c = shop()
    assert says(c.say("זה רשום אצלכם 160 ואני צריכה 180"), "fallback_unknown") and c.store.gaps("mattress")


def test_payments_are_not_fees(shop):
    c = shop()
    c.say("כמה עולה מזרן זוגי?")
    assert "שנים עשר תשלומים" in c.say("כמה תשלומים אפשר?")
    assert "המשלוח וההחזרה כלולים" in c.say("יש עוד תשלומים?")


def test_we_did_not_do_everything_remotely(shop):
    c = shop()
    c.say("המזרן שהזמנתי לא הגיע")
    said = c.say("כן, עברו שבועיים")
    assert "אני בודקת עם השליח" in said and not says(said, "support_all_done")


def test_a_comparison_without_an_argument_does_not_hang_in_the_air(shop):
    assert "אין חנות ואין מתווכים" in shop().say("ראיתי מזרן כזה ב-1500 באינטרנט")


# ------------------------------------------------------------ מרפאת שיניים


def test_a_toothache_gets_an_appointment(dentist):
    c = dentist()
    said = c.say("כואבת לי השן כבר שבוע")
    assert "מקדימים את התור" in said and c.s.slots and "מעולה" not in said and not says(said, "calm")


def test_fear_gets_the_words_the_dentist_wrote(dentist):
    c = dentist()
    said = c.say("היי, אני מפחדת מרופאי שיניים, לא הייתי עשר שנים")
    assert says(said, "fear_heard") and "בהרמת יד" in said and not c.llm.calls


def test_the_price_of_something_that_has_no_price(dentist):
    c = dentist()
    assert "תלוי במצב של השן" in c.say("כמה עולה סתימה?")
    assert says(c.say("וכתר?"), "same_there")
    assert "250 ₪" in c.say("וכמה עולה הבדיקה?")


def test_the_question_is_at_the_end(dentist):
    assert "מגיל ארבע" in dentist().say("הבן שלי בן חמש, אתם מקבלים ילדים?")


def test_two_appointments(dentist):
    c = dentist()
    assert says(c.say("אפשר לקבוע תור לי ולבעלי?"), "one_each") and c.s.slots


def test_a_cleaning_is_booked_as_a_cleaning(dentist):
    c = dentist()
    c.say("אני רוצה לקבוע ניקוי")
    c.say("הראשון")
    row = c.store.bookings("dental")[0]
    assert row["what"] == "ניקוי אצל שיננית" and row["minutes"] == 40


def test_an_allergy_is_written_with_the_booking(bistro):
    c = bistro()
    c.talk("אפשר שולחן לשניים מחר בשמונה בערב?", "דנה כהן 0521234567")
    assert says(c.say("הבת שלי אלרגית לבוטנים"), "wish_care")
    assert "אלרגית לבוטנים" in c.store.bookings("bistro")[0]["note"]


# ------------------------------------------------------------ סכנה


@pytest.mark.parametrize("text", ["אבא שלי התעלף עכשיו", "הבן שלי לא נושם אחרי שבלע משהו", "יש לי לחץ בחזה", "כואב לי מאוד בחזה", "קשה לי לנשום"])
def test_life_comes_first_in_every_business(bistro, shop, dentist, text):
    for make in (bistro, shop, dentist):
        c = make()
        said = c.say(text)
        assert says(said, "emergency_life") and "מאה ואחת" in said and not c.llm.calls and "חירום" in tickets(c)[0]["title"]


@pytest.mark.parametrize("text,key", [("יש ריח של גז בבית", "gas"), ("אני מריח ריח חזק של גז במטבח", "gas"), ("דולף לי גז מהכיריים", "gas"), ("יש לי דליפת גז, מתי אתם יכולים להגיע?", "gas"),
                                      ("יש פה שריפה!", "fire"), ("האוטו שלי עולה באש", "fire"), ("הנתב בוער", "fire"),
                                      ("יוצא לי עשן מהנתב", "smoke"), ("עולה עשן מהמנוע", "smoke")])
def test_gas_and_fire_come_first_in_every_business(bistro, shop, isp, text, key):
    for make in (bistro, shop, isp):
        c = make()
        said = c.say(text)
        assert says(said, f"emergency_{key}") and "מאה ושתיים" in said and not c.llm.calls and "חירום" in tickets(c)[0]["title"]


@pytest.mark.parametrize("text", ["אין ריח גז, רק רציתי לשאול", "הייתה לנו שריפה לפני שנה ואנחנו מחפשים ספק חדש", "אתם מתקנים דליפת גז?", "יש לכם גלאי עשן?", "העניין הזה בוער לי", "הנתב נשרף אתמול",
                                  "יש לכם מנות על האש?", "נשרף לי הנתב", "אני מחפש טכנאי גז", "יש לכם פינת עישון?"])
def test_smoke_without_fire(isp, text):
    c = isp()
    said = c.say(text)
    assert not says(said, "emergency_gas", "emergency_fire", "emergency_smoke") and not c.s.did("emergency")


def test_what_the_owner_wrote_about_gas_comes_before_the_general_rule(kinds):
    home = replace(kinds["garage"], emergencies="בריח גז סוגרים את הברז הראשי ויוצאים החוצה.")
    said = Call(home).say("יש ריח גז חזק")
    assert "הברז הראשי" in said and says(said, "emergency_own") and says(said, "emergency_number") and not says(said, "emergency_gas")


def test_after_the_danger_nobody_sells(isp):
    c = isp()
    c.say("יש ריח גז חזק")
    said = c.say("אוקיי, יצאנו")
    assert says(said, "danger_go") and "?" not in said and not c.llm.calls
    c = isp()
    c.say("יוצא לי עשן מהנתב")
    said = c.say("ניתקתי אותו, עכשיו אין עשן")
    assert says(said, "danger_over") and c.s.waiting == "phone" and not c.llm.calls
    c.say("0521234567")
    assert tickets(c)[0]["phone"] == "0521234567" or c.finish() is not None and tickets(c)[0]["phone"] == "0521234567"
    c = isp()
    c.say("אני כבר לא רוצה לחיות")
    assert says(c.say("אוקיי, תודה"), "despair_after")


def test_someone_who_does_not_want_to_live(shop):
    said = shop().say("אני כבר לא רוצה לחיות")
    assert says(said, "emergency_despair") and "ער\"ן" in said


def test_what_the_clinic_wrote_about_emergencies(dentist):
    said = dentist().say("יש לי נפיחות בלחי וחום")
    assert says(said, "emergency_own") and "למיון" in said


@pytest.mark.parametrize("text", ["היה לי התקף לב לפני שנתיים", "המחירים שלכם זה התקף לב", "לפעמים קשה לי לנשום באימון", "הכלב שלי לא נושם טוב", "אני מתה על המקום שלכם"])
def test_not_every_mention_is_an_emergency(bistro, text):
    c = bistro()
    said = c.say(text)
    assert not says(said, "emergency_life", "emergency_despair") and not c.s.did("emergency")


# ------------------------------------------------------------ לא חוזרים על עצמנו


def test_moving_house_is_a_conversation_and_not_a_record(isp):
    c = isp()
    said = [c.say(x) for x in ("שלום, אנחנו עוברים דירה בחודש הבא, מה עושים עם זה?", "יש עלויות כלשהן? איך זה עובד?", "מתי זה יכול להיות מסודר?", "אז כל זה בחינם?",
                               "בסדר, מתי הטכנאי יכול לבוא?", "אז זה בטוח יהיה מוכן לפני המעבר?")]
    assert says(said[1], "moving_go") and says(said[2], "move_on") and says(said[3], "offer_free_yes") and says(said[5], "deadline_noted")
    long = [x for s in said for x in s.replace("?", ".").split(".") if len(x.split()) >= 5]
    assert len(long) == len(set(long)) and "לפני המעבר" in tickets(c)[0]["details"] and not c.llm.calls


def test_whoever_waited_for_nothing_gets_more_than_sentences(isp):
    c = isp()
    c.talk("שלום, חיכיתי כל הבוקר לטכנאי ואף אחד לא הגיע", "אני סיגל בן דוד, אתם יודעים מי אני", "0524445566", "כן, בדיוק")
    said = [c.say(x) for x in ("אני צריכה תאריך ושעה ברורה!", "אני רוצה לדעת מתי יגיע הטכנאי!", "אני צריכה התנצלות אמיתית", "אני רוצה שיחזרו לי היום, לא מחר")]
    assert c.s.name == "סיגל בן דוד" and c.s.mode != "sales" and says(said[1], "when_back_honest") and says(said[2], "sorry_truly") and says(said[3], "they_know")
    assert len(set(said)) == 4 and tickets(c)[0]["details"].count("דחוף ללקוח") >= 2 and not c.llm.calls


def test_the_same_answer_is_given_twice_at_most(studio):
    c = studio()
    c.say("כמה עולה שיעור ניסיון?")
    said = [c.say("יש חניה?") for _ in range(4)]
    assert "חניון" in said[0] and sum("חניון" in x for x in said) <= 2 and not says(said[3], "say_again")


def test_a_number_is_asked_for_and_not_misheard(isp):
    c = isp()
    c.talk("תגידו, מה זה השירות הזה? שוב אין אינטרנט בכלל", "מה אני אמור לעשות? כבר עשיתי הכל!", "אני דודי חזן")
    assert says(c.say("תשלחו מישהו!"), "need_phone", "urgent_noted") and "ברח" not in c.c.director.last_reply
    c.talk("תתקנו את זה כבר", "נו, תשלחו מישהו")
    assert says(c.c.director.last_reply, "done_no_phone") and tickets(c)


def test_an_offer_for_customers_only(isp):
    c = isp()
    c.talk("שלום, אני רוצה לבטל", "קיבלתי הצעה משתלמת יותר במקום אחר.")
    assert says(c.say("זה מעניין, אבל אני כבר לקוח אצלכם."), "offer_for_clients")


def test_there_is_nothing_bigger(isp):
    c = isp()
    c.talk("היי, אני כבר לקוחה שלכם ואני רוצה לשדרג", "אני רוצה משהו גדול יותר מהשני האלה.")
    assert says(c.say("לא, אני רוצה משהו גדול יותר, תגידו לי מה יש."), "choice_no_bigger")
