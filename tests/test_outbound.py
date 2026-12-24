"""שיחה יוצאת: אומרים למה התקשרנו, ומי שזה כבר לא בשבילו נפרד אחרי שאלה אחת לכל היותר."""

import copy

import pytest

from conftest import Call, says
from sochen.brain.playbook import OBJECTIONS

GONE, SETTLED = (OBJECTIONS[k]["steps"] for k in ("gone", "settled"))


def has(said, step):
    return any(x.split(".")[0].split("<")[0].split("{")[0].strip() in said for x in step["say"])


@pytest.fixture
def out(isp):
    return lambda *replies, **kw: isp(*replies, direction="outbound", phone="0501234567", **kw)


def test_the_reason_for_the_call_is_said_first(out):
    assert "השארת אצלנו פרטים" in out().greeting


@pytest.mark.parametrize("text", ["כן", "כן, מדברת", "יש לי שתי דקות", "אוקיי, אבל בקצרה", "כן, דבר", "בטח, אני מקשיב"])
def test_a_go_ahead_goes_ahead(out, text):
    c = out()
    said = c.say(text)
    assert says(said, "outbound_go") and "כמה אנשים" in said and not c.llm.calls


def test_still_saying_yes_hears_the_question_again(out):
    c = out()
    c.say("כן")
    said = c.say("יש לי שתי דקות")
    assert says(said, "outbound_go") and said.endswith("כמה אנשים אתם בבית?")


def test_without_a_reason_we_say_what_it_is_about(businesses):
    b = copy.deepcopy(businesses["galnet"])
    b.outbound_reason = ""
    c = Call(b, direction="outbound", phone="0501234567")
    assert "ספק אינטרנט לבית" in c.say("כן")
    c = Call(b, direction="outbound", phone="0501234567")
    assert "הגיע אליי מגל-נט" in c.say("מאיפה יש לכם את המספר שלי?")


def test_how_can_i_help_means_he_did_not_get_why_we_called(out):
    c = out()
    said = c.say("כן, זאת אני. במה אוכל לעזור?")
    assert says(said, "outbound_about") and "ספק אינטרנט לבית" in said and not c.llm.calls


@pytest.mark.parametrize("text", ["כבר לא רלוונטי לי", "אני לא צריכה כלום, תודה", "לא מעוניין", "עזוב, זה ירד מהפרק"])
@pytest.mark.parametrize("answer", ["לא", "סתם ירד מהפרק", "לא, הסתדרתי", "כן", "בזק"])
def test_not_relevant_gets_one_question_and_a_goodbye(out, text, answer):
    c = out()
    c.say("כן")
    assert has(c.say(text), GONE[0]) and not c.c.ended
    said = c.say(answer)
    assert c.c.ended and c.s.outcome == "not_interested" and "?" not in said and not c.llm.calls


def test_not_now_is_not_never(out):
    c = out()
    c.say("כן")
    c.say("כבר לא רלוונטי לי")
    c.say("אולי בהמשך, לא עכשיו")
    assert not c.c.ended


def test_already_bought_elsewhere(out):
    c = out()
    c.say("כן")
    assert has(c.say("כבר התקנתי אינטרנט מחברה אחרת"), SETTLED[0])
    assert has(c.say("כן, מרוצה מאוד"), SETTLED[1]) and c.c.ended
    c = out()
    c.say("כן")
    c.say("כבר סגרתי עם חברה אחרת")
    assert says(c.say("האמת שלא כל כך, זה איטי"), "settled_tell") and not c.c.ended      # כאן יש למי לעזור
    c = out()
    c.say("כן")
    c.say("כבר סגרתי עם חברה אחרת, לא צריך כלום")                                     # אמר הכול במשפט אחד. לא שואלים
    assert c.c.ended


def test_not_sure_hears_what_it_is_about_and_decides(out):
    c = out()
    said = c.say("לא בטוחה שאני צריכה את זה")
    assert says(said, "outbound_maybe") and "ספק אינטרנט לבית" in said and says(said, "outbound_worth")
    assert "כמה אנשים" in c.say("כן")
    c = out()
    c.say("אולי, תלוי במה מדובר")
    c.say("לא")
    assert c.c.ended and c.s.outcome == "not_interested"


def test_no_to_a_good_moment_is_a_request_for_another_time(out):
    c = out()
    c.say("לא")
    assert c.s.waiting == "callback" and not c.c.ended


def test_what_do_you_want_to_offer_me_gets_an_offer(out):
    c = out()
    c.say("כן, במה מדובר?")
    assert "99 ₪" in c.say("ומה את רוצה להציע לי?")
