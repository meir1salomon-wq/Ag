"""החשבון שמוכר: כמה שיחות הולכות לאיבוד, וכמה כסף זה בחודש.

המספרים הם רק של בעל העסק, והחשבון נעשה כאן ולא במודל השפה, שטועה בכפל. את ההנחה היחידה, שאחת מעשר שיחות נסגרת, אומרים בקול.
"""

from __future__ import annotations

import re

from ..hebrew.parse import find_phone, number_words
from ..hebrew.patterns import rx
from .state import State

_LOST_ASKED = re.compile(r"כמה[^?]*(?:בלי מענה|לא (?:נענ|הספק|מספיק)|מפספס)[^?]*\?")
_CALLS_ASKED = re.compile(r"כמה שיחות יש[^?]*\?")
_WHO_ANSWERS = re.compile(r"מי עונה אצלך|ומה קורה היום")
_UNANSWERED = re.compile(r"עם מי שלא נענה")
_PER = rx(r"ביום|בשבוע|בחודש|שיחות")
_DAILY = rx(r"ביום|בשבוע")
_MONEY = rx(r"שקל(?:ים)?|שח|אלף|כסף|₪")
_WORTH_ASKED = re.compile(r"כמה (?:כסף )?(?:שווה|משאיר|משלם|מכניס)[^?]*\?")
_LOST = rx(r"מפספס(?:ת|ים)?|מפסיד(?:ה|ים)?|לא (?:עונה|עונים|נענות|נענה|נענו|מספיקה?(?: לענות)?|מצליחה? לענות)|הולכות לאיבוד|בלי מענה")
_CALLS = rx(r"שיחות|טלפונים|צלצולים|פעמים|כאלה|מתקשרים")
_NOT_COUNT = rx(r"אחוז(?:ים)?|שעות|שעה|דקות|שנים|שנה|עובדים|אנשים|סניפים|בן|בת")
# (מה נאמר, כמה כאלה יש בחודש עבודה, איך חוזרים על זה)
_EVERY = (rx(r"בשבוע|לשבוע|שבועי(?:ת)?"), 4, "בשבוע"), (rx(r"בחודש|לחודש|חודשי(?:ת)?"), 1, "בחודש")


def _count(text: str, low: float, high: float) -> float | None:
    if find_phone(text) or _NOT_COUNT.search(text) or "%" in text:
        return None
    return next((n for n in number_words(re.sub(r"(?<![א-ת])(?:אף|כל) אח[דת]", " ", text)) if low <= n <= high), None)


def _every(text: str) -> tuple[int, str]:
    return next(((times, word) for m, times, word in _EVERY if m.search(text)), (22, "ביום"))


def _clients(n: int) -> str:
    return f"{n} לקוחות" if n > 1 else "לקוח אחד"


def reckon(text: str, last: str, s: State) -> str:
    """המשפט הבא בחשבון, או ריק אם לא נאמר עכשיו מספר ששייך אליו. ``last`` הוא מה שהסוכן אמר לפני כן."""
    if _WORTH_ASKED.search(last) and (won := s.tries.get("won")):
        return _bottom(won, worth, s) if (worth := _count(text, 10, 1_000_000)) else ""
    lost = _LOST_ASKED.search(last) or _LOST.search(text) and (_CALLS.search(text) or _PER.search(text)) or _UNANSWERED.search(last) and _DAILY.search(text)
    calls = _CALLS_ASKED.search(last) or _WHO_ANSWERS.search(last) and _PER.search(text) or s.trade and len(text.split()) <= 4 and (_DAILY.search(text) or "שיחות" in text)
    if not (lost or calls) or len(text.split()) > 14 or "won" in s.tries:
        return ""
    if _MONEY.search(text):                                  # שאלנו כמה שיחות, והוא ענה כמה כסף. גם זה חצי מהחשבון
        if not _LOST_ASKED.search(last) or not (worth := _count(text, 10, 1_000_000)):
            return ""
        s.tries["worth"] = int(worth)
        return f"אז לקוח אחד שווה אצלך {int(worth):,} ₪, וזה כבר חצי מהחשבון. וכמה שיחות ביום נשארות בלי מענה, בערך?"
    if not (n := _count(text, 1, 400)):
        return ""
    times, word = _every(text) if _PER.search(text) and not re.fullmatch(r"[^א-ת]*(?:[א-ת]+ ){0,3}שיחות[^א-ת]*", text) else _every(re.split(r"[.!] ", last)[-1])
    month = int(n * times)
    many = f"{int(n)} {word}" if n > 1 else f"אחת {word}"
    if not lost:
        return f"{many} זה כבר {month:,} שיחות בחודש. וכמה מהן נשארות בלי מענה, בערך?" if times > 1 else f"{month:,} שיחות בחודש, יפה. וכמה מהן נשארות בלי מענה, בערך?"
    s.tries["won"] = won = max(1, month // 10)
    start = f"{many} זה בערך {month:,} שיחות בחודש. " if times > 1 else ""
    share = "אחת מעשר" if month >= 10 else "אחת מהן"
    start += f"נגיד שרק {share} הייתה נסגרת, {'אלה' if won > 1 else 'זה'} {_clients(won)} כל חודש."
    return f"{start} {_bottom(won, s.tries['worth'], s)}" if "worth" in s.tries else f"{start} כמה כסף משאיר אצלך לקוח אחד, בערך?"


def _bottom(won: int, worth: float, s: State) -> str:
    ask = "רוצה שנמשיך מפה?" if s.phone else "על איזה שם לרשום, כדי שהצוות יחזור אליך?" if not s.name else "לאיזה מספר לחזור אליך?"
    return (f"אז לפי המספרים שלך, {_clients(won)} כפול {int(worth):,} זה בערך {int(won * worth):,} ₪ בחודש שמצלצלים אצלך ולא נענים. "
            f"זה לא הבטחה, זה רק חשבון, אבל שווה לבדוק אותו. {ask}")
