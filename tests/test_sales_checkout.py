"""שיחות קבלה שלמות. בודקים גם מה נשמר אצל העסק ומה לא הובטח ללקוח."""

import pytest
from conftest import Call, ROOT

from sochen.brain.business import BusinessError, Product, load
from sochen.brain.skills.advice import budget
from sochen.brain.skills.orders import quote


@pytest.fixture
def shop():
    return Call(load(ROOT / "tests/businesses/mattress"))


def checkout(c):
    c.talk("אני רוצה להזמין מזרן זוגי", "דור לוי", "0521234567")
    assert c.s.waiting == "phone_ok"
    assert "2,490" in c.say("כן")
    assert c.s.order_step == "confirm" and c.s.phone_confirmed
    assert not c.s.did("payment_link") and not c.store.tickets()


def test_complete_order(shop):
    checkout(shop)
    assert "עוד לא בוצע חיוב" in shop.say("כן, בבקשה")
    assert shop.s.did("payment_link") and shop.s.outcome == "ordered"
    shop.say("כן")
    shop.finish()
    ticket, = shop.store.tickets()
    assert ticket["phone"] == "0521234567" and ticket["name"] == "דור לוי"
    assert "מזרן זוגי" in ticket["details"] and "2,490" in ticket["details"]
    assert not shop.llm.calls


@pytest.mark.parametrize("answer", ["כן אבל זה יקר", "כן רק אם המשלוח מחר", "אולי", "רגע", "לא", "לא תודה",
                                    "אני רוצה לחשוב על זה", "לא מאשר", "כן?", "אני לא רוצה להזמין", "תעבירו לנציג"])
def test_no_consent(shop, answer):
    checkout(shop)
    shop.say(answer)
    shop.finish()
    assert not shop.store.tickets() or all(t["kind"] != "order" for t in shop.store.tickets())
    assert shop.s.outcome != "ordered" and not shop.s.did("payment_link")


def test_two_and_addon(shop):
    assert "2,580" in shop.say("אני רוצה להזמין שני מזרני יחיד")
    assert "2,770" in shop.say("תוסיפי גם כרית")
    assert "2,580" in shop.say("בעצם בלי הכרית")
    assert "1,290" in shop.say("בעצם רק אחד")
    assert not shop.store.tickets() and not shop.s.name


def test_correct_and_approve(shop):
    checkout(shop)
    assert "1,290" in shop.say("בעצם מזרן יחיד")
    assert not shop.store.tickets()
    shop.say("אני מאשר")
    assert shop.s.actions[-1]["items"] == {"single": 1}
    assert "זוגי" not in shop.store.tickets()[0]["details"]


def test_order_question(shop):
    shop.say("אני רוצה להזמין מזרן זוגי")
    reply = shop.say("כמה עולה משלוח")
    assert "המשלוח וההחזרה כלולים" in reply and "1,290" not in reply
    assert shop.s.waiting == "name" and not shop.store.tickets()


def test_withdraw_order(shop):
    checkout(shop)
    shop.say("כן")
    shop.say("התחרטתי אני לא רוצה להזמין")
    assert shop.store.tickets()[0]["status"] == "withdrawn"
    assert shop.s.did("order_withdrawn") and not shop.s.did("payment_link")
    assert shop.s.outcome != "ordered"


def test_hangup_with_phone_is_not_a_sale(shop):
    checkout(shop)
    shop.finish()
    assert not shop.store.tickets() and not shop.store.leads() and shop.s.outcome != "ordered"


def test_separate_billing_periods():
    items = [Product("a", "התקנה", 99.90, "חד פעמי"), Product("b", "מנוי", 29.95, "לחודש")]
    _, total = quote(items, {"a": 2, "b": 3})
    assert total == "199.8 ₪ חד פעמי ועוד 89.85 ₪ לחודש"


@pytest.mark.parametrize("text,value", [("עד אלפיים שקל", 2000), ("מקסימום 1,200 ש״ח", 1200),
    ("התקציב שלי 110 שקל לחודש", 110), ("עד יום שני", None), ("עד 4 אנשים", None),
    ("עד 100 מגה", None), ("שילמתי 120 שקל", None), ("תקציב של 2500", 2500)])
def test_cap(text, value):
    assert budget(text) == value


def test_dont_downsell_wrong_size(shop):
    response = shop.say("אנחנו זוג מחפשים מזרן עד 2000 שקל")
    assert "490 ₪ מעל" in response and "יחיד" not in response
    assert shop.say("מה יש בתקציב שלי") != response
    assert not shop.s.recommended and not shop.llm.calls


def test_sales_funnel(shop):
    response = shop.say("יש לי תקציב של 1500 שקל מה אתם מציעים")
    assert "1,290" in response and "2,490" not in response
    assert "מזרן יחיד" in shop.say("אני רוצה את זה")
    shop.talk("דנה לוי", "0521234567", "כן", "כן")
    assert shop.s.outcome == "ordered" and not shop.llm.calls


def test_subscription_tradeoff(isp):
    c = isp()
    response = c.say("אנחנו חמישה בבית ואני עובד מהבית התקציב שלי 110 שקל לחודש")
    assert "9 ₪ מעל" in response and "99 ₪" in response
    response = c.say("מה ההבדל בין שתי החבילות")
    assert "20 ₪ לחודש" in response and "עבודה מהבית" in response
    assert "114 ₪" in c.say("יש לי חדר שהקליטה בו חלשה")
    assert "4 ₪ מעל" in c.say("כמה זה יחד")
    assert not c.llm.calls


def test_explain_why_and_let_them_think(isp):
    c = isp()
    c.say("אני עובד מהבית מה הכי מתאים לי")
    assert "עבודה מהבית" in c.say("למה דווקא זה")
    c.say("מה הכי זול")
    assert "99 ₪" in c.say("אני רק רוצה לחשוב על זה")
    assert not c.llm.calls and not c.store.tickets()


@pytest.mark.parametrize("price", ["-1", "true", ".nan", ".inf", "9.999"])
def test_price_must_be_payable(tmp_path, price):
    data = (ROOT / "tests/businesses/mattress/business.yaml").read_text(encoding="utf-8")
    (tmp_path / "business.yaml").write_text(data.replace("price: 1290", f"price: {price}"), encoding="utf-8")
    with pytest.raises(BusinessError):
        load(tmp_path)


def test_unquoted_is_not_free(shop):
    p = shop.c.b.products[1]
    p.price = None
    assert "0 ₪" not in p.spoken and "ללא עלות" not in p.spoken
    assert "הצעת מחיר" in shop.say("אני רוצה להזמין מזרן זוגי")
    assert not shop.store.tickets()


@pytest.mark.parametrize("event", ["silence", "cut", "not_heard"])
def test_yes_after_interruption_is_not_consent(shop, event):
    checkout(shop)
    if event == "silence":
        shop.c.silence()
    elif event == "not_heard":
        shop.c.not_heard()
    else:
        shop.c.interrupted("מזרן זוגי")
    assert "להעביר לצוות" in shop.say("כן")
    assert not shop.store.tickets()
    shop.say("כן")
    assert shop.s.did("payment_link")


def test_no_hidden_llm_in_economy_mode(shop):
    import asyncio
    import json
    from unittest.mock import AsyncMock

    shop.c.economy = True
    shop.llm.warm = AsyncMock()
    shop.llm.json = AsyncMock()
    asyncio.run(shop.c.warm())
    checkout(shop)
    shop.say("כן")
    shop.finish()
    shop.llm.warm.assert_not_awaited()
    shop.llm.json.assert_not_awaited()
    assert not shop.llm.calls
    state = json.loads(shop.store.calls()[0]["state"])
    assert sum(state["model_requests"].values()) == 0
    assert shop.store.leads()[0]["status"] == "בקשה לתשלום"


def test_budget_for_monthly_service(studio):
    c = studio()
    assert "420" in c.say("יש לי תקציב של 450 שקל לחודש ואני רוצה פעמיים בשבוע")
    answer = c.say("מה ההבדל בין שתי החבילות")
    assert "120 ₪ לחודש" in answer and "650" not in answer
    assert "52.5" in c.say("מה זה יוצא לשיעור") and not c.llm.calls


def test_service_from_need_to_calendar():
    c = Call(load(ROOT / "tests/businesses/garage"))
    assert "490" in c.say("אני צריך טיפול שנתי התקציב שלי 600 שקל")
    assert "שנה" in c.say("למה דווקא זה")
    c.talk("אפשר מחר בשמונה וחצי בבוקר", "דנה לוי", "0521234567", "כן")
    entry, = c.store.bookings()
    assert entry["what"] == "טיפול קטן" and entry["minutes"] == 120
    assert entry["name"] == "דנה לוי" and not c.llm.calls


def test_trade_down_requires_separate_approval(shop):
    assert "2,770" in shop.say("אני רוצה להזמין שני מזרני יחיד וכרית")
    assert "2,580" in shop.say("יקר לי")
    assert not shop.s.name and "pillow" in shop.s.basket
    shop.say("כן")
    assert shop.s.basket == {"single": 2} and not shop.store.tickets()


@pytest.mark.parametrize("text", ["אני לא מוכן לתת פרטים", "לא רוצה למסור טלפון", "בלי פרטים"])
def test_decline_contact(shop, text):
    shop.say("אני רוצה להזמין מזרן יחיד")
    assert "לא העברתי" in shop.say(text)
    assert not shop.s.waiting and not shop.s.basket and not shop.store.tickets()


def test_conditional_return_question(shop):
    shop.say("אני רוצה להזמין מזרן יחיד")
    assert "לוקחים אותו בחזרה" in shop.say("כן אבל אם זה לא מתאים לי")
    assert shop.s.basket == {"single": 1} and not shop.store.tickets()


def test_plural_accessory(shop):
    shop.say("אני רוצה להזמין כרית")
    assert "380 ₪" in shop.say("לא בעצם שתי כריות")
    assert shop.s.basket == {"pillow": 2}


def test_voice_order_without_real_telephony():
    from voice_kit import VoiceCall

    async def customer(c):
        await c.agent_done()
        for text in ("אני רוצה להזמין מזרן יחיד", "דנה לוי", "0521234567", "כן"):
            await c.say(text)
            await c.agent_done()
        assert not c.store.tickets()
        await c.say("אני מאשרת")
        await c.agent_done()
        c.session.hangup()

    c = VoiceCall(load(ROOT / "tests/businesses/mattress")).play(customer)
    assert c.result["outcome"] == "ordered" and not c.llm.calls
    assert len(c.store.tickets()) == 1


def test_conditional_then_yes_cannot_bypass_condition(shop):
    checkout(shop)
    assert "התנאי" in shop.say("כן אבל רק אם אפשר מחר")
    shop.say("כן")
    assert not shop.s.did("payment_link") and not shop.store.tickets()


async def test_catalog_replay():
    from scripts.sales_replay import replay

    result = await replay(ROOT / "examples/sales.json")
    assert not result["failed"] and not any(result["requests"].values())


def test_delivery_then_pickup():
    c = Call(load(ROOT / "examples/headphones"))
    assert "איסוף" in c.say("אני רוצה להזמין אוזניות משרד")
    assert "איסוף" in c.say("כן")
    assert "274 ₪" in c.say("משלוח")
    c.talk("אבי לוי", "0521234567", "כן")
    assert c.s.order_step == "confirm"
    updated = c.say("בעצם איסוף עצמי")
    assert "249" in updated and "274" not in updated and not c.store.tickets()
    c.say("כן")
    assert c.s.actions[-1]["delivery"] == "pickup" and c.s.actions[-1]["fee"] == 0


def test_delivery_once_for_multiple_items():
    c = Call(load(ROOT / "examples/headphones"))
    c.talk("אני רוצה להזמין אוזניות משרד", "משלוח")
    assert "309 ₪" in c.say("תוסיפי נרתיק")
    c.talk("אבי לוי", "0521234567", "כן", "כן")
    assert c.s.actions[-1]["fee"] == 25
    assert "309 ₪" in c.store.tickets()[0]["details"]


def test_budget_overrun_does_not_count_as_order_consent():
    c = Call(load(ROOT / "examples/headphones"))
    c.talk("אני ברכבת כל יום, התקציב שלי 420 שקל", "אני רוצה את זה")
    assert "4 ₪ מעל" in c.say("משלוח")
    assert c.s.order_step == "overage" and not c.s.waiting
    c.say("כן")
    assert c.s.waiting == "name" and not c.store.tickets()
    c.talk("דנה לוי", "0521234567", "כן")
    assert c.s.order_step == "confirm" and not c.store.tickets()
    c.say("תוסיפי נרתיק")
    assert c.s.order_step == "overage"
    c.say("כן")
    assert c.s.order_step == "confirm" and not c.store.tickets()


@pytest.mark.parametrize("text", ["אפשר לבטל את ההזמנה?", "מה קורה אם אני רוצה לבטל את ההזמנה", "אל תבטלי את ההזמנה"])
def test_withdrawal_requires_a_request(shop, text):
    checkout(shop)
    shop.talk("כן", text)
    assert shop.s.did("payment_link") and shop.store.tickets()[0]["status"] == "open"
    shop.say("תבטלי את ההזמנה")
    assert shop.store.tickets()[0]["status"] == "withdrawn"


def test_privacy_during_order(shop):
    checkout(shop)
    shop.say("אל תקליטו אותי בבקשה")
    assert shop.s.off_record
    shop.say("כן")
    assert not shop.store.tickets()


def test_phone_readback_interrupted(shop):
    shop.talk("אני רוצה להזמין מזרן זוגי", "דור לוי", "0521234567")
    shop.c.interrupted("אפס חמש")
    shop.say("כן")
    assert not shop.s.phone_confirmed and shop.s.waiting == "phone_ok"
    shop.say("כן")
    assert shop.s.phone_confirmed and not shop.store.tickets()


def test_large_quantity_not_one(shop):
    shop.say("אני רוצה להזמין 1000 מזרני יחיד")
    assert shop.s.basket == {"single": 1000}


def test_excluded_addon(shop):
    shop.say("אני רוצה להזמין מזרן יחיד בלי כרית")
    assert shop.s.basket == {"single": 1}


@pytest.mark.parametrize("choice,expected", [("אני רוצה את השני", "travel"), ("אקח את הראשונה", "office"),
                                               ("הזול יותר", "office"), ("אקח את אוזניות נסיעה", "travel")])
def test_choose_after_comparison(choice, expected):
    c = Call(load(ROOT / "examples/headphones"))
    assert "150 ₪" in c.say("מה ההבדל בין שני הדגמים")
    assert "לבחור" in c.say("אני רוצה את זה")
    assert not c.s.basket
    c.say(choice)
    assert c.s.basket == {expected: 1} and not c.store.tickets()

def test_decline_does_not_make_marketing_lead(shop):
    checkout(shop)
    shop.say("לא, אני לא רוצה להזמין")
    shop.finish()
    assert not shop.store.leads() and not shop.store.tickets()


def test_monthly_budget_excludes_one_off_charges(shop):
    shop.s.budget, shop.s.monthly_budget = 110, True
    recurring = Product("subscription", "מנוי", 119, "לחודש")
    setup = Product("setup", "התקנה", 99, "חד פעמי")
    for items in ([recurring, setup], [recurring]):
        assert "9 ₪ מעל" in shop.c.director._over_budget(items, fee=25)
