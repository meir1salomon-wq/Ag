"""לאיזה טיפול קובעים, ומה חשוב שיידעו לפני שהלקוח מגיע: "אצל דנה", "ליד החלון", "הבן שלי אלרגי לבוטנים".

הבקשה נשמרת עם המועד במילים של הלקוח. הסוכן לא מבטיח שהיא תסתדר, אלא אומר שהוא רשם אותה.
"""

from __future__ import annotations

import re
from functools import cache

from ...hebrew.names import KNOWN
from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from .. import signals
from ..business import Product
from ..knowledge import tokens
from ..plan import Plan
from .company import how_many

_THIS_VISIT = rx(r"(?<![א-ת])ה(?:בדיקה|אבחון|ביקור|פגישה|תור|שיעור|ייעוץ|הגעה|טיפול|מפגש|אימון)(?![א-ת])(?! ה)")
# סוג הבקשה קובע מה עונים. לאלרגיה מזכירים לומר שוב במקום, ועל מקום ליד החלון לא מבטיחים
_WISHES = {
    "care": rx(r"(?<![א-ת])(?:אלרגיה|אלרגיות|אלרגית?|אלרגיים|צליאקית?|צליאק|רגישות ל(?!קר|קור|חם|חום|מתוק)|רגישה? ל(?!כאב|קר|קור|חם|חום|מתוק|מגע|לחיצה))(?![א-ת])?"),
    "need": rx(r"(?<![א-ת])(?:כיסא(?:ות)? (?:תינוק|תינוקות|אוכל|גבוה|גלגלים)|(?:עם|יש לנו|יש לי) (?:עגלה|עגלת|כיסא גלגלים)|נגישות|נגיש(?:ה)? לכיסא|מתורגמן|חניית נכים)(?![א-ת])"),
    "joy": rx(r"(?<![א-ת])(?:יום הולדת|יום נישואים|יום נישואין|מסיבת רווקות|מסיבת רווקים|הצעת נישואים|הצעת נישואין|ימי הולדת)(?![א-ת])"),
    "place": rx(r"(?<![א-ת])(?:ליד (?:ה?חלון|ה?בר|ה?נוף)|(?:ב|ל)(?:גינה|חוץ|מרפסת|חצר|פנים|פינה|פטיו|גג)|(?:שולחן|מקום|חדר|פינה) (?:[א-ת]+ )?(?:שקטה?|פרטית?|צדדי|רחוק מ[א-ת]+)|לא ליד (?:ה?שירותים|ה?דלת|ה?מטבח)|על הבר|עם נוף)(?![א-ת])"),
}
_BY_WHO = rx(r"(?<![א-ת])(?:אצל|עם ד(?:\"|״)ר|לד(?:\"|״)ר|ד(?:\"|״)ר|עם דוקטור|לדוקטור|עם ה?(?:מטפלת|מטפל|ספר|ספרית|מדריכה|רופאה|רופא|קוסמטיקאית)) (?P<who>[א-ת']{2,})")
_ASKS_FOR = rx(r"(?:אפשר|רוצה|רוצים|נשמח|אשמח|מעדיפה?|מעדיפים|עדיף|רק|תור|לקבוע|מבקשת?|יש)(?![א-ת])")


@cache
def _called(name: str) -> re.Pattern:
    """"תור לפן", "פנוי ללק ג'ל?": במילה קצרה קשה לדעת מה אות שימוש ומה חלק מהמילה, אז מחפשים את השם עצמו."""
    return rx(rf"{re.escape(name)}(?![א-ת])")


class Notes:
    def _own(self) -> Product | None:
        """הטיפול שקובעים לו תור בשמו, כשלעסק יש כמה: "ניקוי אצל שיננית". מה שהלקוח ביקש, או מה שהמלצנו עליו."""
        return next((p for p in self.b.products if p.minutes and p.id == (self.s.service or self.s.recommended)), None)

    def _service(self, text: str) -> Product | None:
        """על איזה מהטיפולים הלקוח מדבר. רק כשזה ברור: "טיפול" לבד הוא גם הקטן וגם הגדול."""
        own = [p for p in self.b.products if p.minutes]
        if _THIS_VISIT.search(text) and not any(_called(p.name).search(text) for p in own) \
                and (now := next((p for key in (self.s.service, self.s.recommended, self.s.focus) for p in own if p.id == key), None)):
            return now                                          # "כמה עולה הבדיקה?", אחרי "אבחון תקלה": אותו דבר, ולא "בדיקה לפני קנייה"
        words = {p.id: set(tokens(p.name)) for p in own}
        said = set(tokens(text))
        score = {p.id: sum(1 / sum(t in w for w in words.values()) for t in said & words[p.id]) + 2 * any(self._means(text, m) for m in p.match)
                 + 2 * bool(_called(p.name).search(text)) for p in own}
        best = max(score.values(), default=0)
        hits = [p for p in own if score[p.id] == best]
        return hits[0] if best >= 1 and len(hits) == 1 else None

    def _hear_wishes(self, text: str) -> str:
        """רושם בקשה שנאמרה בכל מקום במשפט. מחזיר את הסוג שלה, או ריק."""
        s = self.s
        if not self.b.calendar.get("what") or s.leaving or "question" in signals.detect(text) and not _ASKS_FOR.search(text):
            return ""
        for part in re.split(r"[.!?,]\s*", text):
            m = _BY_WHO.search(part)
            kind = "person" if m and m["who"].split("'")[0] in KNOWN else next((k for k, pattern in _WISHES.items() if pattern.search(part)), "")
            if kind:
                said = part.strip(" ,.")
                if said not in s.wishes:
                    s.wishes.append(said)
                    if s.booking_id:
                        self.store.update_booking(s.booking_id, note=self._note())
                return kind
        return ""

    def _wish(self, text: str, sig: set[str]) -> Plan | None:
        """משפט שכולו בקשה. כשנאמר איתה גם מתי או כמה, ממשיכים בקביעה, והבקשה נקראת בסיכום."""
        s = self.s
        if not s.wish or s.waiting in ("who", "visit_name", "drop", "late") or s.mode in ("retention", "support") or sig & {"cancel", "problem", "price_question", "fees", "opt_out"}:
            return None
        if how_many(text) and s.waiting != "people" or find_when(text, self.now()) or any(k.startswith("obj:") for k in sig):
            return None
        s.mode = s.mode or "sales"
        known = self._known_answer(text, sig | {"question"}) if "question" in sig or s.wish in ("place", "need") else ""
        said = known or self.line(f"wish_{s.wish}")
        if s.waiting == "slot" and s.slots:
            return Plan(scripted=f"{said} {self._options('slot_which')}")
        if s.waiting in ("people", "name", "phone"):
            return Plan(scripted=f"{said} {self._question(s.waiting) if s.waiting != 'people' else self.line('ask_people')}")
        if s.booked:
            return Plan(scripted=f"{said} {self._go_on()}")
        plan = self._close(text, {"buy"})
        plan.lead = said
        return plan

    def _note(self) -> str:
        """מה שהעסק צריך לדעת לפני שהלקוח מגיע: מה הוא ענה לשאלות שלנו, ומה הוא ביקש."""
        s = self.s
        return "; ".join(dict.fromkeys(x.strip(" .,!") for x in [*(a for _, a in s.learned), s.about, *s.wishes] if x.strip()))[:400]
