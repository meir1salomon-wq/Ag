"""גובה הקול, כרמז חלש למין הדובר.

בעברית אי אפשר לפנות לאדם בלי לבחור לשון זכר או נקבה, ונציג אנושי מחליט לפי הקול. אותו דבר קורה כאן,
רק בזהירות: בתחום הביניים לא מנחשים, וכל מילה של הלקוח ("אני מתעניינת") גוברת על הרמז.
"""

from __future__ import annotations

import numpy as np

from .pcm import RATE

_LOW, _HIGH = 65.0, 350.0
MALE_BELOW, FEMALE_ABOVE = 145.0, 180.0


def median_pitch(x: np.ndarray, rate: int = RATE) -> tuple[float, int]:
    """גובה הקול החציוני בהרץ, ומספר החלונות הקוליים שעליהם הוא מבוסס."""
    size, hop = int(rate * 0.048), int(rate * 0.016)
    if len(x) < size:
        return 0.0, 0
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::hop]
    frames = frames - frames.mean(axis=1, keepdims=True)
    energy = np.sqrt((frames ** 2).mean(axis=1))
    frames = frames[energy > max(0.004, 0.25 * float(np.percentile(energy, 90)))]
    if not len(frames):
        return 0.0, 0
    n = 1 << (2 * size - 1).bit_length()
    window = np.hanning(size)
    corr = np.fft.irfft(np.abs(np.fft.rfft(frames * window, n)) ** 2)[:, :size]
    shape = np.fft.irfft(np.abs(np.fft.rfft(window, n)) ** 2)[:size]        # מפצה על דעיכת החלון
    norm = corr / np.maximum(corr[:, :1], 1e-9) / np.maximum(shape / shape[0], 1e-3)
    lo, hi = int(rate / _HIGH), int(rate / _LOW)
    part = norm[:, lo: hi + 1]
    best = part.max(axis=1)
    found = []
    for row, top in zip(part, best):
        if top < 0.6:
            continue
        # השיא הראשון שכמעט שווה לגבוה ביותר, אחרת מקבלים חצי מהתדר האמיתי
        near = np.flatnonzero((row[1:-1] >= 0.88 * top) & (row[1:-1] >= row[:-2]) & (row[1:-1] >= row[2:]))
        if len(near):
            found.append(rate / (lo + 1 + int(near[0])))
    return (float(np.median(found)), len(found)) if found else (0.0, 0)


def voice_gender(x: np.ndarray, rate: int = RATE) -> str | None:
    """"m", "f" או None כשאי אפשר לדעת. דורש כחצי שנייה של קול ברור."""
    hz, count = median_pitch(x, rate)
    if count < 30:
        return None
    return "m" if hz < MALE_BELOW else "f" if FEMALE_ABOVE < hz < 300 else None
