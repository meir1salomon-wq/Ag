"""כלי שמע בסיסיים: המרה מבתים ואליהם, קצב דגימה, וקיצוץ שקט."""

from __future__ import annotations

from functools import lru_cache
from math import gcd

import numpy as np

RATE = 16000     # הקצב שבו עובדים זיהוי הדיבור והתמלול
FRAME = 512      # 32 מילישניות, הגודל שמודל זיהוי הדיבור דורש


def from_pcm(data: bytes) -> np.ndarray:
    return np.frombuffer(data[: len(data) // 2 * 2], "<i2").astype(np.float32) / 32768.0


def to_pcm(x: np.ndarray) -> bytes:
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def louder(x: np.ndarray, gain: float) -> np.ndarray:
    """מגביר בלי לצרום: הצלילים החלשים עולים, והחזקים כמעט לא."""
    return x if gain <= 1 else np.tanh(x * gain).astype(np.float32)


@lru_cache(maxsize=32)
def _bank(up: int, down: int, zeros: int = 14) -> np.ndarray:
    """מסנן מעביר נמוכים, מחולק לשלבים: שורה לכל מיקום אפשרי של דגימה חדשה בין שתי ישנות."""
    slow = max(up, down)
    taps = 2 * int(np.ceil(zeros * slow / up))
    n = np.arange(taps * up) - (taps * up - 1) / 2
    h = np.sinc(n / slow * 0.94) * np.kaiser(taps * up, 8.0)
    h *= up / h.sum()
    return h.reshape(taps, up).T[:, ::-1].astype(np.float32)


class Resampler:
    """ממיר קצב דגימה בזרם רציף, בלי קליקים בין חתיכה לחתיכה, ובהשהיה של כאלפית שנייה.

    ספריות מוכנות צוברות עד עשירית שנייה לפני שהן מחזירות משהו, וזה מורגש בשיחה.
    """

    def __init__(self, src: int, dst: int):
        g = gcd(src, dst)
        self.up, self.down = dst // g, src // g
        self.same = src == dst
        if not self.same:
            self._bank = _bank(self.up, self.down)
            self._buf = np.zeros(self._bank.shape[1] - 1, np.float32)
            self._t = 0                        # מיקום הדגימה הבאה, ביחידות של 1/up דגימת מקור

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.same:
            return x
        taps = self._bank.shape[1]
        buf = np.concatenate([self._buf, x])
        ready = len(buf) - taps + 1            # כמה דגימות מקור חדשות אפשר למרכז
        t = np.arange(self._t, ready * self.up, self.down)
        self._t += len(t) * self.down - ready * self.up
        self._buf = buf[ready:]
        if not len(t):
            return np.zeros(0, np.float32)
        windows = np.lib.stride_tricks.sliding_window_view(buf, taps)[t // self.up]
        return np.einsum("ij,ij->i", windows, self._bank[t % self.up])


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """המרת הקלטה שלמה, מיושרת בזמן למקור."""
    if src == dst or not len(x):
        return x
    r = Resampler(src, dst)
    half = r._bank.shape[1] // 2
    out = r(np.concatenate([x, np.zeros(half + r.down, np.float32)]))
    skip = round(half * dst / src)
    return out[skip: skip + round(len(x) * dst / src)]


def trim(x: np.ndarray, rate: int, keep: float = 0.04, floor: float = 0.004) -> np.ndarray:
    """מוריד שקט מההתחלה ומהסוף. מנועי דיבור מוסיפים אותו, והוא נשמע כהשתהות."""
    loud = np.flatnonzero(np.abs(x) > floor)
    if not len(loud):
        return x[:0]
    pad = int(rate * keep)
    return x[max(0, loud[0] - pad): loud[-1] + pad]
