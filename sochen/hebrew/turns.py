"""האם הלקוח סיים לדבר, או רק עצר לנשום?

זיהוי שקט לבדו גורם לסוכן להתפרץ באמצע משפט או להגיב לאט מדי. כאן מסתכלים על תוכן המשפט:
"אז אני רוצה ש..." דורש סבלנות, "כמה זה עולה?" אפשר לענות עליו מיד.
"""

from __future__ import annotations

import re

from .parse import partial_digits

COMPLETE, UNSURE, INCOMPLETE = "complete", "unsure", "incomplete"

_DANGLING = set("""
אז כי ש של את עם על אל אבל או וגם וגם גם אם כש כשאני שאני שזה בגלל בשביל כדי לפני אחרי בלי בין מ ל ב ה ו כמו לגבי
בעצם כאילו נגיד סתם רק עוד יותר פחות הכי כל איזה איזו אני אנחנו הוא היא הם זה זאת יש היה היו יהיה צריך צריכה רוצה
יכול יכולה מאוד ממש בערך בדיוק אולי לא ואז ואם ואני וזה ולא שלי שלנו אפילו למרות אלא אמ אה אממ אהה המ מה שאנחנו
""".split())
_COMPLETE_ALONE = set("""
כן לא בטח ברור אוקיי בסדר סבבה מעולה מצוין יופי טוב תודה ביי שלום הלו היי נכון בדיוק אין יש מחר היום אולי מסכים
מסכימה רוצה הבנתי למה כמה מתי איפה מי מה איך ממש צודק צודקת סגור יאללה להתראות
""".split())
_QUESTION = re.compile(r"^(?:אז |ו|אבל |תגיד(?:י)? |תגידו )?(?:כמה|מה|מתי|איפה|איך|למה|מי|האם|איזה|איזו|אפשר|יש לכם|יש לך|אתם|זה)(?![א-ת])")
_HESITATION = re.compile(r"(?:^|\s)(?:א+מ+|אה+|המ+|ש+נ?י+ה|רגע|תן לי לחשוב|תני לי לחשוב)[\s.,…]*$")

BACKCHANNEL = re.compile(
    r"^(?:(?:כן|אה+|אהה|אהא|אה-הא|מממ?|המ+|אוקיי|אוקי|אוקיי|או קיי|בסדר|הבנתי|נכון|ברור|טוב|יופי|סבבה|בטח|"
    r"מצוין|מעולה|בדיוק|אין בעיה|וואו|נו|לגמרי|מגניב)[\s,.!?]*){1,3}$")

# ביטויים שמודל התמלול ממציא על רעש או שקט, כי הופיעו בכתוביות שעליהן אומן
_HALLUCINATION = re.compile(
    r"^(?:תודה (?:רבה )?ש?(?:צפיתם|הקשבתם|על הצפייה|על ההקשבה).*|כתוביות.*|תרגום.*|תמלול.*|הבהובים.*|♪.*|\[.*\]|\(.*\)|"
    r"(?:אה[, .]*){4,}|(?:כן[, .]*){6,}|\.+|you|thank you\.?)$", re.I)


def is_backchannel(text: str) -> bool:
    """"אהה", "כן כן", "הבנתי" תוך כדי שהסוכן מדבר — הקשבה, לא קטיעה."""
    return bool(BACKCHANNEL.match(text.strip()))


_HELLO = set("הלו היי הי שלום אהלן כן מי זה מדבר מדברת בוקר ערב צהריים טוב טובים יום".split())


def is_hello(text: str) -> bool:
    """"הלו?", "כן, מי זה?" על תחילת הפתיחה של הסוכן. הוא בדיוק מציג את עצמו, אז אין סיבה לעצור."""
    words = re.findall(r"[א-ת]+", text)
    return 0 < len(words) <= 5 and set(words) <= _HELLO


def is_noise(text: str, no_speech_prob: float = 0.0, avg_logprob: float = 0.0) -> bool:
    t = text.strip()
    if not re.search(r"[א-תA-Za-z0-9]", t) or _HALLUCINATION.match(t):
        return True
    if no_speech_prob > 0.6 and avg_logprob < -0.8:
        return True
    words = t.split()
    return len(words) >= 6 and len(set(words)) <= max(1, len(words) // 6)   # חזרתיות היא סימן להזיה


def pause_after(text: str, waiting: str | None = None) -> float:
    """כמה שניות שקט צריך אחרי המילים האלה כדי לדעת שהלקוח סיים. ``waiting``: מה הסוכן ביקש ממנו."""
    if 2 <= partial_digits(text) < 9:
        return 1.7                          # מי שמכתיב מספר עוצר בין הקבוצות
    kind = completeness(text)
    if kind == UNSURE and waiting:          # תשובה קצרה לשאלה ישירה, למשל שם
        return 0.5
    return {COMPLETE: 0.32, UNSURE: 0.7, INCOMPLETE: 1.4}[kind]


def completeness(text: str) -> str:
    raw = text.strip()
    t = raw.rstrip(" .,!…")
    words = re.findall(r"[א-ת'\"]+|\d+|[A-Za-z]+", t)
    if not words:
        return UNSURE
    if raw.endswith(("...", "…", ",", "-")) or _HESITATION.search(t):
        return INCOMPLETE
    digits = partial_digits(t)
    if 2 <= digits < 9:      # באמצע הכתבת מספר טלפון
        return INCOMPLETE
    if digits >= 9 or raw.endswith("?"):
        return COMPLETE
    if len(words) <= 2 and words[-1] in _COMPLETE_ALONE:
        return COMPLETE
    if words[-1] in _DANGLING:
        return INCOMPLETE
    if _QUESTION.match(t) and len(words) >= 3:
        return COMPLETE
    if len(words) >= 4:
        return COMPLETE
    return UNSURE
