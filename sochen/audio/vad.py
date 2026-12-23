"""זיהוי דיבור (Silero). המודל הקטן מגיע יחד עם ספריית התמלול, אז אין מה להוריד."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from .pcm import FRAME

_CONTEXT = 64


@lru_cache(maxsize=1)
def _session():
    import faster_whisper
    import onnxruntime as ort

    found = sorted((Path(faster_whisper.__file__).parent / "assets").glob("silero_vad*.onnx"))
    if not found:
        raise RuntimeError("מודל זיהוי הדיבור חסר בהתקנת faster-whisper")
    o = ort.SessionOptions()
    o.intra_op_num_threads = o.inter_op_num_threads = 1
    o.log_severity_level = 3
    return ort.InferenceSession(str(found[-1]), o, providers=["CPUExecutionProvider"])


class Vad:
    """מקבל 32 מילישניות של שמע ב-16k ומחזיר את הסיכוי שיש בהן דיבור. אובייקט אחד לכל שיחה."""

    def __init__(self):
        self._run = _session().run
        self._h = np.zeros((1, 1, 128), np.float32)
        self._c = np.zeros((1, 1, 128), np.float32)
        self._tail = np.zeros(_CONTEXT, np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        x = np.concatenate([self._tail, frame])[None, :]
        self._tail = frame[-_CONTEXT:]
        p, self._h, self._c = self._run(None, {"input": x, "h": self._h, "c": self._c})
        return float(p.reshape(-1)[0])


def probabilities(x: np.ndarray) -> np.ndarray:
    """סיכוי לדיבור לאורך הקלטה שלמה, חלון אחר חלון."""
    vad = Vad()
    return np.array([vad(x[i: i + FRAME]) for i in range(0, len(x) - FRAME + 1, FRAME)], np.float32)
