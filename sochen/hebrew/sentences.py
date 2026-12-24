"""חיתוך זרם הטקסט של המודל למשפטים, כדי להתחיל לדבר לפני שהתשובה הושלמה."""

from __future__ import annotations

import re
from collections.abc import Callable

_END = re.compile(r"[.!?…]+[\"')]*(?=\s|$)|\n+")
_SOFT = re.compile(r"[,;:–](?=\s)")
_ASKING = re.compile(r"(?<![א-ת])(?:ו|אז )?(?:מה|כמה|איך|מתי|איפה|למה|איזה|איזו|האם|מי)(?![א-ת])(?! ש)")
_NOT_END = re.compile(r"(?:\b\d+\.|ד\"ר\.|וכו'\.)$")


def split_sentences(text: str, least: int = 3) -> list[str]:
    """מפרק טקסט מוכן למשפטים להקראה. מילה בודדת מצטרפת לשכנה, כי לבדה היא נשמעת קטועה."""
    out: list[str] = []
    for part in re.split(r"(?<=[.!?])\s+", text.strip()):
        if out and (len(out[-1].split()) < least or _NOT_END.search(out[-1])):
            out[-1] += f" {part}"
        elif part:
            out.append(part)
    if len(out) > 1 and len(out[-1].split()) < least:
        out[-2:] = [f"{out[-2]} {out[-1]}"]
    return out


class SentenceStream:
    """``feed`` מקבל חתיכות טקסט ומחזיר משפטים שלמים.

    החתיכה הראשונה רשאית להסתיים כבר בפסיק (אחרי שלוש מילים), כי היא קובעת כמה מהר הלקוח שומע תשובה.
    ``hurry`` אומרת אם לסוכן עומדות להיגמר המילים. גם אז חותכים בפסיק, כדי שלא ישתתק באמצע תשובה.
    """

    def __init__(self, fast_first: bool = True, min_first_words: int = 3, hurry: Callable[[], bool] = lambda: False):
        self.buf = ""
        self.first = fast_first
        self.min_first = min_first_words
        self.hurry = hurry

    def feed(self, piece: str) -> list[str]:
        self.buf += piece
        out = []
        while (cut := self._cut()) is not None:
            s, self.buf = self.buf[:cut].strip(), self.buf[cut:].lstrip()
            if s:
                out.append(s)
                self.first = False
        return out

    def _cut(self) -> int | None:
        for m in _END.finditer(self.buf):
            if m.end() >= len(self.buf) and "\n" not in m.group(0):
                return None                    # אולי זו נקודה עשרונית או סימן נוסף בדרך
            if not _NOT_END.search(self.buf[:m.end()].strip()):
                return m.end()
        if self.first or _SOFT.search(self.buf) and self.hurry():
            for m in _SOFT.finditer(self.buf):
                head = self.buf[:m.start()]
                if _ASKING.search(head):
                    return None                # שאלה נבדקת בשלמותה: "מה הכי חשוב לך בבית," בלי ההמשך נשמע כמו קו שנקטע
                if len(head.split()) >= self.min_first:
                    return m.end()
        return None

    def flush(self) -> str:
        s, self.buf = self.buf.strip(), ""
        return s
