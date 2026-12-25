"""בדיקות קו עם שעון מדומה, כולל הצטברות שמע, זיהוי סוף תור וקטיעה."""

import asyncio

import numpy as np
import pytest

from conftest import ROOT, Call
from sochen.audio.pcm import FRAME, RATE, from_pcm
from sochen.brain.business import load
from sochen.voice.ear import TICK
from sochen.voice.player import Player
from sochen.voice.session import VoiceSession
from voice_kit import Line, Mouth, Stt, VoiceCall, run


def session(b):
    return VoiceSession(Call(b).c, Stt([]), Mouth(), Line(), vad=lambda frame: float(np.any(frame)))


def test_quiet_line_clock_without_packets(businesses):
    async def check():
        s = session(businesses["studio-liba"])
        start = s._clock()
        for _ in range(30):
            assert not np.any(await s._next_frame())
        assert s._clock() - start == pytest.approx(30 * TICK)
    run(check())


async def test_partial_bytes_are_kept(businesses):
    s = session(businesses["studio-liba"])
    data = np.arange(2 * FRAME, dtype="<i2").tobytes()
    for i in range(0, len(data), 37):
        s.feed(data[i:i + 37])
    assert s._frames.qsize() == 2
    frames = np.concatenate([await s._next_frame(), await s._next_frame()])
    np.testing.assert_array_equal(frames, from_pcm(data))


async def test_queue_is_bounded_and_closes_when_full(businesses):
    s = session(businesses["studio-liba"])
    s.feed(bytes(FRAME * 2 * 5000))
    assert s.overruns == 1 and s._frames.full() and s._frames.qsize() * TICK <= 2.1
    s.hangup()
    s.feed(bytes(FRAME * 2 * 5000))
    assert s.overruns == 1


def test_lost_audio_cannot_complete_an_order():
    async def customer(c):
        await c.agent_done()
        for text in ("אני רוצה להזמין מזרן יחיד", "דנה לוי", "0521234567"):
            await c.say(text)
            await c.agent_done()
        assert c.conv.state.waiting == "order_ok"
        c.session.feed(bytes(FRAME * 2 * 150))
        await c.agent_done()
        await c.say("כן")
        await c.agent_done()
        assert not c.store.tickets()
        await c.say("מאשרת")
        await c.agent_done()
        c.session.hangup()
    c = VoiceCall(load(ROOT / "tests/businesses/mattress")).play(customer)
    assert c.line.of("audio_gap") and len(c.store.tickets()) == 1


def test_yes_started_during_order_readback_is_not_consent():
    async def customer(c):
        await c.agent_done()
        for text in ("אני רוצה להזמין מזרן יחיד", "דנה לוי"):
            await c.say(text)
            await c.agent_done()
        await c.say("0521234567")
        await c.agent_talking()
        while c.session._busy or c.session.player.remaining > 0.22:
            await c.wait(0.02)
        await c.say("כן", 0.35)
        await c.wait(1.2)
        c.session.hangup()
    c = VoiceCall(load(ROOT / "tests/businesses/mattress")).play(customer)
    assert not c.store.tickets() and c.result["outcome"] != "ordered"


async def test_player_reclaims_queued_sentences_in_order():
    line = Line()
    p = Player(line.send, RATE)
    p._clock = lambda: 10.0
    p._until = 10.0
    for label in ("אחד", "שניים", "שלושה"):
        p.add(np.zeros(320, np.float32), RATE, label, answer=True)
        p._next()
    p.pause_and_reclaim()
    assert not p.heard() and p.answer_at is None and p.first_at is None
    p.resume()
    for _ in range(3):
        p._next()
    p._clock = lambda: 11.0
    assert p.heard() == "אחד שניים שלושה" and not p.active


async def test_echo_window_wraps_without_losing_alignment():
    p = Player(Line().send, RATE)
    original = p._past
    data = np.arange(3 * RATE, dtype=np.float32)
    p._tape.append(data)
    for i in range(0, len(data), FRAME):
        p.tap(min(FRAME, len(data) - i))
    assert original is p._past
    for seconds in (0.1, 0.8, 2.0):
        np.testing.assert_array_equal(p.past(seconds), data[-int(seconds * RATE):])
