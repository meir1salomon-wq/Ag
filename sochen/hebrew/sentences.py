"""חיתוך זרם הטקסט של המודל למשפטים, כדי להתחיל לדבר לפני שהתשובה הושלמה."""

from __future__ import annotations

import re

_END = re.compile(r"[.!?…]+[\"')]*(?=\s|$)|\n+")
_SOFT = re.compile(r"[,;:–](?=\s)")
_NOT_END = re.compile(r"(?:\b\d+\.|ד\"ר\.|וכו'\.)$")


class SentenceStream:
    """``feed`` מקבל חתיכות טקסט ומחזיר משפטים שלמים.

    החתיכה הראשונה רשאית להסתיים כבר בפסיק (אחרי שלוש מילים), כי היא קובעת כמה מהר הלקוח שומע תשובה.
    """

    def __init__(self, fast_first: bool = True, min_first_words: int = 3):
        self.buf = ""
        self.first = fast_first
        self.min_first = min_first_words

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
        if self.first:
            for m in _SOFT.finditer(self.buf):
                if len(self.buf[:m.start()].split()) >= self.min_first:
                    return m.end()
        return None

    def flush(self) -> str:
        s, self.buf = self.buf.strip(), ""
        return s
