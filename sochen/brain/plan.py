"""המבנים שהבמאי ומנוע השיחה מחליפים ביניהם."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Plan:
    """מה לעשות בתור הזה. ``scripted`` נאמר מילה במילה. אחרת המודל מנסח לפי ``note``."""
    scripted: str = ""
    lead: str = ""              # תגובה אנושית קצרה שנאמרת מיד, לפני שהמודל מתחיל
    note: str = ""
    suffix: str = ""            # נאמר מילה במילה אחרי המודל, שמתבקש לומר משפט אחד בלבד בלי שאלה
    ask: str = ""               # השאלה שצריכה להישאל. נאמרת כאן אם המודל שכח
    price: str = ""             # הלקוח שאל מחיר: אם המודל לא נקב במספר, זה נאמר לפני השאלה שלו
    facts: str = ""             # עובדות שמותר לצטט בתור הזה, מעבר למידע הקבוע
    filler: str = ""            # מילת גישור, אם התשובה מתעכבת
    sense: bool = False         # הכללים לא בטוחים מה הלקוח עשה, והמודל יגיד
    open: bool = False          # משאירים ללקוח מקום לדבר. אם הוא שותק, הסוכן ממשיך מעצמו
    beat: float = 0.0           # שניות של שתיקה לפני שעונים. על מחיר עונים מיד, על "יקר לי" לא
    wait: float = 0.0           # כמה זמן הלקוח ביקש שנחכה לו, למשל אחרי "שנייה, אני בודק"
    end: bool = False
    transfer: bool = False


@dataclass
class Note:
    """הנחיה פנימית קצרה למודל השפה."""
    goal: str = ""
    do: list[str] = field(default_factory=list)
    say: str = ""
    facts: list[str] = field(default_factory=list)
    avoid: str = ""
    words: int = 26
