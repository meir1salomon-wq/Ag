"""חיפוש במאגר הידע של העסק, מותאם לעברית.

בעברית "במחיר", "המחירים" ו"מחיר" הן אותה מילה לחיפוש. כאן מקלפים אותיות שימוש וסיומות,
ומדרגים ב-BM25. זה מהיר, רץ בלי מודל נוסף, ומספיק טוב למאגר של עסק בודד.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..hebrew.patterns import rx
from ..hebrew.places import unplaced

_STOP = set("""
של את על עם אם כי או גם זה זאת זו הוא היא הם אני אתם אתה אנחנו יש אין לא כן מה מי איך כמה מתי למה האם לי לך לו
לנו לכם שלי שלך שלכם שלנו אז רק עוד כל יותר אפשר רוצה צריך צריכה היה להיות עכשיו פה שם אבל אליי אליך תגידי תגיד בעצם
אצלכם אצלנו אליכם אלייך איתכם בשביל בכלל רגע טוב תודה שלום היי סתם לדעת לשאול רציתי שאלה אוקיי בסדר אה נו כאילו ממש משהו קורה קרה היום
""".split())
_SYN = {"עולה": "מחיר", "עלות": "מחיר", "תעריף": "מחיר", "מחירון": "מחיר", "עולים": "מחיר", "לבטל": "ביטול",
        "מבטלים": "ביטול", "לעזוב": "ביטול", "כתובת": "מיקום", "נמצאים": "מיקום", "ממוקמים": "מיקום", "איפה": "מיקום", "היכן": "מיקום",
        "פתוחים": "שעות", "פתוח": "שעות", "סגורים": "שעות", "תשלומים": "פריסה", "לפרוס": "פריסה", "אשראי": "תשלום", "לשלם": "תשלום", "משלמים": "תשלום", "מזומן": "תשלום", "היריון": "הריון", "בהיריון": "הריון", "חנייה": "חניה", "חונים": "חניה",
        "ברקסים": "בלמים", "ברקס": "בלמים", "בלם": "בלמים", "לחנות": "חניה", "מחנים": "חניה", "ראוטר": "נתב", "מודם": "נתב",
        "מראש": "קודם", "החזרים": "החזר",      # "לבטל מראש" לא מדבר על הראש
        "מנות": "מנה", "שולחנות": "שולחן", "שיניים": "שן", "דגים": "דג", "אנשים": "איש", "שתי": "שני", "שתיים": "שני", "שתים": "שני", "חמישה": "חמש", "שישה": "שש", "אחת": "אחד",
        "כלבת": "רבייס", "עוגיות": "עוגייה", "עוגיה": "עוגייה", "עוגייה": "עוגייה",      # מחלה, ולא כלב
        "אחריות": "אחראי", "לאחר": "איחור", "אאחר": "איחור", "מאחר": "איחור", "מאחרת": "איחור", "מאחרים": "איחור", "איחרתי": "איחור"}      # "אחריות", "אחרת" ו"מאחרת" הן לא אותה מילה
_TWICE = "פעמיים שנתיים יומיים שבועיים חודשיים שעתיים אלפיים מאתיים צהריים בינתיים".split()      # "פעמיים" ו"פעמים" הן לא אותו דבר
# מילים קצרות שהסוף שלהן הוא לא סיומת: "השנה" ו"לשנה" הן "שנה", ו"ברשת" היא "רשת"
_SYN |= {w: w for w in ("שנה שעה דקה מנה קפה בית שבת רשת דלת עיר אמת דעת שני חצי נקי פרי זוג שיער").split() + _TWICE}
# שם עצם של שתי אותיות: "הגב" הוא "גב". רק מהרשימה, כי "כלב" הוא לא "לב" ו"מיד" הוא לא "יד"
_SYN |= {p + w: w for w in "גב שן לב חג גג גן קו גז בר סט צג דם דג לק שף פח תה יד חם".split() for p in "הב"} | {"ל" + w: w for w in "גב שן חג גן קו סט".split()} | {"הקר": "קר"}
_FIN = str.maketrans("ךםןףץ", "כמנפצ")


def stem(word: str) -> str:
    """הסיומת יורדת לפני אותיות השימוש, ולכן "משלוח" ו"משלוחים" הן אותה מילה, גם כשהאות הראשונה נראית כמו אות שימוש."""
    w = _known(word)
    double = w in _TWICE
    w = re.sub("ייה$", "יה", w.translate(_FIN))              # "כרטיסייה" ו"כרטיסיה"
    if w.endswith("יימ") and len(w) > 5 and not double:
        w = w[:-2]                                            # "מכנסיים", "מנויים"
    for suf in ("יות", "ות", "ימ", "ית", "ה", "ת", "י"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    while len(w) > 3 and w[0] in "והבלכמש":
        w = w[1:]
    return w


def _known(word: str) -> str:
    """מילה נרדפת, גם כשיש לפניה אותיות שימוש: "ובתשלומים" ← "פריסה"."""
    for i in range(max(1, len(word) - 2)):
        if word[i:] in _SYN:
            return _SYN[word[i:]]
        if word[i] not in "והבלכמש":
            break
    return word


_SERVE = {stem(w) for w in "מקבלים מקבלת מטפלים מטפלת עושים עושה עובדים עובדת מתעסקים".split()}      # "אתם מקבלים ילדים?" היא "אתם מטפלים בילדים?"
_LIGHT = _SERVE | {stem(w) for w in "מקום במקום נוח נוחה באזור בסביבה לגבי בנושא בעניין קל קרוב בערך מסודר טובה תוכנית מעשי דברים פרטים מידע".split()}      # "יש חניה נוחה במקום?" היא "יש חניה?"


_MAYBE_ONE_DAY = {stem(w) for w in "קורה יקרה נגיד נניח פתאום ארצה נרצה אצטרך אחליט באמצע פעם יום אחד סתם".split()}
_DIGIT = {"1": "אחד", "2": "שני", "3": "שלוש", "4": "ארבע", "5": "חמש", "6": "שש", "7": "שבע", "8": "שמונה", "9": "תשע", "10": "עשר"}      # "אנחנו 4" הוא "ארבעה"


_FRAME = {stem(w) for w in "זמן לוקח לוקחת ייקח נמשך נמשכת אורך עולה מחיר עושים עובד צריך צריכים להביא אפשר מקבלים".split()}      # מילים שיש בכל שאלה, ולא אומרות על מה היא
_EXTRA = re.compile(r"(?<![א-ת])(?:עוד|איזשהם|איזה) תשלומים|תשלומים (?:נוספים|אחרים)")      # "יש עוד תשלומים?" שואלת על עמלות, ו"אפשר בתשלומים?" על פריסה


_FREE = re.compile(r"(?<![א-ת])(?:ללא|בלי)(?: שום)? (?:תשלום|עלות)(?![א-ת])")      # "איסוף ללא תשלום" לא מדבר על איך משלמים


def tokens(text: str) -> list[str]:
    text = _FREE.sub("חינם", _EXTRA.sub("עמלה", text))
    words = [_DIGIT.get(w, w) for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}|\d+", text.lower())]
    return [stem(w) for w in words if w not in _STOP and not (w[0] in "ושכ" and w[1:] in _STOP)]


def roots(text: str) -> set[str]:
    """כמו tokens, ובלי אותיות הניקוד: "נופל" ו"נפל", "להתקין" ו"התקנה"."""
    return {re.sub("[יו]", "", w) or w for w in tokens(text)}


_ASIDE = re.compile(r"(?<![א-ת])(?:(?<=כמה )(?:זמן|שנים|חודשים)(?= (?:יש |לי |לנו |ה?תקופת )*ה?(?:אחריות|ניסיון|התחייבות))|ש(?:מגיעה?|תגיע|יגיע|אקבל|נקבל|יש) (?:לי|לנו)|(?:שאתם|שאתן) (?:נותנים|מציעים|מוכרים|עושים|מספקים)|ה?מדויקת?|בדיוק|בערך)(?![א-ת])")      # "מה המהירות המדויקת שמגיעה לי?" היא "מה המהירות?"


_SUCH_AS = re.compile(r"(?<![א-ת])(?:כמו|למשל|נגיד|לדוגמה),? (?!ש)([א-ת].*)$")
_HOW_MUCH = rx(r"(?:^|[,.] ?)(?:אז |אוקיי,? |רגע,? |סליחה,? )*(?:כמה|מתי|איך|איפה|מאיפה|לאן|איזה|איזו|אילו|תוך כמה|עד כמה|עד מתי|ממתי|למה|מי|מה (?:ה?מחיר|ה?עלות|מחיר|עלות|הזמן|שעות|השעות))(?![א-ת])")
_ASKING = rx(r"(?:^|[ ,])(כמה זמן|תוך כמה|כמה|מתי|איך|איפה|לאן|למה|מי)(?![א-ת])")
_SAME_ASK = {"תוך כמה": "כמה זמן"}
_NOT = re.compile(r"(?<![א-ת])(?:לא|אין|בלי)(?![א-ת])")
_YES_FIRST = re.compile(r"^(?:כן|לא|ברור|בטח|בהחלט)[,.] (?!אבל|רק|ו)")
_WHAT_IS = re.compile(r"(?:^|[^א-ת])מה ז(?:ה|את|ו|אומרת) (?!כולל|עולה|אומר|נותן|בדיוק|בעצם)[א-ת]+\s*\??\s*$")


def _shape(question: str) -> tuple:
    """"מתי מגיעים?" ו"איך מגיעים?" הן אותן מילים ושתי שאלות, וגם "הנתב שלי?" ו"מה זה נתב?"."""
    m = _ASKING.search(question)
    return _SAME_ASK.get(m[1], m[1]) if m else "", bool(_NOT.search(question)), bool(_WHAT_IS.search(question))


def suited(question: str, answer: str) -> str:
    """"כמה עולה המשלוח?" לא עונים "לא, המשלוח כלול", אלא "המשלוח כלול"."""
    return _YES_FIRST.sub("", answer) if _HOW_MUCH.search(question) else answer


class Knowledge:
    def __init__(self, facts: list[str], faq: list[tuple[str, str]] = (), rules: list[str] = ()):
        self.rules = [(set(tokens(r)), r) for r in rules]
        self.facts, self.own = facts, " ".join(facts)
        self.faq = [(q - _SERVE or q, set(tokens(a)), a, x.strip()) for x, a in ((x, a) for q, a in faq for x in q.split("?")) if (q := set(tokens(x)))]      # כמה ניסוחים של אותה שאלה, בשורה אחת
        self.docs = [Counter(tokens(f)) for f in facts]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / max(1, len(self.lens)) or 1
        df = Counter(t for d in self.docs for t in d)
        n = len(facts)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

        self.common, self.rare = df, max(self.idf.values(), default=1.0)

    def answer(self, question: str, rules: bool = True) -> str:
        """התשובה המוכנה של העסק, רק אם זו בבירור אותה שאלה."""
        return self.match(question, rules)[1]

    def exact(self, question: str) -> str:
        """התשובה למי ששאל בדיוק את מה שבעל העסק כתב, מילה במילה. כאן אין מה לנחש, והתשובה נאמרת כמו שהיא, עם ה"כן" שלה."""
        asked = set(tokens(question))
        return next((a for _, _, a, asks in self.faq if asked and asked == set(tokens(asks)) and _shape(question) == _shape(asks)), "")

    def _rival(self, asked: set[str], q: set[str], a: set[str]) -> bool:
        """"כמה זמן לוקח טסט?" לא נענית ב"כמה זמן לוקח טיפול?": אותה שאלה, על דבר אחר שהעסק מכיר."""
        return bool(not (asked & q) - _FRAME and q - asked - _FRAME and any(t in self.common for t in asked - q - a - _LIGHT - _FRAME))

    def rival(self, text: str, question: str, answer: str) -> bool:
        return self._rival(set(tokens(text)), set(tokens(question)), set(tokens(answer)))

    def match(self, question: str, rules: bool = True) -> tuple[str, str]:
        """(השאלה כמו שהעסק כתב אותה, התשובה): רוב המשקל של מילות הלקוח מופיע בה, ולהפך."""
        there = unplaced(question, self.own)                 # "יש סיבים בפתח תקווה?" היא "יש סיבים באזור שלי?"
        asked = set(tokens(_ASIDE.sub(" ", there)))
        asked = asked - (_LIGHT if there == question else _LIGHT - {"אזור"}) or asked
        best, top, wrote = "", 0.0, ""

        def w(words: set[str]) -> float:
            return sum(self.idf.get(t, self.rare) for t in words)      # מילה שלא מוכרת לעסק היא סימן לשאלה אחרת
        what_is = _WHAT_IS.search(question)                  # "מה זה נתב?" מבקש הסבר, ולא את מה שכתוב על הנתב
        for q, a, text, asks in self.faq:
            if not asked or not q or not asked & q or what_is and len(asked) == 1:
                continue
            if self._rival(asked, q, a):
                continue
            ours, theirs = w(asked & q) / w(q), w(asked & (q | a)) / w(asked)
            if ours >= 0.5 and theirs >= 0.62 and ours + theirs > top:
                best, top, wrote = text, ours + theirs, asks
        if not best and not what_is and rules and asked != set(tokens("חינם")):      # "אז כל זה בחינם?" לא שואל על שום דבר מסוים. "אפשר לשלם באשראי?", "ואם ארצה להקפיא?": כתוב בכללים של העסק
            asked = asked - _LIGHT - _MAYBE_ONE_DAY or asked
            fit = [(w(asked & words) / w(asked), r) for words, r in self.rules if any(self.common[t] <= 2 for t in asked & words)]      # "המנוי" לבד מופיע בכל מקום
            top, best = max((x for x in fit if x[0] >= 0.8), default=(0.0, ""))
        if not best and (m := _SUCH_AS.search(question)):    # "ומה לגבי משהו מעשי, כמו חניה?"
            return self.match(m[1], rules)
        return wrote, suited(question, best)

    def search(self, query: str, k: int = 2, min_score: float = 1.6, must: str = "") -> list[str]:
        q = set(tokens(query))
        scored = []
        for i, d in enumerate(self.docs):
            if must and must not in self.facts[i]:
                continue
            s = sum(self.idf[t] * d[t] * 2.2 / (d[t] + 1.2 * (0.25 + 0.75 * self.lens[i] / self.avg)) for t in q if t in d)
            if s >= min_score:
                scored.append((s, i))
        scored.sort(reverse=True)
        return [self.facts[i] for s, i in scored[:k] if s >= scored[0][0] * 0.55]
