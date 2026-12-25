"""מתקן שגיאות שמיעה: "חמה עולה שי עור" הוא "כמה עולה שיעור".

תמלול טועה כמעט תמיד במילה שנשמעת דומה: ח במקום כ, ט במקום ת, אות שימוש שנבלעה, או שתי מילים שנדבקו. לכן לכל מילה מחפשים
מילים שנשמעות כמוה, ובוחרים את הרצף שהכי סביר שלקוח יגיד לעסק הזה. הסבירות באה ממשפטי הלקוחות שבמאגרים, מהמידע של העסק,
ומשכיחות המילים בעברית. מילה משתנה רק כשהמשפט נעשה סביר בהרבה, ומילה מוכרת שיושבת טוב במקומה נשארת.

שכיחות המילים (words.gz) נגזרה מהמאגר wordfreq של Robyn Speer, ברישיון CC BY-SA 4.0.
"""

from __future__ import annotations

import gzip
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from functools import cache, lru_cache
from importlib import resources

from .names import KNOWN, SURNAMES

_FINAL = str.maketrans("ךםןףץ", "כמנפצ")
_ENDS = dict(zip("כמנפצ", "ךםןףץ", strict=True))
_SOUND = {**dict.fromkeys("אהועי", ""), **dict.fromkeys("בפ", "B"), **dict.fromkeys("כקחג", "K"), **dict.fromkeys("טתד", "T"), **dict.fromkeys("סשצז", "S"),
          **dict.fromkeys("מנ", "M"), "ל": "L", "ר": "R"}
_NEAR = {frozenset(p): c for c, pairs in {
    0.5: "אע אה עה כק חכ טת סש בו", 0.8: "בפ סז סצ צז שצ דת דט מנ גק חה חק יא יה וא יע יו", 1.4: "לר ופ חר כג נל שז תש".split()}.items()
    for p in (pairs.split() if isinstance(pairs, str) else pairs)}
_SOFT, _PREFIX = set("אהוי"), "והשבלמכ"
_TAILS = {"ימ", "ות", "ת", "ה", "מ", "נו", "תי", "י"}

_CHANGED = 1.1          # מחיר בסיס לכל שינוי. גבוה יותר: פחות תיקונים
_REAL = 1.4             # ותוספת כשמה שנשמע הוא מילה אמיתית. מודל תמלול טועה בה פחות, וגם הלקוח יודע מה הוא אומר
_FAR = 3.0              # מעל זה שתי מילים כבר לא נשמעות דומה
_NEARBY = 1.5           # ומילה אמיתית מתחלפת רק באחת שנשמעת כמעט אותו דבר
_MARGIN = 0.8           # כמה המשפט המתוקן צריך להיות סביר יותר
_OURS = -3.7            # סבירות ממוצעת למילה. משפט פחות סביר מזה הוא על משהו אחר לגמרי, ושם אין לנו מה לתקן
_UNSEEN = -8.6          # מילה שלא קיימת בשום מקום
# מי שעונה במילה אחת אומר כמעט תמיד אחת מאלה. אין משפט מסביב שיעזור להבין, אז משווים אליהן
_ANSWERS = ("כן לא בטח ברור אוקיי סבבה בסדר מתאים מעולה מצוין נכון בדיוק יאללה תודה אולי עדיף רגע שלום ביי היום מחר מחרתיים בבוקר בצהריים בערב "
            "ראשון שני שלישי רביעי חמישי שישי הראשון השני הראשונה השנייה שמונה תשע עשר שתיים שלוש ארבע חמש שבע פעמיים פעם מתי כמה איפה למה").split()


def _plain(word: str) -> str:
    return word.translate(_FINAL)


def _shape(word: str) -> str:
    return word[:-1] + _ENDS.get(word[-1], word[-1]) if len(word) > 1 else word


def _skeleton(word: str) -> str:
    return "".join(_SOUND.get(c, "") for c in _plain(word))


@cache
def _general() -> dict[str, float]:
    """כל מילה נפוצה בעברית, וההסתברות שלה (לוג עשרוני)."""
    raw = gzip.decompress(resources.files("sochen.hebrew").joinpath("words.gz").read_bytes()).decode()
    return {w: -int(level) / 100 for level, *words in (r.split(" ") for r in raw.splitlines()) for w in words}


def common(word: str) -> float:
    """כמה המילה נפוצה בעברית, בלוג עשרוני. מינוס 9 למילה שלא מוכרת."""
    return _general().get(word, -9.0)


@lru_cache(20000)
def distance(heard: str, word: str) -> float:
    """כמה שתי מילים נשמעות שונה. 0 = אותו דבר."""
    a, b = _plain(heard), _plain(word)
    short, long = sorted((a, b), key=len)
    if len(short) > 2 and long.startswith(short) and long[len(short):] in _TAILS:
        return 1.1                                           # "עובד" במקום "עובדים": סוף המילה נבלע
    last = [0.0]
    for j, y in enumerate(b):
        last.append(last[-1] + _gap(y, j, len(b)))
    for i, x in enumerate(a):
        row = [last[0] + _gap(x, i, len(a))]
        for j, y in enumerate(b):
            same = 0.0 if x == y else _NEAR.get(frozenset((x, y)), 2.6)
            row.append(min(last[j] + same, last[j + 1] + _gap(x, i, len(a)), row[j] + _gap(y, j, len(b))))
        last = row
    return last[-1]


def _same_but_gender(a: str, b: str) -> bool:
    short, long = sorted((_plain(a), _plain(b)), key=len)
    return long[:-1] == short and long[-1] in "תהי"


def _gap(letter: str, i: int, size: int) -> float:
    if letter in _SOFT:
        return 0.7
    return 1.2 if letter == "ע" or not i and letter in _PREFIX or i >= size - 1 and letter in "תמנ" else 2.2


def _words(text: str) -> list[str]:
    return re.findall(r"[א-ת]+", re.sub(r"(?<=[א-ת])[\"'׳״](?=[א-ת])", "", text))


class Mender:
    def __init__(self, sentences: Iterable[tuple[str, float]]):
        """``sentences``: (משפט, משקל). מה שלקוחות אומרים, ומה שכתוב על העסק."""
        self.one: Counter[str] = Counter()
        self.two: Counter[tuple[str, str]] = Counter()
        self.first: Counter[str] = Counter()
        for text, weight in sentences:
            for part in re.split(r"[.?!,:;\n]", text):
                ws = ["<", *_words(part), ">"]
                if len(ws) > 2:
                    for a, b in zip(ws, ws[1:], strict=False):
                        self.one[b] += weight
                        self.first[a] += weight
                        self.two[a, b] += weight
        self.total = sum(self.one.values()) or 1.0
        self.sounds: dict[str, list[str]] = defaultdict(list)
        known = {w for w in self.one if w not in "<>"} | {w for w, p in _general().items() if p > -4.6 and len(w) > 1}
        for w in known:
            s = _skeleton(w)
            for k in {s, *(s[:i] + s[i + 1:] for i in range(len(s)) if len(s) > 2)}:
                self.sounds[k].append(w)
        self._near = lru_cache(4000)(self._look)

    # ---- כמה סביר

    def _uni(self, w: str) -> float:
        """הסיכוי למילה, גם עם אות שימוש שעוד לא ראינו עליה."""
        ours = self.one.get(w, 0) / self.total
        if not ours and len(w) > 3 and w[0] in _PREFIX:
            ours = self.one.get(w[1:], 0) / self.total * 0.15
        return 0.6 * ours + 0.4 * 10 ** _general().get(w, _UNSEEN if len(w) > 1 else -9.0)

    def _next(self, a: str, b: str) -> float:
        """לוג ההסתברות ש-``b`` באה אחרי ``a``."""
        seen = self.first.get(a, 0)
        pair = self.two.get((a, b), 0) / (seen + 3) if seen else 0.0
        end = self.one[">"] / self.total if b == ">" else self._uni(b)
        return math.log10(pair + 0.4 * end + 1e-12)

    def score(self, text: str) -> float:
        """כמה סביר שלקוח יאמר את זה לעסק הזה, בממוצע למילה."""
        ws = ["<", *_words(text), ">"]
        return sum(self._next(a, b) for a, b in zip(ws, ws[1:], strict=False)) / (len(ws) - 1)

    # ---- מה עוד נשמע ככה

    def _look(self, w: str) -> tuple[tuple[tuple[str, ...], float], ...]:
        """((מילים, מחיר), ...) של מה שהמילה הזאת יכולה להיות."""
        found: dict[tuple[str, ...], float] = {(w,): 0.0}
        if w in KNOWN or w in SURNAMES:                      # שם של אדם הוא לא טעות
            return ((w,), 0.0),
        real = self.one.get(w, 0) >= 1 or _general().get(w, -9) > -6.1
        stems = [("", w)] + [(w[:n], w[n:]) for n in (1, 2) if len(w) - n >= 3 and all(c in _PREFIX for c in w[:n])]
        for head, body in stems:
            s = _skeleton(body)
            near = {x for k in {s, *(s[:i] + s[i + 1:] for i in range(len(s)) if len(s) > 2)} for x in self.sounds.get(k, ())}
            for x in near:
                if real and not head and _same_but_gender(body, x):          # "שוקלת" היא לא "שוקל". ככה יודעים איך לפנות אליה
                    continue
                if abs(len(x) - len(body)) <= 2 and x != body and (d := distance(body, x)) <= min(_NEARBY if real else _FAR, 0.75 * len(body)):
                    cost = _CHANGED + _REAL * real + d + 0.4 * bool(head)
                    if cost < found.get((head + x,), 9):
                        found[(head + x,)] = cost
        if _general().get(w, -9) < -5.6 and not self.one.get(w):         # מילה שלא קיימת: אולי שתיים שנדבקו
            for i in range(2, len(w) - 1):
                a, b = _shape(w[:i]), w[i:]
                if self._real(a) and (self._real(b) or _general().get(b, -9) > -6.6 and self.one.get(a, 0) > 50 or len(b) > 5 and b[0] in _PREFIX and self._real(b[1:])):
                    found[(a, b)] = 1.6
        best = sorted(found.items(), key=lambda x: x[1] - sum(math.log10(self._uni(y) + 1e-12) for y in x[0]) / len(x[0]))[:10]
        return tuple(best) if any(k == (w,) for k, _ in best) else ((((w,), 0.0)), *best)

    def _real(self, w: str) -> bool:
        return self.one.get(w, 0) >= 2 or _general().get(w, -9) > -4.4

    # ---- הרצף הסביר ביותר

    def choose(self, heard: str, others: Iterable[str] = (), sure: bool = False) -> str:
        """המשפט כפי שכנראה נאמר, מתוך מה שהתמלול שמע ומה שהוא התלבט לגביו. ``sure``: התמלול לא התלבט, אז רק תיקון מובהק."""
        size, best = len(_words(heard)), self.mend(heard, sure)
        value = self._total(best)
        for other in others:
            if len(_words(other)) == size and re.findall(r"\d+", other) == re.findall(r"\d+", heard):
                fixed = self.mend(other)
                if self._total(fixed) > value + 1.5:
                    best, value = fixed, self._total(fixed)
        return best

    def _total(self, text: str) -> float:
        return self.score(text) * (len(_words(text)) + 1)

    def _answer(self, w: str, sure: bool) -> str | None:
        """"מטעים" לבד, כתשובה, הוא "מתאים". None: זו מילה שהגיוני לומר, או שאין מילה אחת ברורה שנשמעת כמוה."""
        if w in _ANSWERS or w in KNOWN or w in SURNAMES or self.one.get(w, 0) >= 1 and common(w) > -8:
            return None
        far = (1.0 if sure else 1.4) if common(w) > -6.1 else min(_FAR, 0.6 * len(w))
        near = sorted((distance(w, x), x) for x in _ANSWERS)
        return near[0][1] if near[0][0] <= far and near[1][0] - near[0][0] >= 0.4 else None

    def mend(self, text: str, sure: bool = False) -> str:
        """המשפט אחרי תיקון. סימני הפיסוק והמספרים נשארים."""
        if len(ws := _words(text)) == 1 and not re.search(r"\d", text) and ws[0] in text and (meant := self._answer(ws[0], sure)):
            return text.replace(ws[0], meant)
        parts = re.findall(r"[א-ת]+(?:[\"'׳״][א-ת]+)*[\"'׳״]?|[^א-ת\s]+|\s+", text)
        spots = [i for i, p in enumerate(parts) if re.match(r"[א-ת]", p)]
        if not spots or len(spots) > 40:
            return text
        ways: dict[int, dict[str, tuple[float, float, list[tuple[int, tuple[str, ...]]]]]] = {0: {"<": (0.0, 0.0, [])}}
        for n, i in enumerate(spots):
            w = parts[i]
            options = [(1, k, c) for k, c in (self._near(w) if w.isalpha() else (((w,), 0.0),))]
            if n + 1 < len(spots) and spots[n + 1] == i + 2 and parts[i + 1].isspace():
                both = _plain(w) + parts[i + 2]
                if 3 <= len(both) <= 10 and both.isalpha() and self._real(both) and not (self._real(w) and self._real(parts[i + 2])):
                    options.append((2, (both,), 1.6))
            for prev, (total, _, path) in ways.get(n, {}).items():
                for size, words, cost in options:
                    value = total - cost
                    a = prev
                    for b in words:
                        value += self._next(a, b)
                        a = b
                    if size == 2:
                        value -= 1.0
                    there = ways.setdefault(n + size, {})
                    if a not in there or value > there[a][0]:
                        there[a] = (value, cost, [*path, (i, words)])
        end = [(v + self._next(a, ">"), path) for a, (v, _, path) in ways[len(spots)].items()]
        best, path = max(end, key=lambda x: x[0])
        said = ["<", *(parts[i] for i in spots), ">"]
        raw = sum(self._next(a, b) for a, b in zip(said, said[1:], strict=False))
        if best < raw + _MARGIN + sure or self._total(fixed := self._join(parts, spots, dict(path))) < _OURS * (len(_words(fixed)) + 1):
            return text
        return fixed

    @staticmethod
    def _join(parts: list[str], spots: list[int], taken: dict[int, tuple[str, ...]]) -> str:
        out = list(parts)
        for i in spots:
            if i in taken:
                out[i] = " ".join(taken[i])
            else:                                            # המילה נבלעה בזו שלפניה
                out[i - 1] = out[i] = ""
        return "".join(out)
