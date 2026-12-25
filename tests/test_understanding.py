"""להבין מה הלקוח עשה, גם במילים שאף כלל לא צפה: מאגר המשפטים, ואז המודל שבוחר בין האפשרויות הקרובות."""

import time
from collections import Counter

import pytest
from conftest import says

from sochen.brain import sense
from sochen.brain.llm import LLMError
from sochen.brain.said import said
from sochen.brain.signals import detect


def reads(text: str, mode: str = "sales") -> sense.Reading:
    return sense.read(text, mode, detect(text))


# ---- המאגר

def test_the_phrasebook_and_the_moves_match():
    book = said()
    assert set(book.keys) == set(sense.MOVES)
    assert all(len(v) >= 15 for v in book.lines.values())
    twice = [x for x, n in Counter(x for v in book.lines.values() for x in v).items() if n > 1]
    assert not twice                                  # משפט אחד בשתי קבוצות רק מבלבל


def test_every_move_can_be_picked_in_some_conversation():
    reachable = set(f"{sense._ALWAYS} {' '.join(sense._BY_MODE.values())}".split())
    assert reachable == set(sense.MOVES)
    assert len({m.word for m in sense.MOVES.values()}) == len(sense.MOVES)


@pytest.mark.parametrize("text,key", [      # משפטים חדשים, שלא נמצאים במאגר
    ("טוב יאללה תרשמי אותי וזהו", "go"), ("אני צריכה לדבר על זה עם הבעל שלי קודם", "consult"), ("זה המון כסף בשבילי", "price"),
    ("קראתי עליכם ביקורות ממש גרועות", "reviews"), ("אני צריך לישון על זה לילה", "think"), ("ניסיתי כבר דבר כזה וזה לא עזר לי", "tried"),
    ("אין לי דקה לעצמי עם הילדים והעבודה", "busy"), ("כבר יש לי מישהו שעושה לי את זה", "competitor")])
def test_new_sentences_are_understood(text, key):
    assert all(text not in v for v in said().lines.values())
    r = reads(text)
    assert (r.sure or r.options[0]).key == key


def test_reading_is_instant():
    said()
    start = time.perf_counter()
    for _ in range(20):
        reads("אני אריץ את זה עם השותף שלי ונראה")
    assert (time.perf_counter() - start) / 20 < 0.02


# ---- מתי פועלים לבד, ומתי שואלים את המודל

def test_when_not_sure_there_is_always_a_way_out():
    r = reads("הכלב שלי אכל את הספה אתמול, אז מה דעתכם")
    assert not r.sure and [m.key for m in r.options][-1] == "story" and 3 <= len(r.options) <= 6


def test_thanks_alone_is_not_a_goodbye():
    assert reads("תודה").sure is None


@pytest.mark.parametrize("text", ["אני לא בטוחה שהבנתי את זה עד הסוף", "כל היום מתקשרים אליי ממקומות כאלה"])
def test_removing_from_the_list_is_never_a_guess(text):
    r = reads(text)
    assert r.sure is None or r.sure.key != "opt_out"
    assert r.hunch is None or r.hunch.key not in sense._SURER


@pytest.mark.parametrize("head,key,rest", [
    ("[לא עזר] אוי.", "not_fixed", "אוי."), ("[אין כסף]\nברור.", "no_money", "ברור."), (" [ לא פנוי ]: אין בעיה.", "busy_now", "אין בעיה."),
    ("[קדימה] מעולה.", "go", "מעולה."), ("[בלה] שלום.", None, "שלום."), ("שלום.", None, "שלום.")])
def test_the_word_in_brackets(head, key, rest):
    move, left = sense.split(head)
    assert ((move.key if move else None), left) == (key, rest)


def test_waiting_for_the_bracket_to_close():
    assert sense.pending("") and sense.pending("[לא") and sense.pending(" [ לא עז")
    assert not sense.pending("[לא עזר]") and not sense.pending("שלום") and not sense.pending("[" + "א" * 40)


# ---- בתוך שיחה

def test_a_clear_sentence_does_not_wait_for_the_model(studio):
    c = studio()
    c.say("כמה זה עולה?")
    assert says(c.say("טוב יאללה תרשמי אותי וזהו"), "slot_two") and not c.llm.calls


def test_the_model_picks_between_the_close_options_and_the_plan_changes(studio):
    c = studio("[להתייעץ] ברור, לכי על זה.")
    c.say("כמה זה עולה?")
    c.say("מה זה כולל?")
    calls = len(c.llm.calls)
    said_ = c.say("בבית יש עוד מישהו שצריך להסכים")
    assert "consult" in c.s.objections and len(c.llm.calls) == calls + 1 and "[" not in said_
    asked = c.llm.calls[-1][-1]["content"]
    assert "[להתייעץ]" in asked and "[סיפור]" in asked


def test_a_word_that_adds_nothing_keeps_the_answer(studio):
    c = studio("[סיפור] איזה בלגן, ועוד על הספה.")
    assert "איזה בלגן" in c.say("הכלב שלי אכל לנו את הספה אתמול") and len(c.llm.calls) == 1


def test_when_the_model_is_down_the_best_guess_is_used(studio):
    c = studio()
    c.say("בואי נקבע שיעור")
    text = "אנחנו מחליטים על כאלה דברים יחד בבית"

    async def broken(*a, **k):
        raise LLMError("נפל")
        yield ""
    c.llm.stream = broken
    hunch = reads(text).hunch
    reply = c.say(text)
    assert reply and (hunch is None or c.c.director.heard.hunch == hunch)


@pytest.mark.parametrize("text", ["עד מתי אתם פתוחים בשישי?", "יש לכם חניה?"])
def test_a_ready_answer_wins(studio, text):
    c = studio()
    c.say(text)
    assert not c.llm.calls and c.c.director.heard == sense.Reading()


def test_a_question_with_an_hour_in_it_is_not_a_booking(studio):
    c = studio("ריקוד לילדים אין אצלנו.")
    assert "אין אצלנו" in c.say("תגידי, יש אצלכם גם ריקוד לילדים בשעות אחר הצהריים?") and not c.s.slots
    assert says(studio().say("יש משהו פנוי מחר?"), "slot_heard")


def test_classifier_cache_preserves_scores(tmp_path, monkeypatch):
    from sochen.brain.said import Said

    path = tmp_path / "cache" / "said.bin"
    groups = {"price": "מה המחיר\nכמה עולה", "buy": "בוא נסגור\nרוצה לקנות"}
    expected = Said(groups, path).rank("כמה עולה")
    assert path.is_file()
    with monkeypatch.context() as patch:
        patch.setattr(Said, "_train", lambda self: pytest.fail("unexpected training"))
        assert Said(groups, path).rank("כמה עולה") == expected
    original = path.read_bytes()
    path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    assert Said(groups, path).rank("כמה עולה") == expected
    assert path.read_bytes() == original
    groups["price"] += "\nמה העלות"
    assert Said(groups, path).rank("מה העלות") == Said(groups).rank("מה העלות")
    assert path.read_bytes() != original


def test_classifier_cache_is_optional(tmp_path):
    from sochen.brain.said import Said

    groups = {"a": "כמה", "b": "מתי"}
    assert Said(groups, tmp_path).rank("מתי") == Said(groups).rank("מתי")


def test_sparse_scores_match_dense_reference():
    """השוואה עצמאית לחישוב המלא הקודם, כולל שורה ריקה וחזרה על מילה."""
    import zlib

    import numpy as np

    from sochen.brain.said import Said, _features, _SIZE

    groups = {"price": "כמה עולה\nמחיר מחיר\n123", "buy": "בוא נסגור\nרוצה לקנות"}
    model = Said(groups)

    def dense(text):
        v = np.zeros(_SIZE, np.float32)
        for f in _features(text):
            h = zlib.crc32(f.encode())
            v[h % _SIZE] += 1 if h >> 16 & 1 else -1
        return np.sign(v) * np.sqrt(np.abs(v))

    m = np.array([dense(t) for lines in groups.values() for t in lines.splitlines()])
    rare = (np.log((1 + len(m)) / (1 + (m != 0).sum(0))) + 1).astype(np.float32)
    m *= rare
    m /= np.maximum(1e-9, np.linalg.norm(m, axis=1, keepdims=True))
    which = np.array([0, 0, 0, 1, 1])
    sizes = np.bincount(which)
    target = np.eye(2)[which] - 0.5
    weights = m.T @ np.linalg.solve(m @ m.T + np.diag(np.sqrt(sizes[which] / sizes.mean())), target)
    for text in ("אפשר לדעת כמה עולה", "אני רוצה לקנות", "מחיר מחיר מחיר", "123"):
        x = dense(text) * rare
        expected = x @ weights / max(np.linalg.norm(x), 1e-9)
        actual = dict(model.rank(text))
        np.testing.assert_allclose([actual[k] for k in groups], expected, atol=1e-6)
