"""הזמנה בטלפון, מהמשפט הראשון ועד מה שהעסק מקבל. בודקים מה נשמר, מה נאמר בחזרה, ושאין הזמנה בלי "כן" ברור."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from conftest import ROOT, Call, says

from sochen.brain.business import Product, load
from sochen.brain.skills.orders import approval, fulfilment, quote

PHONE = "0521234567"


@pytest.fixture
def shop():
    """מזרנים: בלי דמי משלוח בקובץ, ולכן לא שואלים איך זה מגיע."""
    return Call(load(ROOT / "tests/businesses/mattress"))


@pytest.fixture
def phones():
    return Call(load(ROOT / "tests/businesses/phones"))


@pytest.fixture
def headphones():
    return Call(load(ROOT / "examples/headphones"))


def to_the_end(c, what="אני רוצה להזמין מזרן זוגי"):
    """עד הסיכום: מה, שם וטלפון. עכשיו מחכים ל"כן"."""
    said = c.talk(what, "דור לוי", PHONE)
    assert c.s.waiting == "order_ok" and not c.store.tickets()
    return said


def order(c):
    return next((t for t in c.store.tickets() if t["kind"] == "order"), None)


# ---- מהתחלה ועד הסוף

def test_a_whole_order(shop):
    recap = to_the_end(shop)
    assert "מזרן זוגי" in recap and "2,490 ₪" in recap and "אפס חמש שתיים" in recap      # הסיכום אומר הכול, ופעם אחת
    assert says(shop.say("כן, בבקשה"), "done_payment")
    shop.say("כן")
    shop.finish()
    ticket, = shop.store.tickets()
    assert ticket["phone"] == PHONE and ticket["name"] == "דור לוי" and "מזרן זוגי" in ticket["details"] and "2,490" in ticket["details"]
    assert shop.s.outcome == "ordered" and not shop.llm.calls


def test_one_sentence_order(phones):
    said = phones.say("תרשום לי אייפון 15 וכיסוי, איסוף עצמי, על שם נטע ברק, 0521234567")
    assert phones.s.basket == {"a15": 1, "cover": 1} and phones.s.delivery == "pickup" and phones.s.waiting == "order_ok"
    assert "3,079 ₪" in said
    phones.say("מאשרת")
    assert order(phones)["name"] == "נטע ברק"


def test_delivery_with_an_address_in_pieces(phones):
    phones.say("אני רוצה להזמין גלקסי 24")
    assert phones.s.waiting == "delivery"
    assert "2,820 ₪" in phones.say("משלוח")                  # עם המשלוח
    assert says(phones.say("הרצל 5"), "ask_city")
    phones.say("רמת גן")
    assert phones.s.ship_to == "הרצל 5, רמת גן" and phones.s.waiting == "name"
    phones.talk("דור לוי", PHONE, "כן")
    assert "רמת גן" in order(phones)["details"] and phones.s.actions[-1]["fee"] == 30


def test_only_the_missing_detail_is_asked_again(phones):
    phones.talk("אני רוצה להזמין גלקסי 24", "משלוח")
    assert says(phones.say("אבי לוי, 0541112233"), "ask_address", "ask_address_again")      # מסר משהו אחר, ולא מתעלמים ממנו
    assert phones.s.name == "אבי לוי" and phones.s.phone == "0541112233"
    assert "הרצל 12 רמת גן" in phones.say("הרצל 12 רמת גן") and phones.s.waiting == "order_ok"


def test_delivery_then_pickup(headphones):
    c = headphones
    c.say("אני רוצה להזמין אוזניות משרד")
    c.say("כן")                                              # "כן" ל"לאסוף או לשלוח?" לא אומר מה
    assert c.s.waiting == "delivery" and not c.s.delivery
    assert "274 ₪" in c.say("משלוח להרצל 5 חולון")
    c.talk("אבי לוי", PHONE)
    updated = c.say("בעצם איסוף עצמי")
    assert "249 ₪" in updated and "274" not in updated and not c.store.tickets()
    c.say("כן")
    assert c.s.actions[-1]["delivery"] == "pickup" and c.s.actions[-1]["fee"] == 0


def test_delivery_is_paid_once(headphones):
    c = headphones
    c.talk("אני רוצה להזמין אוזניות משרד", "משלוח להרצל 5 חולון")
    assert "309 ₪" in c.say("תוסיפי נרתיק")
    c.talk("אבי לוי", PHONE, "כן")
    assert c.s.actions[-1]["fee"] == 25 and "309 ₪" in order(c)["details"]


# ---- מה בהזמנה

def test_items_change_and_the_customer_hears_it(shop):
    assert "2,580 ₪" in shop.say("אני רוצה להזמין שני מזרני יחיד")
    assert "2,770 ₪" in shop.say("תוסיפי גם כרית")
    assert "2,580 ₪" in shop.say("בעצם בלי הכרית")
    assert "1,290 ₪" in shop.say("בעצם רק אחד")
    assert shop.s.basket == {"single": 1} and not shop.store.tickets()


@pytest.mark.parametrize("said,basket", [
    ("אני רוצה להזמין 1000 מזרני יחיד", {"single": 1000}),
    ("אני רוצה להזמין מזרן יחיד בלי כרית", {"single": 1}),
    ("תזמיני לי מזרן זוגי ושתי כריות", {"double": 1, "pillow": 2}),
    ("אני רוצה להזמין שלוש כריות", {"pillow": 3})])
def test_how_many_of_what(shop, said, basket):
    shop.say(said)
    assert shop.s.basket == basket


def test_correcting_the_count_of_an_accessory(shop):
    shop.say("אני רוצה להזמין כרית")
    assert "380 ₪" in shop.say("לא, בעצם שתי כריות")


def test_a_swap_at_the_last_moment(shop):
    to_the_end(shop)
    assert "1,290 ₪" in shop.say("בעצם מזרן יחיד") and not shop.store.tickets()
    shop.say("אני מאשר")
    assert shop.s.actions[-1]["items"] == {"single": 1} and "זוגי" not in order(shop)["details"]


def test_two_that_fit_the_words(phones):
    assert says(phones.say("אני רוצה להזמין אייפון"), "order_which", "order_which_priced")
    phones.say("הפרו")
    assert phones.s.basket == {"a15p": 1}


def test_a_model_we_do_not_sell(phones):
    said = phones.say("אני רוצה להזמין אייפון 14")
    assert "אייפון 14" in said and "אייפון 15" in said and not phones.s.basket


@pytest.mark.parametrize("choice,expected", [("אני רוצה את השני", "travel"), ("אקח את הראשונה", "office"),
                                             ("הזול יותר", "office"), ("אקח את אוזניות נסיעה", "travel")])
def test_choosing_after_a_comparison(headphones, choice, expected):
    assert "150 ₪" in headphones.say("מה ההבדל בין שני הדגמים")
    assert says(headphones.say("אני רוצה את זה"), "order_which")      # עוד לא אמר איזה מהם
    assert not headphones.s.basket
    headphones.say(choice)
    assert headphones.s.basket == {expected: 1} and not headphones.store.tickets()


def test_no_price_no_order(shop):
    double = next(p for p in shop.c.b.products if p.id == "double")
    double.price = None
    assert "0 ₪" not in double.spoken and "ללא עלות" not in double.spoken
    assert says(shop.say("אני רוצה להזמין מזרן זוגי"), "order_quote")
    assert not shop.s.basket and not shop.store.tickets()


def test_separate_billing_periods():
    items = [Product("a", "התקנה", 99.90, "חד פעמי"), Product("b", "מנוי", 29.95, "לחודש")]
    assert quote(items, {"a": 2, "b": 3}) == "199.8 ₪ חד פעמי ועוד 89.85 ₪ לחודש"


# ---- "כן" הוא רק כן

@pytest.mark.parametrize("answer", ["כן אבל זה יקר", "כן רק אם המשלוח מחר", "אולי", "רגע", "לא", "לא תודה", "אני רוצה לחשוב על זה", "לא מאשר", "כן?",
                                    "אני לא רוצה להזמין", "תעבירו לנציג", "אל תקליטו אותי בבקשה", "אוקיי, ואם לא טוב לי אפשר להחזיר?",
                                    "כן, ואם זה לא מתאים?", "כן, אבל לא עכשיו", "כמה זמן אחריות?", "תשלחי לי את הפרטים בוואטסאפ", "אני אדבר עם אשתי"])
def test_not_a_yes(shop, answer):
    to_the_end(shop)
    shop.say(answer)
    assert not shop.s.did("payment_link") and not order(shop) and shop.s.outcome != "ordered"


@pytest.mark.parametrize("answer", ["כן", "כן כן", "מאשרת", "סגור", "יאללה, תשלחי", "תשלחי לי בוואטסאפ", "כן, ומתי זה מגיע?", "כן ותארזו יפה", "הכול נכון"])
def test_a_yes(shop, answer):
    to_the_end(shop)
    shop.say(answer)
    assert shop.s.did("payment_link") and order(shop)


@pytest.mark.parametrize("event", ["silence", "cut", "not_heard"])
def test_yes_counts_only_right_after_the_recap(shop, event):
    to_the_end(shop)
    {"silence": shop.c.silence, "not_heard": shop.c.not_heard, "cut": lambda: shop.c.interrupted("אז ככה, מזרן זוגי")}[event]()
    again = shop.say("כן")
    assert "?" in again and ("2,490 ₪" in again) is (event == "cut") and not shop.store.tickets()      # את מה שכבר שמע לא מדקלמים שוב
    shop.say("כן")
    assert shop.s.did("payment_link")


def test_yes_after_only_the_number_was_cut(shop):
    """שמע את המחיר, וקטע באמצע המספר: חוזרים רק על המספר."""
    said = to_the_end(shop)
    shop.c.interrupted(said[:said.index("אפס חמש") + 8])
    again = shop.say("כן")
    assert "אפס חמש שתיים" in again and "2,490" not in again and not shop.store.tickets()
    shop.say("כן")
    assert shop.s.phone_confirmed and order(shop)


def test_what_did_you_say(shop):
    to_the_end(shop)
    assert "2,490 ₪" in shop.say("מה? לא הבנתי")
    shop.say("כן")
    assert order(shop)


@pytest.mark.parametrize("text,yes", [("כן", True), ("כן, אבל", False), ("כן?", False), ("לא נורא", False), ("למה לא", True), ("אפשר", True),
                                      ("בסדר, תשלחי", True), ("כן רגע", False), ("אני לא בטוח", False)])
def test_approval(text, yes):
    assert approval(text) is yes


@pytest.mark.parametrize("text,way", [("איסוף", "pickup"), ("אני אבוא לקחת", "pickup"), ("בלי משלוח", "pickup"), ("משלוח הביתה", "delivery"), ("לא איסוף, משלוח", "delivery"),
                                      ("אקח את זה", ""), ("תשלחו לי קישור", ""), ("משלוח או איסוף", "")])
def test_pickup_or_delivery(text, way):
    assert fulfilment(text) == way


# ---- באמצע: שאלות, תנאים והתלבטות

def test_a_question_does_not_lose_the_order(shop):
    shop.say("אני רוצה להזמין מזרן זוגי")
    said = shop.say("כמה עולה משלוח")
    assert "המשלוח וההחזרה כלולים" in said and "1,290" not in said and shop.s.waiting == "name"
    assert "עשר שנים" in shop.say("וכמה זמן אחריות?")
    shop.say("דור לוי")
    assert "מאה לילות" in shop.say("ואם זה לא יתאים לי?")
    assert shop.s.basket == {"double": 1} and shop.s.waiting == "phone"


def test_a_question_without_an_answer_reaches_the_team(shop):
    to_the_end(shop)
    assert says(shop.say("ואפשר לשלם במזומן?"), "order_question")
    shop.say("כן")
    assert "במזומן" in order(shop)["details"]


def test_a_condition_goes_with_the_order(shop):
    to_the_end(shop)
    assert says(shop.say("כן, אבל רק אם זה מגיע עד יום שישי"), "order_condition") and not order(shop)
    assert says(shop.say("כן"), "done_payment_if")
    assert "התנאי" in order(shop)["details"] and "תנאי" in order(shop)["title"]


def test_what_is_the_link_for(shop):
    to_the_end(shop)
    assert says(shop.say("למה צריך קישור?"), "link_why") and shop.s.waiting == "order_ok"
    shop.say("כן")
    assert says(shop.say("ומתי הקישור יגיע?"), "link_when")


def test_a_card_number_is_never_needed(shop):
    shop.say("אני רוצה להזמין מזרן זוגי")
    said = shop.say("אני לא נותן מספר אשראי בטלפון")
    assert says(said, "card_never") and shop.s.waiting == "name" and shop.s.basket


def test_too_expensive_drops_the_extras_first(shop):
    assert "2,770 ₪" in shop.say("אני רוצה להזמין שני מזרני יחיד וכרית")
    assert "2,580 ₪" in shop.say("יקר לי") and "pillow" in shop.s.basket      # רק מציעים
    shop.say("כן")
    assert shop.s.basket == {"single": 2} and not shop.store.tickets()


def test_a_single_mattress_is_not_a_cheaper_double(shop):
    to_the_end(shop)
    assert "יחיד" not in shop.say("כן, אבל זה יקר") and shop.s.basket == {"double": 1}


def test_a_simpler_model_is_offered_once(phones):
    phones.say("אני רוצה להזמין אייפון 15 פרו")
    assert "אייפון 15" in (said := phones.say("וואי, זה יקר")) and "1,000 ₪" in said
    phones.say("אז הרגיל")
    assert phones.s.basket == {"a15": 1}


def test_delivery_that_passes_the_budget_is_said(headphones):
    c = headphones
    c.talk("אני ברכבת כל יום, התקציב שלי 420 שקל", "אני רוצה את זה")
    said = c.say("משלוח")
    assert "424 ₪" in said and "420 ₪" in said and "399 ₪" in said and c.s.waiting == "delivery"
    c.say("כן")                                              # אישר את המשלוח, ולא את ההזמנה
    assert c.s.delivery == "delivery" and not c.store.tickets()


@pytest.mark.parametrize("text", ["אני לא מוכן לתת פרטים", "לא רוצה למסור טלפון", "בלי פרטים"])
def test_no_details_no_order(shop, text):
    shop.say("אני רוצה להזמין מזרן יחיד")
    assert says(shop.say(text), "order_no_details")
    shop.finish()
    assert not shop.s.waiting and not shop.store.tickets() and not shop.store.leads()


# ---- מתחרט

@pytest.mark.parametrize("text", ["לא, אני לא רוצה להזמין", "עזבי, לא משנה", "התחרטתי"])
def test_changing_ones_mind_leaves_nothing(shop, text):
    to_the_end(shop)
    assert says(shop.say(text), "order_dropped")
    shop.finish()
    assert not shop.s.basket and not shop.store.leads() and not shop.store.tickets()


@pytest.mark.parametrize("text", ["אפשר לבטל את ההזמנה?", "מה קורה אם אני רוצה לבטל את ההזמנה", "אל תבטלי את ההזמנה"])
def test_asking_about_cancelling_is_not_cancelling(shop, text):
    to_the_end(shop)
    shop.talk("כן", text)
    assert shop.s.did("payment_link") and shop.store.tickets()[0]["status"] == "open"
    shop.say("תבטלי את ההזמנה")
    assert shop.store.tickets()[0]["status"] == "withdrawn"


def test_withdrawing_after_approval(shop):
    to_the_end(shop)
    shop.talk("כן", "התחרטתי אני לא רוצה להזמין")
    assert shop.store.tickets()[0]["status"] == "withdrawn" and shop.s.did("order_withdrawn") and not shop.s.did("payment_link")
    assert shop.s.outcome != "ordered"


def test_adding_after_approval_updates_the_same_ticket(shop):
    to_the_end(shop)
    said = shop.talk("כן", "אה, תוסיפי גם כרית")
    assert "2,680 ₪" in said
    ticket, = shop.store.tickets()
    assert "כרית" in ticket["details"] and "2,680" in ticket["details"]


def test_a_dropped_line_keeps_the_customer(shop):
    """הקו נפל אחרי שמסר טלפון: אין הזמנה, ויש למי לחזור."""
    to_the_end(shop)
    shop.finish()
    lead, = shop.store.leads()
    assert lead["status"] == "הזמנה שלא הסתיימה" and not shop.store.tickets() and shop.s.outcome != "ordered"


# ---- בלי המודל, ובקול

def test_an_order_needs_no_language_model(shop):
    shop.c.economy = True
    shop.llm.json = AsyncMock()
    to_the_end(shop)
    shop.say("כן")
    shop.finish()
    shop.llm.json.assert_not_awaited()
    assert not shop.llm.calls and sum(json.loads(shop.store.calls()[0]["state"])["model_requests"].values()) == 0


def test_a_spoken_order():
    from voice_kit import VoiceCall

    async def customer(c):
        await c.agent_done()
        for text in ("אני רוצה להזמין מזרן יחיד", "דנה לוי", PHONE):
            await c.say(text)
            await c.agent_done()
        assert not c.store.tickets()
        await c.say("אני מאשרת")
        await c.agent_done()
        c.session.hangup()

    c = VoiceCall(load(ROOT / "tests/businesses/mattress")).play(customer)
    assert c.result["outcome"] == "ordered" and not c.llm.calls and len(c.store.tickets()) == 1


def test_the_example_calls():
    from scripts.sales_replay import replay

    result = asyncio.run(replay(ROOT / "examples/sales.json"))
    assert not result["failed"] and not result["requests"]["stream"] and not result["requests"]["summary"] and result["requests"]["warm"] <= 2
