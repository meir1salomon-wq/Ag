"""הפה: משמיע ללקוח בקצב אמיתי, ויודע בכל רגע מה הוא כבר שמע.

בלי זה, כשהלקוח קוטע את הסוכן באמצע, הסוכן חושב שאמר דברים שהלקוח מעולם לא שמע.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import numpy as np

from ..audio.pcm import RATE, Resampler, resample, to_pcm

STEP = 0.02


@dataclass
class _Piece:
    audio: np.ndarray
    text: str
    sent: int = 0
    began: float = 0.0          # מתי הלקוח מתחיל לשמוע את הקטע


class Player:
    def __init__(self, send: Callable[[bytes], Awaitable[None]], rate: int, lead: float = 0.16):
        """``lead``: כמה שמע שולחים מראש כדי שהרשת לא תקטע. ככל שהוא קטן יותר, קטיעה מגיבה מהר יותר."""
        self._send, self.rate, self.lead = send, rate, lead
        self._clock = asyncio.get_running_loop().time
        self._queue: deque[_Piece] = deque()
        self._said: list[_Piece] = []         # מה שהתחיל להישמע מאז תחילת התשובה
        self._until = 0.0                     # עד מתי מספיק השמע שכבר נשלח
        self._paused = False
        self._gain = self._target = 1.0
        self._wake = asyncio.Event()
        self._to16 = Resampler(rate, RATE)
        self._tape: deque[np.ndarray] = deque()
        self._past = np.zeros(RATE * 2, np.float32)
        self.first_at: float | None = None    # מתי נשמע הצליל הראשון של התשובה הנוכחית

    # ---- הוספה ושליטה

    def add(self, audio: np.ndarray, rate: int, text: str = "", gap: float = 0.0) -> None:
        audio = resample(audio, rate, self.rate)
        if gap and (self._queue or self.active):
            audio = np.concatenate([np.zeros(int(gap * self.rate), np.float32), audio])
        self._queue.append(_Piece(audio, text))
        self._wake.set()

    def new_reply(self) -> None:
        self._said = []
        self.first_at = None

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False
        self.duck(False)
        self._wake.set()

    def duck(self, on: bool) -> None:
        """מנמיך את הקול כשהלקוח מתחיל לדבר, עד שמתברר אם הוא קוטע או רק אומר "אהה"."""
        self._target = 0.3 if on else 1.0

    @property
    def active(self) -> bool:
        return bool(self._queue) or self._until > self._clock()

    @property
    def remaining(self) -> float:
        left = sum(len(p.audio) - p.sent for p in self._queue) / self.rate
        return max(0.0, self._until - self._clock()) + left

    def heard(self) -> str:
        """הטקסט שהלקוח שמע עד עכשיו בתשובה הנוכחית."""
        now, out = self._clock(), []
        for p in self._said:
            part = (now - p.began) * self.rate / max(1, len(p.audio))
            if part >= 0.92:
                out.append(p.text)
            elif part > 0:
                words = p.text.split()
                out.append(" ".join(words[: int(len(words) * part)]))
        return " ".join(x for x in out if x)

    def stop(self) -> str:
        """עוצר מיד ומחזיר מה הלקוח הספיק לשמוע."""
        heard = self.heard()
        self._queue.clear()
        self._until = 0.0
        self._paused = False
        self._gain = self._target = 1.0
        self._tape.clear()
        return heard

    # ---- הנגינה עצמה

    async def run(self) -> None:
        while True:
            if not self._queue or self._paused:
                self._wake.clear()
                if not self._queue or self._paused:
                    await self._wake.wait()
                continue
            now = self._clock()
            self._until = max(self._until, now)
            if (early := self._until - now - self.lead) > 0.001:
                await asyncio.sleep(early)
                continue
            await self._send(to_pcm(self._next()))

    def _next(self) -> np.ndarray:
        size, parts, need = int(self.rate * STEP), [], int(self.rate * STEP)
        while need and self._queue:
            p = self._queue[0]
            if not p.sent:
                p.began = self._until + (size - need) / self.rate
                self._said.append(p)
                self.first_at = self.first_at or p.began
            chunk = p.audio[p.sent: p.sent + need]
            p.sent += len(chunk)
            need -= len(chunk)
            parts.append(chunk)
            if p.sent >= len(p.audio):
                self._queue.popleft()
        frame = np.concatenate(parts) if parts else np.zeros(0, np.float32)
        if self._gain != self._target or self._gain != 1.0:
            end = self._gain + float(np.clip(self._target - self._gain, -0.25, 0.25))      # מעבר רך, בלי נקישה
            frame = frame * np.linspace(self._gain, end, len(frame), dtype=np.float32)
            self._gain = end
        self._until += len(frame) / self.rate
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
        self._past = np.concatenate([self._past[count:], frame])
        return frame

    def past(self, seconds: float) -> np.ndarray:
        return self._past[-int(seconds * RATE):]
