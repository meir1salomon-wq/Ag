"""הבנה של מה שהכללים לא תופסים.

אנשים לא מדברים בתבניות: "תכניסי אותי לזה", "אני אריץ את זה עם השותף שלי", "טוב, שכנעת". הכללים ב-signals
מיידיים ובטוחים, אבל מכירים רק ניסוחים צפויים. לכן כשהם לא מצאו דבר ברור, המודל פותח את התשובה שלו במילה אחת
בסוגריים שאומרת מה הלקוח עשה. זה עולה תווים בודדים, והבמאי יכול לעבור מיד למהלך הנכון.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Move:
    word: str
    means: str
    examples: tuple[str, ...]
    adds: frozenset[str] = frozenset()           # הסימנים שהמילה מוסיפה, כאילו הכללים מצאו אותם
    drops: frozenset[str] = frozenset()          # סימנים חלשים שהיא סותרת


def _m(word: str, means: str, examples: str, adds: str = "", drops: str = "") -> Move:
    return Move(word, means, tuple(e.strip() for e in examples.split("|")), frozenset(adds.split()), frozenset(drops.split()))


MOVES = {m.word: m for m in (
    _m("קדימה", "מסכים, רוצה לנסות או להתקדם", "סבבה, נראה לי טוב | איך נרשמים? | תשמרו לי מקום | אני בפנים", "buy", "no question"),
    _m("מועד", "אומר מתי נוח לו או שואל על זמן", "רק בבקרים | מה עם יום חמישי? | אחרי שמונה", "when", "question"),
    _m("שאלה", "שואל על השירות", "יש מעלית? | זה טוב לילדים?", "question", "yes no"),
    _m("סיפור", "מספר על עצמו או עונה על שאלה", "אני עובדת מהבית | כבר שנה כואב לי | בעיקר בשביל הכיף"),
    _m("יקר", "המחיר מפריע לו", "וואו, זה הרבה | אין לי תקציב לזה | במקום אחר לוקחים פחות", "obj:price", "yes no question"),
    _m("לחשוב", "מתלבט או רוצה זמן", "אני צריך לישון על זה | אולי בהמשך | עוד לא החלטתי", "obj:think", "yes no"),
    _m("להתייעץ", "רוצה לבדוק עם אדם אחר", "אני אשאל את אשתי | זה תלוי באבא שלי", "obj:consult", "yes no"),
    _m("ספק", "יש לו מקום אחר, או שמישהו מרוצה ממקום אחר", "אחי הולך למישהו אחר וטוב לו | יש לי כבר מישהו קבוע", "obj:competitor", "yes no"),
    _m("אמון", "חושד או נכווה", "שמעתי עליכם דברים לא טובים | זה נשמע טוב מדי", "obj:trust", "yes no"),
    _m("לא", "מסרב או מוותר", "פחות מתאים לי | אני אדלג", "obj:not_interested", "yes buy"),
    _m("פרידה", "מסיים את השיחה", "יאללה ביי | חייב לסיים", "leaving", "yes buy"),
    _m("נציג", "רוצה לדבר עם אדם", "תעבירו אותי למישהו אמיתי | אין שם מישהו מהצוות?", "want_human", "question"),
    _m("ביטול", "לקוח קיים שרוצה לבטל או לעזוב", "תסגרו לי את המנוי | אני לא ממשיכה אצלכם", "cancel", "yes buy question"),
    _m("נשאר", "מוכן להישאר או מקבל את ההצעה", "טוב, נשאיר בינתיים | זה כבר נשמע אחרת | תפעילו לי את זה", "stay yes", "no question"),
    _m("תקלה", "משהו לא עובד לו", "הכול תקוע לי | זה פתאום מת", "problem", "yes no question"),
    _m("הצליח", "הבעיה נפתרה או שהצעד עזר", "אה, הנה חזר | וואלה עלה", "fixed yes", "not_fixed no question"),
    _m("לא הצליח", "הצעד לא עזר", "כלום, אותו סיפור | ניסיתי, גורנישט", "not_fixed no", "fixed yes question"),
    _m("מתקשה", "לא מצליח לבצע או לא הבין", "איפה זה בכלל? | אני לא מבינה בדברים האלה", "lost", "yes no"),
    _m("רגע", "צריך עוד קצת זמן, עוד לא סיים", "שנייה, אני הולך לשם | זה עוד עולה", "hold", "yes no question"),
)}

_COMMON = ("שאלה", "סיפור", "נציג", "פרידה")
_BY_MODE = {
    "sales": ("קדימה", "מועד", "יקר", "לחשוב", "להתייעץ", "ספק", "אמון", "לא", *_COMMON),
    "retention": ("ביטול", "נשאר", "יקר", "לחשוב", "להתייעץ", "ספק", *_COMMON),
    "support": ("תקלה", "הצליח", "לא הצליח", "מתקשה", "רגע", "ביטול", *_COMMON),
    "service": ("קדימה", "מועד", "ביטול", "תקלה", "יקר", *_COMMON),
}

# סימנים שמספיקים לבדם. כשיש אחד מהם לא שואלים את המודל מה הלקוח עשה
_WEAK = {"question", "yes", "no", "existing", "greeting_only", "who_is_this", "price_question", "mood:happy", "mood:angry", "mood:sad", "obj:no_need", "unsure"}

_TAG = re.compile(r"^\s*\[\s*([^\]\n]{1,20}?)\s*\]\s*[:,.]?\s*")


def clear(sig: set[str]) -> bool:
    """האם הכללים כבר יודעים מה הלקוח עשה."""
    return any(s not in _WEAK and not s.startswith("life:") for s in sig)


def words(mode: str) -> tuple[str, ...]:
    return _BY_MODE.get(mode, _BY_MODE["service"])


def apply(word: str, sig: set[str]) -> set[str]:
    """הסימנים אחרי שהמודל אמר מה הלקוח עשה."""
    m = MOVES.get(word)
    return (sig - m.drops) | m.adds if m else set(sig)


def section(modes: list[str]) -> str:
    """החלק בהנחיות הקבועות שמלמד את המודל את המילים, רק לסוגי השיחה של העסק הזה."""
    used = dict.fromkeys(w for mode in ("service", *modes) for w in words(mode))
    rows = [f"[{w}] {MOVES[w].means}. " + ", ".join(f'"{e}"' for e in MOVES[w].examples) for w in used]
    return "לפני כל תשובה כותבים בסוגריים מרובעים מילה אחת שאומרת מה הלקוח עשה עכשיו:\n" + "\n".join(rows)


def ask(mode: str) -> str:
    """התזכורת הקצרה שמצטרפת להנחיה של כל תור."""
    return "לפתוח במילה המתאימה בסוגריים: " + " ".join(f"[{w}]" for w in words(mode)) + "."


def split(text: str) -> tuple[str, str]:
    """מפריד בין המילה שבסוגריים לבין התשובה עצמה."""
    m = _TAG.match(text)
    if not m:
        return "", text
    return m.group(1) if m.group(1) in MOVES else "", text[m.end():]


def pending(text: str) -> bool:
    """האם ייתכן שהסוגריים עוד לא נסגרו, ולכן מוקדם להמשיך."""
    t = text.lstrip()
    return not t or t.startswith("[") and "]" not in t and len(t) < 24
