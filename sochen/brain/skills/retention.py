"""שימור לקוח: להבין את הסיבה, להציע פתרון אחד שמתאים לה, ולכבד את ההחלטה.

בקשת ביטול נרשמת תמיד. לקוח שביקש לעזוב ולא נותנים לו הוא גם בעיה חוקית וגם פרסום רע.
"""

from __future__ import annotations

from ...hebrew.patterns import rx
from ..business import Offer
from ..plan import Plan

_PLACES = (r"(?:ה?צפון|ה?דרום|ה?מרכז|ה?שרון|ה?גליל|ה?נגב|אילת|חיפה|ירושלים|תל אביב|באר שבע|אשדוד|אשקלון|נתניה|חולון|בת ים|ראשון|רחובות|פתח תקווה|רמת גן|גבעתיים|הרצליה|רעננה|כפר סבא|"
           r"הוד השרון|מודיעין|חדרה|עפולה|נהריה|עכו|טבריה|צפת|קריי?ת [א-ת]+|קיבוץ|מושב|יישוב|חו\"ל|אמריקה|אירופה|הורים|דירה|בית)")
# הסיבה המיוחדת קודמת לסיבה הכללית: "מצאתי יותר זול במקום אחר" הוא קודם כול מתחרה
_REASONS = {
    "pause": rx(r"פציעה|נפצעתי|ניתוח|הריון|בהיריון|לידה|ילדתי|מילואים|קיבלתי צו|נוסע|טס(?:ה|ים)?(?![א-ת])|חו\"ל|חופש|לתקופה|בינתיים|חולה|מחלה"),
    "moving": rx(rf"(?:עובר(?:ת|ים)?|עברתי|עברנו) (?:עכשיו |בקרוב |השבוע |החודש )?(?:לגור|עיר|כתובת|ל?{_PLACES})|מעבר דירה|רחוק"),
    "unhappy": rx(r"לא (?:מרוצה|מרוצים|עובד|טוב(?! לי המחיר)|אהבתי|נהנית|נהנה|משהו)|שירות גרוע|תקלות|מאוכזב|בעיות|איטי|מתנתק|גרוע"),
    "competitor": rx(r"הצעה|מתחר|(?:חברה|ספק|סטודיו|מקום|מכון|רשת) אחרת?|(?:עובר(?:ת|ים)?|עברתי|עברנו) ל|מצאתי|נפתח(?:ה)? (?:לי |לנו |אצלי )?(?:ליד|מתחת|קרוב|סטודיו|מכון)|מציעים לי"),
    "not_using": rx(r"לא (?:כל כך |ממש |באמת )?(?:משתמש|מגיע|מנצל|מספיקה?(?= (?:להגיע|לבוא|ללכת|לנצל|להתאמן|להשתמש))|הולך|הולכת|באה|בא )|אין לי זמן|לא יוצא לי|בקושי|עמוס|לא צריכ|לא צריך|יושב שם"),
    "price": rx(r"יקר|מחיר|כסף|תקציב|זול|הוצאות|התייקר|העל(?:יתם|ו) (?:לי )?(?:את )?(?:ה)?מחיר|לשלם|משלמת? (?:יותר מדי|המון|סתם)"),
}
_INSISTS = rx(r"פשוט (?:ת)?בטל|רק (?:ל)?בטל|תבטלו? (?:לי )?(?:את זה |את המנוי |בבקשה )?(?:ו)?(?:זהו|כבר|עכשיו|ודי|וזהו)|בטל[יו]? (?:ו)?(?:זהו|די|כבר|עכשיו)|"
                      r"לא (?:רוצה|מעוניינת?) (?:לשמוע|הצעות|להישאר|כלום)|החלטתי|סופית?|בלי (?:הצעות|שכנועים|משחקים)|תבטלי? (?:ו)?די")
_OUT = rx(r"(?<![א-ת])(?:ת|ל|נ|א)בטלי?ו?(?![א-ת])|(?<![א-ת])ביטול|להתנתק|לעזוב|(?<![א-ת])(?:ת|ל)נתקי?ו?(?![א-ת])|(?<![א-ת])(?:ת|ל)סגו?רי?ו? (?:לי )?(?:את )?(?:זה|המנוי|החשבון|הקו)")
_STAY = rx(r"להשאיר|להישאר|נשאר(?:ת|ים)?|תשאיר|תשאירי|תשאירו|נמשיך|ממשיכה?|תקפיא|להקפיא|בואי? ננסה|ניתן לזה")
_WRITTEN = rx(r"(?:לראות|לקבל|לקרוא|רוצה|תשלחו?|תשלחי|שלחו?|אפשר) (?:לי |לנו )?(?:את )?(?:כל )?(?:ה)?(?:פרטים|תנאים|הצעה|זה)(?: ה?[א-ת]+)?(?: של ההצעה)?(?: בכתב| במייל| בהודעה| בווטסאפ)|(?:לראות|לקבל|לקרוא) (?:קודם )?(?:את )?(?:כל )?ה(?:פרטים|תנאים|הצעה)|(?<![א-ת])בכתב(?![א-ת])")
_SENSED = {"obj:price": "price", "obj:competitor": "competitor", "obj:cheaper": "competitor", "obj:time": "not_using"}      # מה שהמודל הבין, בשפה של השימור
_REASON_NAMES = {"price": "המחיר", "not_using": "לא משתמשים בשירות", "moving": "מעבר דירה או מרחק", "unhappy": "חוסר שביעות רצון",
                 "competitor": "הצעה של מישהו אחר", "pause": "הפסקה זמנית"}


class Retention:
    def _retention(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if s.stage in ("kept", "wrap"):
            return self._chat(text, sig)
        if s.did("send_info") and sig & {"obj:think", "obj:later"}:      # ההצעה נשלחת אליו, והוא רוצה לקרוא בנחת
            if not s.phone and s.tries.get("phone", 0) < 2:
                return self._ask("phone", self.line("no_rush"))
            s.stage = "wrap"
            return Plan(scripted=self.line("read_first"))
        if s.stage == "process" or _INSISTS.search(text) or "firm_no" in sig:
            return self._cancel()
        reasons = [k for k, pattern in _REASONS.items() if pattern.search(text)] or [r for k, r in _SENSED.items() if k in sig]
        if sig & {"cheapest", "discount"} and "price" not in reasons:
            reasons.append("price")
        # כמה סיבות במשפט אחד: קודם זו שיש לנו מה להציע עליה
        reason = next((r for r in reasons if r != s.cancel_reason and self._answers(r)), None) or next(iter(reasons), None)
        short = len(text.split()) <= 12 and "question" not in sig and not sig & {"mood:angry", "mood:sad"}

        if s.stage == "reason":
            if not reason and not s.tries.get("reason"):
                s.tries["reason"] = 1
                if short:
                    return Plan(scripted=self.line("retention_reason"))
                return self._llm(self._stage_note("reason", "retention"), text, sig, ask=self.line("retention_why"))
            s.cancel_reason = reason or "other"
            s.stage = "offer"
            return self._offer(text, sig, short)

        if "what_now" in sig and s.offers_used:              # "אז מה עושים?"
            return Plan(scripted=self.line("retention_activate"))
        out = "cancel" in sig or bool(_OUT.search(text)) and not _STAY.search(text)
        wants_out = out or "no" in sig
        if sig & {"discount", "cheapest"} and s.offers_used and not out and not self._answers("price"):      # "אין משהו יותר זול?"
            s.stage = "decide"
            return Plan(scripted=f"{self.line('retention_no_more')} {self.line('retention_decide')}")
        if s.offers_used and not wants_out and ("obj:send_info" in sig or _WRITTEN.search(text)):
            return self._in_writing()
        if (_STAY.search(text) or "stay" in sig) and not wants_out or "yes" in sig and not wants_out and s.stage == "offer":
            return self._keep()
        if "question" in sig and not wants_out and "cheapest" not in sig:
            return self._terms(text, sig)
        if reason and reason != s.cancel_reason and self._answers(reason) and len(s.offers_used) < 2 and not out:      # "וזה גם יקר לי", אחרי שסיפר על הצעה אחרת
            s.cancel_reason, s.stage = reason, "offer"
            return self._offer(text, sig, short)
        if s.stage == "decide":
            return self._cancel() if wants_out or s.tries.get("decide", 0) > 1 else self._decide()
        if reason and reason != s.cancel_reason and len(s.offers_used) < 2 and not out:
            s.cancel_reason = reason
            return self._offer(text, sig, short)
        if out:
            return self._cancel()
        plan = self._probe() if not s.tries.get("probe") and "no" not in sig else self._decide()
        plan.sense = self._unclear(sig)
        return plan

    def _answers(self, reason: str) -> bool:
        """האם יש לעסק הטבה שעוד לא הוצעה, ומתאימה לסיבה הזאת."""
        return any(reason in o.reasons and o.id not in self.s.offers_used for o in self.b.offers)

    def _terms(self, text: str, sig: set[str]) -> Plan:
        """שאלה על ההצעה היא סימן טוב. את התנאים אומר הקוד, במילים שהעסק אישר, והמודל לא מנסח אותם."""
        s = self.s
        activate = self.line("retention_activate" if s.offers_used else "retention_check")
        if s.offers_used and self._is_so(text, " ".join(f"{o.say} {o.more}" for o in self.b.offers if o.id == s.offers_used[-1])):      # "זה קבוע לשנה, נכון?"
            return Plan(scripted=f"{self.line('right')} {activate}")
        if answer := self._known_answer(text, sig):
            return Plan(scripted=f"{answer} {activate}")
        offer = next((o for o in self.b.offers if s.offers_used and o.id == s.offers_used[-1]), None)
        if offer:
            said = offer.more if offer.more and not s.tries.get("terms") else self.line("offer_terms", offer=offer.say.rstrip("."))
            s.tries["terms"] = 1
            return Plan(scripted=f"{self.fill(said)} {activate}")
        return self._llm(self._stage_note("offer", "retention", facts=s.released[-1:]), text, sig, ask=activate)

    def _in_writing(self) -> Plan:
        """רוצה לראות את ההצעה כתובה לפני שהוא מחליט. זו בקשה של מי ששוקל להישאר, ולא לוחצים עליו לענות עכשיו."""
        s = self.s
        offer = next((o for o in self.b.offers if o.id == s.offers_used[-1]), None)
        if not s.did("send_info"):
            self.act("send_info", topic="הצעת שימור")
            self.store.open_ticket(self.b.id, "send_info", "לשלוח ללקוח את הצעת השימור בכתב", f"{offer.say} {offer.more}".strip() if offer else "", self.call_id, self.now(), s.name, s.phone)
        s.outcome = s.outcome or "info_sent"
        said = self.line("retention_written")
        if s.phone:
            s.stage = "wrap"
            return Plan(scripted=f"{said} {self.line('anything_else')}")
        return self._ask("phone", said)

    def _probe(self) -> Plan:
        """הלקוח מהסס. היסוס הוא לא ביטול: שואלים שאלה אחת על מה שמאחוריו, ולא מזכירים ביטול ראשונים."""
        self.s.tries["probe"] = 1
        return Plan(scripted=self.line(f"probe_{self.s.cancel_reason or 'other'}"), beat=0.4)

    def _offer(self, text: str, sig: set[str], short: bool) -> Plan:
        """הבנה, הצעה אחת, ושאלה. ההצעה נאמרת בדיוק כמו שהעסק אישר אותה."""
        s = self.s
        left = [o for o in self.b.offers if o.id not in s.offers_used]
        offer: Offer | None = next((o for o in left if s.cancel_reason in o.reasons), None) or next((o for o in left if not o.reasons), None)
        if not offer:
            return self._decide() if self.b.arguments.get(s.cancel_reason or "") else self._cancel()
        s.offers_used.append(offer.id)
        s.released.append(offer.say)
        said, check = self.fill(offer.say), self.line("retention_check")
        if told := self._moment(sig):                        # "אמא שלי חולה": התגובה לזה באה במקום המשפט הרגיל
            return Plan(lead=self.line(f"lead_{told}"), scripted=f"{said} {check}")
        if short:
            return Plan(scripted=f"{self.line(f'retention_{s.cancel_reason}')} {said} {check}")
        return self._llm(self._stage_note("empathy", "support"), text, sig - {"question", "price_question"}, suffix=f"{said} {check}")

    def _decide(self) -> Plan:
        """הלקוח מתלבט. סיבה אמיתית אחת להישאר, ואז ההחלטה שלו."""
        s = self.s
        s.stage = "decide"
        s.tries["decide"] = s.tries.get("decide", 0) + 1
        arg = self.b.arguments.get(s.cancel_reason or "") if s.tries["decide"] == 1 else ""
        if not arg:
            return Plan(scripted=self.line("retention_decide"))
        return Plan(scripted=f"{self.fill(arg)} {self.line('retention_decide')}")

    def _keep(self) -> Plan:
        s = self.s
        s.stage, s.outcome = "kept", "retained"
        offer = next((o for o in self.b.offers if s.offers_used and o.id == s.offers_used[-1]), None)
        self.act("ticket", topic="הטבת שימור")
        self.store.open_ticket(self.b.id, "retention", "להפעיל הטבת שימור", offer.say if offer else "", self.call_id, self.now(), s.name, s.phone)
        kept = self.line("retention_kept")
        if not s.name or not s.phone:
            return Plan(scripted=f"{kept} {self._ask('name' if not s.name else 'phone').scripted}")
        s.stage = "wrap"
        return Plan(scripted=f"{kept} {self.line('anything_else')}")

    def _cancel(self) -> Plan:
        s = self.s
        if not s.did("cancel"):
            self.act("cancel", reason=s.cancel_reason)
            self.store.open_ticket(self.b.id, "cancel", "בקשת ביטול", f"הסיבה: {why}" if (why := _REASON_NAMES.get(s.cancel_reason or "")) else "", self.call_id, self.now(), s.name, s.phone)
            s.outcome = "cancelled"
        s.mode, s.stage = "retention", "process"
        done = f"{self.line('cancel_done')} {self.fill(self.b.cancel_policy) or self.line('cancel_policy')}"
        if not s.name or not s.phone:
            return Plan(scripted=f"{done} {self._ask('name' if not s.name else 'phone').scripted}")
        s.stage = "wrap"
        return Plan(scripted=f"{done} {self.line('cancel_thanks')} {self.line('anything_else')}")
