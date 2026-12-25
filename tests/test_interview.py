"""סוגי העסקים והשאלון: עסק חדש מדבר יפה עוד לפני שמילאו כלום, וכל תשובה של בעל העסק נשמעת בטלפון כמו שנכתבה."""

import re

import pytest
from conftest import Call

from sochen.brain.business import BusinessError, load
from sochen.kinds import kinds
from sochen.server import editing, interview

HOURS = {d: "09:00-19:00" for d in ("ראשון", "שני", "שלישי", "רביעי", "חמישי")} | {"שישי": "09:00-13:00"}
CALLER = ["היי", "מה אתם עושים?", "כמה זה עולה?", "איפה אתם נמצאים?", "מתי אתם פתוחים?", "אתם עושים גם מוצרים לחלל?", "זה קצת יקר לי", "אפשר מחר בעשר?", "דנה לוי", "0521234567", "כן", "תודה, ביי"]
LEFTOVER = re.compile(r"[${}<>]|None|nan|לדוגמה|\bTODO\b| ,| \.|\.\.(?!\.)")


def new(root, key):
    bid = editing.create(root, "", "העסק של דנה", "", key, "חברה לייעוץ ארגוני" if key == "other" else "")
    return bid, editing.values(root, bid)


def example(card, k):
    """מה שבעל עסק היה עונה: הדוגמה שמופיעה מתחת לשאלה."""
    match card["id"]:
        case "agent":
            return {"agent.name": "דניאל", "agent.voice": "daniel"}
        case "place":
            return {"area": k.area, "a": k.address}
        case "delivery":
            return {"ships": True, "fee": 30, "a": k.shipping}
        case "services":
            return {"products": [{**s, "on": True} for s in k.services]}
        case "hours":
            return {"calendar.hours": HOURS, "calendar.capacity": k.capacity.get("eg"), "calendar.cancel_hours": 24}
        case "problems":
            return {"ids": [o[0] for o in card["fields"][0]["options"]]}
        case "person":
            return {"handoff.phone": "0541234567"}
    return {card["fields"][0]["key"]: card["eg"]}


@pytest.mark.parametrize("key", list(kinds()))
def test_a_new_business_talks_before_anything_is_filled(tmp_path, key):
    bid, _ = new(tmp_path, key)
    b = load(tmp_path / bid)
    c = Call(b)
    for text in CALLER:
        said = c.say(text)
        assert said and not LEFTOVER.search(said), (text, said)
        assert "₪" not in said, ("מחיר שאף אחד לא כתב", text, said)
        if c.c.ended:
            break
    c.finish()
    assert c.store.tickets(b.id) or c.store.bookings(b.id), "הלקוח השאיר פרטים, ואף אחד לא יודע"


@pytest.mark.parametrize("key", list(kinds()))
def test_what_the_owner_wrote_is_what_the_customer_hears(tmp_path, key):
    k = kinds()[key]
    bid, data = new(tmp_path, key)
    first = interview.cards(load(tmp_path / bid), data)
    assert len({c["id"] for c in first}) == len(first) and all(c["name"] for c in first)
    for card in first:
        data = interview.answer(data, card["id"], example(card, k))
    editing.save_values(tmp_path, bid, data)
    b = load(tmp_path / bid)
    after = {c["id"]: c for c in interview.cards(b, editing.values(tmp_path, bid))}
    assert not [c for c in after.values() if not c["done"] and c["id"] not in ("delivery", "services")]
    assert b.agent.gender == "m"                                                      # דניאל לא אומר "אני בודקת"
    asked_twice = 0
    for card in after.values():
        if card["quote"] and card["fields"][0]["key"] == "a":
            written = " ".join(card["value"]["a"].split()).rstrip(".")
            asked_twice += written not in card["says"]
    assert asked_twice <= 1, [(c["quote"], c["says"]) for c in after.values()]        # "מאחר" יכול להופיע פעמיים, בשני ניסוחים


def test_a_price_list_is_not_an_answer(tmp_path):
    bid, data = new(tmp_path, "hair")
    data = interview.answer(data, "services", {"products": [{"name": "תספורת גברים", "price": 80, "on": True}]})
    editing.save_values(tmp_path, bid, data)
    b = load(tmp_path / bid)
    assert "80" in interview.answer_now(b, "כמה עולה תספורת גברים?")
    for q in ("אתם עושים תספורות לילדים?", "המחיר תלוי באורך השיער?"):
        assert interview.answer_now(b, q) == ""                                       # עוד לא יודעים, אז שואלים את בעל העסק


def test_not_relevant_is_not_asked_again(tmp_path):
    bid, data = new(tmp_path, "hair")
    data = interview.answer(data, "parking", None)
    editing.save_values(tmp_path, bid, data)
    again = {c["id"]: c for c in interview.cards(load(tmp_path / bid), editing.values(tmp_path, bid))}
    assert again["parking"]["skipped"] and not again["parking"]["done"]
    data = interview.answer(editing.values(tmp_path, bid), "parking", {"a": "יש חניה בחצר."})
    editing.save_values(tmp_path, bid, data)
    assert "skip" not in editing.values(tmp_path, bid) and Call(load(tmp_path / bid)).say("יש אצלכם חניה?").startswith("יש חניה בחצר.")
    with pytest.raises(BusinessError):
        interview.answer(data, "אין כזאת", {"a": "כן"})


@pytest.mark.parametrize("question,said,full", [
    ("יש חניה?", "כן", "כן, יש חניה."), ("יש חניה?", "אין", "לא, אין חניה."), ("אפשר לשלם בביט?", "לא", "לא, אי אפשר לשלם בביט."),
    ("אתם מקבלים קופות חולים?", "כן", "כן, אנחנו מקבלים קופות חולים."), ("יש חניה?", "רק בערב", "רק בערב."), ("כמה זמן זה לוקח?", "כן", "כן.")])
def test_a_bare_yes_becomes_a_sentence(question, said, full):
    assert interview.full(question, said) == full


def test_delivery_free_paid_and_none(tmp_path):
    bid, data = new(tmp_path, "shop")
    for value, fee, said in (({"ships": True, "fee": 0, "a": "לכל הארץ, תוך שלושה ימים."}, 0, "לכל הארץ"), ({"ships": True, "fee": 30, "a": "לכל הארץ."}, 30, "לכל הארץ"),
                             ({"ships": False, "fee": None, "a": ""}, None, "רק איסוף עצמי")):
        data = interview.answer(data, "delivery", value)
        editing.save_values(tmp_path, bid, data)
        b, data = load(tmp_path / bid), editing.values(tmp_path, bid)
        assert b.delivery_fee == fee and said in Call(b).say("אתם עושים משלוחים?")


@pytest.mark.parametrize("key", ["bakery", "shop"])
def test_a_shop_without_products_takes_details(tmp_path, key):
    """בלי מוצרים אין מה להזמין. לא שואלים "מה לרשום לך", ולא מנחשים מוצר."""
    b = load(tmp_path / new(tmp_path, key)[0])
    assert b.goal == "lead"
    c = Call(b)
    assert "מוצר" not in c.say("שלום, מה אתם מציעים?")
    c.talk("אני צריכה משהו למחר", "דנה לוי", "0521234567", "כן")
    assert not c.llm.calls
    c.finish()
    assert c.store.tickets(b.id)[0]["phone"].endswith("521234567")


def test_details_given_instead_of_the_service_are_not_a_request(tmp_path):
    bid, data = new(tmp_path, "hair")
    data = interview.answer(data, "services", {"products": [{**s, "on": True} for s in kinds()["hair"].services]})
    editing.save_values(tmp_path, bid, interview.answer(data, "hours", {"calendar.hours": HOURS}))
    c = Call(load(tmp_path / bid))
    c.talk("אני צריכה תור למחר", "מחר בעשר", "רונית כהן, 0541234567")
    assert c.s.name == "רונית כהן" and not c.s.wishes and c.s.waiting == "service"
    assert "תספורת נשים מחר" in c.talk("תספורת נשים", "כן")


def test_one_time_is_said_only_next_to_a_monthly_price(tmp_path):
    for key, said in (("dental", False), ("studio", True)):
        bid, data = new(tmp_path, key)
        editing.save_values(tmp_path, bid, interview.answer(data, "services", {"products": [{**s, "on": True} for s in kinds()[key].services]}))
        assert ("חד פעמי" in Call(load(tmp_path / bid)).say("היי, כמה זה עולה?")) == said
