"""מה הלקוח עושה במשפט שלו, גם כשהוא אומר את זה במילים שאף כלל לא צפה.

במאגר said.yaml יש אלפי משפטים של לקוחות, לפי מה שהם עושים בהם: מסכימים, מתלבטים, נפרדים. כאן לומדים מהם מסווג
זעיר, שמסתכל על מילים, שורשים וחלקי מילים. שומרים את המשקלים בין הפעלות ומדרגים מקומית, בלי כרטיס מסך
ובלי מודל להוריד. כשהוא לא בטוח, מודל השפה בוחר בין האפשרויות הקרובות שמצא (sense.py).
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import threading
import zlib
from pathlib import Path

import numpy as np

from .knowledge import stem
from .playbook import _load

_SIZE = 8192             # כמה תכונות שונות זוכרים. פחות מזה, ומילים שונות מתחילות להתנגש


def _features(text: str) -> list[str]:
    words = re.findall(r"[א-ת']+", text)
    if not words:
        return []
    stems = [stem(w) for w in words]
    out = [f"w{w}" for w in words] + [f"s{s}" for s in stems]
    out += [f"b{a} {b}" for a, b in zip(words, words[1:], strict=False)] + [f"B{a} {b}" for a, b in zip(stems, stems[1:], strict=False)]
    out += [f"p{words[0]}", f"P{' '.join(words[:2])}", f"e{words[-1]}", f"n{min(len(words), 8) // 2}"]        # איך זה נפתח, נגמר, וכמה ארוך
    return out + [f"c{w[i:i + 3]}" for w in (f"<{x}>" for x in words) for i in range(len(w) - 2)]


def _counts(texts: list[str]) -> np.ndarray:
    m = np.zeros((len(texts), _SIZE), np.float32)
    for row, text in zip(m, texts, strict=True):
        for f in _features(text):
            h = zlib.crc32(f.encode())
            row[h % _SIZE] += 1 if h >> 16 & 1 else -1
        # בכל שורה רק קומץ תאים לא אפסיים. לא מקצים שלושה עותקים של כל המאגר.
        if len(texts) == 1:
            return np.sign(m) * np.sqrt(np.abs(m))
        nonzero = np.flatnonzero(row)
        values = row[nonzero]
        row[nonzero] = np.sign(values) * np.sqrt(np.abs(values))
    return m


class Said:
    def __init__(self, groups: dict[str, str], path: Path | None = None):
        """``groups``: לכל מהלך של לקוח, המשפטים שלו, אחד בכל שורה."""
        self.lines = {k: [x.strip() for x in v.splitlines() if x.strip()] for k, v in groups.items()}
        self.keys = list(self.lines)
        if path is not None:
            # משנים גרסה עם שינוי במאפיינים, בשורשים או בשיטת האימון. סדר הקבוצות משמעותי.
            signature = hashlib.sha256(json.dumps([1, _SIZE, self.lines], ensure_ascii=False).encode()).digest()
            if self._restore(path, signature):
                return
        self._train()
        if path is not None:
            self._save(path, signature)

    def _restore(self, path: Path, signature: bytes) -> bool:
        # קוראים רק מספר קבוע של ערכי float32. ללא pickle וללא הוראות הקצאה מהקובץ.
        size = 4 * _SIZE * (1 + len(self.keys))
        try:
            with path.open("rb") as f:
                if f.read(32) != signature:
                    return False
                digest, raw = f.read(32), f.read(size + 1)
        except OSError:
            return False
        if len(raw) != size or hashlib.sha256(raw).digest() != digest:
            return False
        values = np.frombuffer(raw, dtype="<f4")
        if not np.isfinite(values).all():
            return False
        self._rare, self._weights = values[:_SIZE], values[_SIZE:].reshape(_SIZE, -1)
        return True

    def _save(self, path: Path, signature: bytes) -> None:
        raw = self._rare.astype("<f4", copy=False).tobytes() + self._weights.astype("<f4", copy=False).tobytes()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete_on_close=False) as f:
                f.write(signature + hashlib.sha256(raw).digest() + raw)
                f.close()
                Path(f.name).replace(path)
        except OSError:
            pass  # תיקייה לקריאה בלבד או דיסק מלא. המסווג בזיכרון כבר מוכן.

    def _train(self) -> None:
        texts = [x for k in self.keys for x in self.lines[k]]
        which = np.repeat(np.arange(len(self.keys)), [len(self.lines[k]) for k in self.keys])
        m = _counts(texts)
        self._rare = (np.log((1 + len(m)) / (1 + (m != 0).sum(0))) + 1).astype(np.float32)
        m = self._scale(m)
        size = np.bincount(which)
        target = np.eye(len(self.keys))[which] - 1 / len(self.keys)
        # קבוצה קטנה נחשבת קצת יותר לכל משפט, כדי שלא תיבלע בגדולות
        self._weights = (m.T @ np.linalg.solve(m @ m.T + np.diag(np.sqrt(size[which] / size.mean())), target)).astype(np.float32)

    def _scale(self, m: np.ndarray) -> np.ndarray:
        m *= self._rare
        m /= np.maximum(1e-9, np.linalg.norm(m, axis=1, keepdims=True))
        return m

    def rank(self, text: str, among: tuple[str, ...] | None = None) -> list[tuple[str, float]]:
        """המהלכים האפשריים, מהסביר ביותר, עם ציון. סביב 0 זה ניחוש, מ-0.4 ומעלה זה כמעט תמיד נכון."""
        score = (self._scale(_counts([text])) @ self._weights)[0]
        found = [(k, float(v)) for k, v in zip(self.keys, score, strict=True) if among is None or k in among]
        return sorted(found, key=lambda x: -x[1])

    def like(self, text: str, key: str, n: int = 2) -> list[str]:
        """המשפטים הכי קרובים מתוך קבוצה אחת, כדוגמה למודל."""
        mine = _words(text)
        return sorted(self.lines[key], key=lambda x: -len(mine & (w := _words(x))) / (3 + len(w)))[:n]


def _words(text: str) -> set[str]:
    return {x for w in re.findall(r"[א-ת']+", text) for x in (w, stem(w))}


_lock = threading.Lock()
_book: Said | None = None


def said(path: Path | None = None) -> Said:
    """הטעינה ברקע והשיחה הראשונה עלולות להתחיל יחד. מאמנים פעם אחת בלבד."""
    global _book
    with _lock:
        if _book is None:
            _book = Said(_load("said"), path)
        return _book
