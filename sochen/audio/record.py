"""הקלטת שיחה: הלקוח בערוץ שמאל, הסוכן בימין. נכתבת לדיסק תוך כדי, כדי שלא תאבד אם משהו נופל."""

from __future__ import annotations

import logging
import wave
from pathlib import Path

import numpy as np

from .pcm import RATE

log = logging.getLogger("sochen.record")


class Recorder:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path.with_suffix(".wav")
        self._w = wave.open(str(self.path), "wb")
        self._w.setnchannels(2)
        self._w.setsampwidth(2)
        self._w.setframerate(RATE)
        self._levels: list[np.ndarray] = []

    def write(self, customer: np.ndarray, agent: np.ndarray) -> None:
        both = np.stack([customer, agent], axis=1)
        self._levels.append(np.sqrt(np.mean(both ** 2, axis=0)))
        self._w.writeframes((np.clip(both, -1, 1) * 32767).astype("<i2").tobytes())

    def close(self) -> Path:
        self._w.close()
        return self.path

    def outline(self, points: int = 700) -> list[list[int]]:
        """עוצמת הדיבור של כל צד לאורך השיחה, 0 עד 100, לציור הרצועה בלוח הבקרה."""
        if not self._levels:
            return [[], []]
        x = np.stack(self._levels)
        parts = np.array_split(x, min(points, len(x)))
        return (np.clip(np.stack([p.max(axis=0) for p in parts]) * 6, 0, 1) * 100).astype(int).T.tolist()


def compress(wav: Path, bitrate: int = 32000) -> Path:
    """מכווץ הקלטה ל-Opus, פי עשרים קטנה יותר. אם זה נכשל נשארים עם הקובץ המקורי."""
    out = wav.with_suffix(".webm")
    try:
        import av

        with av.open(str(wav)) as src, av.open(str(out), "w") as dst:
            stream = dst.add_stream("libopus", rate=48000, layout="stereo", options={"b": str(bitrate)})
            to48 = av.AudioResampler(format="s16", layout="stereo", rate=48000, frame_size=960)
            for frame in src.decode(audio=0):
                for f in to48.resample(frame):
                    dst.mux(stream.encode(f))
            for f in to48.resample(None):
                dst.mux(stream.encode(f))
            dst.mux(stream.encode(None))
        wav.unlink()
        return out
    except Exception as e:                                # noqa: BLE001 - הקלטה לא מכווצת עדיפה על אובדן שלה
        log.warning("כיווץ ההקלטה נכשל, נשארת כקובץ WAV: %s", e)
        out.unlink(missing_ok=True)
        return wav
