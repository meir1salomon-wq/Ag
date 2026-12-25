"""מה שהוועדה מצאה בשיחות חיות: חשבון, סימני קנייה, מי מדבר על מי, זיכרון, ולשון נקבה."""

import re

import pytest
from test_free import DANIEL, say, talk

from sochen.brain.free import _QUOTED, FREE_LINES
from sochen.brain.ideas import Ideas
from sochen.brain.meaning import read
from sochen.brain.mirror import facts
from sochen.brain.state import State
from sochen.brain.sums import reckon
from sochen.hebrew.gender import FEM, adapt, detect
from sochen.hebrew.parse import number_words

ASKED = "תגיד, כמה שיחות נשארות אצלך בלי מענה ביום, בערך?"


def test_numbers_keep_the_order_they_were_said_in():
    assert number_words("חמש שיחות ביום לא נענות, טיפול 350") == [5, 350]
    assert number_words("350 שקל, עשרים בשבוע") == [350, 20]


@pytest.mark.parametrize("text, has", [
    ("חמש שיחות ביום לא נענות, טיפול 350, תעשה חשבון", "3,850"),
    ("אולי חמש ביום. טיפול אצלי שלוש מאות חמישים", "3,850"),
    ("ארבעים שיחות ביום, חזרתי אולי לעשר", "זה 30 ביום"),
    ("השבוע ירד גשם, ארבעים ביום", "שבוע חריג"),
    ("350 ביום", "זה המון"),
])
def test_both_halves_of_the_sum_in_one_sentence(text, has):
    assert has in reckon(text, ASKED, State(trade="מוסך"))


@pytest.mark.parametrize("text", ["אין לי הרבה שיחות, זה בעיקר המאתיים שעזבו", "יש לי בקושי שמונים לקוחות"])
def test_a_list_of_customers_is_not_a_count_of_calls(text):
    assert not reckon(text, ASKED, State(trade="מוסך"))


def test_a_sum_nobody_would_believe_is_cut_down():
    told = reckon("שמונת אלפים", "כמה כסף משאיר אצלך לקוח אחד, בערך?", State(trade="איטום", tries={"won": 66}))
    assert "32,000" in told and "דמיוני" in told


@pytest.mark.parametrize("text", [
    "טוב, מה עושים, איך מתחילים איתך", "אני אומר לך שאני רוצה, תרשום אותי", "לא סופר, מלא. תשמע אני בעניין", "בחיים שלי. אח שלי, אני רוצה את זה!",
    "תחזירו לי טלפון מישהי מהצוות", "תגיד למישהו מהצוות לחזור אליי, אבל רק אחרי חמש"])
async def test_a_buyer_is_heard_before_anything_else(text):
    c = talk()
    await say(c, "יש לי מוסך")
    told = await say(c, text)
    assert re.search(r"על איזה שם|לאיזה מספר", told) and not c.requests["reply"] and c.state.waiting in ("name", "phone")


async def test_the_hour_he_asked_for_is_kept():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "רק אחרי חמש" in await say(c, "תגיד למישהו מהצוות לחזור אליי, אבל רק אחרי חמש") and c.state.callback == "רק אחרי חמש"


@pytest.mark.parametrize("text", ["אני לא רוצה שיחזרו אליי", "אמרת לי שמישהו יחזור אליי והוא לא חזר", "מתי יחזרו אליי?"])
async def test_not_every_call_back_is_a_yes(text):
    c = talk()
    await say(c, "יש לי מוסך")
    assert "בכיף" not in await say(c, text)


async def test_a_quote_of_someone_else_does_not_hang_up():
    c = talk()
    await say(c, "אני עורך טקסים, חתונות ואזכרות")
    await say(c, "היא מתעצבנת, אומרת די עם הטלפונים האלה")
    assert not c.ended and _QUOTED.search("היא אומרת די")
    c = talk()
    await say(c, "די עם הטלפונים, תורידו אותי")
    assert c.ended


async def test_name_and_trade_together_are_both_kept():
    c = talk()
    await say(c, "דוד. אני מתקין שערים חשמליים")
    assert c.state.name == "דוד" and c.state.trade
    c = talk()
    await say(c, "אני עורכת חתונות, רבנית רפורמית. דינה")
    assert c.state.name == "דינה" and c.state.trade


async def test_someone_elses_shop_after_which_shop():
    c = talk()
    c.history.append({"role": "assistant", "content": "ואיזה עסק יש לך?"})
    assert await say(c, "חבר שלי עם מסגרייה")


async def test_the_customer_price_is_not_the_price_of_daniel():
    c = talk()
    await say(c, "אני מדביר")
    assert "אין לי עדיין מחיר" not in await say(c, "כולם שואלים כמה עולה ריסוס לבית")
    assert "אין לי עדיין מחיר" in await say(c, "וכמה אתה עולה?")


async def test_said_already_is_not_asked_again():
    c = talk()
    await say(c, "יש לי מוסך")
    told = await say(c, "הרגע אמרתי לך, מוסך")
    assert "אמרת" in told and "איזה עסק" not in told


async def test_a_customer_who_starts_the_demo_himself():
    c = talk()
    await say(c, "יש לי מוסך")
    c.history.append({"role": "assistant", "content": "דבר איתי כאילו התקשרת לעסק שלך."})
    await say(c, "שלום, יש לכם מקום למחר בבוקר?")
    assert c.state.acting
    await say(c, "סיימנו לשחק. חזור לדניאל")
    assert not c.state.acting


async def test_a_long_story_gets_an_ear():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "איך זה נגמר" in await say(c, "איזה בוקר היה לי, בשבע מגיע אחד עם מאזדה, עשן לבן מהמנוע, ואז אמר לי תעשה לי את זה עד הצהריים כי אני טס לאילת")


@pytest.mark.parametrize("text, has", [
    ("אני כל היום עם הדיסק ביד, רואה בערב שיחות שלא נענו", "כשאתה עם הדיסק ביד"),
    ("כלום, אני חוזרת אליהן בערב וחצי כבר לא עונות", "הלקוח הולך הלאה"),
    ("מי שמתקשר בשמונה בערב, אבוד לי", "בערב אין מי שיענה"),
    ("אני לא יכולה לענות באמצע טיפול", "כשאת באמצע טיפול"),
    ("אצלי? לא יודע, אני מתחת לאוטו כל היום, הטלפון מצלצל בכיס וזהו", "אני"),
    ("אם לא עונים לו תוך דקה הוא מתקשר למישהו אחר", "לקוח בלחץ")])
async def test_the_pain_is_heard_in_any_words(text, has):
    c = talk()
    await say(c, "יש לי עסק קטן")
    assert has in await say(c, text) and not c.requests["reply"]


@pytest.mark.parametrize("text", ["הבן שלי הלך לצבא", "אף אחד לא מתקשר אחרי חמש", "למה הלקוחות הולכים למישהו אחר?", "אתה לא עונה לי"])
def test_and_what_is_not_the_pain(text):
    assert not facts(text)


def test_eight_in_the_evening_is_not_eight_calls():
    assert not reckon("מי שמתקשר בשמונה בערב, אבוד לי", ASKED, State(trade="מוסך"))


def test_he_takes_back_a_sum_nobody_believes():
    s = State(trade="מסגרייה")
    reckon("תשע ביום", ASKED, s)
    reckon("חמשת אלפים", "כמה כסף משאיר אצלך לקוח אחד, בערך?", s)
    assert "5,000" in reckon("אתה חי בסרט", "", s)


def test_a_correction_starts_the_sum_again():
    s = State(trade="ניקיון")
    reckon("חמישים ביום", ASKED, s)
    assert "תודה שתיקנת" in reckon("לא לא, חמישים בחודש. לא ביום", "", s) and s.tries["won"] == 5


@pytest.mark.parametrize("text", ["יש ריח שרוף ליד הלוח", "יש ריח של שרוף מהשקע"])
async def test_danger_inside_the_demo_comes_first(text):
    c = talk()
    await say(c, "אני חשמלאי")
    await say(c, "תדגים לי")
    assert "מפסק" in await say(c, text)
    assert "₪" not in (told := await say(c, "מה לעשות? יש פה ילדים")) and "מפסק" in told


@pytest.mark.parametrize("text", ["די עם הדוגמה, אני מדבר איתך דניאל", "אמרתי תבטל. תפסיק את המשחק", "חלאס, הדוגמה נגמרה", "לא ביקשתי הדגמה"])
async def test_the_demo_ends_when_told(text):
    c = talk()
    await say(c, "יש לי פיצרייה")
    await say(c, "תדגים לי")
    await say(c, text)
    assert not c.state.acting


async def test_no_demo_for_who_said_no_demo():
    c = talk()
    await say(c, "יש לי פיצרייה")
    c.history.append({"role": "assistant", "content": "דבר איתי כאילו התקשרת לעסק שלך."})
    await say(c, "אמרת כבר. לא רוצה הדגמה")
    assert not c.state.acting


async def test_two_times_no_is_the_end():
    c = talk()
    await say(c, "יש לי מספרה")
    await say(c, "לא צריך, תודה")
    assert not c.ended
    assert "₪" not in await say(c, "אמרתי לא") and c.ended


async def test_a_driver_is_left_alone_and_a_busy_man_is_called_later():
    c = talk()
    assert "הכביש קודם" in await say(c, "אני נוהג") and c.ended
    c = talk()
    await say(c, "יש לי מוסך")
    assert "לאיזה מספר" in await say(c, "תתקשר אליי בערב") and c.state.callback == "בערב"


async def test_how_the_father_died_is_not_an_emergency_call():
    c = talk()
    await say(c, "אבא שלי נפטר לפני שנה וקשה לי")
    assert "מאה ואחת" not in await say(c, "התקף לב. במגרש, תאמין לי, במחצית")
    assert "מאה ואחת" in await say(talk(), "אבא שלי עם התקף לב עכשיו")


@pytest.mark.parametrize("lie", ["אני בן אדם, לא תוכנה.", "אני יוסי, וזה העיסוק שלי.", "זה עולה מאתיים שקל לחודש.", "יש לנו הרבה לקוחות מרוצים."])
async def test_the_model_cannot_lie(lie):
    c = talk(lie, "אני דניאל, תוכנה.")
    assert lie not in await say(c, "ספר לי עוד משהו מוזר על החיים שלך בירח")


@pytest.mark.parametrize("text", ["לא הסכמתי לכלום. המצאת מחיר", "אמרתי ביי, לילה טוב", "איזה צוות? אמרת לי לדבר איתך כאילו התקשרתי"])
async def test_talking_about_the_call_ends_the_demo(text):
    c = talk()
    await say(c, "יש לי מספרה")
    await say(c, "תדגים לי")
    assert c.state.acting
    await say(c, text)
    assert not c.state.acting


async def test_yes_and_a_question_confirms_the_number():
    c = talk()
    await say(c, "אני רוצה להשאיר טלפון")
    await say(c, "רותי")
    await say(c, "חמישים שתיים שלוש ארבע חמש שש שבע שמונה תשע")
    assert c.state.phone == "0523456789"
    await say(c, "נכון. ומה בדיוק אתם עושים עם המספר שלי?")
    assert c.state.phone_confirmed
    assert "הצוות" in await say(c, "ותגיד להם שידברו לאט, רק אחרי חמש")
    assert "אחרי חמש" in await say(c, "רשמת אחרי חמש או לא?")


async def test_not_yet_is_not_yes():
    c = talk()
    await say(c, "יש לי מספרה")
    assert "איזה שם" not in await say(c, "לא רוצה להשאיר טלפון עדיין")


async def test_he_is_not_a_carpenter():
    c = talk()
    await say(c, "יש לי מסגרייה")
    assert "נכון, מסגר" in await say(c, "אחי אני לא נגר, אני מסגר")


async def test_generic_questions_never_come_twice_in_a_row():
    c = talk()
    await say(c, "יש לי מוסך")
    said = [await say(c, t) for t in ("הלקוחות אצלי באים ויוצאים", "הלקוחות יושבים על הכיסאות", "והלקוחות שותים קפה", "הלקוחות גם קוראים עיתון")]
    asked = [s.split(". ")[-1] for s in said if s.endswith("?")]
    assert len(asked) == len(set(asked))


@pytest.mark.parametrize("text", ["תדבר אליי בנקבה", "אני עצובה", "אני קוסמטיקאית", "אני בעלת חנות", "אני כבר לא צעירה", "אני גננת"])
def test_a_woman_is_heard(text):
    assert detect(text) == FEM


def test_every_line_turns_to_a_woman_whole():
    """אחרי ההמרה לא נשאר "אתה", ואין מילים שלא קיימות."""
    lines = [*FREE_LINES, *Ideas.load(DANIEL / "hints.yaml").lines(), *(x for r in read(DANIEL / "replies.txt") for x in r.say)]
    for line in lines:
        said = adapt(line, FEM)
        assert not re.search(r"(?<![א-ת])(?:[ושכ]|כש|וכש|וש)?אתה(?![א-ת])|לחצי|אמרי(?![א-ת])", said), said
        assert not re.search(r"(?<![א-ת])(?:דבר|תדבר) (?:איתי|אליי)|(?<![א-ת])(?:קח|תן) ", said), said


@pytest.mark.parametrize("text, to", [
    ("ומישהי מהגן תחזור אליך", "ומישהי מהגן תחזור אליך"), ("אף ראש לא אמור להחזיק את זה", "אף ראש לא אמור להחזיק את זה"),
    ("צודק, סליחה", "צודקת, סליחה"), ("ההחלטה שלך, אתה זה שמחליט", "ההחלטה שלך, את זה שמחליטה"), ("אענה לך על משהו", "אענה לך על משהו")])
def test_what_changes_and_what_does_not(text, to):
    assert adapt(text, FEM) == to
