"""מה יש במחשב הזה, ואילו מודלים ירוצו עליו מהר מספיק לשיחה."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

GB = 1024 ** 3


@dataclass
class Machine:
    system: str                    # windows | mac | linux
    cores: int = 4
    ram: float = 0.0               # GB
    gpu: str = ""                  # שם כרטיס NVIDIA, אם יש
    vram: float = 0.0              # GB
    apple: bool = False            # שבב של אפל, עם זיכרון משותף למעבד ולגרפיקה
    free: float = 0.0              # GB פנויים בדיסק
    problem: str = ""              # סיבה שהמחשב לא נתמך

    def line(self) -> str:
        """תיאור קצר לתצוגה."""
        gpu = f"כרטיס מסך {self.gpu} עם {self.vram:.0f} ג'יגה" if self.gpu else "שבב של אפל" if self.apple else "בלי כרטיס מסך של NVIDIA"
        return f"{gpu}, זיכרון של {self.ram:.0f} ג'יגה, {self.cores} ליבות"


@dataclass
class Choice:
    """הבחירה למחשב הזה. ``models`` לפי סדר העדיפות, והראשון שקיים בספרייה הוא זה שיותקן. בלי אף אחד זה המצב הקל."""
    models: list[str]
    size: float                    # GB להורדה, בערך
    stt_device: str
    stt_precision: str
    why: str
    smaller: list[str] = field(default_factory=list)      # לאן יורדים אם המדידה מראה שזה איטי


_SMALL = ["gemma4:e4b"]
_MID = ["gemma4:12b"]
_LARGE = ["gemma4:26b"]


def choose(m: Machine) -> Choice:
    """כמה שיותר חכם, בתנאי שהתשובה עדיין מגיעה תוך שנייה בערך."""
    if m.gpu and m.vram >= 21:
        return Choice(_LARGE, 18, "cuda", "float16", "כרטיס המסך מספיק למודל הגדול, והשיחה תהיה מהירה.", _MID)
    if m.gpu and m.vram >= 11:
        return Choice(_MID, 7.6, "cuda", "int8_float16", "כרטיס המסך מספיק למודל טוב, והשיחה תהיה מהירה.", _SMALL)
    if m.gpu and m.vram >= 7:
        return Choice(_SMALL, 5, "cuda", "int8_float16", "כרטיס המסך מתאים למודל הקטן, והשיחה תהיה מהירה.")
    if m.apple and m.ram >= 30:
        return Choice(_LARGE, 18, "auto", "default", "יש מספיק זיכרון למודל הגדול.", _MID)
    if m.apple and m.ram >= 15:
        return Choice(_MID, 7.6, "auto", "default", "יש מספיק זיכרון למודל טוב.", _SMALL)
    # מודל שפה בלי כרטיס מסך עונה תוך חמש שניות ויותר, ואף לקוח לא מחכה כל כך. כללי השיחה עונים מיד גם בלעדיו
    return Choice([], 0, "cpu", "int8", "הוא יעבוד במצב הקל, בלי מודל שפה: עונה מיד ממה שכתבתם על העסק, ומה שלא כתוב הוא מבטיח לברר ורושם לכם.")


def _ram() -> float:
    if platform.system() == "Windows":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in "abcdefg")]
        s = Status()
        s.length = ctypes.sizeof(s)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return s.a / GB
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GB


def _nvidia() -> tuple[str, float]:
    exe = shutil.which("nvidia-smi") or shutil.which("nvidia-smi", path="/usr/lib/wsl/lib")
    if not exe:
        return "", 0.0
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15).stdout
        cards = [(name.strip(), float(mem) / 1024) for name, mem in (ln.rsplit(",", 1) for ln in out.strip().splitlines() if "," in ln)]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "", 0.0
    return max(cards, key=lambda c: c[1], default=("", 0.0))


def detect(home: Path) -> Machine:
    system = {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")
    where = next((p for p in (home, *home.parents) if p.exists()), Path.cwd())
    m = Machine(system, os.cpu_count() or 4, _ram(), free=shutil.disk_usage(where).free / GB)
    if system == "mac":
        m.apple = platform.machine() == "arm64"
        if not m.apple:
            m.problem = "מחשבי מק עם מעבד אינטל לא נתמכים. צריך מק עם שבב של אפל, או מחשב עם Windows או Linux."
    else:
        m.gpu, m.vram = _nvidia()
    if not m.problem and m.ram < 3.5:
        m.problem = f"יש במחשב זיכרון של {m.ram:.0f} ג'יגה, וצריך לפחות 4."
    return m
