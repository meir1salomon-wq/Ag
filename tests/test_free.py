"""השיחה החופשית: מה נאמר מיד, מה המודל מקבל, ומתי לא מתפרצים."""

from pathlib import Path

import pytest
from conftest import FakeLLM

from sochen import cores
from sochen.brain import wiki
from sochen.brain.business import load
from sochen.brain.free import SLOW, FreeConversation
from sochen.brain.ideas import Ideas
from sochen.brain.phrases import ready_lines
from sochen.hebrew.sentences import split_sentences
from sochen.store import Store

DANIEL = Path(__file__).parents[1] / "businesses" / "daniel"

# מילה במילה מהשיחה הראשונה של בעל המוצר עם דניאל, על המחשב שלו
REAL = [
    ("כן, כן, אהלן דניאל, מה נשמע?", ()),
    ("אני בסדר גמור, מה תפקידך, מה אתה יודע לעשות? אתה התקשרת אליי ואני חוזר אליך, אני עניתי לך", ("טלפון",)),
    ("אני עוד פה, אתה פשוט מדבר די לאט ואתה לא ברור לי תציג את עצמך, מי אתה? למה שאני אסגור איתך את העסקה? אני לא מבין.", ("אני דניאל", "כי ")),
    ("אתה בינתיים לא יודע לעשות כלום, הרמה שלך די רדודה. אתה מאוד איטי, ולמה שאני סוגר איתך עסקה? מה היתרונות שלך?", ("סיבות",)),
    ("הטענה שלך מאוד חלשה וזה מרגיש לי כמו בזבוז זמן לדבר איתך.", ("חשבון",)),
    ("אתה מאוד גרוע במה שאתה עושה, אני חייב לציין למרות שזאת רק ההתחלה ויש לך המון להשתפר, אתה חייב להשתפר", ("צרם",)),
]


def talk(*replies, **kw):
    return FreeConversation(load(DANIEL), FakeLLM(*replies), Store(), direction="inbound", seed=1, **kw)


async def say(c, text):
    return " ".join([s.text async for s in c.reply(text)])


async def test_the_real_call_that_failed():
    c, told = talk(), []
    c.opening()
    for text, must in REAL:
        said = await say(c, text)
        assert all(m in said for m in must), said
        assert said[-1] in ".?!" and said not in told
        told.append(said)
    sentences = [x for t in told for x in split_sentences(t)]
    assert len(sentences) == len(set(sentences))             # אף משפט לא חזר פעמיים
    assert not c.requests["reply"]                           # וכולן נענו בלי לחכות למודל


async def test_a_lead_is_taken_without_the_model():
    c = talk()
    assert "על איזה שם" in await say(c, "טוב, שכנעת אותי. מה הצעד הבא?")
    assert "יוסי" in await say(c, "יוסי כהן")
    assert "נכון?" in await say(c, "0541234567")
    assert "תודה, יוסי" in await say(c, "כן")
    assert c.state.phone == "0541234567" and c.state.phone_confirmed and not c.requests["reply"]


async def test_what_was_written_ahead_is_said_as_written():
    assert (await say(talk(), "מה הבירה של אוסטרליה?")).startswith("קנברה.")


async def test_a_question_about_him_is_answered_at_once():
    assert "שבת" in await say(talk(), "אתה עונה גם בשבת?")
    assert "זמר" in await say(talk(), "מי זה אריק איינשטיין?") and "הפיזיקאי" in await say(talk(), "מי היה איינשטיין?")


async def test_two_questions_at_once_get_two_answers():
    said = await say(talk(), "תציג את עצמך, מי אתה? ולמה שאני אסגור איתך את העסקה?")
    assert "אני דניאל" in said and "כי " in said


@pytest.mark.parametrize("direction", ["inbound", "outbound"])
def test_the_opening_is_recorded_ahead(direction):
    known = {p.text for p in ready_lines(load(DANIEL))}
    for seed in range(12):
        c = FreeConversation(load(DANIEL), FakeLLM(), Store(), direction=direction, seed=seed)
        assert not [x for x in split_sentences(c.opening().text) if c.speech(x) not in known]


async def test_the_reason_fits_the_trade():
    c = talk("יופי.")
    met = await say(c, "יש לי פיצרייה בחיפה")
    assert "התנור" in met and met.endswith("?") and not c.requests["reply"]
    why = await say(c, "למה שאסגור איתך?")
    assert "התנור" not in why and "איזה עסק" not in why      # כבר נאמר, וכבר יודעים


async def test_the_reason_uses_the_trade_when_both_are_said_together():
    assert "התנור" in await say(talk(), "יש לי פיצרייה, למה שאסגור איתך?")


async def test_when_the_ready_answers_run_out_the_model_goes_on():
    c = talk("אז בוא נדבר על הטלפון שלך.")
    said = [await say(c, "למה שאסגור איתך?") for _ in range(4)]
    assert len(set(said)) == 4 and "הטלפון שלך" in said[-1] and c.requests["reply"]


@pytest.mark.parametrize("text", ["מה אתה חושב על פוליטיקה?", "אני אוהב לדבר לאט", "למה השמיים כחולים?", "הטיול היה גרוע", "הספק שלי איטי", "לילה טוב", "בשבת הייתי אצל ההורים", "אני בלחץ מהעבודה"])
def test_ordinary_talk_goes_to_the_model(text):
    assert not Ideas.load(DANIEL / "hints.yaml").aloud(text, {})


@pytest.mark.parametrize("text", ["הייתי אתמול במסעדה טובה", "יש לי חבר עם מוסך", "הבן שלי מוכר פיצה ואני לא אוהב את זה"])
async def test_someone_elses_business_is_not_his(text):
    c = talk("מעניין.")
    assert "מעניין" in await say(c, text)


def test_every_ready_answer_can_be_recorded_ahead():
    known = {p.text for p in ready_lines(load(DANIEL))}
    assert len(known) > 100 and not any("$" in t for t in known)


async def test_a_slow_model_is_never_cut_in_the_middle_of_a_sentence():
    text = "אני עונה לכל מי שמתקשר, גם בלילה, ורושם לך מה הוא רצה. ואז אתה חוזר אליו בבוקר."
    fast, slow = talk(text), talk(text)
    slow.llm.rate = SLOW - 3
    said = [s.text async for s in slow.reply("ספר על משהו שקרה לך השבוע בעבודה")]
    assert len(said) == 1 and said[0].endswith(".")
    assert len([s async for s in fast.reply("ספר על משהו שקרה לך השבוע בעבודה")]) > 1


def test_the_model_leaves_room_for_the_voice(monkeypatch):
    for logical, physical, brain in ((2, 2, 1), (4, 2, 2), (4, 4, 3), (8, 4, 4), (12, 10, 6)):
        monkeypatch.setattr(cores, "logical", lambda n=logical: n)
        monkeypatch.setattr(cores, "_physical", lambda n=physical: n)
        assert cores.brain() == brain and cores.brain() < logical and cores.voice() >= 1


def test_a_book_of_knowledge(tmp_path):
    page = "קפיברה היא מכרסם גדול שחי בדרום אמריקה, ליד נהרות ואגמים. " + "היא חיה בקבוצות גדולות ואוכלת עשב וצמחי מים. " * 30
    other = "ארמדיל הוא יונק עם שריון שחי באמריקה, וחופר מחילות באדמה. " + "הוא אוכל נמלים וחרקים קטנים בלילה. " * 30
    assert wiki.build([("קפיברה", page), ("ארמדיל", other)], tmp_path / "b.db") == 2
    found = wiki.Wiki(tmp_path / "b.db").find("מה זה קפיברה?")
    assert found and "מכרסם" in found.text
    assert not wiki.Wiki(tmp_path / "b.db").find("כמה עולה כרטיס לקולנוע?")


def test_the_addition_is_only_for_the_model_it_was_made_on(tmp_path):
    from sochen.engine import voice_of
    (tmp_path / "daniel").mkdir()
    assert voice_of(Path("gemma-4-E2B-it.gguf"), tmp_path) is None
    (tmp_path / "daniel" / "voice.gguf").write_bytes(b"x")
    assert voice_of(Path("gemma-4-E2B-it.gguf"), tmp_path) == tmp_path / "daniel" / "voice.gguf"
    assert voice_of(Path("gemma-4-E4B-it.gguf"), tmp_path) is None


def test_his_character_stays_with_him(tmp_path):
    from sochen.engine import HIS_SHARE, Engine, LocalLLM
    (tmp_path / "voice.gguf").write_bytes(b"x")
    (tmp_path / "voice.txt").write_text("אתה דניאל.", "utf-8")
    llm = LocalLLM(Engine(tmp_path / "gemma-E2B.gguf", voice=tmp_path / "voice.gguf"))

    def share(system, schema=None):
        return llm._body([{"role": "system", "content": system}, {"role": "user", "content": "היי"}], 50, 0.2, schema, None, True)[1]["lora"][0]["scale"]
    assert share("אתה דניאל.") == HIS_SHARE and share("לסכם את השיחה") == share("עסק אחר") == 0
