"""איזו תשובה מהמאגר באמת נכתבה על מה שנאמר עכשיו.

המשפט הדומה ביותר הוא לא תמיד התשובה הנכונה: "סתם אומר לך שאני מפורק" יצא קרוב ל"לא רוצה להשאיר טלפון". כאן שוקלים יחד
כמה סימנים: כמה הוא קרוב לכל הניסוחים של אותה תשובה ולא רק לאחד, אילו מילים נדירות משותפות, אם התשובה עצמה מדברת על זה,
וכמה היא בולטת מעל האחרות. את המשקלים למדו עצים קטנים מהמאגר עצמו (scripts/train_pick.py), והחישוב לוקח אלפיות שנייה.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import numpy as np

TREES = Path(__file__).with_name("pick.npz")
NAMES = ("best", "three", "mean", "rarest", "shared", "nearest_shared", "answer", "both_ask", "ask_gap", "whom", "words", "length", "center", "said_it", "gap", "rank", "gap_three", "piece", "waits")
_CLOSE = str.maketrans("ךםןףץ", "כמנפצ")
_COMMON = frozenset("אני אתה את הוא היא זה זאת זו לא כן מה מי של על עם אם או גם רק יש אין לי לך לו לה לנו שלי שלך אבל אז כל איך למה כמה איזה תגיד לדעת להיות היה הייתה יהיה כבר עוד פה שם אותי אותך אותו משהו "
                    "מישהו טוב בסדר כמו בלי אל כי אצלי אצלך ככה בעצם סתם ממש מאוד קצת רוצה יכול צריך אחי אומר אמרתי יודע".split())
_ENDING = re.compile(r"(?:ימ|ות|ית|ה|ת|י|כ|נו|ו)$")
_ASK = re.compile(r"ו?(?:מה|איך|למה|כמה|מתי|איפה|מי|האם|איזה|אפשר|יש ל[ךכ]|אתה (?:יודע|יכול|גם))(?![א-ת])")


def stems(text: str) -> set[str]:
    """המילים שיש בהן תוכן, בלי אותיות שימוש ובלי סיומות: "ללקוחות" ו"הלקוח" הן אותה מילה."""
    out = set()
    for w in re.findall(r"[א-ת]+", text):
        if w in _COMMON:
            continue
        w = w.translate(_CLOSE)
        forms, x = {w}, w
        for _ in range(2):
            if len(x) > 3 and x[0] in "ובלכמהש":
                x = x[1:]
                forms.add(x)
        out |= {_ENDING.sub("", y) if len(y) > 3 else y for y in forms}
    return {x for x in out if len(x) > 1 and x not in _COMMON}


def asks(text: str) -> bool:
    return "?" in text or bool(_ASK.match(text))


def _pad(groups: Sequence[np.ndarray]) -> np.ndarray:
    out = np.full((len(groups), max(map(len, groups))), -1)
    for i, g in enumerate(groups):
        out[i, :len(g)] = g
    return out


class Trees:
    def __init__(self, file: Path = TREES):
        with np.load(file, allow_pickle=False) as z:
            self.part, self.cut, self.left, self.right, self.value = (z[k] for k in ("part", "cut", "left", "right", "value"))
            self.chance, self.like = z["chance"], z["like"]
        self.all = np.arange(len(self.part))[:, None]

    def __call__(self, x: np.ndarray) -> np.ndarray:
        """הסיכוי שהתשובה נכתבה על זה, בסולם שבו נמדדת גם קרבה של משפטים: 0.54 מספיק כדי לומר אותה."""
        at = np.zeros((len(self.part), len(x)), np.int32)    # שורש כל עץ, לכל מועמד. מספר שלילי הוא עלה
        rows = np.arange(len(x))[None, :]
        while (inside := at >= 0).any():
            node = np.maximum(at, 0)
            down = np.where(x[rows, self.part[self.all, node]] <= self.cut[self.all, node], self.left[self.all, node], self.right[self.all, node])
            at = np.where(inside, down, at)
        return np.interp(self.value[self.all, ~at].sum(0), self.chance, self.like)


class Picker:
    """``group``: לאיזו תשובה שייך כל ניסוח. ``points`` הם הניסוחים ו-``says`` התשובות, כנקודות באותו מרחב."""

    def __init__(self, texts: Sequence[str], group: np.ndarray, points: np.ndarray, says: np.ndarray, whom, trees: Trees):
        self.group, self.points, self.says, self.whom, self.trees = group, points, says, whom, trees
        self.n = int(group.max()) + 1
        self.of = [np.where(group == i)[0] for i in range(self.n)]
        self.slots = _pad(self.of)
        self.size = np.array([len(x) for x in self.of])
        self.total = np.stack([points[x].sum(0) for x in self.of])
        self.norm = (self.total ** 2).sum(1)
        self.stem = [stems(t) for t in texts]
        self.count = [Counter(s for j in x for s in self.stem[j]) for x in self.of]
        seen = Counter(s for c in self.count for s in c)
        self.rare = {s: float(np.log(self.n / k)) for s, k in seen.items()}
        self.holds: dict[str, list[int]] = {}
        for i, c in enumerate(self.count):
            for s in c:
                self.holds.setdefault(s, []).append(i)
        self.new = float(np.log(self.n))
        self.asks = np.array([asks(t) for t in texts], float)
        self.asking = np.array([self.asks[x].sum() for x in self.of])
        self.on = np.array([whom(t) for t in texts])
        self.long = np.array([len(t.split()) for t in texts])

    def features(self, text: str, v: np.ndarray, allowed: np.ndarray, said_it: np.ndarray, skip: int = -1, piece: float = 1.0, waits: int = 0) -> tuple[np.ndarray, np.ndarray]:
        """המועמדות, והסימנים של כל אחת. ``piece``: איזה חלק זה מכל מה שנאמר. ``waits``: 1 זו השאלה, 1- השאלה היא במשפט אחר. ``skip``: ניסוח שמוציאים מהמאגר, כשהמאגר עצמו הוא הבחינה."""
        own = self.group[skip] if skip >= 0 else -1
        near = np.append(self.points @ v, -9.0)              # המקום האחרון הוא בשביל המשבצות הריקות
        if skip >= 0:
            near[skip] = -9
        size = self.size - (np.arange(self.n) == own)
        total, norm = self.total @ v, self.norm.copy()
        if skip >= 0:
            total[own] -= 1
            norm[own] += 1 - 2 * float(self.total[own] @ v)
        center = total / np.sqrt(np.maximum(norm, 1e-6))
        rows = np.sort(near[self.slots], axis=1)[:, ::-1]
        best = np.where(allowed & (size > 0), rows[:, 0], -9)
        some = np.union1d(np.argsort(-best, kind="stable")[:14], np.argsort(-np.where(allowed & (size > 0), center, -9), kind="stable")[:12])
        some = some[best[some] > -5]
        if not len(some):
            return some, np.empty((0, len(NAMES)))
        rows, size = rows[some], size[some]
        three = np.where(rows[:, :3] > -5, rows[:, :3], 0).sum(1) / np.minimum(size, 3)
        mean = np.where(rows > -5, rows, 0).sum(1) / size
        first = self.slots[some, near[self.slots[some]].argmax(1)]
        mine = stems(text)
        whole = sum(self.rare.get(s, self.new) for s in mine) or 1.0
        asked, who, words = asks(text), self.whom(text), len(text.split())
        out = np.empty((len(some), len(NAMES)))
        for z, (i, b) in enumerate(zip(some, first)):
            had = [self.rare.get(s, self.new) for s in mine if self.count[i][s] - (i == own and s in self.stem[skip]) > 0]
            share = (self.asking[i] - (self.asks[skip] if i == own else 0)) / size[z]
            out[z] = (rows[z, 0], three[z], mean[z], max(had, default=0), sum(had) / whole, sum(self.rare.get(s, self.new) for s in mine & self.stem[b]) / whole, float(self.says[i] @ v),
                      asked == self.asks[b], abs(asked - share), who * self.on[b], words, min(words, self.long[b]) / max(words, self.long[b], 1), center[i], said_it[i], 0, 0, 0, piece, waits)
        for z in range(len(some)):                           # כמה היא בולטת מעל כל האחרות
            others = np.arange(len(some)) != z
            out[z, 14:17] = (out[z, 0] - out[others, 0].max(), (out[:, 0] > out[z, 0]).sum(), out[z, 1] - out[others, 1].max()) if len(some) > 1 else (1, 0, 1)
        return some, out

    def __call__(self, text: str, v: np.ndarray, allowed: np.ndarray, said_it: np.ndarray, piece: float = 1.0, waits: int = 0) -> np.ndarray:
        """ציון לכל תשובה. מה שלא מועמד מקבל 9-."""
        score = np.full(self.n, -9.0)
        some, x = self.features(text, v, allowed, said_it, piece=piece, waits=waits)
        if len(some):
            score[some] = np.maximum(self.trees(x), np.where((x[:, 0] >= 0.9) & (waits >= 0) & (piece > 0.2), x[:, 0], -9))      # נאמר מילה במילה
        return score
