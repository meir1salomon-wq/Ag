"""מה הלקוח אמר על המוצרים: איזה, כמה, ומה לעשות איתם.

"תביא לי שני גלקסי", "וגם כיסוי", "בלי המטען", "במקום הקטן את הגדול". אנשים לא אומרים שם מלא של מוצר,
ולכן "האייפון" יכול להיות אחד משניים, "24" הוא דגם ולא כמות, ו"אייפון 14" הוא מוצר שאין לנו.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..hebrew.parse import number_words
from ..hebrew.patterns import rx
from .business import Product
from .knowledge import stem

_TOKEN = re.compile(r"[א-ת][א-ת'\"]*|[A-Za-z]+|\d+(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
_ONES = {"אחד": 1, "אחת": 1, "שני": 2, "שתי": 2, "שניים": 2, "שתיים": 2, "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5,
         "שישה": 6, "שש": 6, "שבעה": 7, "שבע": 7, "שמונה": 8, "תשעה": 9, "תשע": 9, "עשרה": 10, "עשר": 10, "זוג": 2, "פעמיים": 2}
_SKIP = {"של", "ה", "יחידות", "יחידה", "חתיכות", "פעמים", "קופסאות", "חבילות של", "את", "לי", "לנו"}      # "שלוש יחידות של אייפון"
_EACH = {"יחידות", "יחידה", "חתיכות", "פעמים", "כאלה", "כאלו", "כזה", "כזאת", "בבקשה", "תודה"}
_NOT_COUNT = {"שקל", "שקלים", "ש", "שח", "אלף", "אלפים", "מאות", "אגורות", "גיגה", "אינץ", "אינצ", "ימים", "יום", "שעות", "שעה", "דקות", "חודשים", "חודש", "שבועות",
              "שנים", "שנה", "תשלומים", "אחוז", "אחוזים", "מטר", "מטרים", "סנטימטר", "סמ", "קילו", "ליטר", "אנשים", "ילדים", "צבעים", "דגמים", "סוגים", "אפשרויות"}
_NO = r"(?:בלי|ללא|חוץ מ|תוריד[יו]?|להוריד|תסיר[יו]?|להסיר|תמחק[יו]?|למחוק|תבטל[יו]?|לבטל|תוותר[יו]? על|לוותר על|מוותר(?:ת)? על|" \
      r"לא (?:צריכה?|צריכים|רוצה|רוצים|חייבת?|חייבים|מעוניינת?|בא לי)|אין (?:לי |לנו )?צורך(?: ב)?|עזוב|עזבי|לא)"
_BEFORE_NO = rx(rf"{_NO}(?: (?:לי|לנו|לך|כבר|גם|בבקשה|בכלל|באמת))*(?: את)?(?: ה)?[\s-]*$")
_AFTER_NO = rx(r"^[\s,]*(?:(?:כבר|בעצם|זה|אותו|אותה|אני|אנחנו) )*(?:לא (?:צריכה?|צריכים|רוצה|רוצים|חייבת?|חייבים)|תוריד[יו]?|להוריד|תסיר[יו]?|תמחק[יו]?|עזוב|עזבי|תבטל[יו]?|מיותר(?:ת)?|לא(?! (?:יקר|זול|כולל|רע))(?=[\s.,!]*$))")
_INSTEAD = rx(r"(?:במקום|לא את)(?: ה)?[\s-]*$")
_ADD = rx(r"(?:גם|עוד|תוסיפ[יו]|תוסיף|להוסיף|תוסיפו|אוסיף|נוסיף|בנוסף|פלוס|יחד עם|ביחד עם|בתוספת|וביחד איתו|עם|ו)(?: (?:לי|לנו|לזה|להזמנה|בבקשה|כבר|גם|את|איזה|איזו))*(?: ה)?[\s-]*$")
_FIX = rx(r"בעצם|במקום|התכוונתי|טעיתי|תשנ[יו]|תשנה|לשנות|תחליפ[יו]|תחליף|להחליף|תעביר[יו]?|תיקון|עדיף|אם כבר|שיניתי|אז רק|רק")
_JUST = rx(r"(?<![א-ת])(?:רק|בעצם רק|אך ורק)(?: את)?(?: ה)?[\s-]*$")
_COUNT_ONLY = rx(r"^(?:(?:אה+|שכחתי|אופס|אז|לא|בעצם|רק|סליחה|רגע|כן|אוקיי|טוב|תעש[הי]|תעשו|תביא[יו]?|תרשמ[יו]?|תרשום|תשנה|תשני|אני|אנחנו|צריכה?|צריכים|רוצה|רוצים|אקח|ניקח|לוקחת?|לוקחים|קחי?|לי|לנו|שכחתי|שיהיו|שיהיה|יהיו|את זה|ל|"
                 r"תוסיף|תוסיפ[יו]|להוסיף|עוד|מזה|מהם|כמות|הכמות|של)[\s,.]+)*(?P<n>[א-ת]+|\d{1,3})(?: (?:כאלה|כאלו|כזה|כזאת|יחידות|יחידה|חתיכות|בבקשה|מזה|מהם|מאלה|תודה|ביחד|סך הכול))*[\s.,!]*$")
_ONE_MORE = rx(r"(?<![א-ת])עוד (?:אחד|אחת|כזה|כזאת|יחידה)(?![א-ת])")


@dataclass
class Mention:
    """מוצר שנזכר במשפט. כשיש כמה ``items``, המילים מתאימות לכולם, וצריך לברר איזה."""
    items: list[Product]
    start: int
    end: int
    op: str = "set"               # set | add | remove
    count: int | None = None
    sure: bool = True             # נאמר שם העצם עצמו ("אייפון"), ולא רק מילה מתוך השם ("הפרו")
    model: str = ""               # "אייפון 14": מספר שאין לאף מוצר שלנו
    full: bool = True             # נאמר השם כולו. "עוגה ליום הולדת" היא עוד לא "עוגת שוקולד ליום הולדת"

    @property
    def one(self) -> Product | None:
        return self.items[0] if len(self.items) == 1 and not self.model else None


@dataclass
class _Word:
    text: str
    start: int
    end: int
    roots: set = field(default_factory=set)
    n: int | None = None          # הערך, אם זו מילת מספר
    digits: bool = False          # נאמר בספרות או בכמה מילים ("חמש עשרה"). ככה נשמע דגם, ולא כמות


def _root(word: str) -> str:
    """המילה בלי הסיומת. אותיות שימוש נשארות, כי ב"כיסוי" הכ' היא חלק מהמילה. לכן האות ז' בהתחלה, ש-stem לא נוגע בה."""
    return stem("ז" + word.replace("'", "").replace('"', ""))[1:] if re.match("[א-ת]", word) else word.lower()


def _roots(word: str) -> set[str]:
    """המילה עם כל דרך סבירה להוריד ממנה אותיות שימוש: "וכרית", "שהכיסוי"."""
    m = re.match("[והבלכמש]{1,3}", word)
    cuts = range(len(m[0]) + 1) if m else (0,)
    return {_root(word[i:]) for i in cuts if i == 0 or len(word) - i >= 3}


def _spelling(root: str) -> str:
    """בלי אותיות הניקוד: "איפון" ו"אייפון", "גלאקסי" ו"גלקסי". ריק כשנשארות פחות משלוש אותיות, ואז כל דבר דומה להכול."""
    bare = root[:1] + re.sub("[איו]", "", root[1:])
    return bare if len(bare) >= 3 else ""


def _same(key, word: _Word, loose: bool) -> bool:
    """האם המילה שנאמרה היא המילה הזאת משם המוצר. ``loose``: גם בכתיב אחר."""
    if key in word.roots or not loose or not isinstance(key, str):
        return key in word.roots
    return bool(bare := _spelling(key)) and any(isinstance(r, str) and _spelling(r) == bare and (_within(r, key) or _within(key, r)) for r in word.roots)


def _within(a: str, b: str) -> bool:
    """כל האותיות של ``a`` נמצאות ב-``b`` לפי הסדר. "איפון" הוא "אייפון", ו"אופניים" לא."""
    rest = iter(b)
    return all(c in rest for c in a)


def _words(text: str) -> list[_Word]:
    raw = [(m[0], m.start(), m.end()) for m in _TOKEN.finditer(text)]
    out, i = [], 0
    while i < len(raw):
        w, a, z = raw[i]
        if w[0].isdigit():
            n = float(w.replace(",", ""))
            out.append(_Word(w, a, z, {("#", n)}, int(n) if n == int(n) else None, True))
            i += 1
            continue
        j = i + 1                                            # "עשרים וארבע", "חמש עשרה": מספר אחד
        while j < len(raw) and not text[raw[j - 1][2]:raw[j][1]].strip() and number_words(raw[j][0]) and len(both := number_words(text[a:raw[j][2]])) == 1 \
                and (number_words(w) or both != number_words(raw[j][0])):      # "לשנים עשר": "לשנים" לבד היא לא מספר
            j += 1
        values = number_words(text[a:raw[j - 1][2]])
        if j > i + 1 and len(values) == 1:
            out.append(_Word(text[a:raw[j - 1][2]], a, raw[j - 1][2], {("#", values[0])}, int(values[0]), True))
            i = j
            continue
        n = _ONES.get(w) or _ONES.get(w[1:] if w[0] in "ול" else "")
        out.append(_Word(w, a, z, _roots(w) | ({("#", float(n))} if n else set()), n))
        i += 1
    return out


def _name(p: Product) -> list:
    keys = []
    for w in _words(p.name):
        numbers = [k for k in w.roots if isinstance(k, tuple)]
        keys.append(numbers[0] if w.digits and numbers else _root(w.text))
    return keys


def _match(names: dict[str, list], words: list[_Word], i: int, loose: bool) -> dict[str, int]:
    """לכל מוצר, כמה מילים ברצף מהמקום הזה שייכות לשם שלו."""
    found = {}
    for key, name in names.items():
        left, j, hits = list(name), i, 0
        while j < len(words):
            part = next((k for k in left if _same(k, words[j], loose)), None)
            if part is None:
                if hits and words[j].text in ("ה", "של", "עם") and j + 1 < len(words) and any(_same(k, words[j + 1], loose) for k in left):
                    j += 1
                    continue
                break
            left.remove(part)
            hits, j = hits + 1, j + 1
        if hits:
            found[key] = j - i
    return found


def mentions(products: list[Product], text: str, picking: bool = False) -> list[Mention]:
    """המוצרים שנזכרו, לפי הסדר. ``picking``: שאלנו "איזה מהם?", ולכן גם "15" או "זוגי" לבד הם תשובה."""
    names = {p.id: _name(p) for p in products}
    words, out, i = _words(text), [], 0
    while i < len(words):
        found = _match(names, words, i, loose=False) or _match(names, words, i, loose=True)
        first = words[i]
        the = text[:first.start].rstrip("- ").endswith("ה") and re.search(r"(?<![א-ת])ה[- ]?$", text[:first.start])
        if first.n is not None and found and max(found.values()) < 2 and not (picking and first.digits or the):      # "שני", "2" לבד הם כמות
            found = {}
        if not found:
            i += 1
            continue
        span = max(found.values())
        items = [p for p in products if found.get(p.id) == span]
        said = [w for w in words[i:i + span] if w.text not in ("ה", "של", "עם")]
        whole = [p for p in items if len(names[p.id]) == len(said)]
        full = bool(whole)
        sure = any(_same(names[p.id][0], w, True) for p in items for w in said)
        if not whole and not sure:                           # "את ה-15": זה בלי ה"פרו"
            whole = [p for p in items if len(names[p.id]) == len(said) + 1]
        m = Mention(whole or items, first.start, words[i + span - 1].end, sure=sure, full=full)
        i += span
        if len(m.items) > 1 and i < len(words) and words[i].digits and not text[m.end:words[i].start].strip("- ") and _numbered(m.items, names) \
                and not (i + 1 < len(words) and words[i + 1].text in _NOT_COUNT | _EACH):
            m.model, m.end = words[i].text, words[i].end      # "אייפון 14"
            i += 1
            while i < len(words) and (closer := [p for p in m.items if any(_same(k, words[i], True) for k in names[p.id][1:])]):      # "אייפון 14 פרו"
                m.items, m.end = closer, words[i].end
                i += 1
        out.append(m)
    _amounts(out, words, text)
    _actions(out, text)
    return out


def _numbered(items: list[Product], names: dict[str, list]) -> bool:
    return all(any(isinstance(k, tuple) for k in names[p.id]) for p in items)


def _amounts(found: list[Mention], words: list[_Word], text: str) -> None:
    """כמה מכל אחד. רק מספר שצמוד למוצר, ולא מחיר, זמן או דגם."""
    taken = [(m.start, m.end) for m in found]
    for m in found:
        before = [w for w in words if w.end <= m.start and not any(a <= w.start < z for a, z in taken)]
        k = len(before) - 1
        while k >= 0 and before[k].text in _SKIP:
            k -= 1
        gap = text[before[k].end:m.start] if k >= 0 else "."
        if k >= 0 and before[k].n is not None and not re.search(r"[.,;:!?]", gap) and not any(before[k].start < a < m.start for a, _ in taken):
            plural = m.items[0].name.split()[0].endswith(("ים", "ות"))
            m.count = 1 if before[k].text.lstrip("ו") == "זוג" and plural else before[k].n      # "זוג אוזניות" הוא אחד
            m.start = before[k].start
            continue
        after = [w for w in words if w.start >= m.end]
        if after and after[0].n is not None and after[0].text not in ("שני", "שתי", "זוג") and not re.search(r"[.;:!?]", text[m.end:after[0].start]):
            nxt = after[1] if len(after) > 1 else None
            closed = nxt is None or nxt.text in _EACH or re.search(r"[.,;!?]", text[after[0].end:nxt.start]) or nxt.text[0] == "ו"
            if closed and not (nxt and nxt.text in _NOT_COUNT) and not re.match(r"\s*(?:₪|ש\"ח|%)", text[after[0].end:]) and not any(a <= after[0].start < z for a, z in taken):
                m.count, m.end = after[0].n, after[0].end


def _actions(found: list[Mention], text: str) -> None:
    for i, m in enumerate(found):
        a = found[i - 1].end if i else 0
        z = found[i + 1].start if i + 1 < len(found) else len(text)
        lead, tail = text[a:m.start], text[m.end:z]
        tail = re.split(r"[.!?;]|,(?= ?(?:ו|אבל|רק|אז|תביא|תן|תני))", tail)[0]
        first = text[m.start:m.end].lstrip("-")
        if _INSTEAD.search(lead) or _BEFORE_NO.search(lead) or _AFTER_NO.search(tail) and not (i + 1 < len(found) and _BEFORE_NO.search(text[m.end:z])):
            m.op = "remove"
        elif _ADD.search(lead) or first[:1] == "ו" and not any(p.name.startswith("ו") for p in m.items):
            m.op = "add"


def amount(text: str) -> tuple[str, int] | None:
    """"רק אחד", "תעשי שלושה", "עוד אחד": כמות לבד, בלי שם של מוצר."""
    if _ONE_MORE.search(text) and len(text.split()) <= 7:
        return "add", 1
    m = _COUNT_ONLY.match(text.strip())
    if not m:
        return None
    n = int(m["n"]) if m["n"].isdigit() else _ONES.get(m["n"])
    return ("set", n) if n and m["n"] not in ("שני", "שתי") else None


def corrects(text: str) -> bool:
    """"בעצם", "במקום", "התכוונתי ל": מחליף את מה שנאמר, ולא מוסיף עליו."""
    return bool(_FIX.search(text)) or bool(re.match(r"\s*לא[,.]", text))


def only(text: str) -> bool:
    """מה שלפני שם המוצר: "רק את ה(אייפון)"."""
    return bool(_JUST.search(text))
