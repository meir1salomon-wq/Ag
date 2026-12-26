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
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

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


_ME, _YOU = re.compile(r"(?<![א-ת])(?:אני|לי|שלי|אצלי|אותי|אנחנו|לנו|שלנו|עליי)(?![א-ת])"), re.compile(r"(?<![א-ת])ו?(?:אתה|לך|שלך|אצלך|אותך|אתם|לכם|שלכם|עליך|בך)(?![א-ת])")


def _whom(text: str) -> int:
    """על מי מדברים: 1 על עצמו, 1- על דניאל, 0 על שניהם או שלא נאמר."""
    return bool(_ME.search(text)) - bool(_YOU.search(text))


def _bare(text: str) -> str:
    return re.sub(r"[?!.,]+\s*$", "", " ".join(text.split()))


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
    wish: str = ""                         # "&": מה מאחלים לו בפרידה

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


SAID_IT = 0.05


class Replies:
    """מאגר התשובות של עסק אחד."""

    def __init__(self, replies: list[Reply], meaning: Meaning, saved: Path | None = None, core: Sequence[Reply] = ()):
        """``saved``: הנקודות של המשפטים במאגר. מחשבים אותן פעם אחת, כי במחשב חלש זה לוקח דקה."""
        self.replies, self.meaning = replies, meaning
        self._which = np.repeat(np.arange(len(replies)), [len(r.asks) for r in replies])
        self.core = list(core)                               # מה שכולם שואלים על הסוכן עצמו. הרבה ניסוחים לכל נושא
        self._topic = np.repeat(np.arange(len(self.core)), [len(r.asks) for r in self.core])
        points = _saved([a for r in (*replies, *self.core) for a in r.asks], meaning, saved)
        points, heart = points[:len(self._which)], points[len(self._which):]
        self._seen: dict[str, np.ndarray] = {}
        self._whom = np.array([_whom(a) for r in replies for a in r.asks])
        self._middle = points.mean(0)                        # מה שמשותף לכל המשפטים לא אומר כלום, אז מורידים אותו
        self._points = self._center(points)
        self._heart = self._center(heart) if len(heart) else heart
        for r in self.core:
            r.used = f"core:{r.asks[0][:40]}"

    def _center(self, v: np.ndarray) -> np.ndarray:
        v = v - self._middle
        return v / np.maximum(1e-6, np.linalg.norm(v, axis=1, keepdims=True))

    def vectors(self, texts: list[str]) -> np.ndarray:
        """משפטים כנקודות באותו מרחב של המאגר. מכפלה של שתיים היא כמה הן קרובות."""
        if len(self._seen) > 200:
            self._seen = {}
        seen = self._seen
        for t in texts:
            if t not in seen:
                seen[t] = self.meaning([t])[0]
        return self._center(np.array([seen[t] for t in texts]))

    def topic(self, text: str, weak: bool = False) -> tuple[Reply, float] | None:
        """הנושא שהוא שאל עליו, אם זה אחד מאלה שכולם שואלים. כל נושא נמדד לפי שלושת הניסוחים הקרובים ולא לפי אחד,
        ורק נושא שבולט מעל כל האחרים נבחר: משפט אחד דומה במקרה, שלושה לא. ``weak``: עדיף על "אני לא יודע"."""
        text = re.sub(r",? או שאני [א-ת]+[.!]*$", "", text)      # "תגיד לי מי החברה או שאני מנתקת"
        parts = [p for p in re.split(r"(?<=[.?!,])\s+", text) if len(p.split()) >= 2]
        asked = [text, *(parts if len(parts) > 1 else ())]
        if not self.core or not text.strip():
            return None
        near = self.vectors(asked) @ self._heart.T
        score = np.empty((len(asked), len(self.core)))
        for k in range(len(self.core)):
            best = np.sort(near[:, self._topic == k], axis=1)[:, ::-1]
            score[:, k] = (best[:, 0] + best[:, :3].mean(1)) / 2
        asks = any("?" in p for p in parts)
        for i, p in enumerate(asked):
            score[i] -= 0.03 * bool(i) + 0.1 * bool(i and asks and "?" not in p)      # "אתה בחור טוב. יש לך אבא ואמא?": עונים על השאלה
        for k, r in enumerate(self.core):
            if r.about and not r.about.search(text):
                score[:, k] = -9
        flat = score.max(0)
        if score.shape[1] < 2:
            return None
        first, second = np.argsort(-flat)[:2]
        sure, clear = float(flat[first]), float(flat[first] - flat[second])
        clear += 0.07 * (self.core[first].do == self.core[second].do == "chat")      # שני נושאים קרובים של פטפוט: שניהם בסדר
        return (self.core[first], sure) if sure >= 0.62 and clear >= 0.07 or sure >= 0.54 and clear >= 0.13 or weak and sure >= 0.44 and clear >= 0.04 else None

    def find(self, text: str, last: str = "", skip: str = "") -> tuple[Reply, float] | None:
        """התשובה הקרובה ביותר, וכמה היא קרובה. באמירה ארוכה בודקים גם כל חלק ממנה, כי השאלה היא בדרך כלל בסוף."""
        parts = [p for p in _PARTS.split(text) if len(p.split()) >= 3]
        asked = [text, *(parts if len(parts) > 1 else ())]
        near = self.vectors(asked) @ self._points.T
        near[1:] -= 0.04                                     # חלק של משפט פחות בטוח מהמשפט כולו
        if len(parts) > 1 and "?" in parts[-1]:              # השאלה היא מה שמחכה לתשובה, ומה שלפניה הוא רק הרקע
            near[[i for i, p in enumerate(asked) if i and "?" not in p]] -= 0.06
        near = near.max(0)
        if whom := _whom(text):                              # "אני עייף" ו"אתה מתעייף?" קרובים במשמעות, אבל מדברים על מישהו אחר
            near[self._whom == -whom] -= 0.12
        for i, r in enumerate(self.replies):
            if skip and skip in r.say or r.about and not r.about.search(text):
                near[self._which == i] = -9
            elif r.about and not r.about.pattern.startswith("^(?!"):      # המילה שהתשובה הזאת חייבת באמת נאמרה, אז היא בטוחה יותר
                near[self._which == i] += SAID_IT
            if r.after:                                      # תשובה לשאלה שלנו: אם לא שאלנו היא לא קיימת, ואם שאלנו היא סבירה יותר
                fits = bool(last and r.after.search(last)) and len(text.split()) <= 14
                near[self._which == i] += (0.2 if len(text.split()) <= 4 else 0.1 if len(text.split()) <= 9 else 0.05) if fits else -9
        best = int(near.argmax())
        return self.replies[self._which[best]], float(near[best])


def replies(folder: Path, meaning: Meaning) -> Replies | None:
    """מאגר התשובות של עסק, אם יש לו כזה."""
    found = read(folder / "replies.txt")
    return Replies(found, meaning, folder / "replies.npz", read(folder / "core.txt")) if found else None
