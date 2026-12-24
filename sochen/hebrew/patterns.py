"""ביטויים רגולריים בעברית. כל הביטויים במערכת נבנים כאן, בגלל האותיות הסופיות."""

from __future__ import annotations

import re

_FINAL = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}


def rx(pattern: str, flags: int = 0) -> re.Pattern:
    """מאפשר לכתוב "צריכה?" ולתפוס גם "צריך": בלי הסיומת האות האחרונה הופכת לאות סופית. עובד גם על "תמשיכי?ו?".
    באמצע מילה ("הכו?ל") אין אות סופית, ושם הביטוי נשאר כמו שהוא."""
    def final(m: re.Match) -> str:
        endings = re.findall(r"[התוי]", m[2])
        return f"(?:{_FINAL[m[1]]}(?![א-ת])|{m[1]}[{''.join(endings)}]{{1,{m[2].count('?')}}})"
    return re.compile(re.sub(r"([כמנפצ])((?:(?:[התוי]|\[[התוי]+\])\?)+)(?![א-ת])", final, pattern), flags)
