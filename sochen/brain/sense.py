"""מה הלקוח עשה עכשיו, כשהכללים לא בטוחים.

אנשים לא מדברים בתבניות: "תכניסי אותי לזה", "אני אריץ את זה עם השותף שלי", "טוב, שכנעת". הכללים ב-signals מיידיים
ובטוחים, אבל מכירים רק ניסוחים צפויים. לכן כשהם לא מצאו דבר ברור:
1. משווים את המשפט למאגר של אלפי משפטי לקוחות (said.py). כשהדמיון ברור, הבמאי פועל מיד.
2. כשלא, מודל השפה מקבל את ארבע האפשרויות הקרובות עם דוגמאות, ופותח את התשובה שלו במילה אחת בסוגריים שבוחרת ביניהן.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .said import said


@dataclass(frozen=True)
class Move:
    """דבר אחד שלקוח יכול לעשות במשפט."""
    key: str                                     # הקבוצה שלו ב-said.yaml
    word: str                                    # המילה שהמודל כותב בסוגריים
    means: str
    adds: frozenset[str] = frozenset()           # הסימנים שזה מוסיף, כאילו הכללים מצאו אותם
    drops: frozenset[str] = frozenset()          # סימנים חלשים שזה סותר


def _m(key: str, word: str, means: str, adds: str = "", drops: str = "") -> Move:
    return Move(key, word, means, frozenset(adds.split()), frozenset(drops.split()))


MOVES = {m.key: m for m in (
    _m("go", "קדימה", "מסכים, רוצה לנסות או להתקדם", "buy", "no question"),
    _m("when", "מועד", "אומר מתי נוח לו או שואל על שעה", "when", "question"),
    _m("question", "שאלה", "שואל על השירות", "question", "yes no"),
    _m("price_question", "מחיר", "שואל כמה זה עולה", "price_question question", "yes no"),
    _m("discount", "הנחה", "מבקש הנחה או מחיר טוב יותר", "discount", "yes no question"),
    _m("story", "סיפור", "סתם מספר על עצמו או עונה על שאלה, ואף אפשרות אחרת לא מתאימה"),
    _m("small_talk", "נחמד", "סתם נחמד, מילה טובה או בדיחה", "", "question no"),
    _m("price", "יקר", "המחיר גבוה לו", "obj:price", "yes no question price_question"),
    _m("no_money", "אין כסף", "אין לו עכשיו כסף לזה", "obj:no_money", "yes no question"),
    _m("think", "לחשוב", "מתלבט או רוצה זמן להחליט", "obj:think", "yes no"),
    _m("consult", "להתייעץ", "רוצה לדבר על זה קודם עם אדם אחר", "obj:consult", "yes no"),
    _m("competitor", "ספק", "יש לו כבר מקום אחר או מישהו אחר", "obj:competitor", "yes no"),
    _m("shopping", "משווה", "בודק עוד מקומות", "obj:shopping_around", "yes no"),
    _m("trust", "אמון", "חושד, או לא מאמין שזה אמיתי", "obj:trust", "yes no"),
    _m("reviews", "שמועות", "שמע או קרא עלינו דברים רעים", "obj:bad_reviews", "yes no"),
    _m("burned", "נפגע", "הייתה לו אצלנו חוויה רעה", "obj:bad_experience", "yes no"),
    _m("tried", "ניסה", "כבר ניסה דבר כזה, וזה לא הצליח", "obj:tried_before", "yes no"),
    _m("not_for_me", "חשש", "חושש שזה לא לאנשים כמוהו או שלא יצליח", "obj:not_for_me", "yes no"),
    _m("busy", "עמוס", "אין לו זמן לזה בחיים", "obj:busy_life", "yes no"),
    _m("far", "רחוק", "קשה לו להגיע", "obj:distance", "yes no"),
    _m("refuse", "לא", "מסרב או מוותר", "obj:not_interested", "yes buy"),
    _m("later", "בהמשך", "אולי בתקופה אחרת, לא עכשיו", "obj:later", "yes no"),
    _m("busy_now", "לא פנוי", "לא יכול לדבר ברגע זה", "obj:time", "yes no"),
    _m("pressure", "לחץ", "מרגיש שלוחצים עליו או מוכרים לו", "obj:pressure", "yes no"),
    _m("send", "בכתב", "מבקש שישלחו לו פרטים", "obj:send_info", "yes no question"),
    _m("bye", "פרידה", "מסיים את השיחה", "leaving", "yes no buy"),
    _m("human", "נציג", "רוצה לדבר עם אדם", "want_human", "question"),
    _m("repeat", "שוב", "לא שמע, ומבקש לחזור על זה", "repeat", "question no"),
    _m("opt_out", "הסרה", "לא רוצה שיתקשרו אליו יותר", "opt_out"),
    _m("cancel", "ביטול", "לקוח קיים שרוצה לבטל או לעזוב", "cancel", "yes buy question"),
    _m("stay", "נשאר", "מוכן להישאר או מקבל את ההצעה", "stay yes", "no question"),
    _m("problem", "תקלה", "משהו לא עובד לו", "problem", "yes no question"),
    _m("did", "ביצע", "עשה את מה שביקשנו, ועוד לא אמר אם זה עזר", "did", "no question"),
    _m("fixed", "הצליח", "הבעיה נפתרה או שהצעד עזר", "fixed yes", "not_fixed no question"),
    _m("not_fixed", "לא עזר", "הצעד לא עזר, הבעיה נשארה", "not_fixed no", "fixed yes question"),
    _m("stuck", "מתקשה", "לא מצליח לבצע את מה שביקשנו, או לא הבין", "lost", "yes no"),
    _m("wait", "רגע", "צריך עוד קצת זמן, עוד לא סיים", "hold", "yes no question"),
)}
_BY_WORD = {m.word: m for m in MOVES.values()}

_ALWAYS = "question price_question story small_talk human bye repeat opt_out"
_SALES = "go when discount price no_money think consult competitor shopping trust reviews burned tried not_for_me busy far refuse later busy_now pressure send"
_BY_MODE = {
    "sales": _SALES,
    "retention": "cancel stay price no_money think consult competitor trust burned busy far refuse later busy_now pressure discount",
    "support": "did fixed not_fixed stuck wait problem cancel",
    "service": f"{_SALES} cancel problem",       # עוד לא ידוע על מה השיחה
}

# סימנים שלא מספיקים לבדם. כשאין סימן אחר, בודקים מה הלקוח באמת עשה
_WEAK = {"question", "yes", "no", "existing", "greeting_only", "who_is_this", "price_question", "mood:happy", "mood:angry", "mood:sad", "obj:no_need", "unsure"}

# כמה הדמיון למאגר צריך להיות ברור כדי לפעול בלי לשאול את המודל. במשפטים שהמאגר לא הכיר, 9 מכל 10 שעברו את הסף זוהו נכון
_SURE = 0.4
_SURER = {"bye": 0.55, "opt_out": 0.65, "cancel": 0.5, "refuse": 0.5, "human": 0.5, "problem": 0.5}        # כאן טעות עולה ביוקר
_LIKELY = 0.27                                   # מספיק טוב כשהמודל לא הספיק לענות

# "להתייעץ" במשפט שאין בו אף אדם אחר היא כמעט תמיד טעות: "אני אבדוק את השעות, תודה"
_SOMEONE = re.compile(r"אי?שתי|(?<![א-ת])ה?אי?שה|בעל|שות[פף]|הורים|אי?מא|אבא|בוס|מנהל|חבר|הזוג|משפחה|יחד|אית[והם]|(?<![א-ת])ו?(?:הוא|היא|הם|לו|לה|אותו|אותה)(?![א-ת])|בבית|מישה|אחות|"
                      r"(?<![א-ת])אח(?:י|ים)?(?![א-ת])|ילד|(?<![א-ת])ה(?:בן|בת)(?![א-ת])|יעץ|יועץ|רופא|רואה חשבון|עורך דין|מנכ|ישיבה|ועד|הנהל|אישור|לבד|שנינו|שתינו|לא רק|שמחליט|מטפל|סבתא|צוות")

_ASKS = re.compile(r"(?<![א-ת])(?:שאלה|שאלות|לשאול|לדעת|לברר|לשמוע)(?![א-ת])")      # "יש לי שאלה על המחיר" היא לא "יקר לי"

_TAG = re.compile(r"^\s*\[\s*([^\]\n]{1,20}?)\s*\]\s*[:,.]?\s*")


@dataclass(frozen=True)
class Reading:
    """מה הבנו מהמשפט. ``sure``: ברור מספיק כדי לפעול. אחרת ``options`` הן האפשרויות לבחירת המודל, ו-``hunch`` הניחוש אם אין תשובה."""
    sure: Move | None = None
    options: tuple[Move, ...] = ()
    hunch: Move | None = None


def clear(sig: set[str]) -> bool:
    """האם הכללים כבר יודעים מה הלקוח עשה."""
    return any(s not in _WEAK and not s.startswith("life:") for s in sig)


def read(text: str, mode: str, sig: set[str] = frozenset(), n: int = 4) -> Reading:
    """משווה את המשפט למאגר."""
    ranked = said().rank(text, tuple(f"{_ALWAYS} {_BY_MODE.get(mode, _BY_MODE['service'])}".split()))
    ranked = [x for x in ranked if (x[0] != "consult" or _SOMEONE.search(text)) and (x[0] != "price" or not _ASKS.search(text))]
    key, score = ranked[0]
    if score >= _SURER.get(key, _SURE) and (key not in _SURER or " " in text.strip()):          # "תודה" לבד היא לא פרידה
        return Reading(sure=MOVES[key])
    options = [k for k, v in ranked[:n] if k != "opt_out" or v >= _LIKELY]
    options = [k for k in options if k != "story"] + (["question"] if "question" in sig and "question" not in options else []) \
        + ["story"]                                  # תמיד יש גם בחירה שלא קובעת כלום, והיא האחרונה
    return Reading(options=tuple(MOVES[k] for k in options), hunch=MOVES[key] if score >= _LIKELY and key not in _SURER else None)


def apply(move: Move | None, sig: set[str]) -> set[str]:
    """הסימנים אחרי שהבנו מה הלקוח עשה."""
    return (sig - move.drops) | move.adds if move else set(sig)


def ask(options: tuple[Move, ...], text: str) -> str:
    """החלק בהנחיה שמבקש מהמודל לבחור, עם המשפטים הכי דומים מהמאגר."""
    rows = [f"[{m.word}] {m.means}, כמו " + ", ".join(f'"{x}"' for x in said().like(text, m.key)) for m in options]
    return "קודם כול, בסוגריים מרובעים, מילה אחת שאומרת מה הלקוח עשה עכשיו:\n" + "\n".join(rows)


def split(text: str) -> tuple[Move | None, str]:
    """מפריד בין המילה שבסוגריים לבין התשובה עצמה."""
    m = _TAG.match(text)
    if not m:
        return None, text
    return _BY_WORD.get(m.group(1)), text[m.end():]


def pending(text: str) -> bool:
    """האם ייתכן שהסוגריים עוד לא נסגרו, ולכן מוקדם להמשיך."""
    t = text.lstrip()
    return not t or t.startswith("[") and "]" not in t and len(t) < 24
