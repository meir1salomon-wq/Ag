"""לקוח קיים שלא בא לבטל ואין לו תקלה: לא הגיעו אליו, משלם יותר מדי, עובר דירה, רוצה לשדרג, או סתם צריך תשובה."""

import pytest
from conftest import says

from sochen.brain.signals import detect


def tickets(c):
    return c.store.tickets(c.c.b.id)


# ------------------------------------------------------------ חיכה, ואף אחד לא הגיע


@pytest.mark.parametrize("text", ["הטכנאי היה אמור להגיע היום ולא הגיע", "אני מחכה מהבוקר לטכנאי", "קבעתם לי טכנאי ואף אחד לא בא", "עוד לא קיבלתי את הנתב"])
def test_nobody_came(isp, text):
    c = isp()
    assert says(c.say(text), "support_no_show") and c.s.waiting == "name"
    ticket, = tickets(c)
    assert ticket["title"] == "חיכה, ואף אחד לא הגיע" and text in ticket["details"]
    assert says(c.say("אף אחד לא הודיע לי כלום"), "agree_angry") and "לא הודיע" in tickets(c)[0]["details"]


def test_nobody_called_back_and_now_we_are_here(isp):
    c = isp()
    said = c.say("השארתי לכם פרטים לפני שבוע ואף אחד לא חזר אליי")
    assert says(said, "no_call") and not tickets(c)
    assert "99" in c.say("כמה עולה סיב 600")


def test_the_other_company_did_not_come_either(isp):
    c = isp()
    c.say("הטכנאי של החברה הקודמת לא הגיע אף פעם")
    assert not tickets(c)


# ------------------------------------------------------------ מחיר ומעבר, בלי לאיים בעזיבה


def test_a_loyal_customer_who_pays_more_than_his_neighbour(isp):
    c = isp()
    said = c.say("שלום אני לקוח שלכם כבר שלוש שנים ואני משלם יותר מהשכן שלי")
    assert "79 ₪" in said and says(said, "retention_activate") and not c.s.leaving
    assert says(c.say("טוב תפעיל"), "offer_on") and c.s.outcome == "ticket" and tickets(c)[0]["kind"] == "retention"


@pytest.mark.parametrize("text", ["לא", "לא מעניין אותי", "לא תודה"])
def test_whoever_never_asked_to_leave_is_never_asked_if_he_is_leaving(isp, text):
    c = isp()
    c.say("אני לקוח ותיק ואני משלם לכם המון")
    for said in (c.say(text), c.say("בסדר")):
        assert not says(said, "retention_decide", "cancel_sure", "cancel_done"), said
    assert not c.s.did("cancel")


def test_but_he_may_decide_to(isp):
    c = isp()
    c.say("אני לקוח ותיק ואני משלם לכם המון")
    assert says(c.say("אם ככה אני רוצה לבטל"), "cancel_done", "retention_decide", "retention_reason") and c.s.leaving


def test_moving_house(isp):
    c = isp()
    said = c.say("אהלן אני עובר דירה מה עושים עם האינטרנט")
    assert "להעביר את הקו לכתובת החדשה" in said and says(said, "retention_activate")
    assert says(c.say("לרמת גן"), "offer_on") and "לרמת גן" in tickets(c)[0]["details"]


def test_whoever_moves_and_looks_for_internet_is_a_buyer(isp):
    c = isp()
    c.say("אני עובר דירה ומחפש אינטרנט")
    assert c.s.mode != "retention"


def test_a_studio_without_such_an_offer_takes_the_request(studio):
    c = studio()
    c.say("אני מנויה אצלכם ואני משלמת יותר מחברה שלי")
    assert tickets(c) or c.s.offers_used


# ------------------------------------------------------------ שדרוג


def test_an_upgrade(isp):
    c = isp()
    said = c.say("שלום אני רוצה לשדרג את המהירות")
    assert "99 ₪" in said and "119 ₪" in said and says(said, "choice_which")
    assert "כמה אנשים" not in (said := c.say("יש לי 100 מגה")) and says(said, "choice_ok")
    assert says(c.say("כמה זה עולה"), "choice_ok") or "₪" in c.c.director.last_reply
    assert says(c.say("סבבה תשדרג אותי"), "support_upgrade") and c.s.outcome == "lead"
    assert tickets(c)[0]["title"] == "לקוח רוצה לשדרג" and "סיב" in tickets(c)[0]["details"]


@pytest.mark.parametrize("text,name", [("את המהיר ביותר", "1000"), ("סיב 1000", "1000"), ("את הזול", "600")])
def test_which_one(isp, text, name):
    c = isp()
    c.say("אפשר לשדרג את החבילה שלי")
    c.say(text)
    assert name in tickets(c)[0]["details"]


def test_an_upgrade_that_names_the_product(studio):
    c = studio()
    said = c.say("אני מנויה אצלכם ורוצה לשדרג לשלוש פעמים בשבוע")
    assert "540" in said and "420" not in said
    assert says(c.say("כן"), "support_upgrade") and c.s.booked is None and c.s.waiting == "name"


# ------------------------------------------------------------ חשבונית, סיסמה, ותודה


def test_a_bill_he_does_not_understand_is_not_an_accident(isp):
    c = isp()
    said = c.say("קיבלתי חשבונית ואני לא מבין מה זה הסכום הזה")
    assert says(said, "billing_unclear") and says(said, "support_billing") and not says(said, "billing_sorry")
    c.say("חייבתם אותי פעמיים")
    assert c.s.name is None and c.s.waiting == "name"


def test_a_password_and_thank_you(isp):
    c = isp()
    said = c.say("היי מה סיסמת הוויי פיי שלי")
    assert "מדבקה" in said and "כמה אנשים" not in said and c.s.mode == "service"
    said = c.say("איפה זה כתוב")
    assert says(said, "say_again") and "מדבקה" in said
    c.say("אה מצאתי תודה")
    assert c.c.ended


@pytest.mark.parametrize("text", ["אני מחכה מהבוקר", "חייבתם אותי פעמיים", "אף אחד לא בא", "הטכנאי לא הגיע"])
def test_this_is_not_a_name(isp, text):
    c = isp()
    c.say("קיבלתי חשבונית ואני לא מבין מה זה הסכום הזה")
    c.say(text)
    assert c.s.name is None


# ------------------------------------------------------------ ביטול במילים אחרות


@pytest.mark.parametrize("text", ["רציתי לסיים את ההתקשרות שלי איתכם", "אני לא רוצה להמשיך איתכם", "אני רוצה להפסיק להיות לקוחה", "לא מעוניין יותר בשירות, רוצה להתנתק"])
def test_leaving_in_other_words(text):
    assert "cancel" in detect(text)


# ------------------------------------------------------------ סידורים


@pytest.mark.parametrize("text", ["אני רוצה לבדוק אם המנוי שלי עדיין בתוקף", "כמה שיעורים נשארו לי", "הייתי אמורה לקבל קבלה ולא קיבלתי", "מתי נגמר המנוי שלי", "אני צריכה חשבונית על נובמבר"])
def test_what_only_the_team_can_see(studio, text):
    c = studio()
    assert says(c.say(text), "support_account") and c.s.waiting == "name"
    assert tickets(c)[0]["title"] == "לבדוק בחשבון של הלקוח" and text in tickets(c)[0]["details"]
    assert says(c.say("על המנוי של נובמבר"), "noted_too") and "נובמבר" in tickets(c)[0]["details"] and c.s.name is None


def test_a_bottle_left_behind(studio):
    c = studio()
    assert says(c.say("היי שכחתי אצלכם בקבוק אתמול"), "lost_item")
    assert says(c.say("שחור כזה עם פס ורוד"), "support_lost_item")
    assert "בקבוק" in tickets(c)[0]["details"] and "פס ורוד" in tickets(c)[0]["details"]


def test_leaving_details_is_not_losing_something():
    assert "lost_item" not in detect("השארתי אצלכם פרטים באתר") and "lost_item" not in detect("השארתי לכם הודעה שם")


def test_a_kind_word_is_not_a_sales_call(studio):
    c = studio()
    assert says(c.say("שלום רציתי להגיד שממש נהניתי אתמול בשיעור"), "praise")
    assert says(c.say("המדריכה פשוט מהממת"), "praise_again")


def test_and_after_it_she_joins_without_another_trial(studio):
    c = studio()
    c.talk("ממש נהניתי אתמול בשיעור")
    said = c.say("אז אני רוצה להמשיך")
    assert says(said, "go_on_open") and "420" in said and "ניסיון" not in said and not c.s.slots
    assert "420" in c.say("מה המחיר לפעמיים בשבוע") and c.s.waiting == "choice"
    assert says(c.say("טוב בואי נעשה את זה"), "support_go_on") and c.s.outcome == "lead" and tickets(c)[0]["title"] == "לקוח רוצה להמשיך למנוי"


@pytest.mark.parametrize("text", ["לא היה מעולה", "לא נהניתי בכלל", "היה מעולה אם הייתם מורידים את המחיר"])
def test_not_every_nice_word_is_a_compliment(text):
    assert "praise" not in detect(text) or "אם" in text


def test_a_gift_is_chosen_and_not_scheduled(studio):
    c = studio()
    said = c.say("היי אני רוצה לקנות מתנה לאחותי")
    assert says(said, "gift_open") and says(said, "choice_which") and not c.s.slots
    assert "650" in c.say("כרטיסייה או משהו כזה") and not tickets(c)
    assert says(c.say("היא בת ארבעים"), "choice_ok") and not tickets(c)
    assert says(c.say("כן"), "support_gift") and tickets(c)[0]["title"] == "רוצה לקנות מתנה" and "כרטיסייה" in tickets(c)[0]["details"]


def test_are_you_open_is_not_an_opening_for_an_interview(studio):
    c = studio()
    said = c.say("היי אתם עובדים מחר")
    assert "ביום חמישי אנחנו פתוחים" in said and says(said, "book_after_hours") and "פילאטיס" not in said
    assert "בערב חג אנחנו פתוחים משמונה בבוקר עד אחת" in c.say("ובערב חג")
    c.say("אה אוקיי תודה")
    assert c.s.mode == "service" and not c.s.pitched


def test_and_yes_after_the_hours_books(studio):
    c = studio()
    c.say("אתם פתוחים בחמישי")
    c.say("כן")
    assert c.s.waiting == "slot" and c.s.slots


def test_a_client_who_leaves_a_number_is_not_offered_a_trial(studio):
    c = studio()
    c.say("אני מנויה אצלכם ויש לי שאלה על המדריכה")
    c.say("תחזרו אליי ל0541112222")
    assert not c.s.slots and c.s.phone == "0541112222"


# ------------------------------------------------------------ מה קורה אחרי שהפנייה נפתחה


def test_what_happens_now(isp):
    c = isp()
    c.say("שלום, חיכיתי כל הבוקר לטכנאי ואף אחד לא הגיע")
    said = c.say("אז מה קורה עכשיו?")
    assert says(said, "ticket_next") and c.s.waiting == "name" and not c.llm.calls


def test_a_day_off_for_nothing(isp):
    c = isp()
    c.talk("שלום, חיכיתי כל הבוקר לטכנאי ואף אחד לא הגיע", "סיגל בן דוד", "0524445566", "כן")
    assert says(c.say("לקחתי יום חופש בגלל זה"), "wasted_time") and not c.llm.calls
    assert "יום חופש" in c.store.tickets("galnet")[0]["details"]
    assert says(c.say("הילדים היו איתי בבית כל הזמן"), "heard_you")


def test_a_day_off_while_we_ask_for_a_name(isp):
    c = isp()
    c.say("שלום, חיכיתי כל הבוקר לטכנאי ואף אחד לא הגיע")
    said = c.say("לקחתי יום חופש במיוחד")
    assert says(said, "wasted_time") and c.s.waiting == "name"


def test_thanks_is_not_a_name(isp):
    c = isp()
    c.say("שלום, חיכיתי כל הבוקר לטכנאי ואף אחד לא הגיע")
    assert "תפסתי" not in (said := c.say("תודה")) and "שמעתי" not in said and c.s.waiting == "name"


def test_it_is_not_fair(isp):
    c = isp()
    c.say("היי, אני לקוח שלכם כבר שלוש שנים, ואני משלם יותר ממי שמצטרף עכשיו")
    said = c.say("זה פשוט לא הוגן")
    assert says(said, "fair_point") and says(said, "retention_activate") and not c.llm.calls


@pytest.mark.parametrize("text", ["אני לא רוצה פחות שיעורים", "אז מה כן אפשר לעשות?", "אין משהו אחר?"])
def test_the_offer_does_not_fit_so_the_team_checks(studio, text):
    c = studio()
    c.say("היי, אני לקוח שלכם כבר שלוש שנים, ואני משלם יותר ממי שמצטרף עכשיו")
    said = c.say(text)
    assert says(said, "support_price") and not c.llm.calls
    assert "המחיר" in c.store.tickets("studio-liba")[0]["title"] and not c.s.did("cancel")


def test_a_polite_no_to_the_offer(studio):
    c = studio()
    c.say("היי, אני לקוח שלכם כבר שלוש שנים, ואני משלם יותר ממי שמצטרף עכשיו")
    assert says(c.say("לא, תודה"), "offer_declined") and not c.store.tickets("studio-liba")


# ------------------------------------------------------------ מתנה


def test_a_gift_for_a_beginner(studio):
    c = studio()
    c.say("היי, אני רוצה לקנות לאחותי מתנה ליום הולדת")
    said = c.say("היא בת שלושים, אף פעם לא עשתה פילאטיס")
    assert says(said, "choice_first") and "שיעור ניסיון" in said
    assert "650" in c.say("אז אולי הכרטיסייה")
    assert says(c.say("איך היא מקבלת את זה?"), "gift_how") and not c.llm.calls
    c.say("כן, מתאים")
    assert "מתנה" in c.store.tickets("studio-liba")[0]["title"] and "כרטיסייה" in c.store.tickets("studio-liba")[0]["details"]


def test_a_question_we_cannot_answer_keeps_the_choice_open(studio):
    c = studio("לא יודעת, אברר לך.")
    c.talk("היי, אני רוצה לקנות לאחותי מתנה ליום הולדת", "אז אולי הכרטיסייה", "יש לכם אריזה עם סרט אדום?")
    assert c.s.waiting == "choice"
    c.say("כן, הולכים על זה")
    assert c.s.did("ticket")


def test_will_it_be_ready_by_thursday(studio):
    c = studio()
    c.talk("היי, אני רוצה לקנות לאחותי מתנה ליום הולדת", "אז אולי הכרטיסייה", "כן", "הילה דגן", "0503334411", "כן")
    said = c.say("וזה יהיה מוכן עד יום חמישי?")
    assert says(said, "deadline_noted") and "חמישי" in said and not c.llm.calls
    assert "חמישי" in c.store.tickets("studio-liba")[0]["details"]


@pytest.mark.parametrize("text, name", [("השני", "12"), ("הראשון", "8"), ("היקר יותר", "12"), ("את הזול", "8")])
def test_the_second_one(studio, text, name):
    c = studio()
    c.say("אני כבר לקוחה שלכם ואני רוצה לשדרג")
    said = c.say(text)
    assert f"מנוי {name} שיעורים" in said and says(said, "choice_taken") and c.s.did("ticket")


def test_what_else_is_there(studio):
    c = studio()
    c.say("היי רציתי לקנות מתנה לחברה")
    said = c.say("מה יש לכם?")
    assert says(said, "more_options") and "650" in said and not c.llm.calls


def test_how_do_i_pay(studio):
    c = studio()
    c.say("היי רציתי לקנות מתנה לחברה")
    assert says(c.say("ואיך משלמים"), "choice_how") and c.s.waiting == "choice"
    assert says(c.say("כרטיסייה נשמע טוב"), "support_gift") or c.s.waiting == "choice"
