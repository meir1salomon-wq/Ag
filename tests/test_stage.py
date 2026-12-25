"""ההדגמה, החשבון, והתשובות לפי משמעות."""

import json
import re

import numpy as np
import pytest
from test_free import DANIEL, say, talk

from sochen.brain.business import load
from sochen.brain.ideas import Ideas
from sochen.brain.meaning import Meaning, Replies, read, replies
from sochen.brain.phrases import ready_lines
from sochen.brain.stage import CURTAIN, KINDS, stand_in
from sochen.brain.sums import reckon
from sochen.brain.state import State
from sochen.config import Config
from sochen.kinds import kinds
from sochen.setup import MEANING, MEANING_FOLDER, Setup, Step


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


@pytest.mark.parametrize(("text", "last"), [("לא יודע", "כמה כאלה נשארים היום בלי מענה?"), ("0541234567", "כמה כאלה נשארים היום בלי מענה?"), ("שמונים שקל", "ואתה, מה העסק שלך?"),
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


async def test_setup_keeps_only_the_hebrew(tmp_path, monkeypatch):
    """ההתקנה מקבלת את הקבצים כמו שהם ברשת, ומשאירה מודל קטן שבאמת נטען ועונה."""
    from onnx import TensorProto, helper, numpy_helper, save
    words = ["<s>", "<pad>", "</s>", "<unk>", "▁שלום", "▁привет", "▁לך", "<mask>"]
    table = np.arange(16, dtype=np.float32).reshape(8, 2) + 1

    async def download(src, folder, *_):
        assert src is MEANING
        (folder / "onnx").mkdir(parents=True)
        book = {"version": "1.0", "added_tokens": [{"id": i, "content": w, "single_word": False, "lstrip": False, "rstrip": False, "normalized": False, "special": True}
                                                    for i, w in enumerate(words) if w[0] == "<"],
                "pre_tokenizer": {"type": "Metaspace", "replacement": "▁", "prepend_scheme": "always", "split": True}, "model": {"type": "Unigram", "unk_id": 3, "vocab": [[w, -1.0] for w in words]}}
        (folder / "tokenizer.json").write_text(json.dumps(book), encoding="utf-8")
        ints = [helper.make_tensor_value_info(n, TensorProto.INT64, ["b", "n"]) for n in ("input_ids", "attention_mask")]
        nodes = [helper.make_node("Gather", ["table", "input_ids"], ["found"]), helper.make_node("Cast", ["attention_mask"], ["mask"], to=TensorProto.FLOAT),
                 helper.make_node("Unsqueeze", ["mask", "last"], ["wide"]), helper.make_node("Mul", ["found", "wide"], ["out"])]
        graph = helper.make_graph(nodes, "g", ints, [helper.make_tensor_value_info("out", TensorProto.FLOAT, ["b", "n", 2])],
                                  [numpy_helper.from_array(table, "table"), numpy_helper.from_array(np.array([2], np.int64), "last")])
        save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9), str(folder / MEANING.proof))
    monkeypatch.setattr("sochen.setup.download", download)
    cfg = Config(home=tmp_path)
    await Setup(cfg, lambda: None)._meaning(Step("brain", ""))
    folder = cfg.path(MEANING_FOLDER)
    assert (folder / "model.onnx").exists() and not (folder / "raw").exists()
    assert "привет" not in (folder / "tokenizer.json").read_text(encoding="utf-8")
    want = table[4] / np.linalg.norm(table[4])
    assert np.allclose(Meaning(folder)(["שלום"])[0], want)


async def test_the_usual_road_from_hello_to_a_lead():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "88 שיחות" in await say(c, "אולי ארבע ביום, מי שלא נענה")
    assert "8,000 ₪" in await say(c, "אלף שקל")
    assert "יוסי" in await say(c, "יוסי") and not c.requests["reply"]


async def test_money_first_is_also_half_of_the_sum():
    c = talk()
    await say(c, "יש לי מוסך")
    assert "440" in await say(c, "עשרים שיחות ביום")
    assert "1,000 ₪" in await say(c, "אלף שקל")
    assert "11,000 ₪" in await say(c, "חמש")


@pytest.mark.parametrize("first", ["יוסי", "קוראים לי יוסי"])
async def test_a_name_at_hello_is_not_a_reason_to_ask_for_a_number(first):
    c = talk()
    c.opening()
    said = await say(c, first)
    assert "יוסי" in said and "מספר" not in said and c.state.name == "יוסי"
    assert "מתחת לרכב" in await say(c, "יש לי מוסך")


def test_a_number_without_a_unit_is_in_the_unit_that_was_asked():
    assert "10 בשבוע" in reckon("אולי עשר שיחות", "וכמה כאלה נשארות בלי מענה בשבוע, בערך?", State())
    assert "10 ביום" in reckon("עשר", "כמה כאלה נשארות אצלך ביום בלי מענה?", State())


async def test_a_no_is_heard():
    assert "לא אלחץ" in (DANIEL / "replies.txt").read_text(encoding="utf-8")
    c = talk()
    await say(c, "יש לי מוסך")
    c._after("לאיזה מספר לחזור אליך?")
    assert "מה המספר" in await say(c, "כן")
