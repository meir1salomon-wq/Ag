"""חלק מהמשפט לא נשמע. עונים על מה שכן נשמע, ולא עושים שום דבר שאי אפשר להחזיר."""

import numpy as np

from conftest import says
from sochen.voice.ear import TICK, Ear

FRAME = 512


def test_no_cancel_on_half_a_sentence(studio):
    c = studio()
    c.talk("אני רוצה לבטל את המנוי", "אני לא מגיעה")
    said = c.say("לא, … תבטלי לי")
    assert says(said, "not_heard_part") and not c.s.did("cancel") and not [t for t in c.store.tickets("studio-liba") if t["kind"] == "cancel"]
    c.say("תבטלי לי את המנוי בבקשה")
    assert c.s.did("cancel")


def test_maybe_he_wants_to_stay(studio):
    c = studio()
    assert says(c.say("אני לא רוצה … לבטל את המנוי"), "not_heard_part") and not c.s.leaving


def test_no_opt_out_on_half_a_sentence(studio):
    c = studio(direction="outbound", phone="0501234567")
    said = c.say("אל תתקשרו … אליי יותר")
    assert says(said, "not_heard_part") and not c.store.is_blocked("0501234567")
    assert c.say("אמרתי אל תתקשרו אליי יותר") and c.s.outcome == "opt_out"


def test_a_question_that_was_heard_is_answered(studio):
    assert "60 ₪" in studio().say("… כמה עולה שיעור ניסיון?")


def test_and_then_he_says_it_again(studio):
    c = studio()
    c.say("אני … לבטל את המנוי")
    assert not c.s.did("cancel")
    c.say("אני רוצה לבטל את המנוי")
    assert c.s.mode == "retention"


# ------------------------------------------------------------ איפה חותכים דיבור ארוך

def ear(speech):
    """אוזן ששמעה את הרצף הזה: 1 הוא חלון של דיבור, ו-0 הוא שקט."""
    marks = iter(speech)
    e = Ear(lambda frame: 0.9 if next(marks) else 0.0)
    for i in range(len(speech)):
        e.push(np.full(FRAME, 0.1 if speech[i] else 0.001, np.float32))
    return e


def test_cut_in_the_longest_breath():
    talk, breath, long_breath = [1] * 60, [0] * 4, [0] * 12
    speech = talk + long_breath + talk + breath + talk
    chunk, spoken = ear(speech).take_chunk(len(talk + long_breath + talk + breath + [1] * 20) * TICK)
    first = len(talk) + len(long_breath)
    assert len(talk) < len(chunk) / FRAME <= first and spoken < (len(talk) + 1) * TICK


def test_what_is_left_after_a_cut_is_still_there():
    speech = [1] * 60 + [0] * 10 + [1] * 80
    e = ear(speech)
    whole = len(e.audio())
    chunk, _ = e.take_chunk(100 * TICK)
    assert len(chunk) + len(e.audio()) == whole and e.spoken > 60 * TICK
