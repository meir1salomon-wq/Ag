"""מה הלקוח סיפר על עצמו, ואיך מגיבים לזה כמו בן אדם.

מודל קטן שמתבקש "להגיב" לסיפור ממציא לפעמים תגובה שלא קשורה. לכן לסיפורים הנפוצים (חברה המליצה, אין לי כוח, זו
מתנה, פעם ראשונה שלי) יש תגובות ושאלות המשך כתובות, ב-stories.yaml, והן נאמרות מיד. לזיהוי לומדים מהדוגמאות שם,
כמו ב-said.py, ולכן גם ניסוח שאף אחד לא כתב מוכר. סיפור שלא מוכר עובר למודל, יחד עם הדוגמאות הכי קרובות.
"""

from __future__ import annotations

import re
from functools import cache

from ..hebrew.patterns import rx
from .playbook import STORIES
from .said import Said

# במשפטים שהמאגר לא הכיר, 93% ממה שעבר את הסף זוהה נכון
_SURE, _LIKELY, _GAP = 0.3, 0.18, 0.1


# "אנחנו שלושה בבית, בערך" דומה ל"איזה שלוש שנים בערך", ואין בו שום זמן
_NEEDS = {"long": rx(r"שנ(?:ה|ים|תיים|ות)|חוד(?:ש|שים|שיים)|שבוע(?:ות|יים)?|ימים|זמן|תקופה|גיל|מאז|תמיד|פעם|נצח|צבא|תיכון|ילדות|ילדה?|חורף|קיץ|אביב|סתיו|קורונה|חגים|לידה|תמול|מזמן|נולדתי")}
_FLIPS = {"friend", "sent", "ad", "knows", "compliment", "decided", "better", "gift", "timing", "good", "curious"}
_DIDNT = re.compile(r"^(?:אבל |כי |ו)?(?:אני |אנחנו )?(?:אף פעם )?לא [א-ת]+(?:תי|נו)(?![א-ת])")


@cache
def _told() -> Said:
    return Said({k: v["heard"] for k, v in STORIES.items() if v.get("heard")})


def theme(text: str, strict: bool = False) -> str:
    """על מה הסיפור, או ריק כשלא בטוחים. במשפט ארוך מספיק שחלק אחד ברור.

    ``strict``: כשהלקוח עונה "כן" או "לא" לשאלה שלנו, רוב מה שאחריהן הוא פרט ולא סיפור, ולכן צריך להיות בטוחים יותר.
    """
    parts = [p for p in re.split(r"[.,!?]", text) if len(p.split()) > 1]
    best, sure = "", 0.0
    for part in dict.fromkeys([text, *parts]):
        (key, score), (_, second) = _told().rank(part)[:2]
        if score > sure and (score >= _SURE or not strict and score >= _LIKELY and score - second >= _GAP):
            best, sure = key, score
    if best in _FLIPS and _DIDNT.match(text):                # "לא שמעתי עליכם" הוא לא "שמעתי עליכם מחברה"
        return ""
    if best in _NEEDS and not _NEEDS[best].search(text):
        return ""
    return best if STORIES.get(best, {}).keys() - {"heard"} else ""          # הערת אגב מוכרת, ואין לה תגובה כתובה


def like(text: str, n: int = 2) -> list[tuple[str, dict]]:
    """הסיפורים הכי קרובים, עם משפט לדוגמה מכל אחד. משמש כדוגמת סגנון למודל."""
    close = [key for key, _ in _told().rank(text) if STORIES[key].get("say")]
    return [(_told().like(text, key, 1)[0], STORIES[key]) for key in close[:n]]
