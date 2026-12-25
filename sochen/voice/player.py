"""הפה: משמיע ללקוח בקצב אמיתי, ויודע בכל רגע מה הוא כבר שמע.

בלי זה, כשהלקוח קוטע את הסוכן באמצע, הסוכן חושב שאמר דברים שהלקוח מעולם לא שמע.
כשהלקוח משמיע קול באמצע, הסוכן נעצר ושומר את ההמשך. אם זה היה רק "אהה", הוא ממשיך מהמילה שבה עצר, כמו כל אדם.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import numpy as np

from ..audio.pcm import RATE, Resampler, resample, to_pcm

STEP = 0.02
FADE = 0.08                 # בכמה זמן הקול דועך כשעוצרים, כדי שלא ייחתך כמו סכין


@dataclass(eq=False)
class _Piece:
    audio: np.ndarray
    text: str
    gap: int = 0                # כמה דגימות של שקט לפני המילים
    aside: bool = False         # "אהה" של הקשבה בזמן שהלקוח מדבר. לא נחשב לדיבור של הסוכן
    sent: int = 0
    answer: bool = False


class Player:
    def __init__(self, send: Callable[[bytes], Awaitable[None]], rate: int, lead: float = 0.16):
        """``lead``: כמה שמע שולחים מראש כדי שהרשת לא תקטע. ככל שהוא קטן יותר, קטיעה מגיבה מהר יותר."""
        self._send, self.rate, self.lead = send, rate, lead
        self._clock = asyncio.get_running_loop().time
        self._queue: deque[_Piece] = deque()
        self._said: list[_Piece] = []         # מה שהתחיל להישמע מאז תחילת התשובה
        self._until = 0.0                     # עד מתי מספיק השמע שכבר נשלח
        self._speech_until = 0.0              # אותו דבר, בלי מילות הקשבה
        self._hold = 0.0                      # לא מתחילים להשמיע לפני הרגע הזה
        self._paused_at: float | None = None
        self._gain = self._target = 1.0
        self._wake = asyncio.Event()
        self._to16 = Resampler(rate, RATE)
        self._tape: deque[np.ndarray] = deque()
        self._past = np.zeros(RATE * 2, np.float32)
        self._cursor = 0
        self.answer_at: float | None = None
        self.first_at: float | None = None    # מתי נשמע הצליל הראשון של התשובה הנוכחית

    # ---- הוספה ושליטה

    def add(self, audio: np.ndarray, rate: int, text: str = "", gap: float = 0.0, *, answer: bool = False) -> None:
        audio = resample(audio, rate, self.rate)
        space = int(gap * self.rate) if self._queue or self.active else 0
        if space:
            audio = np.concatenate([np.zeros(space, np.float32), audio])
        self._queue.append(_Piece(audio, text, space, answer=answer))
        self._wake.set()

    def murmur(self, audio: np.ndarray, rate: int) -> None:
        """קול קטן של הקשבה, בחצי עוצמה."""
        if not self._queue:
            self._queue.append(_Piece(0.5 * resample(audio, rate, self.rate), "", aside=True))
            self._wake.set()

    def new_reply(self) -> None:
        self._said = []
        self.first_at = self.answer_at = None
        self._hold = 0.0

    def hold(self, until: float) -> None:
        """התשובה יכולה להיות מוכנה לפני שנכון לומר אותה."""
        self._hold = until
        self._wake.set()

    def pause(self) -> None:
        """עוצר ברכות ושומר את ההמשך, עד שיתברר אם הלקוח קוטע או רק מקשיב."""
        if self._paused_at is not None:
            return
        self._paused_at = self._clock()
        self._target = 0.0
        if not self._queue or not self._queue[0].sent:
            self._gain = 0.0                  # בין משפטים אין מה להנמיך
        self._wake.set()

    def pause_and_reclaim(self) -> None:
        """הקו מרוקן את התור שלו. מחזירים לנגן דגימות שנשלחו ועדיין לא נשמעו."""
        self.pause()
        self._gain = 0.0
        now = self._clock()
        pending = max(0, round((self._until - now) * self.rate))
        for piece in reversed(self._said):
            if not pending:
                break
            take = min(pending, piece.sent)
            if take and piece.sent == len(piece.audio):
                self._queue.appendleft(piece)
            piece.sent -= take
            pending -= take
        self._until = self._speech_until = now
        self._tape.clear()
        if self.answer_at is not None and self.answer_at >= now:
            self.answer_at = None
        if self.first_at is not None and self.first_at >= now:
            self.first_at = None

    def resume(self) -> None:
        if self._paused_at is None:
            self.duck(1.0)
            return
        long, self._paused_at = self._clock() - self._paused_at > 1.5, None
        if self._queue and self._queue[0].sent > self._queue[0].gap and not self._queue[0].aside:
            self._back_up(self._queue[0], long)
        self._gain = self._target = 1.0
        self._wake.set()

    def _back_up(self, p: _Piece, long: bool) -> None:
        """חוזרים לתחילת המילה שנקטעה, ואחרי הפסקה ארוכה לתחילת המשפט."""
        said = p.sent - p.gap
        if said < 0.5 * self.rate or long and said < 2.5 * self.rate:
            p.sent = p.gap
            return
        step = max(1, self.rate // 100)
        start = max(p.gap, p.sent - int(1.2 * self.rate))
        part = p.audio[start: p.sent - int(FADE * self.rate)]
        n = len(part) // step
        if n < 8:
            return
        loud = np.sqrt((part[: n * step].reshape(n, step) ** 2).mean(1))
        loud = np.convolve(loud, np.ones(3) / 3, "same")
        quiet = np.flatnonzero(loud < 0.12 * float(np.percentile(loud, 90)))
        p.sent = start + step * int(quiet[-1] if len(quiet) else n // 3 + np.argmin(loud[n // 3:]))

    def duck(self, level: float) -> None:
        """מנמיך מעט כשנשמע קול מהצד השני, עד שמתברר אם זה הלקוח."""
        if self._paused_at is None:
            self._target = level

    @property
    def paused(self) -> bool:
        return self._paused_at is not None

    @property
    def active(self) -> bool:
        """הסוכן באמצע דיבור, גם אם עצר לרגע."""
        return any(not p.aside for p in self._queue) or self._speech_until > self._clock()

    @property
    def remaining(self) -> float:
        left = sum(len(p.audio) - p.sent for p in self._queue if not p.aside) / self.rate
        return max(0.0, self._speech_until - self._clock()) + left

    @property
    def quiet_since(self) -> float:
        """מתי נגמר הצליל האחרון שהלקוח שמע."""
        return min(self._until, self._clock())

    def heard(self) -> str:
        """הטקסט שהלקוח שמע עד עכשיו בתשובה הנוכחית."""
        late, out = max(0, round((self._until - self._clock()) * self.rate)), []      # נשלח ועוד לא נשמע
        for p in reversed(self._said):
            waiting = min(p.sent, late)
            late -= waiting
            part = (p.sent - waiting - p.gap) / max(1, len(p.audio) - p.gap)
            if part >= 0.92:
                out.append(p.text)
            elif part > 0:
                words = p.text.split()
                out.append(" ".join(words[: int(len(words) * part)]))
        return " ".join(x for x in reversed(out) if x)

    def stop(self) -> str:
        """מוותר על ההמשך ומחזיר מה הלקוח הספיק לשמוע."""
        heard = self.heard()
        p = self._queue[0] if self._queue else None
        tail = p.audio[p.sent: p.sent + int(FADE * self.rate)] if p and p.sent and heard and self._gain else None
        self._queue.clear()
        self._speech_until = min(self._speech_until, self._clock())
        self._paused_at, self._hold = None, 0.0
        if tail is not None and len(tail):
            self._queue.append(_Piece(tail * np.linspace(self._gain, 0, len(tail), dtype=np.float32), "", aside=True))
            self._wake.set()
        self._gain = self._target = 1.0
        if not heard:
            self._until = self._clock()       # הלקוח עוד לא שמע כלום, והקו זורק גם את מה שבדרך
        return heard

    # ---- הנגינה עצמה

    def _ready(self) -> bool:
        return bool(self._queue) and (self._paused_at is None or self._gain > 0)

    async def run(self) -> None:
        while True:
            if not self._ready():
                self._wake.clear()
                if not self._ready():
                    await self._wake.wait()
                continue
            now = self._clock()
            self._until = max(self._until, now)
            early = max(self._until - now - self.lead, 0.0 if self._queue[0].aside else self._hold - now)
            if early > 0.001:
                await asyncio.sleep(min(early, 0.05))       # התוכנית יכולה להשתנות תוך כדי ההמתנה
                continue
            await self._send(to_pcm(self._next()))

    def _next(self) -> np.ndarray:
        size, parts, need, speech = int(self.rate * STEP), [], int(self.rate * STEP), False
        while need and self._queue:
            p = self._queue[0]
            if p not in self._said:
                self._said.append(p)
            if not p.aside and self.first_at is None:
                self.first_at = self._until + (size - need) / self.rate
            if p.answer and self.answer_at is None and p.sent + need > p.gap:
                self.answer_at = self._until + (size - need + max(0, p.gap - p.sent)) / self.rate
            speech = speech or not p.aside
            chunk = p.audio[p.sent: p.sent + need]
            p.sent += len(chunk)
            need -= len(chunk)
            parts.append(chunk)
            if p.sent >= len(p.audio):
                self._queue.popleft()
        frame = np.concatenate(parts) if parts else np.zeros(0, np.float32)
        if self._gain != self._target or self._gain != 1.0:
            step = STEP / FADE
            end = self._gain + float(np.clip(self._target - self._gain, -step, step))      # מעבר רך, בלי נקישה
            frame = frame * np.linspace(self._gain, end, len(frame), dtype=np.float32)
            self._gain = 0.0 if end < 1e-6 else end
        self._until += len(frame) / self.rate
        if speech:
            self._speech_until = self._until
        self._tape.append(self._to16(frame))
        return frame

    def tap(self, count: int) -> np.ndarray:
        """מה הסוכן השמיע במקביל ל-``count`` הדגימות האחרונות (ב-16k). משמש להקלטה ולזיהוי הד."""
        out, have = [], 0
        while self._tape and have < count:
            x = self._tape.popleft()
            if len(x) > count - have:
                self._tape.appendleft(x[count - have:])
                x = x[: count - have]
            out.append(x)
            have += len(x)
        out.append(np.zeros(count - have, np.float32))
        frame = np.concatenate(out)
        # לא מעתיקים שתי שניות של היסטוריה בכל 32 מילישניות.
        n = len(self._past)
        chunk = frame[-n:]
        head = min(n - self._cursor, len(chunk))
        self._past[self._cursor:self._cursor + head] = chunk[:head]
        if head < len(chunk):
            self._past[:len(chunk) - head] = chunk[head:]
        self._cursor = (self._cursor + len(chunk)) % n
        return frame

    def past(self, seconds: float) -> np.ndarray:
        count = min(len(self._past), max(0, int(seconds * RATE)))
        start = self._cursor - count
        if start >= 0:
            return self._past[start:self._cursor]
        return np.concatenate((self._past[start:], self._past[:self._cursor]))
