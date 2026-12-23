"""הקול של הסוכן: מנוע דיבור מקומי, ומעליו זיכרון של משפטים שכבר הוקראו.

משפטים צפויים (פתיחה, מחירים, שאלות נפוצות, שלבי תקלה) מוקראים מראש ונשמרים לדיסק, ואז הם נשמעים מיד.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections import OrderedDict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Protocol

import numpy as np

from ..audio.pcm import trim

log = logging.getLogger("sochen.tts")


class Engine(Protocol):
    name: str
    rate: int

    def voices(self) -> list[str]: ...

    def synthesize(self, text: str, voice: str, listener: str | None, speed: float) -> np.ndarray:
        """``listener`` הוא מין הלקוח ("m", "f" או None): "לך" נשמע אחרת לגבר ולאישה."""


class Mouth:
    def __init__(self, engine: Engine, folder: Path | None = None, keep: int = 400):
        self.engine, self.rate, self.folder, self.keep = engine, engine.rate, folder, keep
        self._memory: OrderedDict[str, np.ndarray] = OrderedDict()
        self._pool = ThreadPoolExecutor(1, "tts")
        self._live = 0                      # כמה משפטים של שיחות חיות ממתינים כרגע
        if folder:
            folder.mkdir(parents=True, exist_ok=True)

    def _key(self, *parts: object) -> str:
        return hashlib.sha1("|".join(map(str, (self.engine.name, *parts))).encode()).hexdigest()[:20]

    def _load(self, key: str) -> np.ndarray | None:
        if key in self._memory:
            self._memory.move_to_end(key)
            return self._memory[key]
        path = self.folder / f"{key}.npy" if self.folder else None
        if path and path.exists():
            try:
                audio = np.load(path).astype(np.float32) / 32767.0
            except (OSError, ValueError):
                path.unlink(missing_ok=True)       # קובץ שנקטע באמצע כתיבה
                return None
            self._remember(key, audio)
            return audio
        return None

    def _remember(self, key: str, audio: np.ndarray) -> None:
        self._memory[key] = audio
        while len(self._memory) > self.keep:
            self._memory.popitem(last=False)

    def _make(self, text: str, voice: str, listener: str | None, speed: float) -> np.ndarray:
        t = time.perf_counter()
        audio = trim(np.asarray(self.engine.synthesize(text, voice, listener, speed), np.float32), self.rate)
        log.debug("הוקראו %.1f שניות תוך %.2f: %s", len(audio) / self.rate, time.perf_counter() - t, text)
        return audio

    async def say(self, text: str, voice: str, listener: str | None = None, speed: float = 1.0, keep: bool = False) -> np.ndarray:
        """``keep``: משפט כללי שיחזור בשיחות אחרות, ולכן כדאי לשמור אותו לדיסק."""
        key = self._key(text, voice, listener, speed)
        if (ready := self._load(key)) is not None:
            return ready
        self._live += 1
        try:
            audio = await asyncio.get_running_loop().run_in_executor(self._pool, self._make, text, voice, listener, speed)
        finally:
            self._live -= 1
        if keep:
            self._store(key, audio)
        return audio

    def _store(self, key: str, audio: np.ndarray) -> None:
        self._remember(key, audio)
        if self.folder:
            tmp = self.folder / f"{key}.tmp.npy"
            np.save(tmp, (np.clip(audio, -1, 1) * 32767).astype(np.int16))
            tmp.replace(self.folder / f"{key}.npy")

    def prune(self, limit_mb: int = 400) -> None:
        """מוחק את ההקראות שלא נגעו בהן הכי הרבה זמן, אם הן תופסות יותר מדי מקום."""
        files = sorted(self.folder.glob("*.npy"), key=lambda p: p.stat().st_mtime, reverse=True) if self.folder else []
        total = 0
        for f in files:
            total += f.stat().st_size
            if total > limit_mb * 1_000_000:
                f.unlink(missing_ok=True)

    async def prepare(self, phrases: Iterable[tuple[str, str | None]], voice: str, speed: float = 1.0) -> int:
        """מקריא מראש ושומר. שיחה חיה תמיד קודמת: ההכנה מחכה לה בין משפט למשפט."""
        made = 0
        for text, listener in phrases:
            key = self._key(text, voice, listener, speed)
            if key in self._memory or self.folder and (self.folder / f"{key}.npy").exists():
                continue
            while self._live:
                await asyncio.sleep(0.2)
            self._store(key, await asyncio.get_running_loop().run_in_executor(self._pool, self._make, text, voice, listener, speed))
            made += 1
        return made
