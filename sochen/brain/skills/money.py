"""הצעת שימור במספרים: כמה זה יוצא, כמה זה חוסך, ומה לגבי מה שהציעו ללקוח במקום אחר.

המספרים באים רק מהלקוח ומההצעה שהעסק אישר, והחישוב נעשה כאן. המודל לא מחשב ולא מנחש מחיר.
"""

from __future__ import annotations

import re

from ...hebrew.parse import number_words
from ...hebrew.patterns import rx
from ..business import Offer, _num
from ..plan import Plan

_MONTHLY = re.compile(r"(\d[\d,]*) ?(?:₪|שקל(?:ים)?) (?:ל|ב)חודש")
_ANY_PRICE = re.compile(r"\d[\d,]* ?(?:₪|שקל(?:ים)?)(?: ל(?:חודש|שנה|ארבעה חודשים))?")
UNIT_PRICE = rx(r"(?:יוצא|עולה|כמה) (?:לי )?(?:זה )?(?:לי )?(?:כל|ל|פר) ?(?:שיעור|אימון|טיפול|פעם|יחידה|מפגש)")
_YEAR = re.compile(r"(?<![א-ת])(?:לשנה|שנה שלמה|12 חודשים)(?![א-ת])")
# "600 מגה", "עשר שנים": מספר שהוא לא כסף
_UNITS = rx(r"(?:\d+|(?<![א-ת])[א-ת]+) (?:מגה|גיגה|ג'יגה|שנים|שנה|חודשים|ימים|דקות|שעות|אחוז(?:ים)?|שיעורים|פעמים|ערוצים|אנשים|ילדים)(?![א-ת])")
_SPLIT = rx(r"[.!?;]|,(?!\d)|(?=(?<![א-ת])(?:אבל|ואצל|ושם|ועכשיו|והיום|ובמקום|והציעו|וקיבלתי|ומצאתי|ואני|ואתם)(?![א-ת]))")
_PAYS = rx(r"^[\s,]*(?:כבר )?משל(?:ם|מת|מים) |(?:אני|אנחנו) (?:[א-ת]+ )?משל(?:ם|מת|מים)|משל(?:ם|מת|מים) (?:לכם|אצלכם|היום|עכשיו|כרגע)|יורד(?:ים|ת)? (?:לי|לנו)|גוב(?:ה|ים) (?:ממני|ממנו|לי)|עולה לי|לוקחים (?:לי|ממני)")
_THEIRS = rx(r"הצעה|הציעו|(?<![א-ת])(?:נתנו|נותנ(?:ים|ת)?|מציע(?:ים|ה)?|לוקחים|מוכרים)(?! ממני)(?![א-ת])|אצלם|(?:ה|אצל ה)?(?:אחרים|מתחרים?|מתחרה)|במקום אחר|יותר זול|מצאתי|ראיתי|"
             r"בזק|הוט|פרטנר|סלקום|(?<![א-ת])שם(?![א-ת])|מצטרף|חדשים")
_SAVES = rx(r"(?:כמה|מה) (?:זה |אני |בעצם |יוצא |ה)*(?:חוסך|חוסכת|אחסוך|נחסך|הפרש|חיסכון|פחות)|שווה (?:לי )?(?:את )?ה?הפרש|(?:זה|יוצא|יהיה) (?:[א-ת]+ )?(?:פחות|יותר זול|יותר יקר|יותר) ממה ש|(?:ממה|לעומת מה|מול מה) ש(?:אני )?(?:משל(?:ם|מת|מים)|יש לי)")
_MY_BILL = rx(r"כמה (?:אני |אנחנו |בעצם )*(?:משל(?:ם|מת|מים)|יורד (?:לי|לנו)|גובים ממני)(?: [א-ת]+)? ?(?:היום|עכשיו|כרגע|כיום|אצלכם)|כמה (?:אני |אנחנו )?משל(?:ם|מת|מים)[\s?]*$")
# "אתם יכולים לתת לי את אותו מחיר?", "תרדו עוד קצת"
_MATCH = rx(r"(?:את )?(?:אותו|ה)?מחיר (?:כזה|כמו שלהם|כמו שם|זהה)|אותו (?:ה)?מחיר|להשוות (?:לי )?(?:את )?(?:ה)?מחיר|תשוו (?:לי )?(?:את )?ה?מחיר|"
            r"(?:תרד[יו]?|לרדת|להוריד|תוריד[יו]?) (?:לי )?(?:עוד|קצת|יותר|במחיר|את המחיר)|(?:אפשר|יש) (?:גם )?(?:עוד )?(?:יותר )?(?:פחות|הנחה)(?: מזה)?(?![א-ת])|^(?:זה |זה עדיין |עדיין |ממש )*לא מספיק(?: לי| טוב)?[\s.!]*$")


def figures(text: str, bare: bool = False) -> dict[str, int]:
    """מה הלקוח משלם היום (pays), וכמה מציעים לו במקום אחר (theirs). ``bare``: שאלנו כמה הוא משלם, וגם מספר לבד הוא תשובה."""
    out: dict[str, int] = {}
    for part in _SPLIT.split(text):
        n = next((int(x) for x in number_words(_UNITS.sub(" ", part)) if 10 <= x <= 9999), 0)
        if n and _PAYS.search(part) and not _THEIRS.search(part):
            out["pays"] = n
        elif n and _THEIRS.search(part):
            out["theirs"] = n
        elif n and bare:
            out.setdefault("pays", n)
    return out
MY_CASE = rx(r"(?:ש?יתחשבו|להתחשב|ש?יבדקו|ש?תבדקו|לבדוק|ש?יסתכלו|ש?ישקלו) (?:[א-ת]+ )?(?:ב?מקרה שלי|אצלי|עליי|אותי|בי|את המחיר שלי|את החשבון שלי)|ה?מקרה שלי(?![א-ת])")


class Money:
    def _offer_now(self) -> tuple[Offer | None, int]:
        """ההצעה שעל השולחן, וכמה היא עולה בחודש (0 כשאין לה מחיר חודשי)."""
        used = self.s.offers_used
        offer = next((o for o in self.b.offers if used and o.id == used[-1]), None)
        return offer, self._monthly(offer)

    def _monthly(self, offer: Offer | None) -> int:
        m = _MONTHLY.search(self.fill(offer.say)) if offer else None
        return int(m[1].replace(",", "")) if m else 0

    def _figures(self, text: str) -> dict[str, int]:
        found = figures(text, bare=self.s.tries.get("pays") == self.s.turn - 1)
        self.s.pays, self.s.theirs = found.get("pays", self.s.pays), found.get("theirs", self.s.theirs)
        return found

    def _saving(self, offer: Offer) -> str:
        """"זה 40 ₪ פחות כל חודש, ובשנה זה יוצא 480 ₪." רק כשהוא באמת משלם היום יותר."""
        less = self.s.pays - self._monthly(offer)
        if not self.s.pays or not self._monthly(offer) or less <= 0:
            return ""
        return self.line("offer_saves_year" if _YEAR.search(offer.say) else "offer_saves", diff=f"{less} ₪", year=f"{less * 12} ₪")

    def _offer_lead(self, offer: Offer) -> str:
        """מה אומרים לפני ההצעה, כשהוא כבר אמר כמה הציעו לו. None: המשפט הרגיל."""
        ours = self._monthly(offer)
        if not ours or not self.s.theirs or self.s.theirs == ours:
            return ""
        return self.line("offer_beats" if self.s.theirs > ours else "their_price_good")

    def _pays_less(self, offer: Offer) -> bool:
        """ההצעה יקרה ממה שהוא משלם היום. לא מציעים אותה."""
        return 0 < self.s.pays <= self._monthly(offer)

    def _about_money(self, text: str, sig: set[str]) -> Plan | None:
        """ההצעה על השולחן, והוא מדבר במספרים."""
        s, new = self.s, self._figures(text)
        offer, ours = self._offer_now()
        if not offer or "cancel" in sig:
            return None
        ask = self.line("retention_check" if s.leaving else "retention_activate")
        if "pays" in new and ours:
            return self._too_little(text) if self._pays_less(offer) else Plan(scripted=f"{self._saving(offer)} {ask}")
        if "pays" in new and self._price_of(offer):
            return Plan(scripted=f"{self.line('offer_price', price=self._price_of(offer))} {ask}")
        if "theirs" in new and ours:
            gap = abs(s.theirs - ours)
            if ours - s.theirs > ours * 0.2:                 # הרבה פחות. שואלים מה עומד מאחורי זה, ולא מתווכחים
                return Plan(scripted=self.line("big_gap"))
            key = "same_price" if not gap else "we_are_cheaper" if s.theirs > ours else "small_gap"
            return Plan(scripted=f"{self.line(key, diff=f'{gap} ₪')} {ask}")
        if _MATCH.search(text):
            return self._more_than_that(text)
        if ours and _SAVES.search(text):
            if said := self._saving(offer):
                return Plan(scripted=f"{said} {ask}")
            s.tries["pays"] = s.turn
            return Plan(scripted=self.line("what_you_pay"))
        if not ours and offer.more and ("question" in sig or "נכון" in text) and _SAVES.search(text):      # "זה פחות ממה שאני משלם, נכון?" על הצעה שאין לה מחיר חודשי
            s.tries["terms"] = 1
            return Plan(scripted=f"{self.fill(offer.more)} {ask}")
        if _MY_BILL.search(text):
            s.tries["pays"] = s.turn
            return Plan(scripted=self.line("cant_see_bill"))
        if s.tries.get("pays") == s.turn - 1 and "question" not in sig and not sig & {"yes", "buy"} and ours:      # "לא זוכר"
            return Plan(scripted=f"{self.line('pays_unknown', price=self._price_of(offer))} {ask}")
        return None

    def _price_of(self, offer: Offer) -> str:
        m = _ANY_PRICE.search(self.fill(offer.say))
        return m[0] if m else ""

    def _offer_price(self, offer: Offer, text: str) -> str:
        """"כמה זה עולה?" על ההצעה. המחיר שלה, ולא מחיר המחירון. ריק כשאין לה מחיר, או כשהוא שואל על מוצר אחר."""
        named = self._named(text)
        if not self._price_of(offer) or any(p.name not in offer.say for p in named) and named:
            return ""
        if UNIT_PRICE.search(text) and (p := next((p for p in self.b.products if p.units and p.price and any(f"{x} ₪" in offer.say for x in (_num(p.price), f"{p.price:g}"))), None)):
            return self.line("offer_price", price=f"{_num(p.price / p.units)} ₪ ל{p.unit}")
        if offer.more and not self.s.tries.get("terms") and self._price_of(offer).split()[0] in offer.more:
            self.s.tries["terms"] = 1
            return self.fill(offer.more)
        return self.line("offer_price", price=self._price_of(offer))

    def _too_little(self, text: str) -> Plan:
        """הוא כבר משלם פחות ממה שיש לנו להציע. אומרים את זה, והצוות בודק."""
        self.s.mode, self.s.topic = "service", text[:200]
        return self._escalate(None, "price", first="offer_not_better")
