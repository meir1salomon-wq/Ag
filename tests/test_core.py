"""ליבת הידע של דניאל: השאלות שכל בעל עסק שואל, בכל ניסוח, לפני כל הכללים."""

import re
from pathlib import Path

import numpy as np
import pytest
from test_free import DANIEL, say, talk

from sochen.brain.meaning import Meaning, Replies, read
from sochen.brain.sums import reckon
from sochen.brain.state import State

REAL_MODEL = next((p for p in (Path("/opt/models/emb/lean"),) if (p / "tokenizer.json").exists()), None)
CORE = read(DANIEL / "core.txt")


class Bag:
    """משמעות מדומה: שק של מילים. מספיק כשהמשפט כתוב בדיוק כך בקובץ."""

    def __init__(self):
        self.book: dict[str, int] = {}

    def __call__(self, texts):
        out = np.zeros((len(texts), 4000), np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[א-ת]+", t):
                out[i, self.book.setdefault(w, len(self.book) % 4000)] += 1
            out[i] /= np.linalg.norm(out[i]) or 1
        return out


@pytest.fixture(scope="module")
def bag():
    return Replies(read(DANIEL / "replies.txt"), Bag(), None, CORE)


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    if not REAL_MODEL:
        pytest.skip("אין כאן את מודל המשמעות")
    saved = DANIEL / "replies.npz"
    return Replies(read(DANIEL / "replies.txt"), Meaning(REAL_MODEL, 2), saved if saved.exists() else tmp_path_factory.mktemp("b") / "b.npz", CORE)


def test_the_core_is_well_formed():
    asks = [a for r in CORE for a in r.asks]
    assert len(CORE) > 55 and len(asks) == len(set(asks)), {a for a in asks if asks.count(a) > 1}
    assert {r.do for r in CORE} <= {"", "ready", "demo", "chat", "owner"}
    for r in CORE:
        assert len(r.asks) >= 4 and (r.say or r.do in ("ready", "demo")), r.asks[0]
        assert not re.search(r"\d", " ".join(r.say)), r.say


def test_many_questions_do_not_break_the_memory_of_vectors(bag):
    for i in range(230):
        bag.vectors([f"שאלה {i} אחת", f"שאלה {i} שתיים", f"שאלה {i} שלוש"])
    assert len(bag._seen) < 210


@pytest.mark.parametrize("text, answer", [
    ("מי עומד מאחוריך בעצם, איזו חברה זאת?", "צוות קטן"),
    ("ואם המחשב שלי נופל באמצע היום, מי עונה?", "כבוי"),
    ("יש לך יומן משלך או שאתה סתם רושם?", "יומן"),
    ("כמה תעלה לי כל החגיגה הזאת?", "מחיר"),
    ("אצלי מתקשרים גם ברוסית, אתה מסתדר?", "עברית"),
    ("הלקוחות שלי מבוגרים, הם ינתקו לרובוט", "ינתקו"),
    ("לא הבנתי מה אמרת. אמרתי לך שהמבוגרים ינתקו לרובוט", "ינתקו"),
    ("בחנות פיצוחים מי מתקשר? באים, קונים והולכים", "")])
async def test_the_same_question_in_other_words(real, text, answer):
    c = talk(replies=real)
    told = await say(c, text)
    assert answer in told and not c.requests["reply"], told


async def test_asked_twice_the_second_answer_is_short(real):
    c = talk(replies=real)
    first, second = await say(c, "מי זאת החברה שלכם?"), await say(c, "כן אבל מי זאת החברה שלכם?")
    assert first != second and len(second) <= len(first)


async def test_are_you_human_is_never_a_compliment(real):
    assert "תוכנה" in await say(talk(replies=real), "אתה בן אדם?")
    c = talk(replies=real)
    assert "תוכנה" in await say(c, "שאלה ראשונה. אתה בן אדם?")


async def test_what_he_tells_his_customers_is_learned(real):
    c = talk(replies=real)
    c.history.append({"role": "assistant", "content": "מה אתה אומר בדרך כלל?"})
    told = await say(c, "הייתי אומר לו לנקות פילטר ולבדוק את צינור הניקוז, אם לא עוזר אני מגיע")
    assert "למדתי" in told or "ככה" in told
    assert "סיפור" not in told


async def test_a_threat_to_hang_up_is_still_a_question(real):
    c = talk(replies=real)
    assert "צוות" in await say(c, "תגיד לי מי החברה או שאני מנתקת") and not c.last_plan.end


async def test_goodbye_when_we_forgot_to_take_the_number(real):
    c = talk(replies=real)
    assert "שם" in await say(c, "אז אתה לא לוקח ממני מספר? ביי") and not c.last_plan.end


async def test_owner_leaves_the_show_with_a_question_about_the_product(real):
    c = talk(replies=real)
    await say(c, "יש לי מספרה")
    await say(c, "תעשה לי הדגמה")
    assert c.state.acting
    await say(c, "אה לא, יצאתי מהמשחק, שואל אותך. אתה שולח וואטסאפ?")
    assert not c.state.acting


async def test_the_owner_fixes_a_price_in_the_show(real):
    c = talk(replies=real)
    await say(c, "יש לי מספרה לכלבים")
    told = await say(c, "אני לקוח. שלום, כמה עולה תספורת לכלב קטן?")
    price = next(p for p in c.stage.b.products if p.price and f"{p.price:,g}" in told)
    told = await say(c, "למה כזה מחיר? אמרתי מאתיים חמישים")
    assert "250" in told and price.price == 250


async def test_the_number_he_gave_in_the_show_is_heard(real):
    c = talk(replies=real)
    await say(c, "יש לי פנסיון לכלבים")
    await say(c, "אני לקוח. שלום, יש לכם מקום לכלב?")
    await say(c, "יוסי")
    told = await say(c, "אפס חמש ארבע, שבע שבע שלוש, ארבע ארבע אחת שתיים. תגיד יש חצר?")
    assert "חסר" not in told and "מה הטלפון" not in told


@pytest.mark.parametrize("text", ["אני בן שישים ושמונה", "יש לי שלושה נכדים", "במשפט של עשר מילים"])
def test_not_every_number_is_a_count_of_calls(text):
    s = State()
    assert not reckon(text, "כמה שיחות נשארות אצלך בלי מענה ביום, בערך?", s)
