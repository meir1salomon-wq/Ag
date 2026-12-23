"""האם מה שהמיקרופון קלט הוא בעצם הסוכן עצמו, שחזר דרך רמקול?

בדפדפן ובקו טלפון יש ביטול הד, אבל ברמקול פתוח הוא לפעמים נכשל, ואז הסוכן "קוטע" את עצמו שוב ושוב.
"""

from __future__ import annotations

import numpy as np


def similarity(heard: np.ndarray, played: np.ndarray) -> float:
    """0 עד 1: כמה ``heard`` מופיע בתוך ``played`` (שניהם ב-16k, ``played`` ארוך יותר ומכסה גם את העבר הקרוב)."""
    if len(played) < len(heard) or len(heard) < 1600:
        return 0.0
    a, b = np.diff(heard).astype(np.float64), np.diff(played).astype(np.float64)      # הדגשת גבוהים מחדדת את ההתאמה
    a -= a.mean()
    n = 1 << (len(a) + len(b)).bit_length()
    corr = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)[: len(b) - len(a) + 1]
    total = np.concatenate([[0.0], np.cumsum(b * b)])
    energy = total[len(a):] - total[: len(total) - len(a)]
    floor = 1e-4 * float(energy.max()) + 1e-12
    return float(np.max(np.abs(corr) / np.sqrt(np.maximum(energy, floor) * float(a @ a) + 1e-12)))
