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
from collections.abc import Callable, Iterable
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


def spoken_to(text: str, listener: str | None) -> str | None:
    """למי זה נאמר, אם זה משנה את ההקראה."""
    return listener if _TO_YOU.search(text) else None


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
        """``listener`` הוא מין הלקוח ("m", "f" או None): "לך" נשמע אחרת לגבר ולאישה.

        למנוע שיש לו גם ``draft`` באותה חתימה, ו-``quick`` שונה מאפס, זה מה שרץ כשלקוח מחכה.
        """


class Mouth:
    rate = RATE

    def __init__(self, engine: Engine, folder: Path | None = None, keep: int = 100):
        self.engine, self.folder, self.keep = engine, folder, keep
        self.shelves: list[Path] = []       # הקלטות שהגיעו מוכנות עם העסק. קוראים מהן ולא כותבים אליהן
        self._memory: OrderedDict[str, np.ndarray] = OrderedDict()
        self._turns: dict[str, int] = {}
        self._pool = ThreadPoolExecutor(1, "tts")
        self._disk = ThreadPoolExecutor(1, "tts-save")
        self.drafts: dict[str, tuple] = {}                   # נאמר מהר בשיחה, ומחכה להקלטה באיכות מלאה אחריה
        self._live = 0                      # כמה משפטים של שיחות חיות ממתינים כרגע
        self.alone = False       # הקול ומודל השפה חולקים מעבד אחד, ואז בזמן שיחה לא מכינים כלום
        self.on_call: Callable[[], bool] = lambda: False      # יש עכשיו שיחה. ההכנה מראש מפנה לה את המעבד
        if folder:
            folder.mkdir(parents=True, exist_ok=True)

    def _key(self, text: str, voice: str, listener: str | None, speed: float) -> str:
        return hashlib.sha1(f"{self.engine.name}|{text}|{voice}|{spoken_to(text, listener)}|{speed:.3f}".encode()).hexdigest()[:20]

    def _shelf(self, key: str) -> Path | None:
        return next((f for s in self.shelves if (f := s / f"{key}.opus").exists()), None)

    def _file(self, key: str) -> Path | None:
        return self.folder / f"{key}.opus" if self.folder else None

    def _has(self, key: str) -> bool:
        return key in self._memory or bool(f := self._file(key)) and f.exists() or bool(self._shelf(key))

    def ready(self, text: str, voice: str, listener: str | None = None, speed: float = 1.0) -> bool:
        """האם זה כבר הוקלט, ויישמע בלי המתנה."""
        return self._has(f"{self._key(text, voice, listener, speed)}-0")

    def _recall(self, key: str) -> np.ndarray | None:
        """משפט שכבר הוקרא. אם יש לו כמה הקלטות, בכל פעם נשמעת אחרת."""
        have = [k for i in range(TAKES) if self._has(k := f"{key}-{i}")]
        if not have:
            return None
        if len(have) == 1:
            return self._load(have[0])
        turn = self._turns.get(key, random.randrange(len(have)))
        self._turns[key] = turn + 1
        return self._load(have[turn % len(have)])

    def _load(self, key: str) -> np.ndarray | None:
        if key in self._memory:
            self._memory.move_to_end(key)
            return self._memory[key]
        path, ready = self._file(key), self._shelf(key)
        path = ready or path
        if path and path.exists():
            try:
                audio = unpack(path.read_bytes())
            except (OSError, ValueError):
                if not ready:
                    path.unlink(missing_ok=True)       # קובץ שנקטע באמצע כתיבה
                return None
            self._remember(key, audio)
            return audio
        return None

    def _remember(self, key: str, audio: np.ndarray) -> None:
        self._memory[key] = audio
        while len(self._memory) > self.keep:
            self._memory.popitem(last=False)

    def _make(self, text: str, voice: str, listener: str | None, speed: float, quick: bool = False) -> np.ndarray:
        t = time.perf_counter()
        read = self.engine.draft if quick else self.engine.synthesize
        made = np.asarray(read(text, voice, listener, speed), np.float32)
        audio = resample(trim(made, self.engine.rate), self.engine.rate, self.rate)
        log.debug("הוקראו %.1f שניות תוך %.2f: %s", len(audio) / self.rate, time.perf_counter() - t, text)
        return audio

    async def say(self, text: str, voice: str, listener: str | None = None, speed: float = 1.0, keep: bool = False) -> np.ndarray:
        """``keep``: משפט כללי שיחזור בשיחות אחרות, ולכן כדאי לשמור אותו לדיסק."""
        key = self._key(text, voice, listener, speed)
        if (ready := self._recall(key)) is not None:
            return ready
        quick = bool(getattr(self.engine, "quick", 0))
        self._live += 1
        try:
            audio = await asyncio.get_running_loop().run_in_executor(self._pool, self._make, text, voice, listener, speed, quick)
        finally:
            self._live -= 1
        if keep:
            self._remember(f"{key}-0", audio)
            if quick:
                self.drafts[f"{key}-0"] = (text, voice, listener, speed)
            elif self.folder:
                self._disk.submit(self._write, f"{key}-0", audio)
        return audio

    def _write(self, key: str, audio: np.ndarray) -> None:
        """שומר לדיסק, תמיד בצד: כיווץ של משפט אחד לוקח כשלושים אלפיות שנייה, ובזמן הזה השיחות היו נתקעות."""
        if path := self._file(key):
            tmp = path.with_suffix(".tmp")
            try:
                tmp.write_bytes(pack(audio))
                tmp.replace(path)
            except OSError as e:
                log.warning("לא הצלחתי לשמור הקראה: %s", e)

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

        שיחה חיה תמיד קודמת: כל עוד יש כזאת מכינים לכל היותר משפט אחד בדקה.
        """
        made, phrases = 0, list(phrases)
        while self.drafts:
            key, what = next(iter(self.drafts.items()))
            await self._record(key, *what)
            self.drafts.pop(key, None)
        for take in range(TAKES):
            for p in phrases:
                key = f"{self._key(p.text, voice, p.listener, speed * p.pace)}-{take}"
                if take >= p.takes:
                    continue
                if self._has(key):
                    if (path := self._file(key)) and path.exists():
                        path.touch()                 # עדיין בשימוש. מה שנשאר מאחור הוא ניסוחים ישנים, ואותם prune ימחק
                    continue
                await self._record(key, p.text, voice, p.listener, speed * p.pace)
                made += 1
        return made

    async def _record(self, key: str, *what) -> None:
        loop = asyncio.get_running_loop()
        since = loop.time()
        while self._live or self.on_call() and (self.alone or loop.time() - since < 60):
            await asyncio.sleep(0.2)
        audio = await loop.run_in_executor(self._pool, self._make, *what)
        self._remember(key, audio)
        await loop.run_in_executor(self._disk, self._write, key, audio)
