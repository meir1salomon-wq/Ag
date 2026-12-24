"""הקול של הסוכן: מנוע דיבור מקומי, ומעליו זיכרון של משפטים שכבר הוקראו.

משפטים צפויים (פתיחה, מחירים, שאלות נפוצות, שלבי תקלה) מוקראים מראש ונשמרים לדיסק, ואז הם נשמעים מיד.
משפטים שנאמרים הרבה מוקלטים כמה פעמים. אדם לא אומר "איך אפשר לעזור?" פעמיים בדיוק באותה מנגינה.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import re
import time
from collections import OrderedDict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from ..audio.pack import RATE, pack, unpack
from ..audio.pcm import resample, trim

log = logging.getLogger("sochen.tts")

TAKES = 3
# מילים שנשמעות אחרת לגבר ולאישה: "לך", "שלך", "רצית". משפט בלעדיהן מוקלט פעם אחת לכולם
_TO_YOU = re.compile(r"[א-ת]ך(?![א-ת])|[א-ת]{2}ת(?![א-ת])")


@dataclass(frozen=True)
class Phrase:
    """משפט להקראה מראש."""
    text: str
    listener: str | None = None
    pace: float = 1.0
    takes: int = 1


class Engine(Protocol):
    name: str
    rate: int

    def voices(self) -> list[str]: ...

    def synthesize(self, text: str, voice: str, listener: str | None, speed: float) -> np.ndarray:
        """``listener`` הוא מין הלקוח ("m", "f" או None): "לך" נשמע אחרת לגבר ולאישה."""


class Mouth:
    rate = RATE

    def __init__(self, engine: Engine, folder: Path | None = None, keep: int = 100):
        self.engine, self.folder, self.keep = engine, folder, keep
        self._memory: OrderedDict[str, np.ndarray] = OrderedDict()
        self._turns: dict[str, int] = {}
        self._pool = ThreadPoolExecutor(1, "tts")
        self._live = 0                      # כמה משפטים של שיחות חיות ממתינים כרגע
        if folder:
            folder.mkdir(parents=True, exist_ok=True)

    def _key(self, text: str, voice: str, listener: str | None, speed: float) -> str:
        who = listener if _TO_YOU.search(text) else None
        return hashlib.sha1(f"{self.engine.name}|{text}|{voice}|{who}|{speed:.3f}".encode()).hexdigest()[:20]

    def _file(self, key: str) -> Path | None:
        return self.folder / f"{key}.opus" if self.folder else None

    def _has(self, key: str) -> bool:
        return key in self._memory or bool(f := self._file(key)) and f.exists()

    def _recall(self, key: str) -> np.ndarray | None:
        """משפט שכבר הוקרא. אם יש לו כמה הקלטות, בכל פעם נשמעת אחרת."""
        have = [k for i in range(TAKES) if self._has(k := f"{key}-{i}")]
        if not have:
            return None
        turn = self._turns.get(key, random.randrange(len(have)))
        self._turns[key] = turn + 1
        return self._load(have[turn % len(have)])

    def _load(self, key: str) -> np.ndarray | None:
        if key in self._memory:
            self._memory.move_to_end(key)
            return self._memory[key]
        path = self._file(key)
        if path and path.exists():
            try:
                audio = unpack(path.read_bytes())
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
        made = np.asarray(self.engine.synthesize(text, voice, listener, speed), np.float32)
        audio = resample(trim(made, self.engine.rate), self.engine.rate, self.rate)
        log.debug("הוקראו %.1f שניות תוך %.2f: %s", len(audio) / self.rate, time.perf_counter() - t, text)
        return audio

    async def say(self, text: str, voice: str, listener: str | None = None, speed: float = 1.0, keep: bool = False) -> np.ndarray:
        """``keep``: משפט כללי שיחזור בשיחות אחרות, ולכן כדאי לשמור אותו לדיסק."""
        key = self._key(text, voice, listener, speed)
        if (ready := self._recall(key)) is not None:
            return ready
        self._live += 1
        try:
            audio = await asyncio.get_running_loop().run_in_executor(self._pool, self._make, text, voice, listener, speed)
        finally:
            self._live -= 1
        if keep:
            self._store(f"{key}-0", audio)
        return audio

    def _store(self, key: str, audio: np.ndarray) -> None:
        self._remember(key, audio)
        if path := self._file(key):
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(pack(audio))
            tmp.replace(path)

    def prune(self, limit_mb: int = 400) -> None:
        """מוחק את ההקראות שלא היה בהן צורך הכי הרבה זמן, אם הן תופסות יותר מדי מקום."""
        files = sorted(self.folder.glob("*.opus"), key=lambda p: p.stat().st_mtime, reverse=True) if self.folder else []
        total = 0
        for f in files:
            total += f.stat().st_size
            if total > limit_mb * 1_000_000:
                f.unlink(missing_ok=True)

    async def prepare(self, phrases: Iterable[Phrase], voice: str, speed: float = 1.0) -> int:
        """מקריא מראש ושומר: קודם כל המשפטים פעם אחת, ואז הקלטות נוספות של מה שנאמר הרבה.

        שיחה חיה תמיד קודמת: ההכנה מחכה לה בין משפט למשפט.
        """
        made, phrases = 0, list(phrases)
        for take in range(TAKES):
            for p in phrases:
                key = f"{self._key(p.text, voice, p.listener, speed * p.pace)}-{take}"
                if take >= p.takes:
                    continue
                if self._has(key):
                    if path := self._file(key):
                        path.touch()                 # עדיין בשימוש. מה שנשאר מאחור הוא ניסוחים ישנים, ואותם prune ימחק
                    continue
                while self._live:
                    await asyncio.sleep(0.2)
                audio = await asyncio.get_running_loop().run_in_executor(
                    self._pool, self._make, p.text, voice, p.listener, speed * p.pace)
                self._store(key, audio)
                made += 1
        return made
