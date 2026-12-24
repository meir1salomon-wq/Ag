"""מה הלקוח סיפר על עצמו: תגובה כתובה לסיפורים מוכרים, ומה קורה כשהסיפור לא מוכר."""

import pytest
from conftest import says

from sochen.brain import stories
from sochen.brain.playbook import STORIES
from sochen.hebrew.register import robotic

# ניסוחים שלא מופיעים במאגר
NEW = [("אחותי סיפרה לי עליכם דברים טובים", "friend"), ("ראיתי אתכם באינסטגרם אתמול בערב", "ad"), ("אני גמורה לגמרי מהעבודה והילדים", "worn"),
       ("זאת מתנה ליום הולדת של אמא שלי", "gift"), ("אף פעם לא ניסיתי דבר כזה", "first"), ("הפסקתי להתאמן אחרי הקורונה", "stopped"),
       ("המקום הקודם פשוט לא עונה לטלפון", "bad_now"), ("יושב מול המסך משמונה עד שש", "desk")]


@pytest.mark.parametrize("text,key", NEW)
def test_a_story_is_recognized_in_other_words(text, key):
    assert stories.theme(text) == key and text not in STORIES[key]["heard"]


@pytest.mark.parametrize("text", ["אני מטפסת על קירות", "יש לי דג זהב בסלון", "נשבר לי המסך של הטלפון", "אני שר באמבטיה"])
def test_a_remark_that_has_nothing_to_do_with_anything_gets_no_ready_reaction(text):
    assert stories.theme(text) == ""


def test_every_written_reaction_sounds_like_a_person():
    for key, st in STORIES.items():
        assert st.get("say") or st.get("ask") or key == "aside", key
        for line in st.get("say", []):
            assert not robotic(line) and len(line.split()) <= 10 and "?" not in line, line
        for line in st.get("ask", []):
            assert line.endswith("?") and line.count("?") == 1 and not robotic(line), line
        assert "say" not in st or len(st["say"]) >= 2, key           # לא אותה מילה לכל לקוח


def test_a_known_story_is_answered_at_once(studio):
    c = studio()
    c.say("היי, מה אתם מציעים?")
    said = c.say("חברה שלי מהעבודה המליצה לי עליכם")
    assert any(x in said for x in STORIES["friend"]["say"]) and any(said.endswith(x) for x in STORIES["friend"]["ask"]) and not c.llm.calls


def test_the_same_reaction_is_not_given_twice(studio):
    c = studio()
    c.say("היי, מה אתם מציעים?")
    first, second = c.say("אני מותשת מהעבודה ומהילדים"), c.say("אין לי כוח לכלום בסוף היום")
    assert any(x in first for x in STORIES["worn"]["say"]) and not any(x in second for x in STORIES["worn"]["say"])


def test_only_one_question_about_the_story_itself(studio):
    c = studio()
    c.say("היי, מה אתם מציעים?")
    c.say("חברה שלי המליצה לי עליכם")
    said = c.say("אני בדרך כלל יושבת מול המחשב כל היום")
    assert not any(q in said for st in STORIES.values() for q in st.get("ask", []))


def test_an_unknown_story_goes_to_the_model_with_close_examples(studio):
    c = studio("קירות, איזה אומץ. ואיך הידיים אחרי זה?")
    c.say("אני מטפסת על קירות, זה התחביב הכי גדול שלי")
    assert len(c.llm.calls) == 1 and c.note.count("תשובה:") >= 2


def test_a_question_is_never_answered_with_a_reaction(studio):
    c = studio("כן, אפשר להגיע לבד.")
    c.say("היי, מה אתם מציעים?")
    said = c.say("חברה שלי המליצה, אפשר לבוא לבד בלי בן זוג?")
    assert not any(x in said for x in STORIES["friend"]["say"])


# ---- "ספרי לי עוד": כל פעם משהו שעוד לא נאמר

def test_tell_me_more_never_repeats(studio):
    c = studio()
    c.say("היי, מה אתם מציעים?")
    heard = [c.say("ספרי לי עוד") for _ in range(3)]
    facts = [max(x.split(". "), key=len) for x in heard]
    assert len(set(facts)) == 3 and not c.llm.calls


def test_details_told_once_are_not_repeated_in_the_recommendation(studio):
    c = studio()
    asked = c.say("מה זה כולל בעצם שיעור ניסיון?")
    assert "היכרות אישית" in asked
    c.say("הגב שלי תפוס מהישיבה")
    said = c.say("בעיקר בבוקר")
    assert "היכרות אישית" not in said


# ---- מי שרוצה להתחיל, אצל עסק שחוזר אליו בטלפון

def test_someone_ready_gets_one_question_and_a_recommendation(isp):
    c = isp()
    first = c.say("היי, אני רוצה להתחיל אצלכם")
    assert says(first, "close_which") and first.count("?") == 1
    then = c.say("ארבעה, אני ואשתי ושני ילדים")
    assert "₪" in then and not c.s.outcome
    assert says(c.say("כן, נשמע טוב"), "close_lead") and c.s.waiting == "name" and c.s.outcome == "lead"


def test_what_now_and_when_are_answered(isp):
    c = isp()
    c.talk("היי, אני רוצה להתחיל אצלכם", "ארבעה", "כן, נשמע טוב", "דנה לוי", "0521234567")
    assert says(c.say("כן, נכון. מה עכשיו?"), "done_lead") and not c.llm.calls
    said = c.say("אז מתי זה יקרה?")
    assert says(said, "when_by_phone") and says(said, "when_call") and c.s.waiting == "callback"
    assert "מחר בבוקר" in c.say("מחר בבוקר")


# ---- שימור: סיבה חדשה שיש לה הצעה, וגבול ברור כשאין יותר

def test_a_second_reason_with_an_offer_is_used(studio):
    c = studio()
    c.say("אני רוצה לבטל את המנוי")
    c.say("קיבלתי הצעה ממקום אחר")
    assert "650 ₪" in c.say("זה גם יקר לי, האמת")


def test_when_there_is_nothing_more_to_offer_it_is_said_plainly(studio):
    c = studio()
    c.say("אני רוצה לבטל את המנוי, זה יקר לי")
    said = c.say("אין לכם משהו יותר זול?")
    assert says(said, "retention_no_more") and "60 ₪" not in said


# ---- שיחת חולין בתחילת השיחה: מגיבים במילה, ואז שואלים במה לעזור

@pytest.mark.parametrize("text,key", [("אהלן, מה שלומך? איזה חום היום, אה?", "hot"), ("סליחה על הרעש, הילדים פה משתוללים", "noise"), ("אני תקוע בפקק כבר שעה", "traffic")])
def test_small_talk_gets_a_word_and_then_the_question(isp, text, key):
    c = isp()
    said = c.say(text)
    assert any(x in said for x in STORIES[key]["say"]) and says(said, "how_help") and not c.llm.calls


def test_a_couple_is_not_a_full_house(isp):
    c = isp()
    c.say("היי, רציתי לשמוע פרטים על מה שאתם מציעים")
    assert not any(x in c.say("אנחנו שני אנשים בבית, אני ובעלי.") for x in STORIES["family"]["say"])


def test_needing_what_the_business_sells_is_interest(isp):
    c = isp()
    said = c.say("אני צריכה אינטרנט, אבל אני לא מבינה בזה כלום")
    assert c.s.mode == "sales" and any(x in said for x in STORIES["not_technical"]["say"]) and said.endswith("?")
    c = isp("בטח. מה קורה שם?")
    c.say("אני צריכה עזרה עם האינטרנט")
    assert c.s.mode != "sales"


def test_the_difference_between_two_products(isp):
    c = isp()
    c.say("כמה זה עולה?")
    said = c.say("אז מה ההבדל ביניהם?")
    assert "זוג או משפחה קטנה" in said and "הרבה מכשירים" in said and not c.llm.calls


def test_a_courtesy_is_not_answered_twice(isp):
    c = isp("בסדר גמור, תודה ששאלת.")
    said = c.say("מה שלומך? אני מנצחת על מקהלה, ואנחנו שרים היום בנמל")
    assert said.count("תודה ששאלת") == 1


def test_silence_before_anything_was_said_is_not_anything_else(isp):
    c = isp("אני כאן.")
    c.say("אהלן")
    c.plan.open = True
    assert says(c.c.silence().text, "how_help")
