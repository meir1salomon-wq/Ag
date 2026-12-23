"""תמלול עברית מקומי: Whisper שאומן על עברית על ידי ivrit.ai."""

from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from .audio.pcm import RATE

log = logging.getLogger("sochen.stt")


@dataclass
class Heard:
    text: str
    no_speech: float = 0.0       # הסיכוי שזה בכלל לא דיבור
    logprob: float = 0.0         # כמה המודל בטוח במילים
    took: float = 0.0            # שניות עיבוד


class Whisper:
    def __init__(self, model: str, device: str = "auto", precision: str = "default", beam: int = 0,
                 workers: int = 1, threads: int = 0):
        from faster_whisper import WhisperModel

        self._m = WhisperModel(model, device=device, compute_type=precision, num_workers=workers, cpu_threads=threads)
        self.device = self._m.model.device
        self.beam = beam or (5 if self.device == "cuda" else 2)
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
