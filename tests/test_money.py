"""הצעת שימור במספרים: המחיר של ההצעה, כמה זה חוסך, וכמה הציעו לו במקום אחר."""

import pytest
from conftest import says

from sochen.brain.skills.money import figures


@pytest.fixture
def offered(isp):
    """לקוח שביקש לעזוב, וכבר שמע את ההצעה של 79 ₪."""
    def start(*said, reason="קיבלתי הצעה זולה יותר"):
        c = isp()
        c.talk("שלום, אני רוצה לבטל", reason, *said)
        return c
    return start


# ------------------------------------------------------------ מה הלקוח אמר


@pytest.mark.parametrize("text, found", [
    ("אני משלם 140 שקל בחודש וזה יקר", {"pays": 140}),
    ("אני משלמת מאה וארבעים שקל בחודש", {"pays": 140}),
    ("אני משלם 140 ואצל המתחרים זה 99", {"pays": 140, "theirs": 99}),
    ("קיבלתי הצעה מבזק ב-69 שקל", {"theirs": 69}),
    ("הציעו לי 600 מגה ב-79", {"theirs": 79}),
    ("אני לקוח כבר 20 שנה ומשלם לכם 150", {"pays": 150}),
    ("יש לי 100 מגה ואני משלם 119", {"pays": 119}),
    ("אני משלם יותר מדי", {}),
    ("119", {}),
])
def test_only_numbers_he_actually_said(text, found):
    assert figures(text) == found


def test_a_bare_number_counts_only_when_we_asked():
    assert figures("119", bare=True) == {"pays": 119} and figures("לא זוכר", bare=True) == {}


# ------------------------------------------------------------ המחיר של ההצעה


@pytest.mark.parametrize("text", ["כמה זה עולה?", "ומה המחיר המלא?", "כמה אני אשלם בסוף?", "לא צריך, אני רוצה לראות את המחיר המלא."])
def test_the_price_of_the_offer_and_not_of_the_price_list(offered, text):
    c = offered(text)
    said = c.c.director.last_reply
    assert "79 ₪" in said and "99 ₪" not in said and not c.s.did("cancel") and not c.llm.calls


def test_another_product_still_has_its_own_price(offered):
    assert "119" in offered().say("וכמה עולה סיב 1000 מגה?")


def test_the_price_of_one_lesson(studio):
    c = studio()
    c.talk("היי אני רוצה לבטל את המנוי", "יקר לי")
    assert "65 ₪ לשיעור" in c.say("כמה זה יוצא לי לשיעור?")


def test_what_happens_after_the_year(offered):
    c = offered("לכמה זמן?")
    said = c.say("ואחרי השנה?")
    assert "מתעדכן לפי המחירון" in said and "שנה שלמה" not in said


# ------------------------------------------------------------ כמה זה חוסך


def test_he_said_what_he_pays_so_we_do_the_math(offered):
    c = offered(reason="אני משלם 140 שקל בחודש וזה יקר")
    said = c.c.director.last_reply
    assert "79 ₪" in said and "61 ₪" in said and "732 ₪" in said and not c.llm.calls


def test_how_much_do_i_save(offered):
    c = offered()
    assert says(c.say("כמה זה חוסך לי?"), "what_you_pay")
    said = c.say("119")
    assert "40 ₪" in said and "480 ₪" in said


def test_he_does_not_remember_what_he_pays(offered):
    said = offered("זה פחות ממה שאני משלם היום?").say("לא זוכר")
    assert "79 ₪" in said and "הביטול" not in said


def test_we_cannot_see_his_bill(offered):
    c = offered()
    assert says(c.say("כמה אני משלם עכשיו?"), "cant_see_bill") and "40 ₪" in c.say("119 שקל")


def test_he_already_pays_less(offered):
    c = offered(reason="אני משלם 75 שקל וזה יקר לי")
    said = c.c.director.last_reply
    assert says(said, "offer_not_better") and "79" not in said and c.store.tickets("galnet")[0]["title"].startswith("לקוח קיים מבקש")
    c.say("לא, פשוט תבטל")
    assert c.s.did("cancel")


# ------------------------------------------------------------ מה הציעו לו במקום אחר


def test_their_price_is_higher(offered):
    assert says(offered(reason="קיבלתי הצעה מבזק ב-89 שקל").c.director.last_reply, "offer_beats")


def test_their_price_is_a_little_lower(offered):
    c = offered()
    said = c.say("האחרים נותנים לי 69")
    assert says(said, "small_gap") and "10 ₪" in said and not c.llm.calls


def test_the_same_price(offered):
    assert says(offered().say("שם זה 79 שקל"), "same_price")


@pytest.mark.parametrize("answer, key", [("לא שאלתי", "probe_not_sure"), ("רק להתחלה", "probe_not_sure"), ("כן, קבוע", "probe_yes_competitor")])
def test_their_price_is_much_lower(offered, answer, key):
    c = offered()
    assert says(c.say("שם זה 39 שקל"), "big_gap")
    said = c.say(answer)
    assert says(said, key) and "המחיר קבוע לשנה" in said and not c.s.did("cancel") and not c.s.did("ticket")


@pytest.mark.parametrize("text", ["אתם יכולים לתת לי את אותו מחיר?", "לא מספיק", "תרדו לי עוד קצת", "אפשר פחות?"])
def test_he_wants_a_better_price(offered, text):
    c = offered()
    assert says(c.say(text), "offer_limit") and not c.s.did("cancel")


def test_a_loyal_client_with_numbers(isp):
    c = isp()
    said = c.say("היי, אני לקוח שלכם כבר שלוש שנים, משלם 129, וחדשים משלמים אצלכם 99")
    assert says(said, "offer_beats") and "50 ₪" in said and "לבטל" not in said
    c.say("בסדר")
    assert c.s.did("ticket")


# ------------------------------------------------------------ "כן" הוא תשובה למה ששאלנו


def test_yes_to_another_question_does_not_activate_anything(offered):
    c = offered("אה וואלה")
    c.c.director.last_reply = "ואם שמים את המחיר בצד, היה לך טוב פה?"
    c.s.cancel_reason, c.s.tries["probe"] = "price", 1
    said = c.say("כן")
    assert says(said, "probe_yes_price") and says(said, "retention_activate") and not c.s.actions
    c.say("כן")
    assert c.s.did("ticket") and c.s.outcome == "retained"


def test_nice_is_not_yet_yes(offered):
    c = offered("אה וואלה")
    assert says(c.c.director.last_reply, "retention_activate") and not c.s.actions


@pytest.mark.parametrize("text", ["לא ענו לי בטלפון", "לא מספיק טוב אצלכם"])
def test_a_sentence_that_starts_with_no_is_not_a_cancellation(isp, text):
    c = isp()
    c.talk("שלום, אני רוצה לבטל", "לא מרוצה מהשירות", "לא")
    said = c.say(text)
    assert not c.s.did("cancel") or says(said, "cancel_sure")


def test_a_plain_no_is(isp):
    c = isp()
    c.talk("שלום, אני רוצה לבטל", "לא מרוצה מהשירות", "לא", "לא, תודה")
    assert c.s.did("cancel")
