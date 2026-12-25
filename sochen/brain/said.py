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
from functools import cache
from importlib import resources
from pathlib import Path

import numpy as np

from ..hebrew.mend import common
from ..hebrew.names import KNOWN, SURNAMES
from .knowledge import stem
from .playbook import _load

_SIZE = 32768            # כמה תכונות שונות זוכרים. פחות מזה, ומילים שונות מתחילות להתנגש


def _features(text: str) -> list[str]:
    words = re.findall(r"[א-ת']+", text)
    if not words:
        return []
    stems = [stem(w) for w in words]
    out = [f"w{w}" for w in words] + [f"s{s}" for s in stems]
    out += [f"b{a} {b}" for a, b in zip(words, words[1:], strict=False)] + [f"B{a} {b}" for a, b in zip(stems, stems[1:], strict=False)]
    out += [f"p{words[0]}", f"P{' '.join(words[:2])}", f"e{words[-1]}", f"n{min(len(words), 8) // 2}"]        # איך זה נפתח, נגמר, וכמה ארוך
    return out + [f"c{w[i:i + 3]}" for w in (f"<{x}>" for x in words) for i in range(len(w) - 2)]


def _counts(text: str) -> dict[int, int]:
    counts: dict[int, int] = {}
    for f in _features(text):
        h = zlib.crc32(f.encode())
        j = h % _SIZE
        counts[j] = counts.get(j, 0) + (1 if h >> 16 & 1 else -1)
    return {j: n for j, n in counts.items() if n}


def _scale(counts: np.ndarray, rare: np.ndarray) -> np.ndarray:
    return np.sign(counts) * np.sqrt(np.abs(counts)) * rare


@cache
def _everyday() -> frozenset[str]:
    """שורשי כל המילים במאגרים ובסוגי העסקים: מה שלקוחות ועסקים אומרים, ולא שמות של אנשים."""
    folders = resources.files("sochen.brain").joinpath("playbooks"), resources.files("sochen.kinds")
    texts = (f.read_text(encoding="utf-8") for d in folders for f in d.iterdir() if f.name.endswith(".yaml"))
    return frozenset(stem(w) for t in texts for w in set(re.findall(r"[א-ת'\"]{2,}", t)) if w not in KNOWN)


def ordinary(word: str) -> bool:
    """מילה רגילה, ולא שם. מי שענה "קומה רביעית" כשביקשו ממנו שם לא קוראים לו קומה."""
    return word not in KNOWN and word not in SURNAMES and (stem(word) in _everyday() or common(word) > -4.9)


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
        # לכל משפט יש כמה עשרות מאפיינים מתוך אלפים. שומרים רק את התאים הפעילים
        # ומחשבים את אותה מטריצת דמיון לפי משפטים שחולקים מאפיין.
        texts = [x for k in self.keys for x in self.lines[k]]
        which = np.repeat(np.arange(len(self.keys)), [len(self.lines[k]) for k in self.keys])
        rows, columns, values = [], [], []
        for i, text in enumerate(texts):
            for j, count in _counts(text).items():
                rows.append(i)
                columns.append(j)
                values.append(count)
        row, col = np.array(rows, dtype=np.intp), np.array(columns, dtype=np.intp)
        data = np.array(values, dtype=np.float32)
        del rows, columns, values
        frequency = np.bincount(col, minlength=_SIZE)
        self._rare = (np.log((1 + len(texts)) / (1 + frequency)) + 1).astype(np.float32)
        data = _scale(data, self._rare[col])
        norms = np.sqrt(np.bincount(row, weights=data * data))
        data /= np.maximum(1e-9, norms[row])

        size = np.bincount(which)
        gram = np.zeros((len(texts), len(texts)), dtype=np.float64)
        np.fill_diagonal(gram, np.sqrt(size[which] / size.mean()))
        by_feature = np.argsort(col, kind="stable")
        end = 0
        for count in frequency[frequency > 0]:
            start, end = end, end + count
            idx = by_feature[start:end]
            active = row[idx]
            gram[np.ix_(active, active)] += np.outer(data[idx], data[idx])
        target = np.eye(len(self.keys))[which] - 1 / len(self.keys)
        coefficients = np.linalg.solve(gram, target)
        weights = np.zeros((_SIZE, len(self.keys)))
        ends = np.cumsum(np.bincount(row, minlength=len(texts)))
        start = 0
        for i, end in enumerate(ends):
            weights[col[start:end]] += data[start:end, None] * coefficients[i]
            start = end
        self._weights = weights.astype(np.float32)

    def rank(self, text: str, among: tuple[str, ...] | None = None) -> list[tuple[str, float]]:
        """המהלכים האפשריים, מהסביר ביותר, עם ציון. סביב 0 זה ניחוש, מ-0.4 ומעלה זה כמעט תמיד נכון."""
        counts = _counts(text)
        indices = np.fromiter(counts, dtype=np.intp)
        values = _scale(np.fromiter(counts.values(), dtype=np.float32), self._rare[indices])
        values /= max(1e-9, np.linalg.norm(values))
        score = values @ self._weights[indices]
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
