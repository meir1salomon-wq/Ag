"""מה שהופך שיחה לאנושית: תגובה למה שסופר, מקום לדבר, הודאה בטעות, זיכרון, ומילים של בני אדם."""

import asyncio
from datetime import datetime

import pytest
from conftest import says

from sochen.brain import examples
from sochen.brain.signals import MOMENTS, detect
from sochen.hebrew.register import parrots, robotic


# ---- מגיבים למה שהלקוח סיפר

def test_good_news_come_before_business(studio):
    c = studio()
    first = c.say("היי, ילדתי לפני שלושה חודשים ואני רוצה לחזור לעצמי")
    assert says(first[:25], "lead_birth") and first.endswith("בינתיים?") and not c.llm.calls
    assert not says(c.say("כן, ילדתי לא מזמן. כמה זה עולה?"), "lead_birth")          # מברכים פעם אחת
    assert says(c.say("תודה, ביי"), "bye_birth")                                      # וזוכרים בסוף


@pytest.mark.parametrize("text,moment", [
    ("אבא שלי נפטר לפני שבוע", "loss"), ("בעלי במילואים כבר חודשיים", "reserve"), ("פיטרו אותי אתמול", "hard"),
    ("ילדתי לפני חודש", "birth"), ("אני בהיריון, חודש חמישי", "expecting"), ("אני בסדר, לא ילדתי", ""), ("הגב שלי הרוס", "pain")])
def test_life_moments_are_noticed(text, moment):
    assert [m for m in MOMENTS if f"life:{m}" in detect(text)][:1] == ([moment] if moment else [])


def test_nobody_is_sold_to_in_mourning(studio):
    c = studio()
    said = c.say("אבא שלי נפטר לפני שבוע ואני צריכה לעשות משהו בשביל עצמי")
    assert says(said, "lead_loss") and says(said, "after_loss") and "₪" not in said and not c.llm.calls      # ברגע כזה לא מאלתרים
    assert says(c.say("תודה, ביי"), "bye_loss")


def test_the_follow_up_is_about_what_the_customer_told(studio):
    c = studio("קירות, איזה אומץ. ואיך הידיים אחרי זה?")
    said = c.say("אני מטפסת על קירות, זה התחביב הכי גדול שלי")
    assert said.endswith("ואיך הידיים אחרי זה?") and "ושאלה אחת קצרה בסוף" in c.note


# ---- לא כל משפט נגמר בשאלה

def test_after_two_questions_the_agent_gives_something_and_leaves_room(studio):
    c = studio("סוף היום זה הכי מעצבן.")
    c.say("היי, מה אתם מציעים?")
    c.say("הגב שלי הרוס, אני עשר שעות ביום מול מחשב")
    said = c.say("בעיקר בסוף היום")
    assert "שיעור ניסיון" in said and not said.endswith("?") and c.plan.open and c.c.patience < 2.5
    assert says(c.c.silence().text, "how_sounds")                                    # רק אם הלקוח שותק, ממשיכים


def test_calls_are_not_an_interrogation(studio, isp):
    ends = []
    for call, lines in ((studio, ("היי, ראיתי פרסום, מה אתם מציעים?", "הגב שלי הרוס מהישיבה מול המחשב", "בעיקר בסוף היום", "כמה זה עולה?", "ואם אני רוצה פעמיים בשבוע?",
                                  "יש לכם חניה?", "מה צריך להביא?", "טוב, תודה, אני אחשוב על זה", "ביי")),
                        (isp, ("האינטרנט לא עובד לי מהבוקר", "כן, היא דולקת", "אדום", "כיביתי", "חיברתי", "יש, חזר!", "לא, תודה רבה"))):
        c = call()
        ends += [c.say(x).endswith("?") for x in lines]
    assert sum(ends) <= 0.7 * len(ends), ends


# ---- טעינו? מודים, ועונים על מה שבאמת נשאל

def test_a_correction_gets_a_short_apology_and_the_right_answer(studio):
    c = studio()
    c.say("יש לכם חניה?")
    said = c.say("לא, שאלתי על המחיר")
    assert says(said, "repair") and "60 ₪" in said and "חניון" not in said
    said = c.say("לא הבנת אותי")
    assert says(said, "repair") and says(said, "repair_ask")
    assert says(c.say("אמרתי שאני רוצה לקבוע"), "slot_two") and not c.llm.calls


def test_a_wrong_digit_is_fixed_without_arguing(studio):
    c = studio()
    c.talk("בואי נקבע", "מחר בעשר", "דנה כהן", "0547891234")
    said = c.say("לא, אמרתי חמש שש")
    assert says(said, "fix_phone") and c.s.waiting == "phone" and c.s.phone is None


# ---- שיחה יוצאת: קודם מוודאים עם מי מדברים

def test_outbound_first_asks_for_the_person(studio):
    c = studio(direction="outbound", phone="0501234567", name="דנה כהן")
    assert says(c.greeting, "greeting_check") and "ליבה" not in c.greeting and not c.c.noticed
    who = c.say("מי זה?")
    assert says(who, "greeting_check_who") and "שיעור" not in who
    why = c.say("כן, זאת דנה")
    assert "השארת אצלנו פרטים" in why and "מוקלטת" in why and says(why, "good_time") and c.c.noticed
    assert says(c.say("כן, אפשר"), "outbound_go")


def test_whoever_answers_instead_does_not_hear_why_we_called(studio):
    c = studio(direction="outbound", phone="0501234567", name="דנה כהן")
    said = c.say("לא, זאת אמא שלה, היא לא בבית")
    assert says(said, "not_here") and "שיעור" not in said and "פילאטיס" not in said
    assert says(c.say("אחרי שש"), "not_here_done") and c.c.ended
    assert c.store.tickets("studio-liba")[0]["kind"] == "callback"


# ---- הגילוי הנאות נאמר גם כשהפתיחה נקטעה

def test_a_cut_off_notice_is_said_in_the_next_turn(studio):
    c = studio()
    assert c.c.noticed
    c.c.interrupted("היי, טוב")
    assert not c.c.noticed
    assert says(c.say("כמה זה עולה?"), "notice_late") and c.c.noticed


# ---- קביעת מועד כמו בין אנשים

def test_yes_to_two_hours_gets_one_offer_and_not_the_same_question(studio):
    c = studio()
    assert says(c.say("אני רוצה לנסות שיעור"), "slot_two")
    sure = c.say("כן")
    assert says(sure, "slot_sure") and not c.s.booked
    assert says(c.say("כן"), "slot_saved") and c.s.booked


def test_only_the_missing_part_is_asked(studio):
    c = studio()
    c.say("אני מתעניינת בפילאטיס, אבל אני יכולה רק בערב")
    c.say("בואי נקבע")
    said = c.say("לא, זה לא מסתדר לי")
    assert says(said, "slot_free_day") and not says(said, "slot_free")


def test_details_before_a_time_are_kept_and_the_hours_stay_on_the_table(studio):
    c = studio()
    c.say("אני רוצה לנסות שיעור")
    said = c.say("קוראים לי מאיה")
    assert says(said, "got_details_named") and says(said, "slot_which") and c.s.name == "מאיה"


def test_a_customer_who_leaves_without_an_hour_is_reminded_once(studio):
    c = studio()
    c.talk("אני רוצה לנסות שיעור", "קוראים לי מאיה")
    assert says(c.say("טוב תודה ביי"), "slot_before_bye") and not c.c.ended
    assert says(c.say("לא, עזבי"), "goodbye", "goodbye_with") and c.c.ended and not c.s.booked


def test_not_sure_about_the_offer_is_hesitation_and_not_a_no(studio):
    c = studio()
    c.say("אני מתעניינת בפילאטיס")
    c.s.stage = "match"
    said = c.say("לא יודעת...")
    assert c.s.objections == {"think": 1} and said.endswith("?") and not c.s.refusals


# ---- מחיר, כמו שמדברים על כסף

def test_the_same_price_is_never_recited_twice(studio):
    c = studio()
    first = c.say("כמה זה עולה?")
    again = c.say("אז כמה זה יוצא?")
    assert again != first and says(again, "price_again") and "540" in again          # מה שכבר נאמר, ומה בא אחריו
    assert c.say("כמה אמרת?").startswith("שיעור ניסיון עולה 60 ₪, ופעמיים בשבוע זה 420 ₪")


@pytest.mark.parametrize("text,price", [("ואם אני רוצה פעמיים בשבוע?", "420"), ("ושלוש פעמים?", "540"), ("ומה עם הכרטיסייה?", "650"), ("ואם אני מביאה איתי כלב?", "")])
def test_and_what_if_is_still_about_the_price(studio, text, price):
    c = studio()
    c.say("כמה זה עולה?")
    said = c.say(text)
    assert (f"{price} ₪" in said and not c.llm.calls) if price else c.llm.calls


# ---- שימור

def test_a_question_about_the_offer_is_answered_in_approved_words(studio):
    c = studio()
    c.talk("אני רוצה לבטל את המנוי", "אני לא מגיעה, סתם משלמת")
    said = c.say("איך זה עובד בדיוק?")
    assert "בחודש הזה לא משלמים כלום" in said and says(said, "retention_activate") and not c.llm.calls
    assert says(c.say("טוב, אז תקפיאו לי"), "retention_kept") and c.s.outcome == "retained"


def test_a_customer_who_moved_to_a_competitor_and_insists_is_let_go(isp):
    c = isp()
    c.say("אני רוצה להתנתק")
    assert says(c.say("עברתי לספק אחר"), "retention_competitor") and c.s.cancel_reason == "competitor"
    assert says(c.say("לא, תודה, תנתקו"), "cancel_done") and c.s.did("cancel")


# ---- תמיכה

def test_a_step_that_was_done_is_not_explained_again(isp):
    c = isp()
    c.talk("האינטרנט לא עובד לי", "כן, היא דולקת", "אדום", "כיביתי", "חיברתי", "לא, אין אינטרנט", "לחצתי")
    said = c.say("גם פה")
    assert said.endswith("השתנה משהו?") and len(said.split()) <= 4 and not c.llm.calls


def test_declining_a_product_is_not_celebrated(isp):
    c = isp()
    c.talk("האינטרנט איטי נורא", "רק בחדר של הילדים", "כן שם זה טס")
    said = c.say("לא תודה")
    assert says(said, "support_declined") and not says(said, "support_solved") and c.s.outcome == "info"


def test_anything_else_yes(studio):
    c = studio()
    c.talk("בואי נקבע", "מחר בעשר", "דנה כהן", "0547891234", "כן")
    assert says(c.say("כן"), "go_on") and not c.c.ended


# ---- פרידה

@pytest.mark.parametrize("when,key", [
    (datetime(2026, 12, 25, 10, 0), "bye_shabbat"), (datetime(2026, 9, 11, 10, 0), "bye_new_year"), (datetime(2026, 9, 20, 10, 0), "bye_kippur"),
    (datetime(2026, 4, 21, 12, 0), "")])          # ערב יום העצמאות הוא יום הזיכרון. לא אומרים בו "חג שמח"
def test_the_goodbye_knows_what_day_it_is(studio, when, key):
    c = studio(now=when)
    c.say("יש לכם חניה?")
    said = c.say("תודה, ביי")
    assert c.c.ended and (says(said, key) if key else "חג" not in said and "שבת" not in said)


# ---- מילים של בני אדם

@pytest.mark.parametrize("text", ["הבקשה נרשמה במערכת.", "אני מבינה שאתה מתוסכל.", "אשמח לעמוד לרשותך.", "להמשיך, או להסיר?", "שיהיה לך יום מקסים.",
                                  "אפשר לשאול מה הסיבה?", "אנחנו כאן כדי לעזור."])
def test_what_only_a_machine_would_say(text):
    assert robotic(text)


@pytest.mark.parametrize("text", ["עשר שעות על כיסא, לא פלא שהגב צועק.", "רשמתי לך מחר בעשר.", "אוי, איזה סיוט.", "הגיוני לגמרי, זה לא מעט כסף."])
def test_what_people_do_say(text):
    assert not robotic(text)


def test_repeating_the_customer_is_not_listening():
    told = "אני עובדת עשר שעות ביום מול מחשב"
    assert parrots("אז את עובדת עשר שעות ביום מול מחשב.", told)
    assert not parrots("עשר שעות?", told) and not parrots("עשר שעות על כיסא, לא פלא שהגב צועק.", told)


def test_a_robotic_sentence_is_never_spoken_and_gets_one_more_try(studio):
    c = studio("אני מבינה שאת מתוסכלת מהמצב.", "מגיל שש, איזו התמדה.")
    said = c.say("אני אוספת בולים מגיל שש ולא מוותרת על אף אחד")
    assert "מתוסכלת" not in said and said.startswith("מגיל שש") and "כמו הודעה מוקלטת" in c.note


def test_the_same_opener_is_not_used_twice(studio):
    c = studio("וואו, קירות זה אומץ. ואיך הידיים אחרי זה?", "וואו, בקיץ זה הכי כיף.")
    assert c.say("אני מטפסת על קירות, זה התחביב הכי גדול שלי").count("וואו") == 1
    assert "וואו" not in c.say("בעיקר בקיץ, כשכל הקירות יבשים")
    assert "לא לפתוח ב" in c.note


def test_the_model_does_not_ask_what_the_code_is_about_to_ask(studio):
    c = studio("נעים לשמוע. כמה זמן את כבר חושבת על זה?")
    c.say("היי, מה אתם מציעים?")
    said = c.say("סתם, אני מטפסת על קירות")
    assert "נעים לשמוע" in said and "חושבת על זה" not in said and said.count("?") == 1


# ---- דוגמאות לסגנון

def test_examples_fit_the_moment_and_do_not_repeat():
    now = detect("הגב שלי גמור מהעבודה מול המחשב")
    first = examples.pick("הגב שלי גמור מהעבודה מול המחשב", "sales", now)
    assert first and "shares_pain" in first[0].moments
    again = examples.pick("הגב שלי גמור מהעבודה מול המחשב", "sales", now, skip={e.customer for e in first})
    assert not {e.customer for e in first} & {e.customer for e in again}


def test_the_model_sees_an_example_only_when_it_helps(studio):
    c = studio("קירות, איזה אומץ.")
    c.say("אני מטפסת על קירות, זה התחביב הכי גדול שלי")
    assert "ככה נשמעת תשובה טובה ברגע דומה" in c.note
    c = studio("כן, יש.")
    c.say("אפשר להתאמן אצלכם אחרי ניתוח ברך, או שזה מסוכן?")
    assert "ככה נשמעת תשובה טובה" not in c.note                       # יש עובדה לענות איתה. דוגמה מעסק אחר רק תבלבל


def test_every_example_is_something_we_would_say():
    assert len(examples.BANK) >= 100
    for e in examples.BANK:
        assert not robotic(e.agent), e.agent


# ---- הלקוח המשיך לדבר לפני ששמע תשובה: כאילו לא נאמר כלום

def test_taking_a_turn_back_takes_everything_back(studio):
    c = studio()
    before = c.c.director.mark()
    c.say("ילדתי לפני חודש, כמה זה עולה?")
    assert c.s.moments and c.s.priced
    assert c.c.rewind() == "ילדתי לפני חודש, כמה זה עולה?"
    assert (c.s.moments, c.s.priced, c.s.turn, c.c.director.last_reply) == ([], [], 0, before[1])
    assert says(c.say("ילדתי לפני חודש, כמה זה עולה בחודש?"), "lead_birth")


def test_two_calls_do_not_sound_the_same(studio):
    def talk(seed):
        c = studio(seed=seed)
        return [c.greeting, c.say("אני רוצה לנסות שיעור"), c.say("הראשון"), c.say("דנה כהן"), c.say("0547891234"), c.say("כן")]
    a, b = talk(1), talk(5)
    assert sum(x != y for x, y in zip(a, b, strict=True)) >= 4


def test_nothing_is_promised_when_the_model_is_silent(studio):
    from sochen.brain.llm import LLMError
    c = studio()

    async def broken(*a, **k):
        raise LLMError("נפל")
        yield ""
    c.llm.stream = broken
    said = c.say("הגב שלי הרוס, אני עשר שעות ביום מול מחשב")
    assert says(said, "lead_pain") and said.endswith("?")               # התגובה והשאלה כתובות מראש, ולכן השיחה ממשיכה
    asyncio.run(c.c.finish())


def test_details_are_not_collected_like_a_form(studio):
    """שתי שאלות ברצף, ואז מבקשים בלי סימן שאלה: "רק חסר לי שם."."""
    for seed in range(6):
        c = studio(seed=seed)
        said = [c.say(x) for x in ("אני רוצה לקבוע שיעור ניסיון", "הראשון", "דנה כהן", "0541234567", "כן")]
        row = "".join("=" if says(x, "confirm_phone") else "?" if x.endswith("?") else "." for x in said)      # "נכון?" אחרי המספר הוא חזרה, ולא שאלה
        assert "???" not in row and c.s.booked and c.s.name and c.s.phone, (row, said)


def test_a_request_without_a_question_mark_is_still_waiting_for_an_answer(studio):
    c = studio()
    c.say("אני רוצה לקבוע שיעור ניסיון")
    c.s.asks_in_row, c.s.gender = 2, "f"                     # "תגידי לי רק את השם."
    said = c.say("הראשון")
    assert says(said, "ask_name") and not said.endswith("?") and c.c.patience == 6.5
