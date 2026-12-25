"""מה יש אצל העסק ומה אין: "אתם עושים גם X?". מודל קטן אומר "בטח" גם כשאין לו מושג, ולכן הקוד עונה."""

import pytest
from conftest import ROOT, Call, load_all, says

from sochen.brain.business import load

GARAGE = load(ROOT / "tests/businesses/garage")
PHONES = load(ROOT / "tests/businesses/phones")
BISTRO = load(ROOT / "tests/businesses/bistro")


def ask(business, *said):
    c = Call(business)
    replies = [c.say(x) for x in said]
    assert not c.llm.calls, replies
    return c, replies[-1]


@pytest.mark.parametrize("business,text,what", [
    (PHONES, "אתם מוכרים גם טאבלטים?", "טאבלטים"), (PHONES, "יש לכם אופניים חשמליים?", "אופניים חשמליים"), (PHONES, "יש לכם במקרה שעונים חכמים?", "שעונים חכמים"),
    (BISTRO, "אתם עושים קייטרינג?", "קייטרינג"), (BISTRO, "יש לכם יין?", "יין")])
def test_what_is_not_written_is_not_promised(business, text, what):
    c, said = ask(business, text)
    assert says(said, "not_on_the_list") and what in said
    assert "אייפון" not in said                                                       # "אופניים" הם לא "אייפון"
    assert [g["question"] for g in c.store.gaps(business.id)] == [text]              # בעל העסק רואה מה שאלו


def test_the_nearest_thing_is_offered(studio):
    c = studio()
    said = c.say("אתם עושים שיעורים פרטיים?")
    assert says(said, "not_on_the_list") and says(said, "known_near") and "שיעור ניסיון" in said and not c.llm.calls


def test_what_is_written_is_a_yes():
    _, said = ask(BISTRO, "יש לכם מנות טבעוניות?")
    assert said.startswith("כן, ") and "טבעונית" in said


def test_a_follow_up_is_about_the_same_thing():
    """"אתם עושים טסט?" "כן." "כמה זמן זה לוקח?": לא עונים כמה זמן לוקח טיפול, ולא שואלים "מה צריך לעשות באוטו?"."""
    c, said = ask(GARAGE, "היי, אתם עושים טסט?", "כמה זמן זה לוקח?")
    assert "טיפול" not in said and says(said, "topic_unknown")
    said = c.say("אפשר מחר?")
    assert c.s.waiting == "slot" and not says(said, "which_service")
    c.talk("בשבע וחצי", "דנה לוי", "0521234567", "כן")
    assert c.s.booked and "טסט" in c.store.bookings(GARAGE.id)[0]["note"]


def test_the_price_of_what_he_asked_about():
    _, said = ask(GARAGE, "אתם עושים טסט?", "וכמה זה עולה?")
    assert "180" in said and "490" not in said
    c, said = ask(PHONES, "אתם מוכרים טאבלטים?", "וכמה זה עולה?")
    assert says(said, "that_too") and "₪" not in said and len(c.store.gaps(PHONES.id)) == 2


def test_a_verb_of_one_service_and_a_name_of_another():
    b = load(ROOT / "tests/businesses/garage")
    said = Call(b).say("אתם מתקנים מחשבים?")
    assert says(said, "not_sure_we_do") and "₪" not in said


@pytest.mark.parametrize("text", ["אפשר להזמין שולחן להערב?", "היי, אפשר להזמין פיצה?", "אפשר לקבוע תור לרופא שיניים?"])
def test_a_request_for_another_kind_of_place(text):
    c, said = ask(GARAGE, text)
    assert says(said, "looking_for_us") and "מוסך" in said
    assert says(c.say("אה, לא"), "your_mistake") and c.c.ended


def test_a_restaurant_does_take_tables():
    _, said = ask(BISTRO, "אפשר להזמין שולחן להערב?")
    assert not says(said, "looking_for_us")


@pytest.mark.parametrize("text", ["לא, אני רק שואלת", "סתם מתעניינת", "לא לא, רק בודקת"])
def test_just_asking(studio, text):
    c = studio()
    c.say("מה קורה אם אני מבטלת באמצע החודש?")
    said = c.say(text)
    assert says(said, "only_asking") or "בשביל זה אני כאן" in said, said
    assert "לא ברור" not in said and not c.llm.calls


def test_he_will_call_by_himself(studio):
    c = studio()
    c.talk("כמה עולה פעמיים בשבוע?", "וואי זה יקר", "אני אחשוב על זה")
    said = c.say("לא צריך, אני אתקשר")
    assert says(said, "will_return") and "תדברו" not in said and c.c.ended and not c.llm.calls


def test_every_business_knows_its_own_things():
    """עסק אף פעם לא אומר "לא רואה אצלי" על משהו מהמחירון שלו."""
    for b in [*load_all(ROOT / "businesses").values(), GARAGE, PHONES, BISTRO]:
        for p in b.products:
            said = Call(b).say(f"יש לכם {p.name}?")
            assert not says(said, "not_on_the_list"), (b.id, p.name, said)
