"""ההתקנה: מורידה את שלושת המודלים, כותבת הגדרות שמתאימות למחשב, ומודדת כמה מהר הסוכן עונה.

אותה התקנה רצה גם מלוח הבקרה וגם משורת הפקודה. כל שלב מדווח התקדמות דרך ``tell``.
הורדה שנקטעה ממשיכה מאותה נקודה, וקובץ שהגיע פגום מזוהה ויורד שוב.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import httpx

from . import cores
from .brain import meaning, wiki
from .config import Config
from .engine import tune, voice_of
from .machine import Choice, Machine, choose, detect
from .shrink import shrink

log = logging.getLogger("sochen.setup")

HUB = "https://huggingface.co"
OLLAMA_PAGE = "https://ollama.com/download"


@dataclass(frozen=True)
class Source:
    repo: str
    revision: str
    files: tuple[str, ...]
    size: float                    # GB, להערכה לפני ההורדה
    proof: str                     # קובץ שקיומו אומר שההורדה הושלמה
    kind: str = "models"           # models | datasets

    @property
    def where(self) -> str:
        return self.repo if self.kind == "models" else f"{self.kind}/{self.repo}"


EARS = Source("ivrit-ai/whisper-large-v3-turbo-ct2", "72ad623a37947395efcc3933132353790e5a12f5", ("*",), 1.6, "model.bin")
# רק מה שנחוץ לעברית. בלי מודל ההגייה המקורי (1.2 ג'יגה) וכלי השפות האחרות
VOICE = Source("notmax123/BlueV3-onnx", "e9fbcd90b01e0f265c176ce00533bb14fc329944",
               ("onnx/[!r]*", "voices/*"), 0.4, "onnx/vector_estimator.onnx")
# איך קוראים כל מילה. גרסה מכווצת של אותו מודל: פחות מאלפית המילים נקראת אחרת, ברבע מהזיכרון והזמן
READING = Source("notmax123/RenikudPlus", "679c56ca449d41873fb8ff7711ddf7563d28198f", ("model_int8.onnx",), 0.3, "model_int8.onnx")


# מודל השפה למנוע הפנימי. Gemma 4 של גוגל, בגרסה שאומנה מראש לעבוד מכווצת
_QAT = "unsloth/gemma-4-{}-it-qat-GGUF"
BRAINS = {k: Source(_QAT.format(n), rev, (f"gemma-4-{n}-it-qat-UD-Q4_K_XL.gguf",), size, f"gemma-4-{n}-it-qat-UD-Q4_K_XL.gguf") for k, n, rev, size in (
    ("e2b", "E2B", "66a399f68ddd113b06dff02fca9523e55465d11d", 2.6), ("e4b", "E4B", "8c5a9e4fd5482e2be20fe0bf013b4c262a8f4265", 4.2))}
BRAIN_FOLDER = "models/brain"
# ויקיפדיה בעברית, החלק עם הערכים הגדולים. ממנה נבנה ספר קטן, כדי שהמודל לא ינחש עובדות
BOOK = Source("wikimedia/wikipedia", "b04c8d1ceb2f5cd4588862100d08de323dccfbaa", ("20231101.he/train-00000-of-00004.parquet",), 0.35,
              "20231101.he/train-00000-of-00004.parquet", "datasets")
KNOWLEDGE = "models/knowledge/wiki.db"
# משווה משפטים לפי המשמעות שלהם. BGE-M3 (רישיון MIT), בגרסה מכווצת. אחרי ההורדה נשארת ממנו רק העברית
MEANING = Source("Xenova/bge-m3", "4de13258303883538bd53b696b452bf8099f0858", ("onnx/model_quantized.onnx", "tokenizer.json"), 0.6, "onnx/model_quantized.onnx")
MEANING_FOLDER = "models/meaning"
FAST = 13.0                        # כמה חלקי מילה בשנייה המודל הקטן צריך לכתוב כדי שהגדול, שכותב בחצי מהקצב, עוד יספיק לדבר ברצף


class SetupError(RuntimeError):
    """תקלה בהתקנה, בניסוח שאפשר להבין ולפעול לפיו."""


@dataclass
class Step:
    id: str
    title: str
    state: str = "waiting"         # waiting | working | done | failed
    note: str = ""
    done: int = 0                  # בתים
    total: int = 0


@dataclass
class Speed:
    """כמה זמן לוקח לכל חלק, בשניות, וכמה הלקוח מחכה בסוף."""
    hear: float = 0.0
    think: float = 0.0
    speak: float = 0.0
    heard: str = ""                # מה הסוכן שמע כשהוא הקשיב לעצמו
    clear: bool = True             # האם מה ששמע דומה למה שנאמר
    rate: float = 0.0              # חלקי מילה בשנייה. דיבור רציף צריך בערך שישה
    light: bool = False            # המצב הקל: כמעט כל משפט הוקלט מראש, אז מחכים רק להקשבה

    @property
    def total(self) -> float:
        return round(self.hear + (0 if self.light else self.think + self.speak), 2)

    @property
    def wait(self) -> str:
        """הזמן עד התשובה, במילים."""
        return "פחות מחצי שנייה" if self.total < 0.45 else "שנייה בערך" if 0.8 <= self.total < 1.2 else f"{self.total:.1f} שניות בערך"

    @property
    def verdict(self) -> str:
        if self.total <= 1.3:
            return "זה מהיר. כדאי לנסות עכשיו שיחה אמיתית, גם מהטלפון."
        if self.total <= 3.2 and self.rate:
            return "טוב. יש רגע של מחשבה לפני תשובה, כמו אצל בן אדם."
        if self.total <= 2.5:
            return "סביר. תהיה השהיה קטנה לפני כל תשובה." if self.light else "סביר. תהיה השהיה קטנה לפני תשובות שלא הוכנו מראש."
        return "איטי לשיחת טלפון. בצ'אט זה עובד טוב, ולשיחות קוליות כדאי מחשב עם כרטיס מסך של NVIDIA או מק חדש."


# ------------------------------------------------------------------ הורדה

async def _tree(http: httpx.AsyncClient, src: Source) -> list[dict]:
    r = await http.get(f"/api/{src.kind}/{src.repo}/tree/{src.revision}", params={"recursive": "true"})
    if r.status_code in (401, 403, 404):
        raise SetupError(f"המודל {src.repo} לא נמצא. ייתכן שהוא הוסר או שונה, וצריך לעדכן את התוכנה.")
    r.raise_for_status()
    return [f for f in r.json() if f["type"] == "file" and any(fnmatch(f["path"], p) for p in src.files) and not f["path"].startswith(".")]


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


async def _fetch(http: httpx.AsyncClient, url: str, target: Path, size: int, sha: str, got: Callable[[int], None]) -> None:
    part = target.with_name(target.name + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        have = part.stat().st_size if part.exists() else 0
        try:
            if have < size or not size:
                headers = {"Accept-Encoding": "identity", **({"Range": f"bytes={have}-"} if have else {})}
                async with http.stream("GET", url, headers=headers, follow_redirects=True) as r:
                    r.raise_for_status()
                    if have and r.status_code != 206:           # השרת לא ממשיך מאמצע, אז מתחילים מחדש
                        got(-have)
                        have = 0
                    with part.open("ab" if have else "wb") as f:
                        async for chunk in r.aiter_raw():
                            f.write(chunk)
                            got(len(chunk))
            if size and part.stat().st_size != size or sha and await asyncio.to_thread(_digest, part) != sha:
                got(-part.stat().st_size)
                part.unlink()
                raise SetupError(f"הקובץ {target.name} הגיע פגום.")
            part.replace(target)
            return
        except (httpx.HTTPError, SetupError) as e:
            if attempt == 5:
                raise SetupError(f"ההורדה של {target.name} נכשלה ({e or type(e).__name__}). בדקו את החיבור לאינטרנט ונסו שוב, היא תמשיך מאותה נקודה.") from e
            log.warning("ההורדה של %s נקטעה: %r. מנסים שוב.", target.name, e)
            await asyncio.sleep(min(2 ** attempt, 15))


async def download(src: Source, folder: Path, step: Step, tell: Callable[[], None], hub: str = "") -> None:
    async with httpx.AsyncClient(base_url=hub or os.environ.get("HF_ENDPOINT") or HUB, timeout=httpx.Timeout(60, connect=20), follow_redirects=True) as http:
        try:
            files = await _tree(http, src)
        except httpx.HTTPError as e:
            raise SetupError(f"אין גישה ל-{http.base_url.host}, שממנו יורדים המודלים. בדקו את החיבור לאינטרנט.") from e
        step.total = sum(f["size"] for f in files)
        step.done = 0

        def got(n: int) -> None:
            step.done += n
            tell()

        for f in sorted(files, key=lambda f: f["size"]):
            target, sha = folder / f["path"], (f.get("lfs") or {}).get("oid", "")
            if not target.resolve().is_relative_to(folder.resolve()):
                raise SetupError(f"רשימת הקבצים של {src.repo} לא תקינה.")
            if target.exists() and target.stat().st_size == f["size"]:
                got(f["size"])
                continue
            part = target.with_name(target.name + ".part")
            if part.exists():
                got(part.stat().st_size)
            await _fetch(http, f"/{src.where}/resolve/{src.revision}/{f['path']}", target, f["size"], sha, got)


# ------------------------------------------------------------------ Ollama

def ollama_exe() -> str:
    """איפה Ollama מותקן, גם אם החלון הנוכחי נפתח לפני שהותקן."""
    places = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe", Path("/Applications/Ollama.app/Contents/Resources/ollama"),
              Path("/opt/homebrew/bin/ollama"), Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]
    return shutil.which("ollama") or next((str(p) for p in places if p.is_file()), "")


async def ollama_up(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=4, trust_env=False) as http:
            return (await http.get(f"{url.rstrip('/')}/api/version")).status_code == 200
    except httpx.HTTPError:
        return False


def _installer(m: Machine) -> list[str]:
    """הפקודה שמתקינה את Ollama, או ריק אם צריך לעשות את זה ביד."""
    if m.system == "windows" and shutil.which("winget"):
        return ["winget", "install", "--id", "Ollama.Ollama", "-e", "--silent", "--accept-source-agreements", "--accept-package-agreements"]
    if m.system == "mac" and shutil.which("brew"):
        return ["brew", "install", "--cask", "ollama"]
    if m.system == "linux" and hasattr(os, "geteuid") and os.geteuid() == 0 and shutil.which("curl"):
        return ["sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"]
    return []


async def ollama_ready(cfg: Config, m: Machine, step: Step, tell: Callable[[], None]) -> None:
    """מוודא שתוכנת Ollama מותקנת ופועלת."""
    url = cfg.llm.url
    if await ollama_up(url):
        return
    if not ollama_exe():
        command = _installer(m)
        by_hand = (f"צריך להתקין את Ollama, התוכנה החינמית שמריצה את המודל. מורידים מ-{OLLAMA_PAGE}, מתקינים, וחוזרים לכאן."
                   + (" ב-Linux: curl -fsSL https://ollama.com/install.sh | sh" if m.system == "linux" else ""))
        if not command:
            raise SetupError(by_hand)
        step.note = "מתקין את Ollama, התוכנה שמריצה את המודל"
        tell()
        done = await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, errors="replace")
        if done.returncode and not ollama_exe():
            log.error("התקנת Ollama נכשלה: %s", (done.stdout + done.stderr)[-800:])
            raise SetupError(by_hand)
    if not await ollama_up(url):
        step.note = "מפעיל את Ollama"
        tell()
        if not await ollama_start(url):
            raise SetupError("Ollama מותקן אבל לא עונה. הפעילו אותו ידנית ונסו שוב.")


async def ollama_start(url: str) -> bool:
    """מפעיל את Ollama ברקע, אם הוא מותקן ולא פועל. הוא ממשיך לרוץ גם אחרי שהסוכן נסגר."""
    if await ollama_up(url):
        return True
    if not (exe := ollama_exe()):
        return False
    quiet: dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        quiet["creationflags"] = 0x08000208               # בלי חלון, ובנפרד מהתהליך הזה
    else:
        quiet["start_new_session"] = True
    subprocess.Popen([exe, "serve"], **quiet)
    for _ in range(40):
        await asyncio.sleep(0.5)
        if await ollama_up(url):
            return True
    return False


async def pull(url: str, model: str, step: Step, tell: Callable[[], None]) -> bool:
    """מוריד מודל דרך Ollama. False אם אין מודל בשם הזה."""
    parts: dict[str, tuple[int, int]] = {}
    async with httpx.AsyncClient(base_url=url.rstrip("/"), timeout=httpx.Timeout(None, connect=10), trust_env=False) as http:
        for attempt in range(4):
            try:
                async with http.stream("POST", "/api/pull", json={"model": model, "stream": True}) as r:
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        d = json.loads(line)
                        if error := str(d.get("error") or ""):
                            if re.search(r"not (?:exist|found)|invalid model|manifest unknown", error):
                                return False
                            raise SetupError(f"Ollama לא הצליח להוריד את {model}: {error[:200]}")
                        if d.get("total"):
                            parts[d.get("digest", "")] = (d.get("completed", 0), d["total"])
                            step.done, step.total = (sum(x) for x in zip(*parts.values()))
                            tell()
                        if d.get("status") == "success":
                            return True
            except (httpx.HTTPError, SetupError) as e:
                if attempt == 3:
                    raise SetupError(f"ההורדה של {model} נקטעה. בדקו את החיבור לאינטרנט ונסו שוב, היא תמשיך מאותה נקודה.") from e
                await asyncio.sleep(3)
    raise SetupError(f"ההורדה של {model} לא הסתיימה. נסו שוב.")


async def installed(url: str) -> list[str]:
    async with httpx.AsyncClient(timeout=10, trust_env=False) as http:
        r = await http.get(f"{url.rstrip('/')}/api/tags")
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models") or []]


# ------------------------------------------------------------------ הגדרות

_TEMPLATE = """# ההגדרות של הסוכן במחשב הזה. נוצר בהתקנה, ואפשר לשנות כל שורה. ההסבר המלא: docs/settings.md

llm:                            # המודל שמנסח תשובות
{brain}

stt:                            # התמלול
  device: {device}
  precision: {precision}

calls:
  limit: {limit}                      # כמה שיחות במקביל. כל שיחה נוספת מאטה את התשובות

# קו טלפון. מסירים את הסולמיות וממלאים את מה שקיבלתם מהספק. ההסבר: docs/phone.md
# phone:
#   - name: הקו הראשי
#     server: sip.example.co.il
#     user: "0771234567"
#     password: "הסיסמה מהספק"
#     business: studio-liba       # שם התיקייה של העסק שעונה בקו
"""


_BRAIN = "  kind: ollama\n  url: http://127.0.0.1:11434\n  model: {}"
_INSIDE = "  kind: builtin                 # המנוע הפנימי, על המעבד. מודל אחר: sochen setup --model e2b או e4b\n  model: {}"
_LIGHT = "  kind: none                    # המצב הקל, בלי מודל שפה. להוספת מודל: sochen setup --model gemma4:e4b"


def write_config(cfg: Config, model: str, device: str, precision: str) -> None:
    """קובץ הגדרות חדש, או עדכון של הקיים בלי לגעת במה שהמשתמש שינה והוסיף. ``model`` ריק הוא המצב הקל."""
    if not cfg.file.exists():
        inside = cfg.llm.kind == "builtin"
        brain = (_INSIDE if inside else _BRAIN).format(model) if model else _LIGHT
        cfg.calls.limit = 1 if inside else 2                 # על המעבד המודל מדבר עם אדם אחד בכל פעם
        cfg.file.write_text(_TEMPLATE.format(brain=brain, device=device, precision=precision, limit=cfg.calls.limit), encoding="utf-8")
        return
    from ruamel.yaml import YAML
    y = YAML()
    y.preserve_quotes, y.width = True, 4096
    data = y.load(cfg.file.read_text(encoding="utf-8")) or {}
    llm = data.setdefault("llm", {})
    if model:
        llm["model"] = model
    if llm.get("kind", "ollama") != cfg.llm.kind:
        llm["kind"] = cfg.llm.kind
    if cfg.llm.kind == "builtin" and cfg.llm.threads:
        llm["threads"] = cfg.llm.threads
    stt = data.setdefault("stt", {})
    stt.setdefault("device", device)
    stt.setdefault("precision", precision)
    tmp = cfg.file.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        y.dump(data, f)
    tmp.replace(cfg.file)


# ------------------------------------------------------------------ מדידה

_TEST = "שלום, אני מתעניינת בשיעור ניסיון. כמה זה עולה, ומתי אפשר לבוא?"


async def measure(llm: Any, stt: Any, mouth: Any, business: Any) -> Speed:
    """שיחה קטנה של הסוכן עם עצמו: הוא אומר משפט, מקשיב לו, ועונה עליו. ככה רואים שהכול עובד יחד."""
    from .audio.pcm import RATE, resample
    from .brain.free import talk_prompt
    from .brain.prompt import system_prompt

    out = Speed(light=llm is None)
    if mouth and stt:
        voice = mouth.engine.voices()[0]
        audio = await mouth.say(_TEST, voice)
        heard = await stt.transcribe(resample(audio, mouth.rate, RATE), "")
        said, got = (set(re.findall(r"[א-ת]{2,}", x)) for x in (_TEST, heard.text))
        out.heard, out.hear = heard.text, round(heard.took, 2)
        out.clear = len(said & got) >= 0.6 * len(said)
    if mouth:
        t = time.perf_counter()
        await mouth.say(f"בדקתי, וזה מסתדר. מתחילים ב-{time.localtime().tm_min + 61} שקלים.", mouth.engine.voices()[0])
        out.speak = round(time.perf_counter() - t, 2)
    if llm:
        system = talk_prompt(business, bool(getattr(llm, "voice", None))) if business.free else system_prompt(business)
        await llm.read(system)
        talk = [{"role": "system", "content": system}, {"role": "user", "content": _TEST}]
        await llm.warm(talk)
        talk += [{"role": "assistant", "content": "שיעור ניסיון עולה 60 שקלים. מתי נוח לך?"}, {"role": "user", "content": "אחרי העבודה. זה מתאים לכאבי גב?"}]
        t, text, count, first = time.perf_counter(), "", 0, 0.0
        async for piece in llm.stream(talk, max_tokens=60):
            text, count, first = text + piece, count + 1, first or time.perf_counter()
            if not out.think and re.search(r"[א-ת]{2}[^.?!]{12,}[.?!,]", text):         # המשפט הראשון כבר יכול להישמע
                out.think = round(time.perf_counter() - t, 2)
        out.think = out.think or round(time.perf_counter() - t, 2)
        out.rate = round((count - 1) / max(0.01, time.perf_counter() - first), 1) if count > 8 else 0.0
    return out


def _pages(file: Path) -> Iterator[tuple[str, str]]:
    import pyarrow.parquet as pq
    with pq.ParquetFile(file) as f:
        for b in f.iter_batches(500, columns=["title", "text"]):
            yield from zip(b["title"].to_pylist(), b["text"].to_pylist(), strict=True)


# ------------------------------------------------------------------ הכול יחד

@dataclass
class Setup:
    cfg: Config
    tell: Callable[[], None] = lambda: None
    machine: Machine | None = None
    choice: Choice | None = None
    model: str = ""                                      # המשתמש בחר מודל בעצמו
    hub: str = ""
    speed: Speed | None = None
    error: str = ""
    running: bool = False
    steps: list[Step] = field(default_factory=lambda: [
        Step("ears", "השמיעה: מבין עברית מדוברת"), Step("voice", "הקול: מדבר עברית"),
        Step("brain", "הראש: מנסח תשובות"), Step("check", "בדיקה: שיחה קצרה עם עצמו")])
    _last: float = 0.0

    def look(self) -> None:
        self.machine = self.machine or detect(self.cfg.home)
        self.choice = self.choice or choose(self.machine)

    def step(self, sid: str) -> Step:
        return next(s for s in self.steps if s.id == sid)

    @property
    def models(self) -> list[str]:
        return [self.model] if self.model else self.choice.models

    def folder(self, sid: str) -> Path:
        return self.cfg.path(self.cfg.stt.model if sid == "ears" else self.cfg.voice.folder)

    def missing(self) -> list[str]:
        """אילו קבצים עוד לא ירדו. המודל של Ollama נבדק בנפרד, מול Ollama עצמו."""
        need = (("ears", self.folder("ears"), EARS), ("voice", self.folder("voice"), VOICE), ("voice", self.folder("voice") / "reading", READING))
        out = [sid for sid, folder, src in need if not (folder / src.proof).exists()]
        if self.cfg.llm.kind == "builtin" and not self.cfg.path(self.cfg.llm.model).is_file():
            out.append("brain")
        elif self.cfg.llm.kind == "builtin" and not self.cfg.llm.threads:      # גרסה קודמת, שלא מדדה את המחשב
            out.append("check")
        return list(dict.fromkeys(out))

    def snapshot(self) -> dict:
        return {"running": self.running, "error": self.error, "steps": [asdict(s) for s in self.steps],
                "machine": self.machine.line() if self.machine else "", "problem": self.machine.problem if self.machine else "",
                "why": self.choice.why if self.choice else "", "model": next(iter(self.models), "") or (f"Gemma 4 {self.choice.brain.upper()}" if self.choice.brain else "") if self.choice else "",
                "size": round(EARS.size + VOICE.size + READING.size + self.choice.size, 1) if self.choice else 0, "free": round(self.machine.free, 1) if self.machine else 0,
                "speed": asdict(self.speed) | {"total": self.speed.total, "wait": self.speed.wait, "verdict": self.speed.verdict} if self.speed else None}

    def _tick(self) -> None:
        """מדווח התקדמות, לא יותר מכמה פעמים בשנייה."""
        if time.monotonic() - self._last > 0.3:
            self._last = time.monotonic()
            self.tell()

    async def _do(self, sid: str, work: Callable[[Step], Any]) -> None:
        s = self.step(sid)
        s.state, s.note = "working", ""
        self.tell()
        try:
            await work(s)
        except Exception:
            s.state = "failed"
            raise
        s.state = "done"
        self.tell()

    async def run(self, check: Callable[[], Any] | None = None) -> None:
        """מתקין את מה שחסר. ``check`` טוענת את המודלים ומחזירה מדידה."""
        self.running, self.error = True, ""
        try:
            self.look()
            if self.machine.problem:
                raise SetupError(self.machine.problem)
            need = sum(src.size for sid, src in (("ears", EARS), ("voice", VOICE), ("voice", READING)) if sid in self.missing()) + self.choice.size
            if self.machine.free < need + 2 and self.missing():
                raise SetupError(f"צריך כ-{need + 2:.0f} ג'יגה פנויים בדיסק, ויש {self.machine.free:.0f}. פנו מקום ונסו שוב.")
            await self._do("ears", self._ears)
            await self._do("voice", self._voice)
            await self._do("brain", self._brain)
            if check:
                await self._do("check", lambda s: self._check(s, check))
        except SetupError as e:
            self.error = str(e)
        except Exception as e:                   # noqa: BLE001 - המשתמש צריך לראות מה קרה, ולא חלון שנסגר
            log.exception("ההתקנה נכשלה")
            self.error = f"ההתקנה נעצרה בגלל תקלה: {type(e).__name__}: {e}"
        finally:
            self.running = False
            self.tell()

    async def _ears(self, step: Step) -> None:
        folder = self.folder("ears")
        small = folder / "small"                              # סימן שהקובץ כבר כווץ, ולכן שונה ממה שיש ברשת
        if small.exists() and (folder / EARS.proof).exists():
            return
        await download(EARS, folder, step, self._tick, self.hub)
        if self.choice.stt_device == "cpu":
            step.note = "מכווץ את המודל, כדי שיתפוס חצי מהזיכרון"
            self.tell()
            try:
                await asyncio.to_thread(shrink, folder / EARS.proof, folder / EARS.proof)
                small.touch()
            except (ValueError, OSError, struct.error) as e:       # המודל המקורי נשאר ועובד, רק בזיכרון גדול יותר
                log.warning("המודל לא כווץ: %s", e)

    async def _voice(self, step: Step) -> None:
        folder = self.folder("voice")
        await download(READING, folder / "reading", step, self._tick, self.hub)
        await download(VOICE, folder, step, self._tick, self.hub)

    async def _brain(self, step: Step) -> None:
        llm = self.cfg.llm
        keeps = self.cfg.file.exists() and llm.kind != "none"  # מי שכבר בחר מודל, הבחירה שלו נשארת
        inside = self.model if self.model in BRAINS else "" if self.model or keeps and llm.kind != "builtin" else self.choice.brain
        if keeps and llm.kind == "builtin" and not self.model:
            inside = next((k for k, src in BRAINS.items() if src.proof in llm.model), inside)
        if inside:
            await self._inside(inside, step)
        elif self.model:
            llm.kind = "ollama"
        elif not self.models and not (self.cfg.file.exists() and llm.kind != "none"):      # מי שכבר בחר מודל, הבחירה שלו נשארת
            llm.kind = "none"
            step.note = "במצב הקל אין מה להוריד"
        if llm.kind == "ollama":
            await ollama_ready(self.cfg, self.machine, step, self.tell)
            for name in self.models or [llm.model]:
                step.note = name
                self.tell()
                if name in await installed(llm.url) or await pull(llm.url, name, step, self._tick):
                    llm.model = name
                    break
            else:
                raise SetupError(f"המודל {', '.join(self.models)} לא נמצא בספרייה של Ollama. אפשר לבחור מודל אחר: sochen setup --model שם")
        if llm.kind == "builtin":
            await self._knowledge(step)
            await self._meaning(step)
        c = self.cfg.stt
        if not self.cfg.file.exists():
            c.device, c.precision = self.choice.stt_device, self.choice.stt_precision
        write_config(self.cfg, "" if llm.kind == "none" else llm.model, c.device, c.precision)

    async def _knowledge(self, step: Step) -> None:
        """הידע הכללי. בלי זה הסוכן עובד רגיל ורק יודע פחות, ולכן תקלה כאן לא עוצרת את ההתקנה."""
        file = self.cfg.path(KNOWLEDGE)
        if file.exists():
            return
        step.note = "ידע כללי מוויקיפדיה"
        self.tell()
        page = file.parent / BOOK.proof
        try:
            await download(BOOK, file.parent, step, self._tick, self.hub)

            def count(n: int) -> None:
                step.note = f"בונה את ספר הידע, {n:,} ערכים"
                self._tick()
            await asyncio.to_thread(wiki.build, _pages(page), file, count)
            shutil.rmtree(page.parent, ignore_errors=True)
        except (SetupError, OSError, ValueError, ImportError, sqlite3.Error) as e:
            log.warning("ספר הידע לא הותקן, וממשיכים בלעדיו: %s", e)

    async def _meaning(self, step: Step) -> None:
        """ההבנה לפי משמעות. גם בלעדיה הסוכן מדבר, ורק מחכה יותר למודל השפה."""
        folder = self.cfg.path(MEANING_FOLDER)
        if (folder / "model.onnx").exists():
            return
        step.note = "הבנה לפי משמעות"
        self.tell()
        try:
            await download(MEANING, folder / "raw", step, self._tick, self.hub)
            step.note = "מכין את ההבנה לפי משמעות"
            self.tell()
            await asyncio.to_thread(meaning.trim, folder / "raw" / MEANING.proof, folder / "raw" / "tokenizer.json", folder)
            shutil.rmtree(folder / "raw", ignore_errors=True)
        except (SetupError, OSError, ValueError, KeyError, ImportError, StopIteration) as e:
            log.warning("ההבנה לפי משמעות לא הותקנה, וממשיכים בלעדיה: %s", e)

    async def _inside(self, key: str, step: Step) -> None:
        """מוריד מודל למנוע הפנימי ובוחר בו."""
        src, llm = BRAINS[key], self.cfg.llm
        step.note = f"Gemma 4 {key.upper()}"
        self.tell()
        await download(src, self.cfg.path(BRAIN_FOLDER), step, self._tick, self.hub)
        llm.kind, llm.model = "builtin", f"{BRAIN_FOLDER}/{src.proof}"

    async def _tune(self, step: Step) -> None:
        """כמה ליבות נותנים למודל. מודדים פעם אחת בהתקנה, כי זה שונה ממחשב למחשב."""
        llm = self.cfg.llm
        if llm.kind != "builtin" or llm.threads or not self.cfg.path(llm.model).exists():
            return
        best, rate = await tune(self.cfg.path(llm.model), llm.context, lambda n: (setattr(step, "note", f"בודק כמה מהר המודל כותב עם {n} ליבות"), self.tell()))
        llm.threads = best or cores.brain()
        log.info("המודל ירוץ על %d ליבות, %.1f חלקי מילה בשנייה", llm.threads, rate)
        if self.cfg.file.exists():
            write_config(self.cfg, llm.model, self.cfg.stt.device, self.cfg.stt.precision)

    async def _check(self, step: Step, check: Callable[[], Any]) -> None:
        step.note = "טוען את המודלים"
        self.tell()
        await self._tune(step)
        self.speed = await check()
        small = self.cfg.llm.kind == "builtin" and BRAINS["e2b"].proof in self.cfg.llm.model
        if small and self.choice.bigger and not self.model and not voice_of(self.cfg.path(self.cfg.llm.model), self.cfg.businesses) and self.speed.rate >= FAST and self.machine.free > BRAINS["e4b"].size + 3:
            step.note = "המחשב מהיר, אז מוריד גם את המודל החכם יותר"
            self.tell()
            before, was = self.cfg.llm.model, self.speed
            await self._inside(self.choice.bigger, step)
            self.speed = await check()
            if self.speed.rate < 5.5 or self.speed.total > 3.4:      # בכל זאת כבד מדי. חוזרים לקטן
                self.cfg.llm.model = before
                self.speed = await check() or was
            write_config(self.cfg, self.cfg.llm.model, self.cfg.stt.device, self.cfg.stt.precision)
        if self.speed.total > 2.5 and self.choice.smaller and not self.model and self.speed.think > 1.2 and self.cfg.llm.kind == "ollama":
            step.note = f"המודל {self.cfg.llm.model} איטי במחשב הזה, אז עוברים לקטן יותר"
            self.tell()
            smaller = self.choice.smaller[0]
            if await pull(self.cfg.llm.url, smaller, step, self._tick):
                self.cfg.llm.model = smaller
                write_config(self.cfg, smaller, self.cfg.stt.device, self.cfg.stt.precision)
                self.speed = await check()
        step.note = ""
