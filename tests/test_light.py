"""מצב קל: מחשב בלי כרטיס מסך ובלי מודל שפה. מה שאין לו מודל שיפתור, הקוד צריך לפתור."""

import random

import numpy as np
import pytest

from sochen.brain import sense, signals
from sochen.brain.listen import mender
from sochen.brain.playbook import LINES
from sochen.brain.rehearse import rehearsed
from sochen.hebrew.mend import distance
from sochen.tts import Mouth, Phrase

from conftest import NOW, Call, says


@pytest.fixture
def light(businesses):
    def make(name="studio-liba", **k):
        c = Call(businesses[name], **k)
        c.c.llm = None
        return c
    return make


# ---- תיקון שמיעה

@pytest.mark.parametrize(("heard", "meant"), [
    ("כמה עולה שיעור ניסיום?", "כמה עולה שיעור ניסיון?"), ("אפשר לקבועתור למחר?", "אפשר לקבוע תור למחר?"), ("אני רוצה לבתל את המנוי", "אני רוצה לבטל את המנוי"),
])
def test_a_misheard_word_is_understood(businesses, heard, meant):
    assert mender(businesses["studio-liba"]).choose(heard) == meant


@pytest.mark.parametrize("text", [
    "אני שוקלת להתחיל להתאמן", "הגב שלי פשוט הרוס", "קוראים לי אביגיל בן דרור", "נולדתי ב-1984", "כמה עולה שיעור ניסיון?", "לא, תודה", "יש לכם חניה?",
])
def test_what_was_heard_well_stays(businesses, text):
    assert mender(businesses["studio-liba"]).choose(text) == text


def test_names_and_numbers_are_never_corrected(light):
    c = light()
    c.s.waiting = "name"
    assert c.c.hear("מיכל ניסיום") == "מיכל ניסיום"


def test_the_other_hypothesis_wins_when_it_makes_sense(businesses):
    assert mender(businesses["studio-liba"]).choose("כמה הולך שמור ניסיון", ("כמה עולה שיעור ניסיון",)) == "כמה עולה שיעור ניסיון"


def test_sounds_alike():
    assert distance("קבוע", "כבוע") < 1 < distance("קבוע", "מחיר")


def test_the_log_keeps_what_was_really_heard(light):
    c = light()
    c.say(c.c.hear("כמה עולה שיעור ניסיום?"))
    turn = next(t for t in c.store.rows("select * from turns where role='customer'"))
    assert turn["text"] == "כמה עולה שיעור ניסיון?" and "ניסיום" in str(turn["meta"])


# ---- כשלא ברור מה נאמר

def _two(c):
    """משפט שהמסווג מתלבט בו בין שתיים."""
    c.talk("היי, כמה עולה שיעור ניסיון?", "פעם ראשונה שלי")
    c.s.meant = "אממ וואלה זה", "think", "price"


def test_two_guesses_become_a_question(light):
    for one, two in (("think", "price"), ("price", "consult")):
        for g in ("m", "f", None):
            c = light()
            c.s.gender = g
            said = c.c.director.line("meant_two", one=c.c.director.fill(LINES["meant"][one]), two=c.c.director.fill(LINES["meant"][two]))
            assert said.endswith("?") and "או ש" in said and "$" not in said and "{" not in said


@pytest.mark.parametrize(("answer", "key"), [("המחיר", "price"), ("השני", "price"), ("צריך לחשוב", "think"), ("כן", "think"), ("הראשון", "think")])
def test_the_answer_is_taken_as_what_was_meant(light, answer, key):
    c = light()
    _two(c)
    c.say(answer)
    assert c.s.objections.get(key) and not c.s.meant


def test_a_clear_new_sentence_beats_the_question(light):
    c = light()
    _two(c)
    assert "חני" in c.say("יש לכם חניה שם?") and not c.s.meant


def test_not_understood_twice_does_not_nag(light):
    c = light()
    c.talk("היי, כמה עולה שיעור ניסיון?", "פעם ראשונה שלי")
    said = [c.say(x) for x in ("גלגול שמיניות באוויר בחיי", "פלא פלאים של ממש אחי", "סהר ירח כוכב ים")]
    assert sum(says(x, k) for x in said for k in ("meant_open", "meant_one", "meant_two")) <= 1


def test_the_first_sentence_is_never_questioned(light):
    for text in ("היי, אני מחפשת משהו לגב", "שלום, אני צריכה עזרה דחופה עם משהו"):
        c = light()
        assert not any(says(c.say(text), k) for k in ("meant_open", "meant_one", "meant_two"))


def test_an_unknown_question_is_never_swallowed(light):
    c = light()
    said = c.talk("היי, כמה עולה שיעור ניסיון?", "עם קוצב לב מותר?")
    assert c.s.owed and ("אברר" in said or "אבדוק" in said or "לברר" in said)


def test_with_a_model_nothing_changes():
    sig = signals.detect("אני קצת בין לבין")
    assert sense.read("אני קצת בין לבין", "sales", sig).options and not sense.read("אני קצת בין לבין", "sales", sig).near


# ---- חזרות והקלטה מראש

def test_rehearsal_puts_the_common_things_first(businesses):
    said = rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, calls=25)
    first = [p.text for p in said[:150]]
    assert any("ליבה" in x for x in first[:6]) and any("שישים" in x for x in first)
    assert len(said) == len(set(said)) and not any("דנה" in p.text and "נעים" in p.text for p in said)


def test_rehearsal_stops_when_a_real_call_starts(businesses):
    everything = rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, calls=8)
    assert len(rehearsed(businesses["studio-liba"], lambda *a, **k: [], lambda: NOW, stop=lambda: True, calls=8)) < len(everything)


def test_a_recorded_wording_is_preferred(light):
    c = light()
    d = c.c.director
    want = LINES["goodbye"][-1]
    d.ready = lambda text: text == d.fill(want)
    assert d.line("goodbye") == d.fill(want) and d.line("goodbye") != d.fill(want)      # ואף פעם לא פעמיים ברצף


async def test_the_mouth_knows_what_is_ready(tmp_path):
    class Engine:
        name, rate = "x", 24000

        def voices(self):
            return ["a"]

        def synthesize(self, text, voice, listener, speed):
            return np.array([random.random()] * 2400, np.float32)
    m = Mouth(Engine(), tmp_path)
    await m.prepare([Phrase("שלום לך")], "a")
    assert m.ready("שלום לך", "a") and not m.ready("שלום לך", "a", "f") and not m.ready("להתראות", "a")
