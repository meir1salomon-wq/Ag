"""שיחה יוצאת, הדקה הראשונה: אומרים במה מדובר, ומי שזה כבר לא בשבילו נפרד מאיתנו אחרי שאלה אחת לכל היותר."""

from __future__ import annotations

from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from ..calendar import when_phrase
from ..plan import Plan
from .details import BUSY

# "כן, דבר", "יש לי שתי דקות": אפשר להתחיל
_GO = rx(r"^(?:כן[, ]+|טוב[, ]+|אוקיי[, ]+)*(?:דבר[יו]?|תדבר[יו]?|תגיד[יו]?(?: מהר)?|ספר[יו]?|קדימה|(?:אבל |רק )*(?:קצר|בקצרה|מהר))[\s.!]*$|יש לך (?:רק )?(?:חצי )?(?:דקה|שתי דקות|חמש דקות|רגע|שנייה)|חיכיתי (?:ש|ל)|סוף סוף|(?:אני )?(?:מקשיבה?|שומעת?)(?: אותך)?[\s.!]*$|(?<![א-ת])השארתי (?:לכם |אצלכם )?(?:את ה?)?(?:פרטים|מספר|הודעה)(?![א-ת])|(?:יש|תן|תני) לי (?:רק )?(?:דקה|דקותיים|שתי דקות|חמש דקות|כמה דקות|רגע|קצת זמן)|(?<![א-ת])(?:ב?קצרה|בקיצור)(?![א-ת])|אני (?:מקשיבה?|שומעת?)|"
         r"^(?:כן|אוקיי|טוב|בטח|יאללה|היי|שלום)[\s,.!]+(?:דברי?|תגידי?|תדברי?|מדברת?|זה אני|זאת אני|אני)(?![א-ת])")
# "במה אוכל לעזור?": לא הבין למה התקשרנו
_WHAT_FOR = rx(r"מה (?:אתם|אתן|אתה|את) (?:רוצים|רוצה|צריכים|צריכה?|מוכרים|מוכרת?|מציעים|מציעה?)(?: ממני)?(?![א-ת])|במה (?:אוכל|אפשר|אני יכולה?) לעזור|מה (?:רצית|רציתם|העניין|הסיפור)(?![א-ת])|(?:על מה|במה|בקשר למה) (?:מדובר|העניין|השיחה)|למה (?:אתם |אתה |את )?(?:התקשרת|התקשרתם|מתקשרים|מתקשרת?)")
# "לא בטוחה שאני צריכה", "תלוי במה": עוד לא סירוב, ועוד לא הסכמה
_MAYBE = rx(r"לא (?:כל כך |ממש )?(?:בטוחה?|יודעת?)|^(?:אולי|תלוי)(?![א-ת])|תלוי (?:ב|ל)?מה")


class Outbound:
    def _outbound(self, text: str, sig: set[str]) -> Plan | None:
        s, words = self.s, len(text.split())
        if self.direction == "outbound" and BUSY.search(text) and "question" not in sig and not s.waiting:      # "לא ממש עכשיו, אני ממש עמוס"
            s.mode, s.stage = "sales", "discover"
            return self._objection("time", text, {"obj:time"})
        if self.direction == "outbound" and "never_asked" in sig and s.turn <= 5 and not s.waiting:
            s.waiting = "keep_number"
            return Plan(scripted=self.line("never_asked"))
        if self.direction == "outbound" and "is_sales" in sig and not s.pitched and not s.tries.get("maybe"):      # "זה מכירות?" "האמת? כן"
            s.mode, s.stage = "sales", "discover"
            s.tries |= {"go": 1, "maybe": s.turn, "pitch": 1}
            return Plan(scripted=f"{self.line('yes_sales')} {self.fill(self.b.pitch or self.b.about)} {self.line('outbound_worth')}")
        if self.direction == "outbound" and s.stage == "open" and words <= 4 and not s.waiting and "question" not in sig and find_when(text, self.now()):
            s.mode, s.stage, s.waiting, s.callback_ok = "sales", "discover", "callback", True      # "יש לך דקה לדבר?" "מחר בערב"
            return self._collect_callback(text, {"yes"})
        if self.direction == "outbound" and s.stage == "discover" and words <= 3 and not s.waiting and "question" not in sig and (when := find_when(text, self.now())):
            s.waiting, s.callback_ok, s.pref, s.tries["guess"] = "callback", True, when, s.turn      # שאלנו מה מביא אותו, והוא אומר "אולי מחר"
            return Plan(scripted=self.line("callback_check", when=when_phrase(when, self.now())))
        if self.direction == "outbound" and sig & {"obj:later", "obj:time"} and not (s.pitched or s.learned or s.waiting) and words <= 8 and "question" not in sig:
            s.mode, s.stage = "sales", "discover"               # "לא עכשיו, לא מתאים לי": קודם כול מתי כן
            return self._objection("time", text, {"obj:time"})
        if self.direction == "outbound" and s.tries.get("go") and s.asked and words <= 6 and _GO.search(text) and not sig & {"question", "no"} \
                and self.fill(s.asked[-1]) in self.last_reply:         # שאלנו, והוא עוד ב"יש לי שתי דקות"
            s.learned = [(q, a) for q, a in s.learned if a != text.strip()]
            return Plan(scripted=f"{self.line('outbound_go')} {self.fill(s.asked[-1])}")
        if self.direction != "outbound" or s.waiting or s.mode not in ("", "sales") or "sales" not in self.b.modes or s.learned or s.pitched or s.actions:
            return None
        if s.tries.get("maybe") == s.turn - 1:               # שמע במשפט במה מדובר
            if "no" in sig:
                return self._refused("gone")
            if "yes" in sig and words <= 5:
                return Plan(scripted=self.line("ack"), ask=self._next_question(text))
        if "obj:think" in sig and s.tries.get("pitch") or s.tries.get("go") and "unsure" in sig:      # שמע במה מדובר, ועדיין לא בטוח
            s.tries["refused"] = s.turn
            return Plan(scripted=self.line("outbound_unsure"), beat=0.4)
        if s.tries.get("go") or any(k.startswith("obj:") and k != "obj:think" for k in sig):
            return None
        s.mode, s.stage = "sales", "discover"
        if "no" in sig and words <= 5 and "question" not in sig:      # "לא" על "תפסתי אותך ברגע נוח?"
            return self._objection("time", text, sig)
        if _MAYBE.search(text) and "yes" not in sig:
            s.tries |= {"go": 1, "maybe": s.turn, "pitch": 1}
            return Plan(scripted=f"{self.line('outbound_maybe')} {self.fill(self.b.pitch or self.b.about)} {self.line('outbound_worth')}")
        why = bool(_WHAT_FOR.search(text))
        if not (why or "yes" in sig and words <= 5 or _GO.search(text) and words <= 9):
            return None
        s.tries["go"] = 1
        if self.b.pitch and not s.tries.get("pitch") and (why or not self._why()):      # עוד לא אמרנו למה התקשרנו
            s.tries["pitch"] = 1
            return Plan(lead=self.line("outbound_about"), scripted=self.fill(self.b.pitch), ask=self._next_question(text))
        return Plan(scripted=f"{self.line('outbound_go')} {self._next_question(text)}")      # "אז ככה." בלי ההמשך משאיר אותו תלוי באוויר
