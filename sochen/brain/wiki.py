"""ידע כללי על המחשב עצמו: ויקיפדיה העברית, חתוכה לקטעים קצרים שאפשר לחפש בהם בלי אינטרנט.

מודל קטן מדבר יפה אבל יודע מעט, וכשהוא לא יודע הוא ממציא. לכן כששואלים אותו שאלת ידע מחפשים קודם את הקטע שעונה עליה,
והוא מקבל אותו באוזן. החיפוש עצמו לוקח אלפיות שנייה. כשאין קטע שבאמת מתאים לא נותנים כלום: קטע לא קשור מטעה יותר מכלום.
"""

from __future__ import annotations

import logging
import math
import re
import sqlite3
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("sochen.wiki")

VERSION = 1
_WORD = re.compile(r"[א-ת]+(?:[\"״'׳][א-ת]+)*|[a-z]+|\d+", re.I)
_FINALS = str.maketrans("ךםןףץ", "כמנפצ")
_SUFFIX = re.compile(r"(?:יות|ות|ים|יה|ית|ייה|ה|ת|י|א)$")
_PER_ARTICLE = 14_000               # תווים. מה שרחוק יותר בערך ארוך הוא כבר פרטים שלא שואלים בטלפון
_PASSAGE = 420
# כותרות של סוף ערך, ואחריהן אין יותר מידע
_TAIL = re.compile(r"^(?:ראו גם|לקריאה נוספת|קישורים חיצוניים|הערות שוליים|ביאורים|גלריה|גלריית תמונות|דיסקוגרפיה|פילמוגרפיה|מקורות|ספריו|ספריה|כתביו)\s*$", re.M)
_SKIP = re.compile(r"\((?:פירושונים|דף פירוש)|^(?:רשימת|קטגוריה|תבנית|פורטל|\d+ ב[א-ת]+$|\d{1,4}$)")

# מילים שיש בכל שאלה ולא אומרות על מה היא
_COMMON = set("""מה מי למה מדוע איך איפה היכן מתי כמה איזה איזו אילו האם זה זו זאת הוא היא הם הן אני אתה את אתם אנחנו של על עם אל אם או כי גם רק לא כן יש אין היה הייתה היו יהיה להיות
 בין לבין אחרי לפני תוך כמו יותר פחות הכי מאוד בכלל בעצם בעצמו פתאום תמיד אף פעם עוד כבר עכשיו היום אז אבל ש שהן שהם שהוא שהיא שזה כש לי לך לו לה לנו לכם להם אותי אותך אותו אותה אותם
 תגיד תגידי ספר ספרי תספר תסביר תסבירי יודע יודעת חושב חושבת דעתך אומר אומרת אומרים נכון באמת בדיוק בערך סתם נגיד שאלה משהו מישהו דבר דברים אדם אנשים בן בת קורה קרה עושה עושים עושות לעשות אפשר צריך
 שמעת מכיר מכירה קוראים נקרא נקראת לוקח עולה גורם נחשב ההבדל הבדל הסיבה בעולם שלנו שלי שלך שלו שלה ככה וואלה אחי טוב טובה הרבה קצת""".split())


@lru_cache(200_000)
def stem(word: str) -> str:
    """גזע גס: בלי אות שימוש אחת בהתחלה ובלי סיומת. אותו דבר נעשה לטקסט ולשאלה, ולכן טעות עקבית לא מפריעה."""
    w = re.sub("[\"״'׳]", "", word).lower().translate(_FINALS)
    if not "א" <= w[:1] <= "ת":
        return w
    if len(w) >= 5 and w[0] in "הובלמשכ":
        w = w[2:] if w[:2] in ("וה", "שה", "וב", "ול", "ומ", "וש", "כש", "מה") and len(w) >= 6 else w[1:]
    cut = _SUFFIX.sub("", w)
    return cut if len(cut) >= 3 else w


def stems(text: str) -> list[str]:
    return [stem(w) for w in _WORD.findall(text)]


def question_words(text: str) -> list[str]:
    return [w for w in dict.fromkeys(x.lower() for x in _WORD.findall(text)) if w not in _COMMON and (w[1:] not in _COMMON or w[0] not in "ושה") and len(w) > 1]


def _dates(m: re.Match) -> str:
    """מהסוגריים שאחרי שם של אדם נשארות רק השנים: "(3 במאי 1898, קייב – 8 בדצמבר 1978)"."""
    years = re.findall(r"(?<!\d)1\d{3}(?!\d)|(?<!\d)20\d\d(?!\d)", m[0])
    if len(years) >= 2 and re.search("[–—-]", m[0]):
        return f"(נולד ב-{years[0]}, מת ב-{years[-1]})"
    return f"(נולד ב-{years[0]})" if years and "נולד" in m[0] else m[0]


def _clean(text: str) -> str:
    text = re.sub(r"\((?:ב?(?:אנגלית|לטינית|יוונית|ערבית|צרפתית|גרמנית|רוסית|ספרדית|איטלקית|שם מדעי|תעתיק|IPA)|[^()א-ת]*)[^()]*\)", "", text)
    return re.sub(r"\s+([,.])", r"\1", re.sub(r"[ \t\xa0]+", " ", text)).strip()


_LIFE = re.compile(r"(?<=.)\((?=[^()]*\d{4})[^()]*\)")


def passages(text: str) -> Iterator[str]:
    """קטעים של כמה משפטים שלמים. כותרת של פרק נדבקת לקטע שאחריה."""
    if m := _TAIL.search(text):
        text = text[: m.start()]
    now, head = "", ""
    text = _LIFE.sub(_dates, text, count=1)
    for line in text[:_PER_ARTICLE].split("\n"):
        line = _clean(line)
        if not line:
            continue
        if len(line) < 45 and line[-1] not in ".!?:;":
            if len(now) > 80:
                yield now
            now, head = "", f"{line}: "
            continue
        for sentence in re.split(r"(?<=[.!?]) (?=[א-ת\"\d])", line):
            if now and len(now) + len(sentence) > _PASSAGE:
                yield now
                now = ""
            now = f"{now} {sentence}" if now else head + sentence
            head = ""
    if len(now) > 60:
        yield now


# ---------------------------------------------------------------- בנייה

_PERSON = re.compile(r"^[^.]{0,160}\([^)]*(?:נולדה?|\d{3,4})")


def _names(title: str, text: str) -> list[tuple[str, int]]:
    """איך יקראו לזה בשיחה: "אוורסט", ואדם גם בשם המשפחה בלבד."""
    bare = [stem(w) for w in _WORD.findall(re.sub(r" ?\(.*", "", title))]
    out = [(" ".join(bare), 0)]
    if 2 <= len(bare) <= 4 and "(" not in title and len(text) > 5000 and _PERSON.match(text):
        out += [(" ".join(bare[i:]), 1) for i in range(1, len(bare))]
        if len(text) > 25_000 and len(bare[0]) > 4:          # "נפוליאון"
            out.append((bare[0], 1))
    if "-" in title and len(first := [stem(w) for w in _WORD.findall(title.split("-")[0])]) > 1:
        out.append((" ".join(first), 1))                     # "תל אביב-יפו"
    if (loose := _loose(bare)) != out[0][0]:
        out.append((loose, 2))
    return [(k, alt) for k, alt in out if k]


def _loose(bare: list[str]) -> str:
    """כתיב מלא וחסר: "טיטאניק" ו"טיטניק"."""
    return "~" + " ".join(w[:1] + re.sub("[אוי]", "", w[1:]) if len(w) > 4 else w for w in bare)


def build(articles: Iterable[tuple[str, str]], file: Path, tell: Callable[[int], None] = lambda n: None) -> int:
    """בונה את הספר. נכתב בצד ומוחלף רק בסוף, כדי שהפסקה באמצע לא תשאיר ספר חצי ריק."""
    part = file.with_suffix(".part")
    part.unlink(missing_ok=True)
    db = sqlite3.connect(part)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE info(version INT, docs INT);"
                     "CREATE TABLE doc(id INTEGER PRIMARY KEY, title TEXT, size INT, body BLOB); CREATE TABLE name(key TEXT, alt INT, doc INT);"
                     "CREATE TABLE word(key TEXT PRIMARY KEY, n INT) WITHOUT ROWID;")
    docs, words = 0, Counter[str]()
    for title, text in articles:
        if len(text) < 600 or _SKIP.search(title) or not (parts := list(passages(text))):
            continue
        docs += 1
        words.update(set(stems(f"{title} {text[:3000]}")))
        db.execute("INSERT INTO doc VALUES (?,?,?,?)", (docs, title, len(text), zlib.compress("\n".join(parts).encode(), 6)))
        db.executemany("INSERT INTO name VALUES (?,?,?)", ((k, alt, docs) for k, alt in _names(title, text)))
        if docs % 500 == 0:
            tell(docs)
    db.executemany("INSERT INTO word VALUES (?,?)", sorted((w, n) for w, n in words.items() if n > 2))
    db.execute("INSERT INTO info VALUES (?,?)", (VERSION, docs))
    db.commit()
    db.execute("CREATE INDEX name_key ON name(key)")
    db.commit()
    db.close()
    part.replace(file)
    return docs


# ---------------------------------------------------------------- חיפוש

@dataclass
class Fact:
    title: str
    text: str
    score: float


class Wiki:
    def __init__(self, file: Path):
        self.db = sqlite3.connect(f"file:{file.as_posix()}?mode=ro", uri=True, check_same_thread=False)
        version, self.docs = self.db.execute("SELECT version, docs FROM info").fetchone()
        if version != VERSION:
            raise ValueError("הספר נבנה בגרסה אחרת")

    def _weight(self, s: str) -> float:
        """מילה נדירה אומרת הרבה על הנושא, ומילה נפוצה כמעט כלום."""
        found = self.db.execute("SELECT n FROM word WHERE key = ?", (s,)).fetchone()
        return math.log((self.docs + 1) / ((found[0] if found else 2) + 1)) + 0.3

    def find(self, question: str, least: float = 0.95) -> Fact | None:
        best = self.search(question, 1)
        return best[0] if best and best[0].score >= least else None

    def search(self, question: str, n: int = 5) -> list[Fact]:
        """רק ערכים שזה השם שלהם, ובתוכם המשפט שעונה. ערך שסתם מזכיר את המילים כמעט תמיד מדבר על משהו אחר."""
        words = question_words(question)
        weight = {s: self._weight(s) for s in (stem(w) for w in words)}
        if not weight:
            return []
        spans = list({" ".join(stem(w) for w in words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 4) + 1)})
        rows = self._named(spans) or self._named([_loose(k.split()) for k in spans if len(k) > 4])
        numeric = bool(re.search(r"(?<![א-ת])(?:כמה|מתי|באיזו שנה|מה (?:המרחק|הגובה|הגודל))(?![א-ת])", question))
        found = [f for _, alt, title, size, body in rows if (f := _answer(title, size, zlib.decompress(body).decode().split("\n"), alt, words, weight, numeric))]
        return sorted(found, key=lambda f: -f.score)[:n]

    def _named(self, spans: list[str]) -> list[tuple]:
        return self.db.execute(f"SELECT doc, min(alt), title, size, body FROM name JOIN doc ON doc.id = name.doc WHERE key IN ({','.join('?' * len(spans))}) "
                               "GROUP BY doc ORDER BY size DESC LIMIT 30", spans).fetchall()


def _answer(title: str, size: int, parts: list[str], alt: int, words: list[str], weight: dict[str, float], numeric: bool) -> Fact | None:
    named, (mean, least) = set(stems(title)), _title_fit(title, words)
    if not alt and least < 0.8 or alt == 1 and mean < 0.3:
        return None
    if alt == 2 and not any(SequenceMatcher(None, t, w).ratio() >= 0.8 for t in _WORD.findall(title) if len(t) > 3 for w in words):
        return None
    if alt == 2:                                             # אותה מילה בכתיב אחר: מבחינת הניקוד היא נאמרה
        weight = dict.fromkeys(named, 5.0) | {s: w for s, w in weight.items() if _loose([s]) not in {_loose([t]) for t in named}}
    total, best, say = sum(weight.values()), -1.0, ""
    lead = re.split(_BREAK, parts[0])[0]
    subject = sum(w for s, w in weight.items() if s in named) / total
    for i, text in enumerate(parts[:45]):
        sentences = re.split(_BREAK, text)
        for j, sentence in enumerate(sentences):
            got = set(stems(sentence))
            cover = sum(w for s, w in weight.items() if s in named or s in got) / total
            score = cover + 0.08 * (i == 0) - 0.01 * j * (i == 0) + 0.05 * bool(numeric and re.search(r"\d", sentence)) - 0.1 * (len(sentence) > 330) - 0.15 * bool(_LEANS.match(sentence))
            if score > best:
                best, say = score, sentence
                if len(say) < 170 and j + 1 < len(sentences):
                    say += " " + sentences[j + 1]
                if i and len(say) < 220:
                    say = f"{lead[:180]} {say}"
    return Fact(title, say[:400], round(best + 0.25 * subject + 0.03 * math.log(size / 1000 + 1) - 0.25 * ("(" in title) - 0.15 * (alt == 1), 3))


_LEANS = re.compile(r"(?:ה?שניים|השלושה|הוא|היא|הם|הן|זה|זאת|כך|לכן|עם זאת|אולם|לאחר מכן|בנוסף|למשל|כמו כן|על כן|לעומת זאת)(?![א-ת])")      # נשען על מה שנאמר לפניו, ולבד אינו מובן
_BREAK = re.compile(r"(?<=[.!?]) (?=[א-ת\"\d])")


def _title_fit(title: str, words: list[str]) -> tuple[float, float]:
    """עד כמה הכותרת היא מה ששאלו עליו. "המדינה" היא "מדינה", ולא "מדין"."""
    name = _WORD.findall(re.sub(r" ?\(.*", "", title).lower())
    if not name:
        return 0.0, 0.0
    fits = [max((_same(t, w) for w in words), default=0.0) for t in name]
    return sum(fits) / len(fits), min(fits)


def _same(title: str, word: str) -> float:
    if title == word or word.endswith(title) and set(word[: -len(title)]) <= set("הובלמשכ") and len(word) - len(title) <= 2:
        return 1.0
    if title.startswith("ה") and title[1:] == word:
        return 0.9
    if stem(title) != stem(word):
        return 0.0
    bare = word[1:] if word[:1] == "ה" else word
    return 0.8 if re.sub(r"(?:ים|ות)$", "", title) == re.sub(r"(?:ים|ות)$", "", bare) or title[:-1] == bare[:-1] and len(title) == len(bare) else 0.3


# ---------------------------------------------------------------- עובדות יומיום

@lru_cache(1)
def _everyday() -> list[tuple[list[set[str]], str]]:
    out = []
    for line in (Path(__file__).parent / "playbooks/facts.txt").read_text(encoding="utf-8").splitlines():
        if "|" in line and line[0] != "#":
            asks, answer = line.split("|", 1)
            out.append(([{stem(w) for w in question_words(a)} for a in asks.split("/")], answer.strip()))
    return out


def answers() -> list[str]:
    """כל התשובות שנכתבו מראש, כדי להקריא אותן מראש."""
    return [text.rstrip(".") for _, text in _everyday()]


def everyday(question: str) -> str:
    """עובדה מהרשימה הכתובה, אם השאלה היא באמת עליה: כל מילות התוכן של אחד הניסוחים, וכמעט בלי מילים אחרות."""
    asked = {stem(w) for w in question_words(question) if w not in ("נורא", "הנורא")}      # "זה נורא" הוא לא נורה
    best, answer = 0.0, ""
    for ways, text in _everyday():
        for way in ways:
            both = len(way & asked)
            if way and both == len(way) and len(way) + 1 >= len(asked) - (len(way) > 2) and (score := both / len(asked | way) + both / 100) > best:
                best, answer = score, text
    return answer if best >= 0.5 else ""
