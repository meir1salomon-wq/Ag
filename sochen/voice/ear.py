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
        self.open = False        # באמצע אמירה, כולל הפסקות קצרות בתוכה
        self.run = 0.0           # דיבור רצוף ברגע זה
        self.voiced = 0.0        # סך הדיבור באמירה
        self.quiet = 0.0         # שקט רצוף מאז המילה האחרונה
        self.breaks: deque[float] = deque(maxlen=12)      # הפסקות שהלקוח עשה באמצע דיבור. לכל אדם קצב משלו

    def push(self, frame: np.ndarray) -> bool:
        """מוסיף 32 מילישניות. מחזיר True ברגע שהלקוח התחיל לדבר."""
        speech = self.vad(frame) >= (0.35 if self.run else 0.5)
        self.run = self.run + TICK if speech else 0.0
        if not self.open:
            self._before.append(frame)
            if self.run < self.start:
                return False
            self.open, self._frames, self.voiced, self.quiet = True, list(self._before), self.run, 0.0
            self._before.clear()
            return True
        self._frames.append(frame)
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

    def audio(self) -> np.ndarray:
        return np.concatenate(self._frames) if self._frames else np.zeros(0, np.float32)

    def last(self, seconds: float) -> np.ndarray:
        frames = self._frames[-round(seconds / TICK):]
        return np.concatenate(frames) if frames else np.zeros(0, np.float32)

    def keep_tail(self) -> None:
        """אמירה ארוכה: מה שכבר תומלל יוצא מהזיכרון, והאמירה עצמה נמשכת."""
        self._frames = self._frames[-round(0.1 / TICK):]

    def close(self) -> None:
        self._before.clear()
        self._before.extend(self._frames[-self._before.maxlen:])
        self.open, self._frames = False, []
        self.run = self.voiced = self.quiet = 0.0
