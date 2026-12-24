"""כלים לבדיקת שיחה קולית בזמן מדומה: שיחה של דקה נבדקת בשבריר שנייה, ותמיד עם אותה תוצאה."""

import asyncio
import heapq

import numpy as np

from sochen.audio.pcm import RATE, from_pcm, to_pcm
from sochen.brain.conversation import Conversation
from sochen.store import Store
from sochen.stt import Heard
from sochen.voice.session import Tempo, VoiceSession

from conftest import NOW, FakeLLM


class VirtualLoop(asyncio.SelectorEventLoop):
    """לולאת אירועים שמדלגת על ההמתנות: השעון קופץ ישר לאירוע הבא."""
    now = 1000.0

    def time(self):
        return self.now

    def run_in_executor(self, executor, func, *args):
        """עבודה בתהליכון לוקחת אפס זמן מדומה."""
        done = self.create_future()
        try:
            done.set_result(func(*args))
        except Exception as e:                       # noqa: BLE001
            done.set_exception(e)
        return done

    def _run_once(self):
        while self._scheduled and self._scheduled[0]._cancelled:
            self._timer_cancelled_count -= 1
            heapq.heappop(self._scheduled)._scheduled = False
        if not self._ready and self._scheduled:
            self.now = max(self.now, self._scheduled[0]._when)
        super()._run_once()


def run(coro):
    loop = VirtualLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class SlowLLM(FakeLLM):
    delay = 0.4

    async def stream(self, *a, **k):
        await asyncio.sleep(self.delay)
        async for x in super().stream(*a, **k):
            yield x


class Stt:
    """כל אמירה מקודדת בעוצמת הצליל שלה, והתמלול מפענח אותה בחזרה."""

    def __init__(self, texts, took=0.12):
        self.texts, self.took, self.calls, self.broken = texts, took, 0, False

    async def transcribe(self, audio, hint=""):
        self.calls += 1
        await asyncio.sleep(self.took)
        if self.broken:
            raise RuntimeError("נפל")
        out = []
        for i in range(0, len(audio) - 319, 320):
            x = np.abs(audio[i: i + 320])
            if x.min() > 0.05 and x.max() - x.min() < 0.004:
                k = round((float(x.mean()) - 0.1) / 0.02)
                if not out or out[-1] != k:
                    out.append(k)
        return Heard(" ".join(self.texts[k] for k in out if k < len(self.texts)), 0.0, -0.2, self.took)


class Mouth:
    rate = 16000

    def __init__(self, took=0.1):
        self.took, self.said = took, []

    async def say(self, text, voice, listener=None, speed=1.0, keep=False):
        await asyncio.sleep(self.took)
        self.said.append((text, listener, keep, speed))
        rng = np.random.default_rng(len(text))
        return rng.normal(0, 0.08, int(16000 * 0.065 * len(text))).astype(np.float32)


class Line:
    """הקו: אוסף את מה שהסוכן השמיע, ומאפשר ללקוח המדומה לדעת מתי הוא מדבר."""
    rate, lead = 16000, 0.16

    def __init__(self):
        self.events, self.audio, self.cleared, self.closed = [], [], 0, False
        self.echo = 0.0
        self.agent_answers = True
        self.heard: dict[int, np.ndarray] = {}       # מה נשמע אצל הלקוח בכל 20 מילישניות
        self._end = 0.0

    async def send(self, pcm):
        now, audio = asyncio.get_running_loop().time(), from_pcm(pcm)
        self.audio.append((now, audio))
        self._end = max(self._end, now)
        for i in range(0, len(audio), 320):
            self.heard[round(self._end / 0.02)] = audio[i: i + 320]
            self._end += 0.02

    async def clear(self):
        self.cleared += 1
        now = asyncio.get_running_loop().time()
        self.heard = {k: v for k, v in self.heard.items() if k * 0.02 <= now}
        self._end = now

    def silences(self, start, end, least=0.0):
        """השתיקות של הסוכן, בין שני רגעים, כפי שהלקוח שומע אותן."""
        out, since = [], start
        for k in range(round(start / 0.02), round(end / 0.02)):
            if k in self.heard and np.abs(self.heard[k]).max() > 1e-3:
                if k * 0.02 - since > least:
                    out.append(round(k * 0.02 - since, 2))
                since = (k + 1) * 0.02
        return [*out, round(end - since, 2)] if end - since > least else out

    async def notify(self, kind, **data):
        self.events.append((round(asyncio.get_running_loop().time() - 1000, 2), kind, data))

    async def close(self):
        self.closed = True

    async def transfer(self, number):
        self.events.append((0, "transfer", {"to": number}))
        return self.agent_answers

    def of(self, kind):
        return [d for _, k, d in self.events if k == kind]


class VoiceCall:
    def __init__(self, business, *replies, direction="inbound", phone=None, store=None, llm_delay=0.4, recording=None, **tempo):
        self.args = business, replies, direction, phone, store or Store(), llm_delay, recording, Tempo(**tempo)

    def play(self, scenario, limit=300.0):
        """``scenario(call)`` היא פונקציה אסינכרונית שמשחקת את הלקוח."""
        return run(self._play(scenario, limit))

    async def _play(self, scenario, limit):
        business, replies, direction, phone, self.store, delay, recording, tempo = self.args
        self.llm = SlowLLM(*replies)
        self.llm.delay = delay
        self.texts: list[str] = []
        self.stt, self.mouth, self.line = Stt(self.texts), Mouth(), Line()
        self.conv = Conversation(business, self.llm, self.store, direction=direction, phone=phone, now=lambda: NOW, seed=1)
        self.session = VoiceSession(self.conv, self.stt, self.mouth, self.line, tempo=tempo, recording=recording,
                                    vad=lambda f: 0.95 if np.abs(f).mean() > 0.04 else 0.02)
        self._speech: list[np.ndarray] = []
        mic = asyncio.create_task(self._mic())
        actor = asyncio.create_task(scenario(self))
        try:
            self.result = await asyncio.wait_for(self.session.run(), limit)
        finally:
            mic.cancel()
            actor.cancel()
            await asyncio.gather(mic, actor, return_exceptions=True)
        if actor.done() and not actor.cancelled() and actor.exception():
            raise actor.exception()
        return self

    async def _mic(self):
        """מיקרופון שפתוח תמיד: שקט, דיבור של הלקוח, והד של הסוכן אם ביקשו."""
        step, loop, i = 320, asyncio.get_running_loop(), 0
        start = loop.time()
        while True:
            x = np.zeros(step, np.float32)
            if self._speech:
                part, rest = self._speech[0][:step], self._speech[0][step:]
                x[: len(part)] = part
                if len(rest):
                    self._speech[0] = rest
                else:
                    self._speech.pop(0)
            elif self.line.echo and (past := self.line.heard.get(round((loop.time() - 0.2) / 0.02))) is not None:
                x[: len(past)] = self.line.echo * past
            self.session.feed(to_pcm(x))
            i += 1
            await asyncio.sleep(max(0, start + i * step / RATE - loop.time()))

    # ---- מה הלקוח המדומה יכול לעשות

    async def say(self, text, seconds=None):
        """אומר משפט, וחוזר כשסיים אותו."""
        self.texts.append(text)
        level = 0.1 + 0.02 * (len(self.texts) - 1)
        n = int(RATE * (seconds or 0.3 + 0.07 * len(text)))
        x = np.full(n, level, np.float32)
        x[1::2] *= -1
        self._speech.append(x)
        while self._speech:
            await asyncio.sleep(0.02)

    async def noise(self, seconds):
        """רעש שזיהוי הדיבור טועה בו: כלב, דלת, טלוויזיה. התמלול לא מוצא בו מילים."""
        self._speech.append(np.random.default_rng(1).uniform(-0.3, 0.3, int(RATE * seconds)).astype(np.float32))
        while self._speech:
            await asyncio.sleep(0.02)

    async def wait(self, seconds):
        await asyncio.sleep(seconds)

    @property
    def now(self):
        return asyncio.get_running_loop().time()

    async def agent_talking(self):
        while not self.session.player.active:
            await asyncio.sleep(0.02)

    async def agent_done(self):
        """מחכה שהסוכן יתחיל לדבר ויסיים."""
        await self.agent_talking()
        while self.session.player.active or self.session._busy and not self.session.conv.ended:
            await asyncio.sleep(0.02)

    @property
    def said(self):
        return [m["content"] for m in self.conv.history if m["role"] == "assistant"]

    @property
    def customer(self):
        return [m["content"] for m in self.conv.history if m["role"] == "user"]
