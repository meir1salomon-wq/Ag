"""מאה שיחות שלמות אצל עסקים מכל הסוגים: כל תשובה אומרת את מה שצריך, מיד, ובלי להמתין למודל השפה."""

import pytest
from calls_kit import CALLS, MODEL, read, replay

ALL = [(p.stem, i, name, turns) for p in sorted(CALLS.glob("*.txt")) for i, (name, turns) in enumerate(read(p), 1)]


@pytest.mark.parametrize("name,turns", [pytest.param(name, turns, id=f"{stem}-{i}") for stem, i, name, turns in ALL])
def test_the_call_still_says_the_right_things(name, turns):
    now = replay(name, [t for t, _ in turns if t])
    changed = [f"ל: {text}\nס: {reply}\n   היה:    {was}\n   עכשיו: {got}" for (text, was), (_, got, reply) in zip([*turns, ("", "")], now, strict=False) if was != got]
    assert not changed, "\n".join(changed)


def test_nothing_waits_for_the_model():
    """מה שנשאר למודל הוא סיפור שלא שמענו כמוהו. שאלות על העסק, מחירים ומועדים נענים מיד."""
    turns = [was for *_, turns in ALL for text, was in turns if text]
    assert len(turns) > 200 and sum(MODEL in x for x in turns) <= 0.03 * len(turns)
