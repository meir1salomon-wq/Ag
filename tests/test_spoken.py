"""שיחות כמו שהתמלול מביא אותן בטלפון: בלי סימני פיסוק, עם "אה" ו"נו", ובמילים שאנשים באמת אומרים."""

import pytest
from conftest import says

from sochen.brain import signals
from sochen.brain.guard import Guard
from sochen.brain.signals import detect, is_question
from sochen.brain.state import State
from sochen.hebrew.parse import find_name
from sochen.hebrew.patterns import rx
from sochen.hebrew.places import unplaced

# ------------------------------------------------------------ שאלות בלי סימן שאלה


@pytest.mark.parametrize("text", [
    "אה אוקיי וכמה זה יוצא לחודש", "וזה קבוע או שזה קופץ אחרי שנה", "היי יש לכם סיבים בפתח תקווה", "אוקיי ותוך כמה זמן אתם מגיעים להתקין",
    "ואם אני לא מרוצה", "ואין איזה קאץ", "זה באמת 99 שקל", "לכמה זמן", "ואחרי שנה כמה זה יעלה", "צריך להביא משהו", "זה כולל את הנתב או לא", "בכמה זה",
    "תגיד לי איפה אתם נמצאים", "כן אבל כמה זה", "אפשר לבוא בלי ניסיון", "היי רציתי לשאול איפה אתם", "אתם מגיעים גם לחולון", "מה זה אומר להקפיא", "וזה עולה כסף",
    "לא עוד שאלה יש אצלכם מקלחות"])
def test_a_question_is_heard_without_a_question_mark(text):
    assert is_question(text)


@pytest.mark.parametrize("text", [
    "אנחנו ארבע נפשות", "לא הכול סבבה", "זה באמת מעניין", "אני אבוא ביום ראשון או שני", "לא יודעת אם לבוא או לא", "צריך לחשוב על זה", "אוקיי אז תרשום",
    "מה שנוח לכם", "אין פה קליטה בכלל", "למה לא", "זה תלוי כמה זה עולה", "אני מהעבודה הולכת ישר הביתה", "כן בטח"])
def test_and_a_statement_is_not_a_question(text):
    assert not is_question(text)


# ------------------------------------------------------------ מילים שלמות


def test_a_pattern_never_matches_inside_another_word():
    """"תן לי לסיים קוד" רשם פעם בקשת ביטול, כי "קו" נמצא בתוך "קוד"."""
    line = rx("קו|יקר|מתי")
    for word in ("קוד", "קורס", "בעיקר", "בעיקרון", "רשמתי", "מתיש", "נרשמתי"):
        assert not line.search(word), word
    for word in ("הקו", "שהקו", "יקרה", "ויקר", "מתי", "קווים"):
        assert line.search(word) or word == "קווים", word
    assert "cancel" not in detect("רגע, תני לי לסיים קוד פה") and "cancel" in detect("אני רוצה לסיים את המנוי")
    assert "buy" not in detect("אני חושב שאני אסגור אצל מישהו אחר") and "price_question" not in detect("יש לי משהו להעלות")


def test_a_chatty_customer_is_never_cancelled(isp):
    c = isp()
    c.talk("אהלן אהלן, מה שלומך?", "וואו השבוע היה מטורף", "רגע תן לי לסיים קוד פה", "זה עניין של עבודה")
    assert c.s.mode != "retention" and not c.s.did("cancel")


# ------------------------------------------------------------ מי שכבר רוצה


def test_no_i_want_to_close_now_is_a_yes(isp):
    c = isp()
    c.talk("היי חברה המליצה לי עליכם ואני רוצה להתחיל", "שניים")
    assert says(c.say("לא, אני רוצה לסגור עכשיו"), "close_now") and c.s.waiting == "name" and not c.s.refusals
    assert says(c.say("אוקיי מה אני צריכה לעשות עכשיו"), "steps_left") and c.s.waiting == "name"
    assert signals.wish("לא, אני רוצה לסגור עכשיו") and not signals.wish("לא, אני לא רוצה")


def test_asking_when_it_can_be_installed_is_a_step_forward(isp):
    c = isp()
    c.talk("אני רוצה לעבור אליכם", "שלושה")
    said = c.say("סבבה ותוך כמה זמן אתם יכולים להתקין")
    assert "חמישה ימי עסקים" in said and says(said, "close_when") and c.s.waiting == "name" and c.s.outcome == "lead"


def test_a_name_is_not_a_must(isp):
    c = isp()
    c.talk("אני רוצה לעבור אליכם", "שלושה", "יאללה בוא נעשה את זה")
    assert says(c.say("לא רוצה להגיד שם"), "no_name") and c.s.waiting == "phone"
    gone = isp()
    gone.talk("אני רוצה לעבור אליכם", "שלושה", "יאללה בוא נעשה את זה")
    said = gone.say("לא עזוב")
    assert "איך קוראים" not in said and gone.s.waiting != "name" and gone.s.outcome != "lead"


@pytest.mark.parametrize("many", ["אנחנו 5", "חמישה", "אנחנו חמש נפשות"])
def test_a_number_is_the_same_in_digits_and_in_words(isp, many):
    c = isp()
    assert "סיב 1000 מגה" in c.talk("אני רוצה לעבור אליכם", many)


# ------------------------------------------------------------ מחיר


def test_a_price_is_confirmed_even_without_a_question_mark(isp):
    c = isp()
    assert "כן, סיב 600 מגה זה 99" in c.talk("היי ראיתי פרסום שלכם", "זה באמת 99 שקל")


def test_what_happens_to_the_price_later_is_answered_once(isp):
    c = isp()
    c.talk("כמה זה עולה", "שניים")
    first = c.say("וזה קבוע או שזה קופץ אחרי שנה")
    assert "מודיעים לך על זה חודש מראש" in first
    again = c.say("ואחרי שנה כמה זה יעלה")
    assert says(again, "beyond_that") and "99" not in again and c.s.owed


@pytest.mark.parametrize("pays, key", [("אני אצל בזק ומשלם 140 שקל", "pays_more"), ("אני משלמת היום 80 בחודש", "pays_less")])
def test_what_he_pays_today_is_compared_honestly(isp, pays, key):
    c = isp()
    assert says(c.say(pays), key) and not c.llm.calls


def test_our_own_price_is_not_what_he_pays_elsewhere(isp):
    c = isp()
    said = c.talk("כמה זה עולה", "מה בדיוק אני משלם ב-99 ₪")
    assert not says(said, "pays_more", "pays_less") and "נתב" in said


def test_whoever_keeps_asking_what_is_included_gets_it_in_writing(isp):
    c = isp()
    c.talk("כמה זה עולה", "מה אני מקבל ב-99", "אבל מה בדיוק נכלל")
    assert says(c.say("אני צריך לדעת מה בדיוק נכלל"), "inside_in_writing")
    assert says(c.say("כן"), "send_ok") and c.s.did("send_info") and c.s.waiting == "phone"


def test_the_price_of_one_lesson(studio):
    c = studio()
    c.say("יש אפשרות לקנות כרטיסייה")
    assert "65 ₪ לשיעור" in c.say("וכמה זה יוצא לשיעור")


def test_no_special_offers_are_invented(isp):
    c = isp()
    said = c.say("אהלן תגיד יש לכם מבצע עכשיו")
    assert says(said, "no_promo") and "99" in said


@pytest.mark.parametrize("text", ["ואין איזה קאץ", "יש פה איזה מלכוד"])
def test_no_catch(isp, text):
    c = isp()
    assert "אין דמי התקנה" in c.talk("כמה זה עולה", text)


def test_several_wordings_of_one_question(isp):
    for asked in ("לכמה זמן המחיר הזה", "כמה זה יעלה אחרי שנה", "המחיר קופץ"):
        assert "קבוע לשנה שלמה" in isp().talk("כמה זה עולה", asked), asked
    assert "עד 600 מגה" in isp().say("מה המהירות המקסימלית שאתם נותנים")


# ------------------------------------------------------------ מי שמתקשר


def test_a_story_without_a_reason_gets_one_direct_question(isp):
    c = isp()
    c.talk("אהלן", "וואו איזה שבוע היה לי")
    said = c.say("הכול קורה ביחד השבוע הזה")
    assert says(said, "which_side") and says(c.say("אני כבר לקוח שלכם"), "how_help") and c.s.mode != "sales"


def test_an_existing_customer_is_not_sold_what_he_has(isp):
    c = isp()
    c.say("כן שלום אני לקוח שלכם אני עובר דירה בחודש הבא")
    said = c.say("אני רוצה להעביר את האינטרנט לכתובת החדשה")
    assert says(said, "offer_on") and c.s.waiting == "name" and "להעביר את הקו לכתובת החדשה" in c.store.tickets("galnet")[0]["details"]
    assert says(c.say("בחודש הבא"), "noted_too") and "בחודש הבא" in c.store.tickets("galnet")[0]["details"]


def test_a_double_charge_gets_an_apology_and_a_ticket(isp):
    c = isp()
    said = c.say("כבר ביקשתי לבטל לפני שבועיים ועדיין חייבתם אותי")
    assert says(said, "billing_sorry") and says(said, "support_billing") and not says(said, "repair")
    assert says(c.say("זה לא בסדר"), "agree_angry") and c.s.waiting == "name"


def test_enough_checks_send_a_technician(isp):
    c = isp()
    assert says(c.say("הלו מה קורה איתכם זה כבר פעם שלישית השבוע שהאינטרנט נופל"), "support_since")
    said = c.say("אני לא רוצה לעשות כלום כבר עשיתי הכול")
    assert says(said, "support_enough") and "טכנאי" in said and c.s.did("ticket")


def test_a_gift_is_not_an_appointment_for_the_buyer(studio):
    c = studio()
    c.talk("כן היי אני רוצה מנוי לאשתי מתנה ליום הולדת", "יש אפשרות לקנות לה כרטיסייה")
    assert says(c.say("אוקיי אז איך עושים את זה"), "support_gift", "close_gift") and c.s.waiting == "name" and not c.s.slots


def test_where_are_you(studio):
    assert "ברחוב הראשי בגבעתיים" in studio().say("אתם באזור רמת גן")


# ------------------------------------------------------------ קביעת מועד


def test_two_days_at_the_same_hour(studio):
    c = studio()
    c.talk("אני רוצה לקבוע", "יש לכם משהו בערב")
    assert len({x.start.hour for x in c.s.slots}) == 1
    assert says(c.say("שש זה טוב"), "slot_which_day") and c.s.waiting == "slot"


def test_the_hour_changes_and_the_name_is_not_lost(studio):
    c = studio()
    c.talk("אני רוצה לקבוע", "רק בבוקר אני יכולה")
    assert c.s.booked and c.s.waiting == "name"
    c.say("אה לא זה לא מסתדר לי")
    assert c.s.name is None and c.s.waiting == "slot" and not c.s.booked


def test_details_for_the_only_hour_are_a_yes(studio):
    c = studio()
    c.talk("אני רוצה לקבוע", "יום שישי יש", "מעולה")
    c.talk("שני כהן", "0523456789")
    assert c.s.booked and c.s.name == "שני כהן" and c.s.phone == "0523456789"


def test_the_first_of_the_month_is_a_date(isp):
    c = isp()
    c.talk("אני רוצה לעבור אליכם", "שניים")
    assert "באחד לחודש" in c.say("אפשר שההתקנה תהיה בראשון לחודש")


@pytest.mark.parametrize("said, name", [("תקפיאי", None), ("אוקיי בסדר תקפיאי", None), ("שני כהן", "שני כהן"), ("תמי", "תמי"), ("אה לא זה לא מסתדר לי", None)])
def test_a_verb_is_not_a_name(said, name):
    assert find_name(said, asked=True) == name


def test_words_of_the_business_are_not_a_name(isp):
    c = isp()
    c.talk("אני רוצה לעבור אליכם", "שלושה", "יאללה בוא נעשה את זה", "המחיר ומה כלול")
    assert c.s.name is None


# ------------------------------------------------------------ מי שרוצה לעזוב


def test_a_freeze_is_simply_done(studio):
    c = studio()
    said = c.say("היי אני רוצה להקפיא את המנוי שלי")
    assert says(said, "freeze_ok") and "להקפיא את המנוי עד חודש" in said and says(said, "retention_activate")
    longer = c.say("אפשר חודשיים")
    assert says(longer, "offer_limit") and says(longer, "offer_meanwhile")
    assert says(c.say("טוב אז תעשו חודש"), "retention_kept") and c.s.outcome == "retained"
    assert "חודשיים" in c.store.tickets("studio-liba")[0]["details"]


def test_a_question_about_the_offer_is_not_a_yes(studio):
    c = studio()
    c.talk("שלום אני רוצה לבטל", "פשוט לא מגיעה")
    assert says(c.say("מה זה אומר להקפיא"), "retention_activate") and c.s.outcome != "retained"
    assert says(c.say("וזה עולה כסף"), "offer_free")
    assert says(c.say("אוקיי בסדר תקפיאי"), "retention_kept") and c.s.name is None


def test_someone_who_was_hurt_is_heard_first(studio):
    c = studio()
    said = c.talk("הלו אני רוצה לעזוב אתכם", "המדריכה הייתה ממש לא נחמדה אליי")
    assert says(said, "retention_unhappy") and "שיעור אישי" in said and not c.s.did("cancel")
    assert says(c.say("אני אדבר עם בעלי ואחזור אליכם"), "retention_think") and not c.s.did("cancel")
    assert says(c.say("לא תודה"), "no_rush_call") and c.s.outcome == "undecided"


def test_an_unknown_reason_gets_one_question_and_then_the_cancellation(studio):
    c = studio()
    said = c.talk("אני רוצה לבטל את המנוי", "השתנו לי סדרי העדיפויות")
    if not c.s.did("cancel"):
        assert says(said, "retention_anything", "retention_reason", "retention_why") or c.llm.calls
    c.say("לא תודה פשוט תבטלי לי")
    assert c.s.did("cancel")


def test_second_thoughts_stop_the_cancellation(studio):
    c = studio()
    c.talk("אני רוצה לבטל את המנוי", "פשוט תבטלי לי")
    assert c.s.did("cancel")
    said = c.say("רגע בעצם אולי נשאר אני אחשוב על זה")
    assert says(said, "cancel_held") and not c.s.did("cancel") and "לא לבצע" in c.store.tickets("studio-liba")[0]["details"]


def test_what_if_i_leave_in_the_middle(isp):
    assert "אין התחייבות" in isp().say("שלום בעיקרון אני רוצה לברר מה קורה אם אני מבטל באמצע החודש")


# ------------------------------------------------------------ שיחה יוצאת


def test_hello_on_an_outgoing_call_means_who_is_it(studio):
    c = studio(direction="outbound")
    said = c.say("הלו")
    assert says(said, "introduce") and "השארת אצלנו פרטים" in said
    go = c.say("אה כן השארתי פרטים נכון")
    assert says(go, "outbound_go") and go.endswith("?") and not c.llm.calls


def test_not_now_is_asked_only_when(studio):
    c = studio(direction="outbound")
    c.say("לא עכשיו לא מתאים לי")
    assert c.s.waiting == "callback" and not c.llm.calls
    c.say("אולי אחרי החגים")
    assert c.s.callback == "אחרי החגים" and c.s.outcome == "callback"


# ------------------------------------------------------------ מה שהמודל שואל ואומר


def test_when_the_model_asks_when_to_call_the_answer_is_kept(isp):
    c = isp("זה באמת לא פשוט. מתי כדאי שנחזור אליך?")
    c.talk("שלום", "אז ככה הסיפור אצלנו בבית קצת מסובך בזמן האחרון עם כל מה שקורה")
    if c.llm.calls:
        c.say("אולי מחר אחר הצהריים")
        assert c.s.callback and c.s.waiting == "phone"


@pytest.mark.parametrize("bad", ["אני אבדוק מה יש במערכת בשעות האלה.", "כדי לבדוק מה אפשר להציע לך, אני צריך לדעת באיזו כתובת אתה נמצא.", "מה מספר הלקוח שלך?"])
def test_the_model_does_not_invent_checks(businesses, bad):
    assert Guard(businesses["galnet"]).check(bad, State(mode="sales"))


def test_a_question_of_the_model_is_never_cut_in_the_middle(isp):
    """המודל שאל שאלה עם פסיק באמצע, והחצי השני נזרק. הלקוח שמע "מה הכי חשוב לך בבית," ושקט."""
    c = isp("תגידו, מה הכי חשוב לך בבית, המהירות או היציבות?")
    said = c.talk("אהלן", "זה יותר עניין של הקצב אתה יודע איך זה אצלנו עם כל הבלגן")
    assert not said.rstrip().endswith(",")


# ------------------------------------------------------------ מתקשרים בשביל מישהו אחר, ומאיפה


def test_asking_for_mother(studio):
    c = studio()
    said = c.say("שלום אמא שלי בת שבעים זה מתאים לה")
    assert "לא התאמן שנים" in said and "מביא אותך" not in said and c.s.other
    assert says(c.say("אוקיי אז איך קובעים לה"), "slot_two", "slot_two_plain") or c.s.waiting == "slot"
    assert says(c.say("הראשון טוב"), "ask_name_other")
    named = c.say("רבקה כהן")
    assert says(named, "got_name_other") and "נעים" not in named and c.s.gender is None


def test_asking_for_a_daughter_gets_one_question_about_her(studio):
    c = studio()
    assert says(c.say("היי אני מחפשת משהו לבת שלי היא בת 16"), "beyond_that") is False and "במקרה הזה" in c.c.director.last_reply
    said = c.say("היא רוקדת בלט ורוצה להתחזק")
    assert "שיעור ניסיון" in said and "מביא אותך" not in said


@pytest.mark.parametrize("text", ["יש לכם סיבים בפתח תקווה", "אתם מגיעים גם לחולון", "שלום אני גר ביישוב קטן ליד עפולה יש שם סיבים", "אתם מגיעים לקריית אתא"])
def test_a_city_is_an_area(isp, text):
    assert "רוב הערים" in isp().say(text)


def test_the_town_of_the_business_itself(studio):
    assert "ברחוב הראשי בגבעתיים" in studio().say("אתם נמצאים בגבעתיים?")


@pytest.mark.parametrize("text, kept", [("אני קדימה", True), ("הלכתי ברחוב", True), ("יש לי תור ברחובות", False), ("אריאל מדבר", True), ("אנחנו גרים בחריש", False)])
def test_words_that_are_also_towns(text, kept):
    assert (unplaced(text) == text) is kept


# ------------------------------------------------------------ תשובות שהן לא תשובה


def test_yes_is_not_an_answer_to_how_many(isp):
    c = isp()
    c.say("אני רוצה לעבור אליכם")
    assert says(c.say("כן"), "ask_again") and "כמה אנשים" in c.c.director.last_reply
    assert "סיב" in c.say("אהה") and c.s.waiting is None                # פעם אחת בלבד, ואז ממשיכים


def test_uh_huh_is_a_yes_and_never_a_name(isp):
    c = isp()
    c.talk("אני רוצה לעבור אליכם", "שניים")
    assert says(c.say("אהה"), "close_lead") and c.s.waiting == "name"
    c.say("אהה")
    assert c.s.name is None and find_name("אהה", asked=True) is None


def test_what_is_it_asks_for_an_explanation(isp):
    c = isp()
    assert "הנתב שלנו" in c.talk("כמה זה עולה", "אוקיי ומה עם הראוטר זה שלי") and "הנתב שלנו" not in isp().talk("אין לי אינטרנט", "מה זה נתב")


# ------------------------------------------------------------ הפרטים שאפשר לפספס


def test_nobody_leaves_a_callback_without_a_number(isp):
    c = isp()
    c.talk("היי רציתי לשמוע פרטים על מה שאתם מציעים", "שניים", "אני אבדוק את זה עם בעלי", "המחיר", "אולי מחר בצהריים")
    assert c.s.waiting == "phone" and says(c.say("אפשר לתת לכם את מספר הטלפון שלי"), "phone_go")
    assert says(c.say("תודה רבה על העזרה"), "ask_phone_before_bye") and not c.plan.end
    c.talk("0521234567", "כן")
    assert c.s.outcome == "callback" and c.s.phone == "0521234567"


def test_whoever_does_not_want_it_in_writing_gets_it_now(isp):
    c = isp()
    c.talk("כמה זה עולה", "ומה כלול בזה")
    assert "אין דמי חיבור" in c.say("מה אני מקבל בכלל בתמורה לזה")         # בפעם השנייה מוסיפים מה שלא נאמר
    c.say("אני רוצה לדעת בדיוק מה זה כולל")
    said = c.say("לא תגידו לי את זה עכשיו בטלפון")          # לא שואלים אותו "על מה?", פשוט מספרים את כל מה שעוד לא נאמר
    assert says(said, "explain_lead") and "חמישה ימי עסקים" in said and not c.llm.calls
