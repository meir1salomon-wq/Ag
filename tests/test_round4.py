"""סיבוב רביעי של הוועדה: ההדגמה, רגע הקנייה, רגעים אישיים, ושאלה ישרה שחוזרת."""

import pytest
import yaml
from test_free import DANIEL, say, talk

from sochen.brain.business import load
from sochen.brain.free import _ALL_WRAP, _GOODBYE, _ON_POINT, _READY, _SHOW, FreeConversation
from sochen.brain.meaning import read
from sochen.brain.stage import stand_in
from sochen.brain.state import State
from sochen.brain.sums import reckon
from sochen.hebrew.gender import FEM, adapt
from sochen.hebrew.parse import number_words

ASKED = "תגיד, כמה שיחות נשארות אצלך בלי מענה ביום, בערך?"
DEMOS = yaml.safe_load((DANIEL / "demos.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("trade", list(DEMOS))
def test_every_demo_trade_can_be_played(trade):
    b = stand_in(trade, load(DANIEL).agent, DANIEL / "demos.yaml")
    assert b.name and b.faq and not any("?" in a and "|" in a for _, a in b.faq)


@pytest.mark.parametrize("text, numbers", [
    ("תיקון זה שלוש מאות חמש מאות", [300, 500]), ("ארבעים חמישים אלף", [40_000, 50_000]), ("שלוש ארבע מאות", [300, 400]), ("לשנים עשר איש", [12])])
def test_a_range_is_two_numbers(text, numbers):
    assert number_words(text) == numbers


@pytest.mark.parametrize("text, left", [
    ("אוקיי אתה לא מקשיב. פעם שלישית. צימר תפוס או פנוי?", "צימר תפוס או פנוי?"),
    ("לא שאלתי מי שומע. שאלתי על החוק", "שאלתי על החוק"),
    ("לא הבנתי מה ענית. מי משלם על הנזק", "מי משלם על הנזק")])
def test_the_complaint_is_only_the_wrapping(text, left):
    assert _ON_POINT.sub("", text) == left and not _ALL_WRAP.match(text)


@pytest.mark.parametrize("text", ["אתה לא מקשיב", "לא ענית לי", "התעלמת ממה שאמרתי"])
def test_a_bare_complaint(text):
    assert _ALL_WRAP.match(text)


@pytest.mark.parametrize("text", ["זה מעצבן אנשים. מתי מתחילים?", "אני רוצה לנסות את זה", "דניאל, איך אני קונה את זה?", "אפשר להתחיל כבר השבוע?"])
async def test_he_wants_to_buy(text):
    c = talk()
    await say(c, "יש לי מוסך")
    assert "על איזה שם" in await say(c, text) and not c.requests["reply"]


async def test_the_second_yes_does_not_get_the_same_speech():
    c = talk()
    await say(c, "יש לי מוסך")
    first = await say(c, "מתי מתחילים?")
    assert await say(c, "אמרתי מתי מתחילים, אני רוצה לנסות") != first


def test_not_every_start_is_a_purchase():
    assert not _READY.search("מתי מתחילים השיעורים אצלי בחוג")


@pytest.mark.parametrize("text", ["לא התרשמתי, תודה", "זה לא בשבילי, אבל תודה", "ביי מאמי", "שבת שלום", "אני אחפש משהו אחר. תודה רבה"])
def test_no_is_a_goodbye(text):
    assert _GOODBYE.search(text)


async def test_the_goodbye_after_a_question():
    c = talk()
    await say(c, "יש לי מוסך")
    await say(c, "איזה נסיעה? אני יושב בחנות. אתה לא מקשיב. ביי")
    assert c.ended


async def test_nothing_is_sold_next_to_a_death():
    c = talk()
    await say(c, "יש לי מוסך")
    said = [await say(c, x) for x in ("בעלי נפטר לפני שנה", "עבדנו פה ביחד", "הוא היה אוהב את המקום", "טוב, לילה טוב")]
    assert not any(w in " ".join(said) for w in ("מספר", "כמה שיחות", "כאילו התקשרת")) and not c.requests["reply"]


async def test_a_customers_name_is_not_his():
    c = talk()
    await say(c, "יש לי קצבייה")
    await say(c, "אם לקוחה שלי, רותי, מתקשרת להזמין צלי, אתה רושם ואני רואה")
    assert c.state.name != "רותי"


@pytest.mark.parametrize("text, first", [("אתה בן אדם?", "לא"), ("אתה תוכנה?", "כן")])
async def test_yes_or_no_starts_with_the_right_word(text, first):
    c = talk()
    assert (await say(c, text)).startswith(first)


async def test_not_understanding_him_is_not_a_complaint_about_an_answer():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "יצא לי מסובך" in await say(c, "לא הבנתי מה אמרת")


@pytest.mark.parametrize("text", ["זוגות עצבניים לפני חתונה, אתה יודע איך זה", "תוכנה? אני לא מבינה בדברים האלה", "זה נכון מה שאמרת, על זה אני רוצה לענות לבד"])
def test_not_a_question(text):
    assert not FreeConversation._question(text)


@pytest.mark.parametrize("text", ["אתה יודע אם הצימר תפוס או לא", "כמה זמן זה לוקח"])
def test_a_question_without_the_mark(text):
    assert FreeConversation._question(text)


def test_he_does_not_know_so_nothing_is_counted():
    assert not reckon("אני לא יודע אם אני מפסיד חמש כאלה ביום", ASKED, State(trade="צימר"))


def test_the_ordinary_day_is_what_counts():
    assert reckon("לפני חג? עשרים. ביום רגיל שתיים", ASKED, State(trade="חנות פרחים")).startswith("2 ביום")


def test_one_event_is_worth_a_lot():
    told = reckon("אולי שתיים. אבל אם זה בר מצווה זה עשרים אלף שקל", ASKED, State(trade="קייטרינג"))
    assert "20,000" in told and "לא סופרים" in told


@pytest.mark.parametrize("text", ["תראה לי. שלום, המזגן מטפטף", "תענה כאילו אתה העסק שלי. שלום, יש תור?"])
def test_show_me(text):
    assert _SHOW.search(text)


async def test_a_hello_in_the_middle_opens_the_demo_and_the_owner_closes_it():
    c = talk()
    await say(c, "יש לי מוסך")
    await say(c, "מפספס הרבה, אולי עשר ביום")
    assert "המחירים והשעות כאן הם רק לדוגמה" in await say(c, "טוב בוא ננסה. שלום, כמה עולה טיפול לרכב?") and c.state.acting
    await say(c, "סיימנו. אז מה הטעם?")
    assert not c.state.acting


def test_a_guard_word_starts_a_word():
    r = next(r for r in read(DANIEL / "replies.txt") if r.asks[0].startswith("מה תגיד לבן אדם שמת לו"))
    assert r.about.search("מה תגיד למי שאיבד מישהו") and not r.about.search("התעלמת ממה שאמרתי, מה אתה אומר")


def test_her_after_a_small_word():
    assert adapt("מה אתה תמיד שואל, ומה אתה עוד צריך?", FEM) == "מה את תמיד שואלת, ומה את עוד צריכה?"
