"""מצב השיחה: כל מה שידוע על הלקוח ועל מה שכבר קרה. נשמר גם ביומן השיחה לצורך ניתוח."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..hebrew.parse import When
from .calendar import Slot


@dataclass
class State:
    mode: str = ""                    # sales | support | retention | service. ריק = עוד לא ברור
    stage: str = "open"
    turn: int = 0

    gender: str | None = None         # מין הלקוח, רק מתוך ראיה בדבריו או בשמו
    voice_gender: str | None = None   # רמז מגובה הקול. משמש רק כשאין ראיה, וכל ראיה גוברת עליו
    name: str | None = None
    phone: str | None = None
    phone_confirmed: bool = False
    email: str | None = None
    client: bool = False              # אמר שהוא כבר לקוח. לא מוכרים לו מה שכבר יש לו

    basket: dict[str, int] = field(default_factory=dict)
    delivery: str = ""                # pickup | delivery
    ship_to: str = ""                 # הכתובת למשלוח
    look: str = ""                    # צבע או מידה, במילים של הלקוח
    diet: str = ""                                                 # "בלי גלוטן". נאמר שוב כשמסכמים את ההזמנה
    order_notes: list[str] = field(default_factory=list)           # תנאים ובקשות על ההזמנה. הצוות בודק אותם לפני התשלום
    order_turn: int = 0               # באיזה תור נאמר הסיכום. "כן" הוא אישור רק מיד אחריו
    recap: str = ""                   # הסיכום שהלקוח כבר שמע
    said_total: str = ""              # הסכום האחרון שהלקוח שמע
    choices: list[str] = field(default_factory=list)               # המוצרים שהוא בוחר ביניהם עכשיו, לפי הסדר שבו נאמרו
    pending: int = 0                  # כמה יחידות ביקש, לפני שהיה ברור ממה
    budget: float | None = None       # כמה אמר שהוא מוכן לשלם
    monthly_budget: bool = False
    recommended: str | None = None
    addon_id: str = ""                # תוספת שדיברנו עליה
    picking: str = ""                 # על מה הוא בוחר מוצר: שדרוג, המשך אחרי ניסיון, מתנה
    leaving: bool = False             # ביקש לעזוב. בלי זה לא מזכירים לו ביטול

    asked: list[str] = field(default_factory=list)                 # שאלות בירור שכבר נשאלו
    asking: str = ""                  # שאלת הבירור האחרונה, כמו שנאמרה: "ומתי זה התחיל?", בלי מה שהלקוח כבר סיפר
    learned: list[tuple[str, str]] = field(default_factory=list)   # (שאלה, תשובת הלקוח)
    objections: dict[str, int] = field(default_factory=dict)
    refusals: int = 0
    pitched: int = 0
    closes: int = 0

    hurry: bool = False               # התקשר ואמר שהוא ממהר. בלי שאלות בירור ובלי הקדמות
    asks_in_row: int = 0              # כמה תורות ברצף נגמרו בשאלה
    waiting: str | None = None        # מה ביקשנו ועדיין לא קיבלנו: name | phone | phone_ok | slot | when | for_whom | callback | keep_number | who | info | visit_* | pick | delivery | address | order_ok
    tries: dict[str, int] = field(default_factory=dict)
    meant: tuple[str, ...] = ()       # "רק שאבין נכון, זה א או ב?": (המשפט שלא הבנו, א, ב), עד שהוא עונה
    slots: list[Slot] = field(default_factory=list)
    pref: When | None = None          # מה הלקוח ביקש לגבי המועד, מצטבר לאורך השיחה
    declined_slots: set[str] = field(default_factory=set)
    booking_id: int | None = None
    booked: Slot | None = None
    people: int = 1                   # כמה באים, כולל מי שמדבר
    service: str = ""                 # הטיפול שהלקוח ביקש לקבוע, בעסק שיש בו כמה
    about: str = ""                   # "אתם עושים טסט?" "כן": על זה הוא מדבר גם כשישאל "כמה זמן זה לוקח?"
    unlisted: str = ""                # "יש לכם טאבלטים?" ולא כתוב. "וכמה זה עולה?" אחרי זה שואל על הטאבלט
    about_at: int = 0                 # באיזה תור זה היה
    wish: str = ""                    # סוג הבקשה שנאמרה בתור הזה: care | need | joy | place | person
    wishes: list[str] = field(default_factory=list)                # "ליד החלון", "אצל דנה". נשמרות עם המועד
    moving: Slot | None = None        # המועד הישן, בזמן שמחפשים אחר במקומו. הוא תקף עד שנקבע חדש
    visit_said: str = ""              # מה ביקש, לפני ששאלנו לאיזה מספר זה רשום: "אפשר להזיז ליום ראשון?"
    visit_phone: str = ""             # המספר הראשון שמסר, כשלא נמצא עליו מועד
    visit: str = ""                   # מה לעשות עם מועד שכבר נקבע: move | cancel | when

    problem: str | None = None
    step: int = -1
    part: int = 0                     # באיזו שורה של הצעד אנחנו. דבר אחד בכל פעם
    visited: list[int] = field(default_factory=list)               # צעדים שכבר ניסינו
    already: list[int] = field(default_factory=list)               # צעדים שהלקוח עשה בעצמו לפני השיחה
    unclear: int = 0
    cancel_reason: str | None = None
    offers_used: list[str] = field(default_factory=list)
    pace: float = 1.0                 # "תדברי לאט יותר", "חזק יותר": נשאר עד סוף השיחה
    loud: float = 1.0
    pays: int = 0                     # כמה הוא משלם היום, וכמה הציעו לו במקום אחר. רק מה שהוא אמר
    theirs: int = 0
    released: list[str] = field(default_factory=list)              # הטבות שמותר כבר להזכיר

    trade: str = ""                   # שיחה חופשית: איזה עסק יש לאדם שמדברים איתו
    acting: bool = False              # והאם הסוכן משחק עכשיו את הנציג של העסק שלו

    actions: list[dict] = field(default_factory=list)
    callback: str | None = None
    callback_ok: bool = False         # הסכים שנחזור אליו, גם אם לא אמר מתי
    outcome: str | None = None
    ended: bool = False
    disclosed_bot: int = 0
    off_record: bool = False          # הלקוח ביקש שלא נקליט, וההקלטה של השיחה לא נשמרת
    wanted: str = ""                  # ביקש לדבר עם מישהו מסוים מהצוות: "דנה"
    other: bool = False               # מתקשר בשביל מישהו אחר: אמא, הבת, בעלי
    focus: str | None = None          # המוצר שמדברים עליו עכשיו, כדי ש"כמה זה עולה?" יקבל את המחיר הנכון
    used_needs: list[str] = field(default_factory=list)
    priced: list[str] = field(default_factory=list)                # מוצרים שהמחיר שלהם כבר נאמר
    told: set[str] = field(default_factory=set)                    # המילים שכבר אמרנו, כדי ש"ספרי לי עוד" יקבל משהו חדש
    spoken: list[str] = field(default_factory=list)                # המשפטים שאמרנו, כדי לא לומר אותם שוב מילה במילה
    themes: list[str] = field(default_factory=list)                # סיפורים שכבר הגבנו להם (stories.yaml)
    moments: list[str] = field(default_factory=list)               # מה הלקוח סיפר על חייו: לידה, מעבר, כאב. מגיבים פעם אחת, וזוכרים בפרידה
    promise: str = ""                 # מה הבטחנו, במילים שנאמרו: "טכנאי יתקשר אליך היום"
    promised: bool = False            # כבר נאמר ללקוח מי יחזור אליו ומתי, אז לא מבטיחים שוב משהו אחר
    topic: str = ""                   # במה הלקוח מתעניין, בלשונו
    owed: str = ""                    # שאלה שהובטחה לה תשובה, ועוד אין לאן לחזור

    @property
    def address(self) -> str | None:
        """באיזו לשון לפנות ללקוח."""
        return self.gender or self.voice_gender

    def did(self, kind: str) -> bool:
        return any(a["kind"] == kind for a in self.actions)

    def snapshot(self) -> dict:
        """לתיעוד ב-JSON, בלי אובייקטים."""
        d = {k: v for k, v in self.__dict__.items() if k not in ("slots", "booked", "declined_slots", "pref", "told", "moving", "spoken")}
        d["slots"] = [s.key for s in self.slots]
        d["booked"] = self.booked.key if self.booked else None
        return d
