"""האוזן: הופכת זרם שמע רציף לקטעי דיבור של הלקוח."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable

import numpy as np

from ..audio.pcm import FRAME, RATE

TICK = FRAME / RATE          # 0.032 שניות


class Ear:
    def __init__(self, vad: Callable[[np.ndarray], float], start: float = 0.09, before: float = 0.35):
        """``start``: כמה דיבור רצוף נחשב להתחלה. ``before``: כמה שמע שלפניו שומרים, כדי לא לאבד הברה ראשונה."""
        self.vad, self.start = vad, start
        self._before: deque[np.ndarray] = deque(maxlen=round(before / TICK))
        self._frames: list[np.ndarray] = []
        self._speech: list[bool] = []                     # באיזה מהם דיברו
        self.open = False        # באמצע אמירה, כולל הפסקות קצרות בתוכה
        self.run = 0.0           # דיבור רצוף ברגע זה
        self.voiced = 0.0        # סך הדיבור באמירה
        self.quiet = 0.0         # שקט רצוף מאז המילה האחרונה
        self.breaks: deque[float] = deque(maxlen=12)      # הפסקות שהלקוח עשה באמצע דיבור. לכל אדם קצב משלו

    def push(self, frame: np.ndarray) -> bool:
        """מוסיף 32 מילישניות. מחזיר True ברגע שהלקוח התחיל לדבר."""
        # "לא" קצר בקו טלפון נשמע לגלאי רק חצי כמו דיבור, אז לפתיחה מספיק פחות. דפיקות ורחש לא מגיעים גם לזה
        speech = self.vad(frame) >= ((0.35 if self.run else 0.5) if self.open else 0.3 if self.run else 0.4)
        self.run = self.run + TICK if speech else 0.0
        if not self.open:
            self._before.append(frame)
            if self.run < self.start:
                return False
            self.open, self._frames, self.voiced, self.quiet = True, list(self._before), self.run, 0.0
            talked = round(self.run / TICK)
            self._speech = [i >= len(self._frames) - talked for i in range(len(self._frames))]
            self._before.clear()
            return True
        self._frames.append(frame)
        self._speech.append(speech)
        if speech:
            self.voiced += TICK
        if self.run < 2 * TICK:              # הבהוב של חלון אחד הוא לא דיבור, ולא מאפס את השקט
            self.quiet += TICK
            return False
        if self.quiet > 0.2:
            self.breaks.append(self.quiet)
        self.quiet = 0.0
        return False

    @property
    def rhythm(self) -> float:
        """כמה ארוכות ההפסקות הרגילות של הלקוח הזה בתוך משפט. 0 כשעוד לא יודעים."""
        return sorted(self.breaks)[len(self.breaks) * 3 // 4] if len(self.breaks) >= 3 else 0.0

    @property
    def spoken(self) -> float:
        """כמה דיבור יש במה שעוד לא נשלח לתמלול."""
        return sum(self._speech) * TICK

    def audio(self) -> np.ndarray:
        return np.concatenate(self._frames) if self._frames else np.zeros(0, np.float32)

    def last(self, seconds: float) -> np.ndarray:
        frames = self._frames[-round(seconds / TICK):]
        return np.concatenate(frames) if frames else np.zeros(0, np.float32)

    def take_chunk(self, seconds: float) -> tuple[np.ndarray, float] | None:
        """חותך את ההתחלה של אמירה ארוכה, כדי לתמלל אותה בזמן שהלקוח ממשיך. מחזיר גם כמה דיבור יש בה."""
        count = max(1, round(seconds / TICK))
        if len(self._frames) < count + round(0.5 / TICK):
            return None
        count = self._seam(count)
        part, spoken = np.concatenate(self._frames[:count]), sum(self._speech[:count]) * TICK
        del self._frames[:count], self._speech[:count]
        return part, spoken

    def _seam(self, end: int) -> int:
        """איפה לחתוך בלי לשבור מילה: באמצע הנשימה הארוכה ביותר בשניות האחרונות, ואם לא הייתה כזאת, ברגע החלש ביותר."""
        best = at = run = 0
        for i in range(max(1, end - round(5 / TICK)), end):
            run = 0 if self._speech[i] else run + 1
            if run and run >= best:
                best, at = run, i + 1 - run // 2
        if best >= 2:
            return at
        start = max(0, end - round(1 / TICK))
        power = [np.dot(frame, frame) for frame in self._frames[start:end]]
        return end - int(np.argmin(power[::-1]))

    def close(self) -> None:
        self._before.clear()
        self._before.extend(self._frames[-self._before.maxlen:])
        self.open, self._frames, self._speech = False, [], []
        self.run = self.voiced = self.quiet = 0.0
