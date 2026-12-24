"""ייעוץ לפני קנייה: לפי מה שהלקוח צריך ולפי הסכום שלו, ביושר. וגם: מה עונים על מחיר שלא כתוב אצל העסק."""

import pytest
from conftest import ROOT, Call, says

from sochen.brain.business import BusinessError, Product, load
from sochen.brain.skills.advice import budget
from sochen.brain.skills.orders import instead


@pytest.fixture
def shop():
    return Call(load(ROOT / "tests/businesses/mattress"))


@pytest.fixture
def headphones():
    return Call(load(ROOT / "examples/headphones"))


@pytest.fixture
def garage():
    return Call(load(ROOT / "tests/businesses/garage"))


# ---- תקציב

@pytest.mark.parametrize("text,value", [
    ("עד אלפיים שקל", 2000), ("מקסימום 1,200 ש״ח", 1200), ("התקציב שלי 110 שקל לחודש", 110), ("תקציב של 2500", 2500), ("אין לי יותר מ-500", 500),
    ("עד יום שני", None), ("עד 4 אנשים", None), ("עד 100 מגה", None), ("שילמתי 120 שקל", None), ("במקום אחר אמרו 300 שקל", None)])
def test_how_much_they_have(text, value):
    assert budget(text) == value


def test_what_fits_is_recommended(garage):
    said = garage.say("אני צריך טיפול שנתי, התקציב שלי 600 שקל")
    assert "490 ₪" in said and "1,150" not in said and not garage.llm.calls


def test_the_gap_is_said_and_nothing_is_swapped(shop):
    """זוג עם 2,000 ₪: אומרים כמה חסר, ולא מוכרים להם מזרן יחיד."""
    said = shop.say("אנחנו זוג מחפשים מזרן עד 2000 שקל")
    assert "2,490 ₪" in said and "490 ₪" in said and "יחיד" not in said
    assert "תשלומים" in said                                 # מה שכתוב אצל העסק ויכול לעזור
    said = shop.say("ומה יש בתקציב שלי?")
    assert says(said, "budget_none") and "יחיד" not in said and not shop.llm.calls


def test_a_plan_above_the_monthly_budget(isp):
    c = isp()
    said = c.say("אנחנו חמישה בבית ואני עובד מהבית התקציב שלי 110 שקל לחודש")
    assert "119 ₪" in said and "9 ₪" in said and "99 ₪" in said
    said = c.say("מה ההבדל ביניהם?")
    assert "20 ₪ לחודש" in said
    c.say("אז הזול")
    assert c.s.focus == "f600" and not c.llm.calls


def test_a_one_off_card_for_who_cannot_pay_monthly(studio):
    c = studio()
    said = c.say("יש לי 300 שקל בחודש, מה אפשר?")
    assert "120 ₪" in said and "650 ₪" in said and not c.llm.calls


def test_a_bare_number_after_talking_money(studio):
    c = studio()
    c.talk("כמה עולה מנוי?", "זה מעל התקציב שלי")
    assert "60 ₪" in c.say("200") and not c.llm.calls


def test_the_budget_can_stretch(isp):
    c = isp()
    c.say("אני רוצה אינטרנט עד 80 שקל")
    assert c.s.budget == 80
    c.say("כן, אפשר קצת יותר")
    assert c.s.budget is None and not c.llm.calls


def test_no_money_no_pushing(isp):
    c = isp()
    c.say("אני רוצה אינטרנט עד 80 שקל")
    said = c.say("לא, זה המקסימום")
    assert says(said, "budget_none") and "?" not in said


def test_monthly_budget_is_not_compared_with_a_one_off(shop):
    shop.s.budget, shop.s.monthly_budget = 110, True
    plans = [Product("subscription", "מנוי", 119, "לחודש"), Product("setup", "התקנה", 99, "חד פעמי")]
    shop.c.b.products = plans
    assert shop.c.director._gap({"subscription": 1, "setup": 1}) == 9


# ---- לפי הצורך

def test_what_they_told_decides(headphones):
    c = headphones
    assert "249 ₪" in c.say("אני עובד מהבית כל היום בזום") and c.s.recommended == "office"
    said = c.say("בעצם אני גם נוסע הרבה ברכבת")
    assert "399 ₪" in said and c.s.recommended == "travel" and not c.llm.calls


def test_why_this_one(headphones):
    c = headphones
    c.say("אני ברכבת כל יום")
    said = c.say("למה דווקא זה?")
    assert "תחבורה ציבורית" in said and not c.llm.calls


def test_an_extra_only_for_whoever_described_needing_it(headphones):
    c = headphones
    assert "נרתיק" not in c.say("אני כל יום ברכבת והרעש משגע אותי")
    assert "434 ₪" in c.say("אני זורק לתיק כל יום")


def test_comparing_says_who_each_is_for(headphones):
    said = headphones.say("מה ההבדל בין שני הדגמים?")
    assert "שיחות וידאו" in said and "תחבורה ציבורית" in said and "150 ₪" in said


def test_choosing_after_a_comparison(isp):
    c = isp()
    c.talk("מה עדיף, 600 או 1000?")
    said = c.say("אני עובד מהבית עם קבצים כבדים")
    assert c.s.focus == "f1000" and "1000" in said and not c.llm.calls


@pytest.mark.parametrize("a,b,ok", [("מזרן זוגי", "מזרן יחיד", False), ("אייפון 15 פרו", "אייפון 15", True), ("מנוי משפחתי", "מנוי יחיד", False), ("סיב 1000 מגה", "סיב 600 מגה", True)])
def test_what_may_replace_what(a, b, ok):
    assert instead(Product("a", a, 200), Product("b", b, 100)) is ok


def test_saying_what_they_want_by_name(isp, studio):
    """"אני רוצה סיב 1000": כבר בחר. שומע כמה זה, ולא נחקר."""
    c = isp()
    said = c.say("אני רוצה סיב 1000")
    assert "119 ₪" in said and c.s.waiting == "name"
    c = studio()
    said = c.say("אני רוצה מנוי של שנים עשר שיעורים")
    assert "540 ₪" in said and c.s.stage == "close" and not c.llm.calls


def test_only_one_visit(studio):
    c = studio()
    said = c.say("אפשר לבוא רק לשיעור אחד?")
    assert "60 ₪" in said and not c.llm.calls


# ---- מחיר שלא כתוב

@pytest.mark.parametrize("name,text,thing", [("galnet", "כמה עולה טלפון קווי?", "טלפון קווי"), ("studio-liba", "כמה עולה אימון אישי?", "אימון אישי"), ("tests/businesses/garage", "כמה עולה פוליש?", "פוליש")])
def test_an_unknown_price_is_not_guessed(name, text, thing):
    c = Call(load(ROOT / name if "/" in name else ROOT / "businesses" / name))
    said = c.say(text)
    assert says(said, "price_other") and thing in said and "₪" not in said and not c.llm.calls
    assert any(thing in g["question"] for g in c.store.gaps(c.c.b.id))


@pytest.mark.parametrize("name,text,price", [("galnet", "כמה עולה המגבר?", "15 ₪"), ("studio-liba", "כמה עולה כרטיסייה?", "650 ₪"), ("tests/businesses/garage", "כמה עולה טסט?", "180 ₪"),
                                             ("studio-liba", "כמה עולה להירשם?", "₪"), ("galnet", "כמה עולה אצלכם בחודש?", "99 ₪")])
def test_a_known_price_is_said(name, text, price):
    c = Call(load(ROOT / name if "/" in name else ROOT / "businesses" / name))
    assert price in c.say(text) and not c.llm.calls


@pytest.mark.parametrize("price", ["-1", "true", ".nan", ".inf", "9.999"])
def test_price_must_be_payable(tmp_path, price):
    data = (ROOT / "tests/businesses/mattress/business.yaml").read_text(encoding="utf-8")
    (tmp_path / "business.yaml").write_text(data.replace("price: 1290", f"price: {price}"), encoding="utf-8")
    with pytest.raises(BusinessError):
        load(tmp_path)


# ---- מהצורך ועד היומן

def test_from_a_need_to_the_calendar(garage):
    c = garage
    c.say("אני צריך טיפול שנתי, התקציב שלי 600 שקל")
    assert "שנה" in c.say("למה דווקא זה?")
    c.talk("אפשר מחר בשמונה וחצי בבוקר", "דנה לוי", "0521234567", "כן")
    entry, = c.store.bookings()
    assert entry["what"] == "טיפול קטן" and entry["minutes"] == 120 and entry["name"] == "דנה לוי" and not c.llm.calls
