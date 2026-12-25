"""השאלות ששואלים כל עסק: חניה, תשלום, נגישות, ותק, משלוחים. לכולן יש תשובה מיד, ובלי להמציא."""

from __future__ import annotations

import re

import pytest

from conftest import ROOT, Call, says
from sochen.brain.business import load, load_all
from sochen.brain.playbook import TOPICS
from sochen.brain.skills.usual import TOPICS_BY_KEY, topic_of

SHOPS = {p.parent.name: load(p) for p in (ROOT / "tests/businesses").glob("*/business.yaml")}
ALL = load_all(ROOT / "businesses") | SHOPS

# איך לקוחות שואלים, ועל מה
ASKED = {
    "parking": ["יש אצלכם חניה?", "איפה אפשר לחנות שם?", "יש חניון קרוב?"],
    "pay_how": ["אפשר לשלם במזומן?", "אתם מקבלים כרטיס אשראי?", "יש ביט?", "איך משלמים?", "ובאשראי?"],
    "installments": ["אפשר לפרוס את זה?", "אפשר לשלם בתשלומים?", "יש תשלומים בלי ריבית?"],
    "hours": ["מה שעות הפעילות שלכם?", "אתם פתוחים בשישי?", "עד מתי אתם פתוחים היום?", "מתי אתם סוגרים?"],
    "location": ["איפה אתם נמצאים?", "מה הכתובת שלכם?", "איך מגיעים אליכם?"],
    "access": ["המקום נגיש?", "יש מעלית?", "אפשר להיכנס עם כיסא גלגלים?"],
    "invoice": ["אתם מוציאים חשבונית?", "אפשר קבלה?", "תתנו לי חשבונית?"],
    "gift_card": ["יש לכם שובר מתנה?", "אפשר לקנות גיפט קארד?"],
    "kids": ["אפשר להגיע עם תינוק?", "אפשר לבוא עם הילדים?", "זה מתאים לילדים?"],
    "pets": ["אפשר לבוא עם הכלב?", "מותר להיכנס עם כלב?"],
    "reviews": ["יש לכם המלצות?", "אפשר לראות ביקורות?"],
    "license": ["אתם מוסמכים?", "יש לכם רישיון?", "יש לכם תעודות?"],
    "site": ["יש לכם אתר?", "מה הכתובת של האתר?"],
    "social": ["יש לכם אינסטגרם?", "מה הפייסבוק שלכם?"],
    "email": ["מה המייל שלכם?", "יש לכם אימייל?"],
    "seniority": ["כמה זמן אתם קיימים?", "כמה שנים אתם בתחום?", "ממתי אתם קיימים?"],
    "bring": ["מה צריך להביא?", "מה כדאי ללבוש?", "צריך להביא משהו?"],
    "facilities": ["יש אצלכם מקלחות?", "יש מזגן?", "יש שירותים במקום?"],
    "home_visit": ["אתם מגיעים עד הבית?", "יש שירות עד הבית?"],
    "kosher": ["אתם כשרים?", "יש תעודת כשרות?"],
    "warranty": ["יש על זה אחריות?", "כמה זמן האחריות?"],
    "insurance": ["אתם עובדים עם קופת חולים?", "אתם מקבלים ביטוח משלים?"],
    "vegan": ["יש מנות טבעוניות?", "יש משהו צמחוני?"],
    "events": ["אתם עושים אירועים?", "אפשר לחגוג אצלכם יום הולדת?"],
    "menu": ["איפה אפשר לראות את התפריט?", "יש תפריט ילדים?"],
    "age": ["מאיזה גיל אפשר?", "יש הגבלת גיל?"],
    "delivery": ["אתם עושים משלוחים?", "אפשר לאסוף מהמקום?", "אתם שולחים עד הבית?"],
    "photos": ["אפשר לראות תמונות?", "יש תמונות של עבודות?"],
    "staff": ["מי המדריכה?", "מי יטפל בי?"],
    "our_phone": ["מה הטלפון שלכם?", "לאיזה מספר להתקשר?"],
    "language": ["אתם מדברים אנגלית?", "יש מישהו שמדבר רוסית?"],
    "owner": ["מי הבעלים?", "מי המנהל?"],
    "duration": ["כמה זמן זה לוקח?", "כמה זמן נמשך טיפול?"],
}


@pytest.mark.parametrize("key", ASKED)
def test_the_ways_people_ask(key):
    goal = (TOPICS[key].get("goals") or ["book"])[0]
    assert {q: (topic_of(q, goal) or [None])[0] and topic_of(q, goal)[0].key for q in ASKED[key]} == {q: key for q in ASKED[key]}


def test_every_topic_knows_its_own_question():
    """מה שכתוב ב-q הוא גם מה שבעל עסק היה כותב, אז חייבים לזהות אותו."""
    for key, asks in ((k, t.asked) for k, t in TOPICS_BY_KEY.items()):
        goal = (TOPICS[key].get("goals") or ["book"])[0]
        assert [q for q in asks if not (hit := topic_of(q, goal)) or hit[0].key != key] == [], key


@pytest.mark.parametrize("text", ["אני גר בקומה שלישית", "אני עם שני ילדים", "כמה עולה המנוי?", "תודה רבה", "אני רוצה לבוא מחר", "יש לי כלב", "עשיתי את זה פעם", "הילדים שלי אוהבים את זה",
                                  "יש עוד תשלומים?", "קיבלתי מתנה", "אני גרה באילת", "זה לא מה שביקשתי"])
def test_what_is_not_one_of_them(text):
    assert topic_of(text) is None


@pytest.mark.parametrize("name", ALL)
def test_nothing_here_needs_the_language_model(name):
    """כל שאלה כזו נענית מיד, אצל כל עסק."""
    slow = []
    for key, asks in ASKED.items():
        if (goals := TOPICS[key].get("goals")) and ALL[name].goal not in goals:
            continue
        for q in asks[:2]:
            c = Call(ALL[name], *["מודל"] * 5)
            said = c.say(q)
            if c.llm.calls or not said or "$" in said:
                slow.append((q, said))
    assert slow == []


def test_what_is_not_known_is_said_by_name(studio):
    c = studio()
    said = c.say("אפשר לבוא עם הכלב?")
    assert says(said, "topic_unknown") and "כלב" in said and "?" not in said and not c.llm.calls
    assert "כלב" in c.store.gaps(c.c.b.id)[0]["question"]
    more = c.say("ויש לכם אינסטגרם?")
    assert says(more, "topic_unknown_more") and "?" not in more
    assert c.say("אוקיי, תבדקי") and c.s.waiting == "phone"


def test_what_the_owner_wrote_is_found_in_other_words(studio):
    c = studio()
    assert "ביט" in c.say("אפשר לשלם באשראי?") and "גרביים" in studio().say("מה כדאי להביא?") and "מוסמכות" in studio().say("יש למדריכות תעודה?")
    assert "פתוחים" in studio().say("מה שעות הפתיחה?") and "12" in studio().say("מה מדיניות הביטולים?")


def test_payments_and_extra_charges_are_two_questions(studio, isp):
    """"אפשר בתשלומים?" לא נענית ב"אין תשלום על הציוד"."""
    for make in (studio, isp):
        assert says(make().say("אפשר בתשלומים?"), "topic_unknown")
    assert "דמי" in isp().say("יש עוד תשלומים?")


def test_a_price_of_something_around(studio):
    bistro = Call(SHOPS["bistro"])
    assert "חינם" in bistro.say("כמה עולה החניה?") and "אין משלוחים" in Call(SHOPS["bistro"]).say("כמה עולה משלוח?")
    said = studio().say("כמה עולה משלוח?")
    assert says(said, "topic_unknown") and "₪" not in said


def test_when_the_team_works_is_an_answer(isp):
    said = isp().say("מה שעות הפתיחה?")
    assert "נציגים זמינים" in said and says(said, "me_always")


def test_a_voucher_is_asked_about_and_a_gift_is_bought(studio):
    assert says(studio().say("יש לכם שובר מתנה?"), "topic_unknown")
    assert says(studio().say("אני רוצה לקנות מתנה לאשתי"), "gift_open")


def test_an_invoice_is_not_always_about_a_charge(studio):
    assert says(studio().say("אפשר חשבונית?"), "topic_unknown")
    c = studio()
    assert not says(c.say("לא קיבלתי חשבונית על החודש שעבר"), "topic_unknown") and c.s.client and c.s.did("ticket")


# ---------------------------------------------------------------- משלוח ואיסוף


@pytest.fixture
def shop():
    return lambda *replies, **kw: Call(SHOPS["phones"], *(replies or ["מודל"] * 9), **kw)


@pytest.mark.parametrize("text", ["יש משלוח?", "אתם עושים משלוחים?", "אתם שולחים עד הבית?", "זה מגיע אליי הביתה?"])
def test_a_shop_that_delivers_says_so_with_the_price(shop, text):
    c = shop()
    said = c.say(text)
    assert says(said, "ships_yes") and "30 ₪" in said and not c.llm.calls


def test_collecting_comes_with_the_address(shop):
    said = shop().say("אפשר לאסוף מהחנות?")
    assert says(said, "collect_yes") and "רוטשילד" in said


def test_today_is_never_promised(shop):
    for text in ("אפשר לקבל את זה היום?", "אפשר משלוח מהיר?"):
        said = shop().say(text)
        assert says(said, "not_today") and "יומיים שלושה" in said


def test_a_faraway_city_is_checked_and_not_promised(shop):
    said = shop().say("אתם שולחים לאילת?")
    assert "משלוח לאילת" in said and "30 ₪" not in said


def test_paying_in_a_shop_that_sends_a_link(shop):
    assert "קישור" in shop().say("אפשר לשלם במזומן?") and "אשראי" in shop().say("אתם מקבלים אשראי?")


def test_a_warranty_that_depends_on_the_product(shop):
    said = shop().say("יש אחריות?")
    assert "אייפון 15" in said and "גלקסי 24" in said and "לשנתיים" in said
    c = shop()
    c.say("כמה עולה גלקסי 24?")
    said = c.say("יש אחריות?")
    assert "לשנתיים" in said and "אייפון" not in said


def test_in_the_middle_of_an_order_the_answer_comes_with_the_link(shop):
    c = shop()
    c.talk("אני רוצה להזמין אייפון 15", "איסוף")
    said = c.say("אפשר לבוא עם הכלב?")
    assert says(said, "order_question") and not re.search("נחזור אליך", said) and not c.llm.calls
