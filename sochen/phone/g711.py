"""קידוד G.711, הקול של קווי הטלפון: A-law (ישראל ואירופה) ו-µ-law (ארה"ב)."""

from __future__ import annotations

import numpy as np


def _alaw() -> np.ndarray:
    x = np.arange(256) ^ 0x55
    exp, man = (x >> 4) & 7, (x & 15) << 4
    v = np.where(exp == 0, man + 8, (man + 0x108) << np.maximum(exp - 1, 0))
    return np.where(x & 0x80, v, -v).astype(np.int16)


def _ulaw() -> np.ndarray:
    x = ~np.arange(256) & 0xFF
    v = ((((x & 15) << 3) + 0x84) << ((x >> 4) & 7)) - 0x84
    return np.where(x & 0x80, -v, v).astype(np.int16)


def _encoder(table: np.ndarray) -> np.ndarray:
    """לכל אחד מ-65,536 הערכים האפשריים: הקוד שהערך שלו הכי קרוב."""
    order = np.argsort(table, kind="stable")
    values = table[order].astype(np.int32)
    middle = (values[1:] + values[:-1]) / 2
    return order[np.searchsorted(middle, np.arange(-32768, 32768))].astype(np.uint8)


_DECODE = {8: _alaw(), 0: _ulaw()}
_ENCODE = {pt: _encoder(t) for pt, t in _DECODE.items()}
SILENCE = {pt: int(e[32768]) for pt, e in _ENCODE.items()}


def decode(data: bytes, payload: int) -> bytes:
    """שמע מהקו ל-PCM של 16 ביט."""
    return _DECODE[payload][np.frombuffer(data, np.uint8)].astype("<i2").tobytes()


def encode(pcm: bytes, payload: int) -> bytes:
    return _ENCODE[payload][np.frombuffer(pcm, "<i2").astype(np.int32) + 32768].tobytes()
