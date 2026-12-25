"""תמלול עברית מקומי: Whisper שאומן על עברית על ידי ivrit.ai.

בלי כרטיס מסך המודל קורא רק את אורך המשפט, ולא חצי דקה שרובה שקט. זה מה שמאפשר למודל המדויק לענות בזמן גם במחשב חלש.
כשהתוצאה נשמעת כמו תקיעה או ניחוש, אותו משפט נקרא שוב בנחת.
"""

from __future__ import annotations

import asyncio
import ctypes
import importlib.util
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .audio.pcm import RATE
from .hebrew.parse import number_words

log = logging.getLogger("sochen.stt")

_FULL = 30.0                 # השניות שעליהן המודל אומן
# חלון קצר: לפחות כמה שניות, וכמה שקט אחרי הדיבור. חלון גדול מדייק יותר, אז לוקחים את הגדול ביותר שהמחשב מספיק לקרוא בזמן
_WINDOWS = (10.0, 5.0), (7.0, 3.0), (4.0, 1.5)
_IN_TIME = 0.55              # שניות לקריאה אחת. עד אז הלקוח עוד לא מרגיש שמחכים
_SURE, _LOST = -0.7, -1.2    # מתחת לראשון שווה לשמוע שוב, ומתחת לשני זה ניחוש


@dataclass
class Heard:
    text: str
    no_speech: float = 0.0       # הסיכוי שזה בכלל לא דיבור
    logprob: float = 0.0         # כמה המודל בטוח במילים
    took: float = 0.0            # שניות עיבוד
    others: tuple[str, ...] = ()       # מה עוד זה יכול היה להיות, מהסביר לפחות


class Dropped(Exception):
    """הלקוח המשיך לדבר, ואין טעם לסיים את התמלול של ההתחלה."""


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


def window(seconds: float, size: tuple[float, float] = _WINDOWS[-1]) -> float:
    """כמה שניות המודל יקרא בשביל משפט באורך הזה."""
    return min(_FULL, max(size[0], seconds + size[1]))


def looped(text: str) -> bool:
    """המודל נתקע: אותו רצף שלוש פעמים. "כן כן כן" הוא דיבור רגיל, ו"תודה רבה ותודה רבה ותודה רבה" כבר לא."""
    words = [re.sub(r"^ו(?=[א-ת]{3})", "", w) for w in re.findall(r"[א-תA-Za-z0-9]+", text)]
    for size in range(1, 9):
        need = 5 if size == 1 else 3
        run = 0
        for a, b in zip(words, words[size:], strict=False):
            run = run + 1 if a == b else 0
            if run >= size * (need - 1):
                return True
    return False


def single(text: str, seconds: float) -> str:
    """בתשובה של מילה אחת המודל ממלא את השקט שאחריה: "לא. לא. לא. לא.". כל הטקסט הוא אותו דבר שוב ושוב, אז זה נאמר פעם אחת.

    בספרות חזרה היא מידע ("חמש חמש"), ולכן משאירים כמה שאפשר להספיק לומר בזמן הזה.
    """
    words = text.split()
    bare = [re.sub(r"[^א-תa-zA-Z0-9]", "", w) for w in words]
    for n in range(1, min(4, len(words) // 2) + 1):
        if all(b == bare[i % n] for i, b in enumerate(bare[:-1])) and bare[(len(bare) - 1) % n].startswith(bare[-1]):       # המילה האחרונה יכולה להיחתך
            fits = max(1, int((seconds - 0.4) / 0.25 / n)) if number_words(" ".join(bare[:n])) or bare[0].isdigit() else 1
            return " ".join(words[:n * min(fits, len(words) // n)])
    return text


def once(text: str) -> str:
    """בחלון קצר המודל לפעמים כותב משפט פעמיים. חזרה של רצף מילים לא משנה את הכוונה, אז משאירים אותו פעם אחת. ספרות לא נוגעים."""
    words, i = text.split(), 0
    bare = [re.sub(r"[^א-תa-zA-Z0-9]", "", w) for w in words]
    while i < len(words):
        for n in range(min(14, (len(words) - i) // 2), 0, -1):
            first = bare[i: i + n]
            if first == bare[i + n: i + 2 * n] and (n > 1 or len(first[0]) > 3) and not number_words(" ".join(first)):
                del words[i: i + n], bare[i: i + n]
                break
        else:
            i += 1
    return " ".join(words)


class Whisper:
    def __init__(self, model: str, device: str = "auto", precision: str = "default", beam: int = 0,
                 workers: int = 1, threads: int = 0, short: bool | None = None):
        """``short``: לקרוא רק את אורך המשפט. None = רק כשאין כרטיס מסך, כי עם כרטיס גם חלון מלא מהיר."""
        from faster_whisper import WhisperModel

        for self.device in (options := _devices(device)):
            last = self.device == options[-1]
            if self.device == "cuda":
                _cuda_libs()
            try:
                kind = precision if self.device == device or len(options) == 1 else "int8" if self.device == "cpu" else "default"
                self._m = WhisperModel(model, device=self.device, compute_type=kind, num_workers=workers, cpu_threads=threads)
                self.beam = beam or {"cuda": 5, "mps": 3}.get(self.device, 2)
                self.short = self.device != "cuda" if short is None else short
                self._words()
                if not last:
                    self._transcribe(np.zeros(RATE, np.float32), "")        # ספרייה חסרה מתגלה רק בחישוב הראשון
                break
            except (RuntimeError, ValueError) as e:
                if last:
                    raise
                log.warning("התמלול לא עובד על %s, עוברים ל-%s: %s", self.device, options[options.index(self.device) + 1], e)
        self.size = _WINDOWS[-1]
        self._pool = ThreadPoolExecutor(workers, "stt")
        self.workers = workers

    def _words(self) -> None:
        """המילון של המודל, ומה שאסור לו לכתוב: סימנים שהם לא דיבור."""
        from faster_whisper.tokenizer import Tokenizer
        from faster_whisper.transcribe import get_suppressed_tokens
        self._tok = Tokenizer(self._m.hf_tokenizer, self._m.model.is_multilingual, task="transcribe", language="he")
        self._quiet = list(get_suppressed_tokens(self._tok, [-1]))

    # ---- קריאה אחת של המודל

    def _read(self, audio: np.ndarray, seconds: float) -> Any:
        """מה שהמודל שומע בחלון באורך הזה."""
        frames = round(seconds * 100)
        room = np.zeros(max(0, round(seconds * RATE) - len(audio)), np.float32)
        features = self._m.feature_extractor(np.concatenate([audio, room]), padding=0)[:, :frames]
        if features.shape[1] < frames:
            features = np.pad(features, ((0, 0), (0, frames - features.shape[1])))
        return self._m.encode(np.ascontiguousarray(features))

    def _write(self, sound: Any, prompt: list[int], limit: int, heat: float = 0.0) -> Heard:
        how = {"beam_size": 1, "num_hypotheses": 5, "sampling_topk": 0, "sampling_temperature": heat} if heat else \
              {"beam_size": self.beam, "num_hypotheses": self.beam}
        r = self._m.model.generate(sound, [prompt], max_length=min(self._m.max_length, len(prompt) + limit), return_scores=True, return_no_speech_prob=True,
                                   suppress_blank=True, suppress_tokens=self._quiet, **how)[0]
        found = sorted(((s, self._tok.decode(ids).strip()) for ids, s in zip(r.sequences_ids, r.scores, strict=True)), reverse=True)
        texts = list(dict.fromkeys(t for _, t in found))
        return Heard(texts[0], r.no_speech_prob, found[0][0], others=tuple(texts[1:]))

    def _transcribe(self, audio: np.ndarray, hint: str, gone: threading.Event | None = None) -> Heard:
        t = time.perf_counter()
        out: list[Heard] = []
        audio = np.asarray(audio, np.float32)
        for at in range(0, max(1, len(audio)), round(_FULL * RATE)):
            part = audio[at: at + round(_FULL * RATE)]
            if len(part) >= RATE // 10 or not at:
                out.append(self._one(part, hint, gone))
        said = [h for h in out if h.text] or out[:1]
        return Heard(" ".join(h.text for h in said).strip(), min(h.no_speech for h in said), min(h.logprob for h in said),
                     time.perf_counter() - t, said[0].others if len(said) == 1 else ())

    def _one(self, audio: np.ndarray, hint: str, gone: threading.Event | None) -> Heard:
        seconds = len(audio) / RATE
        prompt = self._m.get_prompt(self._tok, [], without_timestamps=True, hotwords=hint or None)
        limit = round(24 + 14 * seconds)                   # אף אחד לא מדבר מהר מזה. מודל שנתקע נעצר כאן
        best = Heard("", 1.0, -9.0)
        full = not self.short or window(seconds, self.size) >= _FULL
        tries = [(_FULL, 0.0), (_FULL, 0.4)] if full else [(first := window(seconds, self.size), 0.0), (min(_FULL, max(first + 3, seconds + 6)), 0.0)]
        for i, (size, heat) in enumerate(tries):
            if gone and gone.is_set():
                raise Dropped
            if not i or size != tries[i - 1][0]:
                sound = self._read(audio, size)
            if gone and gone.is_set():
                raise Dropped
            got = self._write(sound, prompt, limit, heat)
            if got.logprob >= _LOST:                       # ניחוש שחוזר על עצמו הוא רעש, ולא תשובה
                got = replace(got, text=single(got.text, seconds), others=tuple(single(t, seconds) for t in got.others))
            stuck = looped(got.text)
            if not stuck and got.logprob > best.logprob or not i:
                best = got
            if not stuck and got.logprob >= (_LOST if full else _SURE) or got.no_speech > 0.6 and got.logprob < _LOST:
                break
        if looped(best.text):
            return Heard("", best.no_speech, -9.0)
        text = once(best.text)
        return Heard(text, best.no_speech, best.logprob, others=tuple(t for t in dict.fromkeys(map(once, best.others)) if t != text and not looped(t)))

    # ---- ממשק

    async def transcribe(self, audio: np.ndarray, hint: str = "") -> Heard:
        """``audio`` ב-16k. ``hint``: מילים שסביר שייאמרו, כמו שמות המוצרים של העסק. ביטול המשימה עוצר גם את החישוב."""
        gone = threading.Event()
        try:
            return await asyncio.get_running_loop().run_in_executor(self._pool, self._transcribe, audio, hint, gone)
        except asyncio.CancelledError:
            gone.set()
            raise

    async def warm(self) -> None:
        """קריאה ראשונה, ובה גם מודדים את המחשב ובוחרים את החלון."""
        await self.transcribe(np.zeros(RATE, np.float32))
        if self.short:
            await asyncio.get_running_loop().run_in_executor(self._pool, self._fit)

    def _fit(self) -> None:
        quiet = np.zeros(RATE, np.float32)
        for self.size in _WINDOWS:
            t = time.perf_counter()
            self._read(quiet, self.size[0])
            if (took := time.perf_counter() - t) <= _IN_TIME:
                break
        log.info("התמלול קורא %.0f שניות בכל פעם (%.2f שנ')", self.size[0], took)
