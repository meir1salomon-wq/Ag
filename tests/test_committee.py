"""מה שהוועדה מצאה בשיחות חיות: חשבון, סימני קנייה, מי מדבר על מי, זיכרון, ולשון נקבה."""

import re

import pytest
from test_free import DANIEL, say, talk

from sochen.brain.free import _QUOTED, FREE_LINES
from sochen.brain.ideas import Ideas
from sochen.brain.meaning import read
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
