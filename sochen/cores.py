"""מי מקבל כמה ליבות.

השמיעה, הראש והקול רצים על אותו מעבד. מודל שפה שמתחלק על כל הליבות קורס כשמשהו אחר תופס אפילו אחת מהן: כל החוטים מחכים לאיטי.
במדידה, תוכנה אחת ברקע הפכה תשובה של שנייה ליותר מ-25 שניות. לכן תמיד נשאר מקום, ומי שמחכה ישן במקום להסתובב סביב עצמו.
"""

from __future__ import annotations

import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

# חוט שסיים והאחרים עוד עובדים הולך לישון, ולא שורף ליבה. צריך להיקבע לפני שהספריות נטענות
CALM = {"OMP_WAIT_POLICY": "PASSIVE", "GOMP_SPINCOUNT": "0", "KMP_BLOCKTIME": "0"}


def logical() -> int:
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0)) or 1
    return os.cpu_count() or 4


@lru_cache(1)
def _physical() -> int:
    """כמה ליבות אמיתיות יש. במעבד עם שני חוטים לליבה, חוט שני על אותה ליבה כמעט לא מוסיף למודל."""
    try:
        if sys.platform == "win32":
            import ctypes
            import struct
            get = ctypes.windll.kernel32.GetLogicalProcessorInformationEx
            size = ctypes.c_ulong(0)
            get(0, None, ctypes.byref(size))                 # 0 = ליבות
            raw = ctypes.create_string_buffer(size.value)
            if not get(0, raw, ctypes.byref(size)):
                return 0
            at = found = 0
            while at < size.value:
                at, found = at + struct.unpack_from("<I", raw, at + 4)[0], found + 1
            return found
        if sys.platform == "darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True, timeout=5).stdout)
        pairs = {f.read_text().strip() for f in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/topology/thread_siblings_list")}
        return len(pairs)
    except (OSError, ValueError, AttributeError):
        return 0


def physical() -> int:
    n = logical()
    return min(n, _physical() or (n if n <= 2 else n // 2))


def brain() -> int:
    """למודל השפה. ליבה אחת לפחות נשארת לקול ולדפדפן. מעבר לשש אין רווח, כי הזיכרון הוא צוואר הבקבוק."""
    return max(1, min(6, physical(), logical() - 1))


def voice() -> int:
    """הקול עובד בזמן שהמודל עוד כותב, ולכן הוא מקבל מעט."""
    return max(1, min(4, max(2 if logical() > 2 else 1, logical() - brain())))


def ears() -> int:
    """בזמן ההקשבה המודל והקול שותקים."""
    return max(1, min(8, physical()))
