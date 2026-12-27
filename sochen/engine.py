"""מנוע השפה שרץ על המעבד, בלי כרטיס מסך ובלי תוכנה נפרדת.

המודל רץ בתהליך משלו (``python -m sochen.engine``), כדי שהחישוב שלו לא יעצור את הקול. התהליך נסגר לבד עם התוכנה.
מה שהמודל קרא נשמר בזיכרון ובדיסק: את ההנחיות הארוכות הוא קורא פעם אחת בלבד, ולא בתחילת כל שיחה.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import socket
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx

from . import cores
from .brain.llm import LLM, LLMError

_HEBREW = r"root ::= [^\u00C0-\u024F\u0370-\u052F\u0600-\u06FF\u0900-\u0E7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]*"
log = logging.getLogger("sochen.engine")


# כמה מהתוספת מפעילים. במלוא העוצמה הוא שנון ומאבד את החוט. בשישים אחוז הוא גם נשמע כמו דניאל וגם עונה לעניין
HIS_SHARE = 0.7


def voice_of(model: Path, businesses: Path) -> Path | None:
    """התוספת של העסק שמדבר חופשי, אם היא נעשתה על המודל הזה. על מודל אחר היא סתם רעש."""
    if "e2b" not in model.name.lower():
        return None
    return next(iter(sorted(businesses.glob("*/voice.gguf"))), None)


class Engine:
    """מפעיל את תהליך המודל, ומחכה עד שהוא מוכן."""

    def __init__(self, model: Path, context: int = 8192, threads: int = 0, voice: Path | None = None):
        self.model, self.context, self.threads = model, context, threads or cores.brain()
        self.voice = voice if voice and voice.is_file() else None      # תוספת קטנה שמלמדת את המודל לדבר כמו הסוכן
        self.port = 0
        self.process: subprocess.Popen | None = None
        self.problem = ""
        self._lock = asyncio.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def alive(self) -> bool:
        return bool(self.process and self.process.poll() is None and self.port)

    async def start(self, wait: float = 240) -> bool:
        async with self._lock:
            if self.alive:
                return True
            if not self.model.is_file():
                self.problem = "מודל השפה עוד לא הותקן. מתקינים אותו במסך ההתקנה."
                return False
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            settings = json.dumps({"model": str(self.model), "port": port, "context": self.context, "threads": self.threads, "voice": str(self.voice or "")})
            quiet = {"creationflags": 0x08000000} if os.name == "nt" else {}      # בלי חלון. בעדיפות רגילה: בעדיפות נמוכה כל תוכנה ברקע עוצרת אותו
            folder = self.model.parent / "engine.log"
            with folder.open("wb") as out:
                self.process = subprocess.Popen([sys.executable, "-m", "sochen.engine", settings], stdin=subprocess.PIPE, stdout=out, stderr=out,
                                                env=os.environ | cores.CALM, **quiet)
            self.port = port
            async with httpx.AsyncClient(trust_env=False, timeout=3) as http:
                for _ in range(int(wait / 0.25)):
                    if self.process.poll() is not None:
                        break
                    try:
                        if (await http.get(f"{self.url}/health")).status_code == 200:
                            self.problem = ""
                            return True
                    except httpx.HTTPError:
                        pass
                    await asyncio.sleep(0.25)
            self.stop()
            self.problem = f"מודל השפה לא עלה. הפרטים בקובץ {folder}. אם נגמר הזיכרון, סוגרים תוכנות אחרות ומפעילים שוב."
            log.error(self.problem)
            return False

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait(10)
        self.process, self.port = None, 0


async def tune(model: Path, context: int, tell: Callable[[int], None] = lambda n: None) -> tuple[int, float]:
    """על כמה ליבות המודל הכי מהיר דווקא במחשב הזה. במעבדים עם ליבות חזקות וחלשות, יותר ליבות הן לפעמים פחות מהירות.

    מחזיר את מספר הליבות ואת הקצב. בודקים כל אפשרות בשנייה-שתיים של כתיבה, והפרש קטן מוכרע לטובת מי שמשאיר מקום לקול.
    """
    best, top = 0, 0.0
    for n in sorted({min(n, cores.brain()) for n in (2, 4, cores.brain())}):
        tell(n)
        engine = Engine(model, context, n)
        try:
            if not await engine.start():
                continue
            async with httpx.AsyncClient(trust_env=False, timeout=60) as http:
                r = await http.post(f"{engine.url}/completion", json={"prompt": "ספר לי על העסק שלך.", "n_predict": 24, "temperature": 0, "ignore_eos": True})
            rate = float(r.json()["timings"]["predicted_per_second"])
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("מדידה עם %d ליבות נכשלה: %r", n, e)
            continue
        finally:
            engine.stop()
        log.info("%d ליבות: %.1f חלקי מילה בשנייה", n, rate)
        if rate > top * 1.08:
            best, top = n, rate
    return best, top


class LocalLLM(LLM):
    """מודל שפה שהתוכנה מפעילה בעצמה. מבחוץ הוא נראה כמו כל מודל אחר."""

    def __init__(self, engine: Engine, temperature: float = 0.6, economy: bool = True):
        super().__init__("http://127.0.0.1", engine.model.stem, "openai", temperature, engine.context, economy=economy)
        self.engine = engine
        self.voice = engine.voice
        self._as_him = (self.voice.with_suffix(".txt").read_text(encoding="utf-8").strip() if self.voice else "")

    def _body(self, *a) -> tuple[str, dict]:
        path, body = super()._body(*a)
        if "response_format" not in body:                    # מודל קטן מחליק לפעמים באמצע מילה לערבית או לרוסית. כאן זה פשוט לא אפשרי
            body["grammar"] = _HEBREW
        if self.voice:                                      # האופי הוא רק שלו. סיכומים, שליפת פרטים ועסקים אחרים מקבלים את המודל הרגיל
            body["lora"] = [{"id": 0, "scale": HIS_SHARE if a[0][0]["content"] == self._as_him else 0.0}]
        return path, body

    async def start(self) -> bool:
        if self.engine.alive:
            return True
        self._read = "", 0.0
        ok = await self.engine.start()
        self.http.base_url = httpx.URL(self.engine.url)
        return ok

    async def stream(self, messages: list[dict], max_tokens: int = 140, temperature: float | None = None, stop: list[str] | None = None) -> AsyncIterator[str]:
        if not self.engine.alive and not await self.start():
            raise LLMError(self.engine.problem)
        async for piece in super().stream(messages, max_tokens, temperature, stop):
            yield piece

    async def complete(self, messages: list[dict], max_tokens: int = 400, temperature: float = 0.2, schema: dict | None = None) -> str:
        if not self.engine.alive and not await self.start():
            raise LLMError(self.engine.problem)
        return await super().complete(messages, max_tokens, temperature, schema)

    async def read(self, system: str) -> None:
        """קריאת ההנחיות לוקחת חצי דקה במחשב חלש. עושים את זה פעם אחת, ובהפעלה הבאה טוענים מהדיסק ברגע."""
        if self.knows(system):
            return
        name = f"{self.engine.model.stem[:24]}-{hashlib.sha256((system + str(self.voice.stat().st_size if self.voice else "")).encode()).hexdigest()[:16]}.read"
        file = self.engine.model.parent / name
        if file.exists() and await self._slot("restore", name):
            file.touch()
        await super().read(system)
        if self.knows(system) and not file.exists() and await self._slot("save", name):
            old = sorted(file.parent.glob("*.read"), key=lambda f: f.stat().st_mtime, reverse=True)
            for f in old[6:]:
                f.unlink(missing_ok=True)

    async def _slot(self, action: str, name: str) -> bool:
        try:
            return (await self.http.post("/slots/0", params={"action": action}, json={"filename": name}, timeout=30)).status_code == 200
        except httpx.HTTPError as e:
            log.info("הזיכרון של המודל לא נשמר או נטען: %r", e)
            return False

    async def health(self) -> tuple[bool, str]:
        return (True, self.model) if self.engine.alive else (False, self.engine.problem or "מודל השפה עולה. עוד רגע.")

    async def close(self) -> None:
        await super().close()
        await asyncio.to_thread(self.engine.stop)


def serve(settings: dict) -> None:
    """התהליך עצמו: טוען את המודל ועונה לבקשות עד שהתוכנה נסגרת."""
    import xllamacpp as x
    p = x.CommonParams()
    p.model.path = settings["model"]
    p.hostnames, p.port = ["127.0.0.1"], settings["port"]
    p.n_ctx, p.n_parallel = settings["context"], 1
    p.cpuparams.n_threads = p.cpuparams_batch.n_threads = settings["threads"]
    p.cpuparams.poll = p.cpuparams_batch.poll = 0            # לא שורפים מעבד בזמן שהאדם מדבר
    p.swa_full, p.cache_ram_mib, p.enable_reasoning = True, 384, 0
    if settings.get("voice"):                                # התוספת שמלמדת את המודל לדבר כמו הסוכן. בלי אימון הוא כללי וקר
        p.lora_adapters = [x.CommonAdapterLoraInfo(settings["voice"], HIS_SHARE)]
    p.slot_save_path = str(Path(settings["model"]).parent) + os.sep
    server = x.Server(p)
    print("ready", server.listening_address, flush=True)
    threading.Thread(target=lambda: (sys.stdin.buffer.read(), os._exit(0)), daemon=True).start()      # הצינור נסגר כשהתוכנה נסגרת, גם אם קרסה
    threading.Event().wait()


if __name__ == "__main__":
    serve(json.loads(sys.argv[1]))
