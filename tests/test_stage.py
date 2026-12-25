"""ההדגמה, החשבון, והתשובות לפי משמעות."""

import re

import numpy as np
import pytest
from test_free import DANIEL, say, talk

from sochen.brain.business import load
from sochen.brain.ideas import Ideas
from sochen.brain.meaning import Replies, read, replies
from sochen.brain.phrases import ready_lines
from sochen.brain.stage import CURTAIN, KINDS, stand_in
from sochen.brain.sums import reckon
from sochen.brain.state import State
from sochen.kinds import kinds


class Words:
    """במקום המודל: שני משפטים קרובים כשיש בהם אותן מילים."""
    calls = 0

    def __call__(self, texts):
        self.calls += 1
        out = np.zeros((len(texts), 2048), np.float32)
        for row, t in zip(out, texts, strict=True):
            for w in re.findall("[א-ת]+", t):
                row[sum(ord(c) * 31 ** i for i, c in enumerate(w)) % 2048] += 1
            row /= max(1e-6, np.linalg.norm(row))
        return out


@pytest.fixture(scope="module")
def bank():
    return Replies(read(DANIEL / "replies.txt"), Words())


# ---- הדגמה

async def test_the_demo_is_a_real_agent_of_his_trade():
    c = talk()
    await say(c, "יש לי פיצרייה בחיפה")
    assert "הפיצרייה, מדבר דניאל" in await say(c, "בוא נעשה ניסיון, אני לקוח")
    assert "130" in await say(c, "אפשר להזמין שתי משפחתיות?")
    assert "זיתים" in await say(c, "עם זיתים")
    assert "הרצל 5 חיפה" in await say(c, "סבבה, רחוב הרצל 5 חיפה")
    await say(c, "יוסי")
    await say(c, "0541234567")
    assert not c.state.name and not c.state.phone            # מה שנאמר בכאילו לא נרשם על בעל העסק
    assert await say(c, "הבנתי את הרעיון, אתה לא רע") == CURTAIN and not c.state.acting
    assert "משה" in await say(c, "משה כהן") and c.state.name == "משה כהן" and not c.requests["reply"]


async def test_the_need_in_the_request_is_answered_at_once():
    said = await say(talk(), "אני לקוח שרוצה לשפץ דירה")
    assert "שיפוצי הבית" in said and "איך אפשר לעזור" not in said and said.endswith("?")


async def test_without_a_trade_he_asks_which():
    c = talk()
    assert "איזה עסק" in await say(c, "אפשר לעשות הדגמה?")
    assert "המספרה, מדבר דניאל" in await say(c, "מספרה")


async def test_a_question_about_the_price_of_daniel_ends_the_demo():
    c = talk()
    await say(c, "תדגים לי, יש לי מוסך")
    assert "אין לי מספר" in await say(c, "כמה אתה עולה?") and not c.state.acting


async def test_a_turn_that_was_taken_back_is_taken_back_in_the_demo_too():
    c = talk()
    await say(c, "תדגים לי, יש לי מספרה")
    n = len(c.stage.history)
    await say(c, "אני רוצה תור")
    assert c.rewind() == "אני רוצה תור" and len(c.stage.history) == n and c.state.acting


@pytest.mark.parametrize("text", ["אני לקוח קבוע של בזק", "אני רוצה לבדוק את זה עם אשתי", "אני רוצה לנסות להבין"])
async def test_ordinary_words_do_not_start_a_demo(text):
    c = talk("אוקיי.", "בסדר.")
    await say(c, text)
    assert not c.state.acting


def test_every_trade_has_a_demo():
    b = load(DANIEL)
    names = {t.name for t in Ideas.load(DANIEL / "hints.yaml").trades}
    assert set(KINDS) <= names and set(KINDS.values()) <= set(kinds())
    for name in names:
        assert stand_in(name, b.agent).pitch


# ---- חשבון

def test_the_sum_is_his_numbers_only():
    s = State()
    first = reckon("אף אחד, מפספס איזה שלוש ביום", "מי עונה אצלך היום, כשהידיים תפוסות?", s)
    assert "3 ביום" in first and "66" in first and "6 לקוחות" in first
    assert "1,200 ₪" in reckon("מאתיים שקל", first, s)


@pytest.mark.parametrize(("text", "last"), [("לא יודע", "כמה כאלה נשארים היום בלי מענה?"), ("0541234567", "כמה כאלה נשארים היום בלי מענה?"), ("שמונים שקל", "כמה כאלה נשארים היום בלי מענה?"),
                                            ("אני בן שלושים", "מי עונה אצלך היום?"), ("יש לי שלושה ילדים", "ואתה, מה העסק שלך?")])
def test_other_numbers_are_not_a_sum(text, last):
    assert not reckon(text, last, State())


# ---- מאגר התשובות

async def test_a_written_answer_is_said_at_once_and_only_once(bank):
    c = talk("זה מהמודל.", "וגם זה מהמודל.", replies=bank)
    said = [await say(c, "מה הסיכון שלי פה?") for _ in range(len(bank.find("מה הסיכון שלי פה?")[0].say) + 1)]
    assert len(set(said)) == len(said) and "מודל" in said[-1] and "מודל" not in said[0]


def test_an_answer_to_a_question_needs_the_question(bank):
    said = "אשתי עונה"
    assert bank.find(said, "מי עונה אצלך היום?")[0].after
    assert not bank.find(said, "איזה עסק יש לך?")[0].after


def test_the_bank_is_well_formed_and_recorded_ahead():
    known = {p.text for p in ready_lines(load(DANIEL))}
    found = read(DANIEL / "replies.txt")
    asks = [a for r in found for a in r.asks if not r.after]
    assert len(found) > 90 and len(asks) == len(set(asks)), {a for a in asks if asks.count(a) > 1}
    assert len(known) > 900


def test_the_bank_is_counted_once(tmp_path):
    (tmp_path / "replies.txt").write_text("> שלום לך\nהיי.\n", encoding="utf-8")
    w = Words()
    replies(tmp_path, w)
    assert replies(tmp_path, w) and w.calls == 1
    (tmp_path / "replies.npz").write_bytes(b"broken")
    assert replies(tmp_path, w) and w.calls == 2
    assert replies(tmp_path / "no", w) is None
