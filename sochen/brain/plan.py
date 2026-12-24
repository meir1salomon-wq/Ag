"""המבנים שהבמאי ומנוע השיחה מחליפים ביניהם."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Plan:
    """מה לעשות בתור הזה. ``scripted`` נאמר מילה במילה, ובלעדיו המודל מנסח לפי ``note``. השאלה ``ask`` באה אחרונה."""
    scripted: str = ""
    lead: str = ""              # תגובה אנושית קצרה שנאמרת מיד, לפני שהמודל מתחיל
    note: str = ""
    suffix: str = ""            # נאמר מילה במילה אחרי המודל
    ask: str = ""               # השאלה שסוגרת את התור. אחרי שתי שאלות ברצף מוותרים עליה, ומשאירים ללקוח מקום
    later: str = ""             # מה לשאול אם השארנו ללקוח מקום והוא שותק
    free: bool = False          # המודל שואל בעצמו, על מה שהלקוח סיפר. ``ask`` נאמרת רק אם הוא לא שאל
    brief: bool = False         # המודל רק מגיב במשפט. אם הוא מתעכב, ממשיכים בלעדיו
    price: str = ""             # הלקוח שאל מחיר: אם המודל לא נקב במספר, זה נאמר לפני השאלה שלו
    facts: str = ""             # עובדות שמותר לצטט בתור הזה, מעבר למידע הקבוע
    filler: str = ""            # מילת גישור, אם התשובה מתעכבת
    sense: bool = False         # הכללים לא בטוחים מה הלקוח עשה, והמודל יגיד
    open: bool = False          # משאירים ללקוח מקום לדבר. אם הוא שותק, הסוכן ממשיך מעצמו
    again: bool = False         # מותר לומר שוב מילה במילה: מצב חירום, או לקוח שביקש לשמוע עוד פעם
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
    words: int = 24
    story: bool = False         # הלקוח סיפר משהו, והמודל רק מגיב לזה
    asks: bool = False          # המודל עצמו שואל. בדרך כלל השאלה כתובה מראש, והקוד אומר אותה אחרי המודל
