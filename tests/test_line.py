"""הקו עצמו, והשנייה הראשונה של שיחה יוצאת: לא שומעים, מקוטע, "תדברי לאט", "אני בנהיגה"."""

import numpy as np
import pytest
from conftest import says

from sochen.audio.pcm import louder
from sochen.brain.skills.line import about_line


@pytest.fixture
def asked(studio):
    """לקוחה ששאלה כמה זה עולה, ושמעה מחיר ושאלה."""
    def start(*said):
        c = studio()
        c.talk("שלום, כמה זה עולה?", *said)
        return c
    return start


# ------------------------------------------------------------ לא שומעים


@pytest.mark.parametrize("text", ["לא שומע אותך", "אני לא שומעת כלום", "לא שומעים", "הקו מקוטע", "את מקוטעת", "אתה נקטע כל הזמן", "יש הפרעות בקו", "השמע נורא חלש",
                                  "נעלמת לי", "הקול שלך נורא חלש", "לא ממש שומעת אותך טוב"])
def test_a_bad_line_gets_the_same_thing_again(asked, text):
    c = asked()
    said = c.say(text)
    assert says(said, "line_sorry") and "60 ₪" in said and said.endswith("מה מביא אותך לפילאטיס?") and "רק שאדע" not in said and not c.llm.calls
    assert c.s.loud > 1 and not c.s.learned


@pytest.mark.parametrize("text", ["לא שמעתי עליכם", "אני לא שומע טוב באוזן ימין, זה בעיה?", "לא שומעים מוזיקה בשיעור?", "כאבי גב", "וזה קבוע או שזה קופץ אחרי שנה", "אני לא שומעת את המדריכה", "הגב שלי חלש"])
def test_not_everything_is_about_the_line(text):
    assert not about_line(text)


def test_the_second_time_we_offer_to_call_back(asked):
    c = asked("לא שומע אותך")
    assert says(c.say("עדיין לא שומעים"), "line_bad") and c.s.waiting == "line"
    c.say("כן")
    assert c.s.waiting == "phone" and c.s.callback == "בהקדם"
    c.talk("0521234567", "כן")
    assert c.c.ended and c.store.tickets("studio-liba")[0]["kind"] == "callback"


def test_the_line_came_back(asked):
    c = asked("הקו מקוטע", "אתה נקטע כל הזמן")
    said = c.say("לא, בסדר, עכשיו שומעים")
    assert says(said, "line_go_on") and said.endswith("מה מביא אותך לפילאטיס?") and not c.s.waiting
    assert "הגב" in c.say("כאבי גב")


def test_still_nothing_means_we_call(asked):
    c = asked("הקו מקוטע", "אתה נקטע כל הזמן")
    c.say("לא שומעים אותך")
    assert c.s.callback and c.s.waiting == "phone"


def test_a_bad_line_is_not_a_name(studio):
    c = studio()
    c.talk("אני רוצה להירשם לניסיון", "מחר בבוקר")
    assert c.s.waiting == "name"
    said = c.say("הקו מקוטע")
    assert not c.s.name and says(said, "line_sorry") and "מצוין, רשמתי" not in said and c.s.waiting == "name"
    c.say("דנה כהן")
    assert c.s.name == "דנה כהן"


def test_without_a_number_nobody_promises_to_call(asked):
    c = asked("הקו מקוטע", "אתה נקטע כל הזמן", "כן")
    said = c.say("אין לי מספר")
    assert says(said, "no_number_callback") and c.c.ended


# ------------------------------------------------------------ לאט יותר, חזק יותר


def test_slower(asked):
    c = asked()
    said = c.say("תדברי קצת יותר לאט בבקשה")
    assert says(said, "slower_ok") and "60 ₪" in said and c.s.pace < 0.9
    c.say("את מדברת מהר")
    assert c.s.pace < 0.8


def test_louder(asked):
    c = asked()
    assert says(c.say("אפשר לדבר יותר חזק?"), "louder_ok") and c.s.loud >= 1.6 and c.s.pace == 1.0


def test_faster_internet_is_not_a_louder_voice(isp):
    c = isp()
    c.say("אני צריך אינטרנט יותר חזק")
    assert c.s.loud == 1.0


def test_gain_does_not_clip():
    x = np.linspace(-1, 1, 1000, dtype=np.float32)
    y = louder(x, 2.0)
    assert np.abs(y).max() < 1 and abs(y[550]) > 1.8 * abs(x[550]) and louder(x, 1.0) is x


# ------------------------------------------------------------ "את שומעת אותי?"


@pytest.mark.parametrize("text", ["את שומעת אותי?", "הלו?", "הלו, את שם?", "שומעים אותי"])
def test_do_you_hear_me(asked, text):
    c = asked()
    said = c.say(text)
    assert says(said, "hear_you") and said.endswith("מה מביא אותך לפילאטיס?") and "₪" not in said


def test_i_hear_you_fine(asked):
    said = asked().say("כן, עכשיו אני שומעת אותך טוב")
    assert says(said, "ack") and said.endswith("מה מביא אותך לפילאטיס?") and "₪" not in said


# ------------------------------------------------------------ לא שמע מול לא הבין


@pytest.mark.parametrize("text", ["מה?", "סליחה, לא שמעתי", "תחזרי על זה שוב", "עוד פעם?", "לא קלטתי"])
def test_say_it_again(asked, text):
    said = asked().say(text)
    assert "60 ₪" in said and says(said, "say_again")


@pytest.mark.parametrize("text", ["לא הבנתי", "מה זאת אומרת?", "לא כל כך הבנתי, תסבירי שוב"])
def test_say_it_in_other_words(studio, text):
    c = studio("בפעם הראשונה משלמים שישים שקלים, ומנוי הוא 420 ₪ לחודש.")
    c.say("שלום, כמה זה עולה?")
    said = c.say(text)
    assert c.llm.calls and "במילים פשוטות אחרות" in str(c.llm.calls[-1]) and not says(said, "say_again")


# ------------------------------------------------------------ "היי, גיא?"


@pytest.fixture
def guy(studio):
    return lambda *a: studio(*a, direction="outbound", phone="0521234567", name="גיא")


@pytest.mark.parametrize("text", ["כן, אבל אני בנהיגה", "כן, זה גיא. רגע, אני ממש באמצע משהו.", "אבל לא עכשיו", "כן, תתקשרו אליי אחר כך", "אני עסוק ממש"])
def test_busy_before_we_said_who_we_are(guy, text):
    c = guy()
    said = c.say(text)
    assert says(said, "busy_who") and "סטודיו ליבה" in said and len(said.split()) <= 18 and c.s.waiting == "callback"
    c.say("מחר בערב")
    assert c.c.ended and c.s.callback == "מחר בערב"


@pytest.mark.parametrize("text, when", [("אני עסוק ממש, תוכל לחזור מחר בערב?", "מחר בערב"), ("כן, אני בישיבה, תחזרי אליי בחמש", "בחמש אחר הצהריים")])
def test_busy_and_already_said_when(guy, text, when):
    c = guy()
    said = c.say(text)
    assert says(said, "sorry_busy") and "סטודיו ליבה" in said and when in said and c.c.ended and c.store.tickets("studio-liba")[0]["kind"] == "callback"


def test_someone_else_says_when(guy):
    c = guy()
    assert says(c.say("לא, הוא בעבודה, תתקשרו בערב"), "not_here_done") and c.c.ended and c.s.callback == "בערב"


def test_not_interested_before_knowing_who(guy):
    c = guy()
    said = c.say("אני לא מעוניין")
    assert says(said, "who_calls") and "השארת אצלנו פרטים" in said and says(said, "outbound_worth")
    c.say("לא תודה")
    assert c.c.ended and c.s.outcome == "not_interested"


def test_cannot_hear_the_first_word(guy):
    said = guy().say("לא שומע אותך")
    assert says(said, "hear_who") and "גיא" in said


def test_time_as_an_answer_to_do_you_have_a_minute(guy):
    c = guy()
    c.say("כן, זה גיא")
    c.say("מחר בערב")
    assert c.c.ended and c.s.callback == "מחר בערב" and not c.s.learned
