"""תמלול עברית מקומי: Whisper שאומן על עברית על ידי ivrit.ai."""

from __future__ import annotations

import asyncio
import ctypes
import importlib.util
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .audio.pcm import RATE

log = logging.getLogger("sochen.stt")


@dataclass
class Heard:
    text: str
    no_speech: float = 0.0       # הסיכוי שזה בכלל לא דיבור
    logprob: float = 0.0         # כמה המודל בטוח במילים
    took: float = 0.0            # שניות עיבוד


def _cuda_libs() -> None:
    """ספריות NVIDIA שהותקנו יחד עם התוכנה לא נמצאות במקום שבו המנוע מחפש אותן, אז טוענים אותן מראש."""
    spec = importlib.util.find_spec("nvidia")
    for base in (spec.submodule_search_locations or []) if spec else []:
        for name in ("cublasLt", "cublas64_*", "cublas.so"):             # הסדר חשוב: השנייה נשענת על הראשונה
            for lib in sorted(Path(base).glob(f"cublas/*/*{name}*")):
                try:
                    ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
                except OSError as e:
                    log.debug("הספרייה %s לא נטענה: %s", lib.name, e)


def _devices(wanted: str) -> list[str]:
    """על מה להריץ, מהמהיר לאיטי. המעבד תמיד בסוף, כי הוא תמיד עובד."""
    if wanted == "cpu":
        return ["cpu"]
    import ctranslate2
    if wanted == "auto":
        found = ["cuda"] if ctranslate2.get_cuda_device_count() else []
        return [*found, *(["mps"] if getattr(ctranslate2, "get_mps_device_count", int)() else []), "cpu"]
    return [wanted, "cpu"]


def _short_window(features: np.ndarray) -> np.ndarray:
    """faster-whisper pads with zeros to 30 s. Only trim that padding, never audio."""
    if features.ndim != 2 or features.shape[-1] <= 800:
        return features
    # 100 frames per second. Leave at least one extra second after longer speech.
    nonzero = np.flatnonzero(np.any(features != 0, axis=0))
    end = int(nonzero[-1]) + 1 if nonzero.size else 0
    length = max(800, ((end + 99) // 100 + 1) * 100)
    return np.ascontiguousarray(features[:, :length])


class Whisper:
    def __init__(self, model: str, device: str = "auto", precision: str = "default", beam: int = 0,
                 workers: int = 1, threads: int = 0, short_turns: bool = False):
        from faster_whisper import WhisperModel

        class ShortWhisper(WhisperModel):
            def encode(self, features):
                return super().encode(_short_window(features))

        engine = ShortWhisper if short_turns else WhisperModel
        for self.device in (options := _devices(device)):
            last = self.device == options[-1]
            if self.device == "cuda":
                _cuda_libs()
            try:
                kind = precision if self.device == device or len(options) == 1 else "int8" if self.device == "cpu" else "default"
                self._m = engine(model, device=self.device, compute_type=kind, num_workers=workers, cpu_threads=threads)
                self.beam = beam or {"cuda": 5, "mps": 3}.get(self.device, 2)
                if not last:
                    self._transcribe(np.zeros(RATE, np.float32), "")        # ספרייה חסרה מתגלה רק בחישוב הראשון
                break
            except (RuntimeError, ValueError) as e:
                if last:
                    raise
                log.warning("התמלול לא עובד על %s, עוברים ל-%s: %s", self.device, options[options.index(self.device) + 1], e)
        self._pool = ThreadPoolExecutor(workers, "stt")

    def _transcribe(self, audio: np.ndarray, hint: str) -> Heard:
        t = time.perf_counter()
        parts, _ = self._m.transcribe(
            audio, language="he", beam_size=self.beam, temperature=[0.0, 0.4], condition_on_previous_text=False,
            without_timestamps=True, hotwords=hint or None, no_speech_threshold=0.6, log_prob_threshold=-1.2)
        parts = list(parts)
        weight = sum(len(p.tokens) for p in parts) or 1
        return Heard(" ".join(p.text.strip() for p in parts).strip(),
                     min((p.no_speech_prob for p in parts), default=1.0),
                     sum(p.avg_logprob * len(p.tokens) for p in parts) / weight if parts else -9.0,
                     time.perf_counter() - t)

    async def transcribe(self, audio: np.ndarray, hint: str = "") -> Heard:
        """``audio`` ב-16k. ``hint``: מילים שסביר שייאמרו, כמו שמות המוצרים של העסק."""
        return await asyncio.get_running_loop().run_in_executor(self._pool, self._transcribe, audio, hint)

    async def warm(self) -> None:
        await self.transcribe(np.zeros(RATE, np.float32))
