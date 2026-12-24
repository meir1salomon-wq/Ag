"""מדידות מקומיות חוזרות. python -m sochen.bench --help"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np


def _times(samples: list[float]) -> dict:
    p50, p95 = np.percentile(samples, [50, 95])
    return {"p50_ms": round(float(p50) * 1000, 3), "p95_ms": round(float(p95) * 1000, 3)}


def _peak() -> float | None:
    if sys.platform not in ("linux", "darwin"):
        return None
    import resource
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(rss / (1024 if sys.platform == "linux" else 1024 ** 2), 2)


def intents(folder: Path) -> dict:
    from .brain.said import said

    path = folder / "said.bin"
    existed = path.is_file()
    start = time.perf_counter()
    book = said(path)
    elapsed = time.perf_counter() - start
    samples = []
    for _ in range(500):
        start = time.perf_counter()
        book.rank("אני רוצה לקבוע תור למחר בבוקר יש לכם משהו פנוי")
        samples.append(time.perf_counter() - start)
    return {"cache_present_at_start": existed, "load_ms": round(elapsed * 1000, 2),
            "process_peak_mib": _peak(), "rank": _times(samples), "runs": len(samples)}


def _words(text: str) -> list[str]:
    return re.findall(r"[א-תa-z0-9]+", re.sub(r"[\u0591-\u05c7'׳״\"]", "", text.lower()))


def _errors(reference: list[str], heard: list[str]) -> int:
    """מרחק עריכה ברמת המילה. שומרים שתי שורות בלבד."""
    row = list(range(len(heard) + 1))
    for i, expected in enumerate(reference, 1):
        prev, row = row, [i]
        for j, word in enumerate(heard, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (word != expected)))
    return row[-1]


def _audio(path: Path, codec: str) -> np.ndarray:
    from .audio.pcm import RATE, from_pcm, resample, to_pcm
    from .phone import g711

    with wave.open(str(path), "rb") as f:
        rate = f.getframerate()
        if f.getnchannels() != 1 or f.getsampwidth() != 2 or rate not in (8000, 16000, 24000, 32000, 44100, 48000):
            raise ValueError("נדרש WAV מונו PCM של 16 ביט בקצב דגימה נפוץ")
        if not 0 < f.getnframes() <= rate * 60:
            raise ValueError("כל הקלטה צריכה לכלול אמירה אחת באורך עד דקה")
        audio = from_pcm(f.readframes(f.getnframes()))
        if len(audio) != f.getnframes():
            raise ValueError("קובץ השמע נקטע")
    if codec != "original":
        payload = {"alaw": 8, "ulaw": 0}[codec]
        encoded = g711.encode(to_pcm(resample(audio, rate, 8000)), payload)
        audio, rate = from_pcm(g711.decode(encoded, payload)), 8000
    return resample(audio, rate, RATE)


async def speech(stt, folder: Path, codec: str) -> dict:
    """זוגות WAV ו-TXT בעלי אותו שם. הדוח מכיל נתונים מצטברים בלבד."""
    from .audio.pcm import RATE

    paths = sorted(folder.glob("*.wav"))
    if not paths:
        raise ValueError("אין קובצי wav בתיקייה")
    samples = []
    errors = words = seconds = 0
    await stt.warm()
    for i, path in enumerate(paths, 1):
        try:
            reference = _words(path.with_suffix(".txt").read_text(encoding="utf-8"))
            audio = _audio(path, codec)
        except (OSError, ValueError, EOFError, wave.Error) as exc:
            raise ValueError(f"זוג שמע ותמלול לא תקין במיקום {i}") from exc
        if not reference:
            raise ValueError(f"תמלול ריק במיקום {i}")
        start = time.perf_counter()
        heard = await stt.transcribe(audio)
        samples.append(time.perf_counter() - start)
        words += len(reference)
        errors += _errors(reference, _words(heard.text))
        seconds += len(audio) / RATE
    return {"codec": codec, "device": stt.device, "utterances": len(samples), "words": words,
            "wer_pct": round(100 * errors / words, 2), "rtf": round(sum(samples) / seconds, 4),
            "stt": _times(samples), "process_peak_mib": _peak()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="mode")
    sub.add_parser("intents").add_argument("--cache", type=Path, default=Path("data/bench"))
    audio = sub.add_parser("speech")
    audio.add_argument("folder", type=Path)
    audio.add_argument("--model", type=Path, default=Path("models/whisper-he"))
    audio.add_argument("--device", choices=["cpu", "cuda", "auto"], default="auto")
    audio.add_argument("--codec", choices=["original", "alaw", "ulaw"], default="original")
    args = parser.parse_args()
    if args.mode == "intents":
        result = intents(args.cache)
    else:
        from .stt import Whisper

        if not (args.model / "model.bin").is_file() or not (args.model / "tokenizer.json").is_file():
            parser.error("נדרש מודל Whisper מקומי עם model.bin ו-tokenizer.json")
        stt = Whisper(str(args.model.resolve()), args.device, "int8" if args.device == "cpu" else "default")
        try:
            result = asyncio.run(speech(stt, args.folder, args.codec))
        except ValueError as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
