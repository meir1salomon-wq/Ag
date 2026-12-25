"""הזיכרון של הקול: מה שכבר הוקרא נשמע מיד, בכמה גוונים, ולא תופס את כל הדיסק."""

import asyncio
import os
import threading

import numpy as np
import pytest

from sochen.audio.pack import RATE, pack, unpack
from sochen.brain.business import load
from sochen.brain.phrases import predictable
from sochen.tts import _TO_YOU, TAKES, Mouth, Phrase


class Engine:
    """מנוע מדומה: כל הקראה היא צליל אחר, כדי שאפשר יהיה להבחין ביניהן."""
    name, rate = "fake", 44100

    def __init__(self):
        self.made: list[tuple] = []

    def voices(self):
        return ["noa"]

    def synthesize(self, text, voice, listener, speed):
        self.made.append((text, listener, speed))
        t = np.arange(int(self.rate * 0.5)) / self.rate
        return np.pad(0.3 * np.sin(2 * np.pi * (200 + 40 * len(self.made)) * t), 20000).astype(np.float32)      # שקט מיותר משני הצדדים


def pitch(x):
    return round(int(np.argmax(np.abs(np.fft.rfft(x[4000:20000])))) * RATE / 16000)


def test_packed_speech_keeps_its_length_and_sound():
    t = np.arange(RATE) / RATE
    x = (0.4 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)
    data = pack(x)
    y = unpack(data)
    assert len(y) == len(x) and np.corrcoef(x[2000:-2000], y[2000:-2000])[0, 1] > 0.98
    assert len(data) < 2 * len(x) / 10
    with pytest.raises(ValueError):
        unpack(b"not audio")


def say_and_save(engine, folder, text):
    mouth = Mouth(engine, folder)
    audio = asyncio.run(mouth.say(text, "noa", keep=True))
    mouth._disk.shutdown()                                                         # השמירה לדיסק נעשית בצד, אחרי שהלקוח כבר שומע
    return audio


def test_a_phrase_is_read_once_and_then_ready(tmp_path):
    engine = Engine()
    first = say_and_save(engine, tmp_path, "שלום")
    assert abs(len(first) / RATE - 0.58) < 0.02                                    # בלי השקט שהמנוע הוסיף, ובקצב של הנגן
    again = asyncio.run(Mouth(engine, tmp_path).say("שלום", "noa"))                # תוכנה שנפתחה מחדש
    assert len(engine.made) == 1 and pitch(again) == pitch(first)


def test_common_phrases_do_not_sound_identical_every_time(tmp_path):
    engine = Engine()
    mouth = Mouth(engine, tmp_path)
    assert asyncio.run(mouth.prepare([Phrase("אהה.", takes=3), Phrase("כתובת.")], "noa")) == 4
    assert [x[0] for x in engine.made] == ["אהה.", "כתובת.", "אהה.", "אהה."]              # קודם הכול פעם אחת, ורק אז הגוונים
    heard = [pitch(asyncio.run(mouth.say("אהה.", "noa"))) for _ in range(4)]
    assert len(set(heard)) == 3 and heard[3] == heard[0] and len(engine.made) == 4
    assert asyncio.run(mouth.prepare([Phrase("אהה.", takes=3)], "noa")) == 0


def test_a_phrase_is_read_again_only_if_it_sounds_different(tmp_path):
    engine = Engine()
    mouth = Mouth(engine, tmp_path)
    for who in ("m", "f"):
        asyncio.run(mouth.say("כמה זה עולה.", "noa", who, keep=True))
        asyncio.run(mouth.say("מה נוח לך?", "noa", who, keep=True))
    assert [x[0] for x in engine.made].count("כמה זה עולה.") == 1 and [x[0] for x in engine.made].count("מה נוח לך?") == 2


def test_a_broken_file_is_read_again(tmp_path):
    engine = Engine()
    say_and_save(engine, tmp_path, "שלום")
    next(tmp_path.glob("*.opus")).write_bytes(b"OggS")
    assert len(asyncio.run(Mouth(engine, tmp_path).say("שלום", "noa", keep=True))) and len(engine.made) == 2


def test_saving_a_phrase_never_stops_the_calls(tmp_path, monkeypatch):
    """כיווץ של משפט לוקח עשרות אלפיות שנייה. אם הוא ירוץ על הצינור של השמע, כל שיחה חיה תקפוץ."""
    where = []
    monkeypatch.setattr("sochen.tts.pack", lambda x: where.append(threading.current_thread()) or b"x")
    mouth = Mouth(Engine(), tmp_path)

    async def run():
        await mouth.say("שלום.", "noa", keep=True)
        await mouth.prepare([Phrase("כתובת.")], "noa")
    asyncio.run(run())
    assert len(where) == 2 and threading.main_thread() not in where


def test_preparing_waits_for_a_live_call(tmp_path):
    engine = Engine()
    mouth, on = Mouth(engine, tmp_path), [True]
    mouth.on_call = lambda: on[0]

    async def run():
        job = asyncio.create_task(mouth.prepare([Phrase("כתובת.")], "noa"))
        await asyncio.sleep(0.05)
        waited = not engine.made
        await mouth.say("שלום.", "noa")                                            # השיחה עצמה לא מחכה לאף אחד
        on[0] = False
        return waited, await job
    assert asyncio.run(run()) == (True, 1) and [x[0] for x in engine.made] == ["שלום.", "כתובת."]


def test_a_waiting_customer_hears_a_quick_draft_and_the_full_recording_is_made_later(tmp_path):
    class Quick(Engine):
        quick = 5

        def draft(self, text, voice, listener, speed):
            return self.synthesize(text + " (מהר)", voice, listener, speed)
    engine = Quick()
    mouth = Mouth(engine, tmp_path)
    first = asyncio.run(mouth.say("רשמתי, מחר בשש.", "noa", keep=True))
    asyncio.run(mouth.say("רשמתי, דנה.", "noa"))                                    # עם שם של לקוח: לא נשמר ולא מוקלט שוב
    assert [x[0] for x in engine.made] == ["רשמתי, מחר בשש. (מהר)", "רשמתי, דנה. (מהר)"] and not list(tmp_path.glob("*.opus"))
    asyncio.run(mouth.prepare([], "noa"))
    assert engine.made[2:] == [("רשמתי, מחר בשש.", None, 1.0)] and len(list(tmp_path.glob("*.opus"))) == 1
    assert pitch(asyncio.run(mouth.say("רשמתי, מחר בשש.", "noa"))) != pitch(first) and not mouth.drafts


def test_old_wordings_are_deleted_first(tmp_path):
    mouth = Mouth(Engine(), tmp_path)
    asyncio.run(mouth.prepare([Phrase("ניסוח ישן."), Phrase("ניסוח חדש.")], "noa"))
    for f in tmp_path.glob("*.opus"):
        os.utime(f, (1, 1))
    asyncio.run(mouth.prepare([Phrase("ניסוח חדש.")], "noa"))
    size = max(f.stat().st_size for f in tmp_path.glob("*.opus"))
    mouth.prune(limit_mb=1.5 * size / 1_000_000)
    assert len(list(tmp_path.glob("*.opus"))) == 1 and Mouth(Engine(), tmp_path)._recall(mouth._key("ניסוח חדש.", "noa", None, 1.0)) is not None


@pytest.mark.parametrize("name", ["studio-liba", "galnet"])
def test_what_is_prepared_in_advance(name):
    phrases = predictable(load(f"businesses/{name}"))
    assert not [p.text for p in phrases if "$" in p.text or "<" in p.text or "{" in p.text]
    takes = {p.text: p.takes for p in phrases}
    assert takes["אהה."] >= 2 and max(takes.values()) == TAKES
    assert len({(p.text, p.listener if _TO_YOU.search(p.text) else None) for p in phrases}) < 3850
    assert not any("קישור לתשלום" in p.text for p in phrases)      # אצל שניהם לא מזמינים בטלפון
