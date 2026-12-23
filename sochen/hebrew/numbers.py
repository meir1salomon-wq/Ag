"""מספרים בעברית מדוברת.

בעברית המספר מתאים את עצמו למין של מה שסופרים ("שלושה שקלים" אבל "שלוש דקות"),
ולכן אי אפשר להסתפק בהמרה עיוורת של ספרות למילים. המודול הזה מממש את הכללים
בלי תלות חיצונית, כדי שהתוצאה תהיה זהה בכל מנוע דיבור.
"""

from __future__ import annotations

MASC = "m"
FEM = "f"

_ONES_F = ["אפס", "אחת", "שתיים", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע", "עשר"]
_ONES_M = ["אפס", "אחד", "שניים", "שלושה", "ארבעה", "חמישה", "שישה", "שבעה", "שמונה", "תשעה", "עשרה"]
_TEENS_F = ["", "אחת עשרה", "שתים עשרה", "שלוש עשרה", "ארבע עשרה", "חמש עשרה",
            "שש עשרה", "שבע עשרה", "שמונה עשרה", "תשע עשרה"]
_TEENS_M = ["", "אחד עשר", "שנים עשר", "שלושה עשר", "ארבעה עשר", "חמישה עשר",
            "שישה עשר", "שבעה עשר", "שמונה עשר", "תשעה עשר"]
_TENS = ["", "עשר", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
_HUNDREDS = ["", "מאה", "מאתיים", "שלוש מאות", "ארבע מאות", "חמש מאות",
             "שש מאות", "שבע מאות", "שמונה מאות", "תשע מאות"]
# צורת הסמיכות משמשת לפני "אלפים" ולפני שם עצם מיודע ("שלושת הימים")
_CONSTRUCT_M = ["", "אחד", "שני", "שלושת", "ארבעת", "חמשת", "ששת", "שבעת", "שמונת", "תשעת", "עשרת"]
_CONSTRUCT_F = ["", "אחת", "שתי", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע", "עשר"]

_ORD_M = ["", "ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שביעי", "שמיני", "תשיעי", "עשירי"]
_ORD_F = ["", "ראשונה", "שנייה", "שלישית", "רביעית", "חמישית", "שישית", "שביעית", "שמינית", "תשיעית", "עשירית"]

_DIGITS = _ONES_F  # ספרות בודדות (טלפון, קוד) נאמרות תמיד בנקבה


def _under_hundred(n: int, gender: str) -> list[str]:
    ones, teens = (_ONES_F, _TEENS_F) if gender == FEM else (_ONES_M, _TEENS_M)
    if n <= 10:
        return [ones[n]]
    if n < 20:
        return [teens[n - 10]]
    tens, unit = divmod(n, 10)
    return [_TENS[tens]] + ([ones[unit]] if unit else [])


def _under_thousand(n: int, gender: str) -> list[str]:
    hundreds, rest = divmod(n, 100)
    parts = [_HUNDREDS[hundreds]] if hundreds else []
    if rest:
        parts += _under_hundred(rest, gender)
    return parts


def _join(parts: list[str]) -> str:
    """בעברית ו' החיבור באה רק לפני הרכיב האחרון: "אלף מאתיים וחמישים"."""
    parts = [p for p in parts if p]
    if len(parts) <= 1:
        return "".join(parts)
    return " ".join(parts[:-1]) + " ו" + parts[-1]


def cardinal(n: int, gender: str = FEM, construct: bool = False) -> str:
    """מספר מונה. ``construct=True`` לצורה שבאה צמוד לשם העצם ("שני ילדים")."""
    n = int(n)
    if n < 0:
        return "מינוס " + cardinal(-n, gender, construct)
    if construct and n == 2:
        return "שני" if gender == MASC else "שתי"
    if n < 1000:
        return _join(_under_thousand(n, gender)) if n else "אפס"

    parts: list[str] = []
    millions, rest = divmod(n, 1_000_000)
    if millions:
        if millions == 1:
            parts.append("מיליון")
        elif millions == 2:
            parts.append("שני מיליון")
        else:
            parts.append(cardinal(millions, MASC) + " מיליון")
    thousands, rest = divmod(rest, 1000)
    if thousands:
        if thousands == 1:
            parts.append("אלף")
        elif thousands == 2:
            parts.append("אלפיים")
        elif thousands <= 10:
            parts.append(_CONSTRUCT_M[thousands] + " אלפים")
        else:
            parts.append(cardinal(thousands, MASC) + " אלף")
    if rest:
        parts += _under_thousand(rest, gender)
    return _join(parts)


def counted(n: int, gender: str, definite: bool = False) -> str:
    """המספר כפי שהוא נאמר לפני שם עצם: "שני שקלים", "שלושת הימים"."""
    if definite and 2 <= n <= 10:
        return (_CONSTRUCT_M if gender == MASC else _CONSTRUCT_F)[n]
    return cardinal(n, gender, construct=(n == 2))


def ordinal(n: int, gender: str = MASC) -> str:
    if 1 <= n <= 10:
        return (_ORD_M if gender == MASC else _ORD_F)[n]
    return cardinal(n, gender)


def spell_digits(digits: str, group: int = 0) -> str:
    """קריאה ספרה-ספרה. פסיק בין קבוצות יוצר הפסקה קצרה שעוזרת לרשום."""
    words = [_DIGITS[int(d)] for d in digits if d.isdigit()]
    if not group:
        return " ".join(words)
    chunks = [" ".join(words[i:i + group]) for i in range(0, len(words), group)]
    return ", ".join(chunks)


def decimal(whole: int, frac: str, gender: str = MASC) -> str:
    """שבר עשרוני. חצי ורבע נאמרים כשבר, השאר עם "נקודה"."""
    frac = frac.rstrip("0")
    if not frac:
        return cardinal(whole, gender)
    special = {"5": "חצי", "25": "רבע", "75": "שלושת רבעי"}
    if frac in special:
        if whole == 0:
            return special[frac]
        tail = "שלושה רבעים" if frac == "75" else special[frac]
        return f"{cardinal(whole, gender)} ו{tail}"
    tail = cardinal(int(frac), FEM) if not frac.startswith("0") else spell_digits(frac)
    return f"{cardinal(whole, FEM)} נקודה {tail}"


def money(shekels: int, agorot: int = 0) -> str:
    """כמו שאומרים בקופה: "שלושה שקלים" אבל "שישים שקל", "חמישים ושניים וחצי שקל", "תשעים ותשע תשעים"."""
    if shekels == 0 and agorot:
        return f"{counted(agorot, FEM)} אגורות" if agorot != 1 else "אגורה אחת"
    if agorot == 50:
        return "שקל וחצי" if shekels == 1 else f"{cardinal(shekels, MASC)} וחצי שקל"
    if agorot >= 10 and shekels >= 10:
        return f"{cardinal(shekels, FEM)} {cardinal(agorot, FEM)}"
    text = "שקל אחד" if shekels == 1 else f"{counted(shekels, MASC)} {'שקלים' if shekels <= 10 else 'שקל'}"
    if agorot == 1:
        text += " ואגורה אחת"
    elif agorot:
        text += f" ו{counted(agorot, FEM)} אגורות"
    return text


_DAY_PARTS = [(5, "לפנות בוקר"), (12, "בבוקר"), (15, "בצהריים"), (18, "אחר הצהריים"), (22, "בערב"), (24, "בלילה")]


def day_part(hour: int) -> str:
    if hour == 0:
        return "בלילה"
    for limit, name in _DAY_PARTS:
        if hour < limit:
            return name
    return "בלילה"


def clock(hour: int, minute: int = 0, with_part: bool = True) -> str:
    """שעה בשעון שתים עשרה שעות, כמו שאומרים בטלפון: "שתיים וחצי בצהריים"."""
    h12 = hour % 12 or 12
    if minute == 0:
        text = cardinal(h12, FEM)
    elif minute == 15:
        text = f"{cardinal(h12, FEM)} ורבע"
    elif minute == 30:
        text = f"{cardinal(h12, FEM)} וחצי"
    elif minute == 45:
        text = f"רבע ל{cardinal(h12 % 12 + 1, FEM)}"
    elif minute < 10:
        text = f"{cardinal(h12, FEM)} ו{cardinal(minute, FEM)} דקות" if minute > 1 else f"{cardinal(h12, FEM)} ודקה"
    else:
        text = f"{cardinal(h12, FEM)} {cardinal(minute, FEM)}"
        if minute % 10 == 0:
            text = f"{cardinal(h12, FEM)} ו{cardinal(minute, FEM)}"
    return f"{text} {day_part(hour)}" if with_part else text
