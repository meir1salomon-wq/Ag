"""הדגמה לעסק שאין לו דוגמה מוכנה: קובה לשישי, מגש מיצים, משאבה לבריכה.

לא יודעים מה הוא מוכר, אז לא שמים לו מוצרים של עסק אחר. מה שכל עסק צריך בטלפון אותו דבר: לקחת הזמנה, לומר מחיר,
לטפל בתלונה, לקחת שם וטלפון. מחיר לדוגמה נאמר תמיד כמחיר לדוגמה.
"""

import re

from ..hebrew.names import KNOWN
from ..hebrew.parse import find_phone
from ..hebrew.patterns import rx

_PRICE = rx(r"כמה (?:זה |הוא |היא )?(?:עולה|עולים|יוצא|תיקחו?|יעלה|אתה? לוקח)|(?:ב)?כמה (?:זה )?(?:יוצא|[א-ת]+ עול(?:ה|ים))|כמה עול(?:ה|ים)|כמה (?:זה |עולה )?ל[א-ת]{3,}|כמה תיקון|מחיר|תמציא")
_LESS = rx(r"הנחה|יקר(?: לי)?|יותר זול|תוריד|תעשה לי מחיר")
_FIX = rx(r"התקלקל(?:ה|ו)?|נשבר(?:ה|ו)?|לא (?:עובדת?|מקררת?|מחממת?|נדלקת?|נסגרת?|נפתחת?)|נזילה|נוזלת?|דולפת?|מטפטפת?|סתום|תקוע(?:ה)?|לתקן|תיקון")
_BAD = rx(r"תקול(?:ה|ים)?|לא הגיע(?:ה|ו)?|איחר(?:ת|תם|ו)|תלונה|מקולקל(?:ת|ים)?|נזק|כועסת?|מאוכזבת?|החזר|להחזיר|בעיה|לבטל")
_OPEN = rx(r"פתוח(?:ים)?|שעות|מתי (?:אתם )?(?:סוגרים|פותחים)|עד מתי")
_SHIP = rx(r"משלוח(?:ים)?|שולחים|מגיעים (?:ל|עד)|להביא (?:לי|עד)")
_WANT = rx(r"אפשר|אני (?:רוצה|צריכה?|מחפשת?|מעוניינ(?:ת)?)|רוצה|צריכה?|יש לכם|יש (?:לך|אצלכם)|פנוי(?:ה|ים)?|להזמין|לקבוע|תור|מקום|תאריך")
_ORDERING = rx(r"אני רוצה,? (?:אז )?מה עושים|איך (?:מזמינים|אני מזמינה?|קובעים|סוגרים)")
_HOW = re.compile(r"(?<![א-ת])(?:איך|למה|מה (?:עושים|לעשות)|ואם|מה אם|איזה|איזו|מי|האם)(?![א-ת])")
_YES = re.compile(r"^(?:כן|בטח|יאללה|סבבה|אוקיי|טוב|בסדר|תרשום|תרשמי|מעולה)(?![א-ת])")
_HI = re.compile(r"^(?:(?:שלום|היי|הלו|אהלן|אח שלי|אחי|תגיד|תגידי|טוב|אז|נו|אוקיי|כן)[,.!? ]+)+")
_ASKING = re.compile(r"^(?:אפשר(?: להזמין| לקבל)?|אני (?:רוצה|צריך|צריכה|מחפש|מחפשת)(?: להזמין)?|יש (?:לכם|אצלכם)|להזמין)\s+")
_PERSONAL = re.compile(r"(?<![א-ת])(?:אתה|את|אתם|שלי|שלך|לי|לך|אצלי|אצלכם|לכם|אני|שלכם)(?![א-ת])")

NAME, PHONE = "על איזה שם?", "ולאיזה מספר לחזור אליך?"
PRICE = ("נגיד מאתיים שקל, וזה סתם מחיר לדוגמה. לרשום לך?", "בדוגמה שלנו זה מאתיים שקל. לרשום לך?", "מאתיים שקל, כמו שאמרתי. זו רק דוגמה, אצלך זה יהיה המחיר שתכתוב.")
LESS = ("הנחה אני נותן רק אם בעל העסק אישר לי מראש. אני רושם שביקשת, והוא חוזר אליך.",)
BAD = ("אני מצטער, זה לא היה צריך לקרות. ספר לי בקצרה מה היה, ואני מעביר את זה עכשיו לבעל העסק.", "רשמתי בדיוק כמו שאמרת. הוא חוזר אליך בעצמו.")
FIX = "אוי, מבאס. אני רושם מה קרה, ובעל העסק חוזר אליך עם מועד.", "רשמתי גם את זה, והוא רואה את זה עכשיו."
OPEN = "היום עד שבע בערב, לדוגמה. אצלך אני אומר את השעות שתכתוב."
SHIP = "כן, יש משלוחים. לאן צריך להביא?"
JUST_SAY = "פשוט אומרים לי, ואני רושם."
NOTED = "רשמתי גם את זה."
BOOKED = "מעולה, רשמתי. בעל העסק מקבל את זה עכשיו כתוב, וחוזר אליך לאשר."
ANY_LINES = NAME, PHONE, *PRICE, *LESS, *BAD, *FIX, OPEN, SHIP, JUST_SAY, "יופי.", NOTED, BOOKED, "בשמחה, אני רושם את זה."


class AnyShop:
    """מי שעונה בעסק שאנחנו לא מכירים. ``None`` = בעל העסק צריך ללמד אותנו את התשובה."""

    def __init__(self):
        self.name = self.phone = ""
        self.waiting = ""
        self.used: dict[str, int] = {}
        self.done = False

    def _line(self, key: str, lines: tuple[str, ...]) -> str:
        n = self.used[key] = self.used.get(key, 0) + 1
        return lines[min(n, len(lines)) - 1]

    def _next(self) -> str:
        self.waiting = "phone" if self.name else "name"
        return PHONE if self.name else NAME

    def _order(self, text: str) -> str:
        """מה הוא ביקש, במילים שלו. רק כשזה קצר ולא מדבר על אף אחד."""
        for part in re.split(r"[.!?]\s*", _HI.sub("", text)):
            what = _ASKING.sub("", _HI.sub("", part.strip())).strip(" ,")
            if what != part.strip() and 1 <= len(what.split()) <= 6 and not _PERSONAL.search(what) and not _HOW.search(what):
                return f"בשמחה, רשמתי: {what}."
        return "בשמחה, אני רושם את זה."

    def answer(self, text: str) -> str | None:
        words = re.findall(r"[א-ת'\"]+", text)
        if phone := find_phone(text):
            self.phone, self.done = phone, True
            return BOOKED
        if self.waiting == "name" and "?" not in text and (found := next((w for w in words if w in KNOWN), words[0] if len(words) == 1 else "")) and not _YES.match(text):
            self.name = found
            return f"נעים מאוד, {found}. {self._next()}"
        if _LESS.search(text):
            return f"{self._line('less', LESS)} {self._next()}"
        if _PRICE.search(text):
            self.waiting = "ok"
            return self._line("price", PRICE)
        if _BAD.search(text):
            return f"{self._line('bad', BAD)} {self._next() if self.used['bad'] > 1 else ''}".strip()
        if _FIX.search(text):
            return f"{self._line('fix', FIX)} {self._next()}"
        if _OPEN.search(text):
            return OPEN
        if _SHIP.search(text) and not self.used.get("ship"):
            return self._line("ship", (SHIP,))
        if _ORDERING.search(text):
            return f"{JUST_SAY} {self._next()}"
        if _HOW.search(text) and not re.match(r"(?:איזה|מי) ", text) or len(words) < 2 and not _YES.match(text) and not self.used:
            return None
        if self.waiting == "ok" and _YES.match(text):
            return f"יופי. {self._next()}"
        if _WANT.search(text) and not self.used.get("order"):
            self.used["order"] = 1
            return f"{self._order(text)} {self._next()}"
        return None if "?" in text else f"{NOTED} {self._next()}"
