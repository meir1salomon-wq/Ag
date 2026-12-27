"""תשובה לפי המשמעות של מה שנאמר, ולא לפי המילים.

אנשים אומרים את אותו דבר במאה דרכים, ושום רשימת מילים לא תתפוס את כולן. מודל קטן הופך כל משפט לנקודה במרחב, ומשפטים
שאומרים אותו דבר נופלים קרוב. כך "הקליינטים שלי מצפים לבן אדם" מגיע לתשובה שנכתבה על "הלקוחות שלי לא ידברו עם מכונה".
זה לוקח כמה עשרות אלפיות שנייה, ואז נאמרת תשובה טובה במקום שמודל השפה הקטן יתאמץ ויתחמק.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..hebrew.patterns import rx
from .echo import Echo
from .pick import Picker, Trees
from .scene import Scene

log = logging.getLogger("sochen.meaning")

SURE = 0.54              # מכאן התשובה הכתובה נאמרת כמו שהיא
_KEEP = re.compile(r"[▁א-תa-zA-Z0-9 .,!?'\"\-:;()/%&+״׳₪–…]*")
_PARTS = re.compile(r"(?<=[.?!])\s+|,\s+(?=ו?(?:למה|מה|איך|כמה|אבל|אז|תגיד|מי|ולמה)(?![א-ת]))")


def trim(source: Path, words_file: Path, folder: Path) -> None:
    """המודל יודע מאה שפות, ומחצית ממנו היא מילון. משאירים את העברית ומעט אנגלית, והוא תופס חצי ועונה אותו דבר."""
    import onnx
    from onnx import numpy_helper

    book = json.loads(words_file.read_text(encoding="utf-8"))
    words = book["model"]["vocab"]
    keep = [i for i, (w, _) in enumerate(words) if i < 4 or _KEEP.fullmatch(w) and (len(re.findall("[a-zA-Z]", w)) <= 3)]
    model = onnx.load(str(source))
    table = next(t for t in model.graph.initializer if list(t.dims)[:1] == [len(words)])
    table.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(table)[keep], table.name))
    book["model"]["vocab"] = [words[i] for i in keep]
    book["added_tokens"] = [t for t in book["added_tokens"] if t["id"] < 4]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tokenizer.json").write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
    part = folder / "model.part"
    (folder / "model.data").unlink(missing_ok=True)
    onnx.save(model, str(part), save_as_external_data=True, location="model.data", size_threshold=1024)
    part.replace(folder / "model.onnx")                      # בסוף: קיומו אומר שהכול מוכן


class Meaning:
    def __init__(self, folder: Path, threads: int = 2, light: bool = False):
        """``light``: המשקולות נשארות בקובץ והמערכת טוענת אותן כשצריך. 40 מגה בזיכרון במקום 330, ובמקום 30 אלפיות שנייה, 70."""
        import onnxruntime as ort
        from tokenizers import Tokenizer
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads, o.log_severity_level = threads, 1, 3
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        o.enable_cpu_mem_arena = False
        o.add_session_config_entry("session.disable_prepacking", str(int(light)))
        self._session = ort.InferenceSession(str(folder / "model.onnx"), o, providers=["CPUExecutionProvider"])
        self._book = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._book.enable_truncation(96)

    def __call__(self, texts: Sequence[str]) -> np.ndarray:
        out = []
        for t in texts:
            ids = np.array([self._book.encode(_bare(t)).ids], np.int64)
            v = self._session.run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids)})[0][0][0]
            out.append(v / np.linalg.norm(v))
        return np.array(out, np.float32)


_REQUEST = rx(r"(?:תספרי?|תגידי?|תני?|תסבירי?|תמכרי?|תמכור|תבחרי?|תעני?|תענה|דברי? איתי)|^ו?(?:מה|איך|למה|כמה|מתי|איפה|מי)(?= )")
_ME, _YOU = re.compile(r"(?<![א-ת])(?:אני|לי|שלי|אצלי|אותי|אנחנו|לנו|שלנו|עליי)(?![א-ת])"), re.compile(r"(?<![א-ת])ו?(?:אתה|לך|שלך|אצלך|אותך|אתם|לכם|שלכם|עליך|בך)(?![א-ת])")


def _whom(text: str) -> int:
    """על מי מדברים: 1 על עצמו, 1- על דניאל, 0 על שניהם או שלא נאמר."""
    return bool(_ME.search(text)) - bool(_YOU.search(text))


def _waits(part: str) -> bool:
    """החלק הזה מחכה לתשובה: שאלה, או בקשה כמו "תספר לי בדיחה". מה שלפניו הוא רק הרקע."""
    return "?" in part or bool(_REQUEST.search(part))


def pieces(text: str) -> list[tuple[str, float, int]]:
    """כל מה שנאמר, ואחריו כל משפט לחוד: איזה חלק הוא מהכול, והאם הוא זה שמחכה לתשובה."""
    parts = [p for p in _PARTS.split(text) if len(p.split()) >= 2]
    n, waiting = len(text.split()), any(map(_waits, parts))
    return [(text, 1.0, 0), *((p, len(p.split()) / n, (1 if _waits(p) else -1) if waiting else 0) for p in (parts if len(parts) > 1 else ()))]


def _bare(text: str) -> str:
    return re.sub(r"[?!.,]+\s*$", "", " ".join(text.split()))


_SELLS = re.compile(r"(?<![א-ת])[ושהבלמכ]{0,2}(?:שיחות|לקוח(?:ות|ה|ים)?|מתקשר(?:ים|ת|ות)?|טלפון|הצוות|לרשום|רושם|רשמתי|מחיר|תור|תורים|העסק|לחזור אליך|יחזרו|יחזור|נכנס|מענה|עונה|עונים|יענה|להזמין|מספר מדויק|סוגרים|המוצרים|עובד(?:ים|ות)|רשומה)(?![א-ת])")
_SELLS_HARD = re.compile(r"(?<![א-ת])ה?שיחות|מי עונה|מתקשרים אליך|לחזור אליך|ללקוחות|(?<![א-ת])לקוח")
_OF_TRADE = re.compile(r"(?<![א-ת])[ובלכמהש]{0,2}(בלמים|בולמים|בול עץ|עצים|לימון|טרקטורון|מעלי(?:ת|ות)|טכנאי|פודל|צמר|מסרגה|סלק|קובה|כופתאות|שניצל|קילו|חלות|חלה|עוגה|עוגות|אולם|חתונה|ארגזים|קרח|דייגים|דבש|דבורים|בניינים|בניין|מטופל(?:ת|ים)?|הסעות|הסעה|מיניבוס|אורתודונט|תספורת|משקפיים|זר|אבנים|כבאים|חדר בריחה|חדרי בריחה|צימר|סנפלינג|גוף האדם|שמלה|שמלות|פיצה|מגש|סיור|מושבים|איזה בד|בדים|ברז|כיור|צמיג|צמיגים|ריססו|מנעולן|דיסק|דונם|מטע|משכנתאות)(?![א-ת])")
REMEMBER = "סיפרת לי ש{}."


@dataclass
class Reply:
    asks: list[str]
    say: list[str]
    after: re.Pattern | None = None        # רק אם זה מה שדניאל שאל עכשיו
    about: re.Pattern | None = None        # תשובה על דבר מסוים: "תל אביב" ו"ברצלונה" קרובות במשמעות, והתשובה לא
    used: str = field(default="")
    do: str = ""                           # core.txt: מה עושים חוץ מלענות
    more: list[tuple[re.Pattern, str]] = field(default_factory=list)      # core.txt: "+ מה הוא עונה : מה אומרים". השיחה נמשכת על אותו נושא
    on: list[str] = field(default_factory=list)       # "*": המשך שמתאים כמעט לכל תשובה
    back: str = ""                         # "~": חזרה לעסק דרך מה שהוא סיפר
    fact: str = ""                         # "<": מה זוכרים ממנו
    _trade: frozenset[str] | None = field(default=None, repr=False)
    wish: str = ""                         # "&": מה מאחלים לו בפרידה

    @property
    def trade(self) -> frozenset[str]:
        """מילים של ענף אחד שיש בתשובה: "אם כתבת לי מחיר לבלמים". היא נאמרת רק למי שדיבר על זה."""
        if self._trade is None:
            said = set(_OF_TRADE.findall(self.say[0])) if self.say else set()
            self._trade = frozenset((w if " " in w else w[:4] if len(w) > 5 else w[:3]) for w in said | set(_OF_TRADE.findall(" ".join(self.asks)))) if said else frozenset()
        return self._trade

    @property
    def sells(self) -> bool:
        """מדברת על הטלפון של העסק או על הלקוחות שלו. למי שאין לו עסק, או למי שמספר על הבית, לא אומרים אותה."""
        return bool(self.say) and bool((_SELLS_HARD if self.do == "chat" else _SELLS).search(self.say[0]))

    @property
    def lines(self) -> list[str]:
        """כל מה שהוא עשוי לומר מכאן, לפי משפטים שמוקלטים מראש."""
        return [*self.say, *(x for _, x in self.more), *self.on, *filter(None, (self.back, self.wish, self.fact and REMEMBER.format(self.fact)))]


def _about(words: str) -> re.Pattern:
    """המילה חייבת להתחיל בתחילת מילה, אולי אחרי אות שימוש או אות של פועל: ``מת`` לא נמצאת בתוך "התעלמת"."""
    return re.compile(words if words.startswith("^") else rf"(?<![א-ת])[ובלכמהשתינא]{{0,3}}(?:{words})")


_OPEN = str.maketrans("ךםןףץ", "כמנפצ")


def _answer(words: str) -> re.Pattern:
    """מה הוא עונה באמצע נושא: מילים שלמות, עם אות שימוש לפניהן או סיומת של נקבה ורבים. "לא מפחד" זה לא "מפחד"."""
    more = "|".join(rf"{w[:-1]}(?:{w[-1]}|{w[-1].translate(_OPEN)}(?:ה|ת|ים|ות|י|ו))" if w[-1:] in "ךםןףץ" else rf"{w}(?:ת|ה|ים|ות|י|ו)?" for w in words.split("|") if len(w) > 2 and w[0] != "^")
    short = "|".join(w for w in words.split("|") if w and (len(w) <= 2 or w[0] == "^"))      # "כן" לבד, ולא בתוך "מוכן"
    if short:
        more = f"(?<![א-ת])(?:{short})" + (f"|{more}" if more else "")
    return re.compile(rf"(?<![א-ת])(?<!לא )(?<!בלי )(?:[ובלכמהש]{{1,2}}(?!(?:{short or "^"})(?![א-ת])))?(?:{more})(?![א-ת])")


def read(file: Path) -> list[Reply]:
    out = []
    for block in re.split(r"\n\s*\n", file.read_text(encoding="utf-8")) if file.exists() else ():
        r = Reply([], [])
        for line in filter(None, map(str.strip, block.split("\n"))):
            if line[0] == ">":
                r.asks += [x.strip() for x in line[1:].split("/") if x.strip()]
            elif line[0] == "@":
                r.after = re.compile(line[1:].strip())
            elif line[0] == "=":
                r.do = line[1:].strip()
            elif line[0] == "!":
                r.about = _about(line[1:].strip())
            elif line[0] == "+":
                rule, told = line[1:].split(" : ", 1)
                r.more.append((_answer(rule.strip()), told.strip()))
            elif line[0] == "*":
                r.on.append(line[1:].strip())
            elif line[0] in "~<&":
                setattr(r, {"~": "back", "<": "fact", "&": "wish"}[line[0]], line[1:].strip())
            elif line[0] != "#":
                r.say.append(line)
        if r.asks and (r.say or r.do):
            r.used = f"reply:{r.asks[0][:40]}"
            out.append(r)
    return out


def _saved(texts: list[str], meaning: Meaning, file: Path | None) -> np.ndarray:
    key = hashlib.sha256("\n".join(texts).encode()).hexdigest()
    try:
        if file and file.exists():
            with np.load(file, allow_pickle=False) as had:
                if str(had["key"]) == key:
                    return had["points"].astype(np.float32)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        log.info("הקובץ %s לא נקרא, ומחשבים מחדש", file)
    points = meaning(texts)
    if file:
        try:
            np.savez(file, key=np.array(key), points=points.astype(np.float16))
        except OSError as e:
            log.info("הנקודות לא נשמרו: %s", e)
    return points


class Replies:
    """מאגר התשובות של עסק אחד."""

    def __init__(self, replies: list[Reply], meaning: Meaning, saved: Path | None = None, core: Sequence[Reply] = ()):
        """``saved``: הנקודות של המשפטים במאגר. מחשבים אותן פעם אחת, כי במחשב חלש זה לוקח דקה."""
        self.replies, self.meaning = replies, meaning
        self._scene = Scene()
        self.core = list(core)                               # מה שכולם שואלים על הסוכן עצמו. הרבה ניסוחים לכל נושא
        both = [*replies, *self.core]
        texts = [a for r in both for a in r.asks]
        points = _saved([*texts, *(r.say[0] if r.say else r.asks[0] for r in both)], meaning, saved)
        points, says = points[:len(texts)], points[len(texts):]
        self._seen: dict[str, np.ndarray] = {}
        self._middle = points.mean(0)                        # מה שמשותף לכל המשפטים לא אומר כלום, אז מורידים אותו
        points = self._center(points)
        says = says - says.mean(0)
        self.echo = Echo(texts)
        self.picker = Picker(texts, np.repeat(np.arange(len(both)), [len(r.asks) for r in both]), points, says / np.maximum(1e-6, np.linalg.norm(says, axis=1, keepdims=True)), _whom, Trees())
        for r in self.core:
            r.used = f"core:{r.asks[0][:40]}"

    def _center(self, v: np.ndarray) -> np.ndarray:
        v = v - self._middle
        return v / np.maximum(1e-6, np.linalg.norm(v, axis=1, keepdims=True))

    def scene(self, text: str, last: str = "") -> float:
        """מדברים על החיים (גבוה) או על העסק (נמוך)."""
        return self._scene(self.meaning([text])[0], self.meaning([last])[0] if last else None)

    def vectors(self, texts: list[str]) -> np.ndarray:
        """משפטים כנקודות באותו מרחב של המאגר. מכפלה של שתיים היא כמה הן קרובות."""
        if len(self._seen) > 200:
            self._seen = {}
        seen = self._seen
        for t in texts:
            if t not in seen:
                seen[t] = self.meaning([t])[0]
        return self._center(np.array([seen[t] for t in texts]))

    def _score(self, text: str, last: str = "", skip: str = "", fits: Callable[[Reply], bool] | None = None) -> np.ndarray:
        """ציון לכל תשובה ולכל נושא. מי שאמר שלושה משפטים ברצף נבדק גם על כל אחד מהם, כי השאלה היא בדרך כלל רק באחד."""
        both = [*self.replies, *self.core]
        found = [r.about is None or bool(r.about.search(text)) for r in both]
        said_it = np.array([bool(r.about) and hit and not r.about.pattern.startswith("^(?!") for r, hit in zip(both, found)], float)
        may = np.array([hit and not (skip and skip in r.say) and not (r.after and not (last and r.after.search(last))) and not (fits and not fits(r)) for r, hit in zip(both, found)])
        said = pieces(text)
        return np.max([self.picker(t, v, may, said_it, share, waits) for (t, share, waits), v in zip(said, self.vectors([t for t, *_ in said]))], axis=0)

    def topic(self, text: str, weak: bool = False, fits: Callable[[Reply], bool] | None = None) -> tuple[Reply, float] | None:
        """הנושא שהוא שאל עליו, אם זה אחד מאלה שכולם שואלים. ``weak``: עדיף על "אני לא יודע"."""
        text = re.sub(r",? או שאני [א-ת]+[.!]*$", "", text)      # "תגיד לי מי החברה או שאני מנתקת"
        if not self.core or not text.strip():
            return None
        score = self._score(text, fits=fits)[len(self.replies):]
        best = int(score.argmax())
        return (self.core[best], float(score[best])) if score[best] >= (0.38 if weak else SURE) else None

    def find(self, text: str, last: str = "", skip: str = "", fits: Callable[[Reply], bool] | None = None) -> tuple[Reply, float] | None:
        """התשובה הקרובה ביותר, וכמה היא קרובה."""
        score = self._score(text, last, skip, fits)[:len(self.replies)]
        n = len(text.split())
        for i, r in enumerate(self.replies):
            if r.after and score[i] > -5:                    # תשובה לשאלה שלנו: אם שאלנו היא סבירה יותר
                score[i] += (0.2 if n <= 4 else 0.1 if n <= 9 else 0.05) if n <= 14 else -9
        best = int(score.argmax())
        return self.replies[best], float(score[best])


def replies(folder: Path, meaning: Meaning) -> Replies | None:
    """מאגר התשובות של עסק, אם יש לו כזה."""
    found = read(folder / "replies.txt")
    return Replies(found, meaning, folder / "replies.npz", read(folder / "core.txt")) if found else None
