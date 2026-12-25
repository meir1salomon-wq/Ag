"""העסק מתקן דברים, והלקוח מספר מה לא בסדר: "נדלקה לי נורה בלוח", "הכלבה צולעת", "נפלה לי סתימה".

בשביל זה הוא התקשר. לא שואלים אותו "איך אפשר לעזור" ולא מחכים למודל: מגיבים במילה, שואלים רק מה שעוד חסר, ומציעים לבדוק.
"""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from ..business import Business, Product
from ..catalog import mentions
from ..discovery import COMMON, WRONG, kinds
from ..knowledge import tokens
from ..plan import Plan
from .details import _calm
from .facts import fact

# מה שממליצים עליו למי שלא יודע מה התקלה: קודם רואים
_CHECK = rx(r"(?<![א-ת])(?:אבחון|בדיקה|בדיקת|ביקור|ייעוץ|פגישה ראשונה|פגישת)(?! (?:לפני|אחרי|תקופתי))")
_PETS = rx(r"וטרינר|חיות|כלבים|חתולים")
_SHE = rx(r"(?:כלבה|כלבלבה|חתולה|גורה|ארנבת|תוכית|אוגרת|שרקנית|היא|שלה)(?![א-ת])")
_ELSE = {"question", "existing", "billing", "cancel", "account", "price_question", "what_offer", "want_human", "a_person", "opt_out", "wrong_number", "repeat", "hold", "greeting_only", "who_is_this", "is_sales", "ask_bot",
         "when_back", "never_asked", "return_item", "praise", "lost_item", "no_show", "no_call", "obj:competitor", "promo", "discount", "listen", "tell_now", "unsure", "visit_have"}
_JUST = {"problem", "request", "complaint", "buy", "when", "item", "yes", "question"}
_ASKING = rx(r"\?|(?<![א-ת])ו?(?:כמה|מתי|מ?איפה|איך|האם|למה|מה|אפשר|אתם|אתה|את|יש לכם|יש אצלכם)(?![א-ת])")      # "יש ריח שרוף" ו"צריך להחליף שקע" הן לא שאלות


def fixes(b: Business, clinic: bool) -> bool:
    """מוסך, אינסטלטור, וטרינר, מרפאה, עורך דין: לשם מתקשרים כשמשהו קרה."""
    return "sales" in b.modes and b.goal != "order" and (clinic or any("trouble" in kinds(q) for q in b.discovery))


class Fixing:
    def _describes(self, text: str, sig: set[str]) -> str:
        """האם הוא מספר עכשיו מה קרה: "wrong" כשברור שמשהו לא בסדר, "told" כשסתם סיפר בשביל מה הוא מתקשר, וריק כשלא."""
        s = self.s
        if not self.fixes or s.client or s.mode in ("support", "retention") or s.waiting or s.booked or s.did("ticket") or sig & (_ELSE - {"question"}) or "question" in sig and _ASKING.search(text):
            return ""
        if WRONG.search(text) or "life:pain" in sig:
            return "wrong"
        soft = {x for x in sig if x in _JUST or x.startswith(("life:", "mood:"))}
        fresh = s.turn <= 2 or s.mode in ("", "service") or self._we_asked()
        return "told" if fresh and not sig - soft and len(text.split()) >= 2 and set(tokens(text)) - COMMON else ""

    def _poor_you(self, how: str, text: str, sig: set[str]) -> str:
        """המילה הראשונה אחרי שסיפר. ריק כשהתגובה כבר תיאמר לבד (_react)."""
        if self._moment(sig):
            return ""
        if how == "told":                                    # "מאזדה 3, 2018", "בראשון לציון"
            return self.line("noted_echo", it=told.echo) if (told := fact(text)) and told.echo else self.line("heard")
        if self.s.tries.get("poor"):                         # "אוי" פעם אחת. אחר כך פשוט מקשיבים
            return self.line("heard")
        self.s.tries["poor"] = 1
        if _PETS.search(f"{self.b.name} {self.b.category}"):
            return self.line("trouble_pet", it="מסכנה" if _SHE.search(" . ".join(self.said)) else "מסכן")
        return self.line("trouble_body" if self.clinic or not self.b.problems and self.b.goal == "book" else "trouble_thing")

    def _on_this(self, text: str) -> str:
        """מה שהעסק כתב בדיוק על זה: "יש לי פנצ'ר", כשכתוב "אתם מתקנים פנצ'רים?"."""
        said = self.know.answer(text) if WRONG.search(text) else ""
        return "" if not said or said in self.s.used_needs else self.fill(said).removeprefix("כן, ")

    def _checkup(self) -> Product | None:
        """מי שתיאר תקלה לא יודע מה הוא צריך. ממליצים לו קודם על בדיקה: "ביקור ואבחון", "פגישה ראשונה"."""
        if not self.fixes or not any(WRONG.search(x) for x in self.said):
            return None
        own = [p for p in self.b.products if not p.addon and _CHECK.search(p.name)]
        return next((p for p in own if p.id == self.b.first_step), own[0] if own else None)

    def _look_at_it(self, text: str, sig: set[str], how: str) -> Plan:
        """ידוע מה קרה, ועכשיו מציעים לראות את זה: הבדיקה והמחיר שלה, או ישר מועד כשאין במחירון בדיקה."""
        s, poor = self.s, self._poor_you(how, text, sig)
        need = next((x for x in self._needs(" . ".join(self.said)) if x not in s.used_needs), "")
        named = [m.one for m in mentions(self.b.products, need) if m.one and not m.one.addon]      # "מתחילים בבדיקה, ובודקים אילו חיסונים חסרים": זה מה שהעסק ממליץ
        product = named[0] if named else self._fit(sure=True) or self._checkup() or (self._fit() if self.b.first_step else None)
        s.stage, s.pitched = "match", s.pitched + 1
        if known := self._on_this(text):
            return Plan(scripted=f"{poor} {known}".strip(), ask=self._advance())
        if product and product.price is not None:
            s.focus = product.id
            return Plan(scripted=f"{poor} {self._recommendation(product)}".strip(), ask=self._advance())
        plan = self._close(text, sig | {"buy"})
        talk = self._legal or re.search("פגיש|ייעוץ", str(self.b.calendar.get("what", "")))      # לעורך דין לא "מראים" פיטורים
        see = self.line("talk_it" if talk and not self.clinic else "see_it") if any(WRONG.search(x) for x in self.said) else ""      # "צריך טיפול לאוטו": אין פה מה "לראות קודם"
        plan.scripted = " ".join(f"{poor} {see} {_calm(plan.scripted) if see or poor else plan.scripted}".split())
        return plan
