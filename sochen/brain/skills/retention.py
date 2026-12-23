"""שימור לקוח: להבין את הסיבה, להציע פתרון אחד שמתאים לה, ולכבד את ההחלטה.

בקשת ביטול נרשמת תמיד. לקוח שביקש לעזוב ולא נותנים לו הוא גם בעיה חוקית וגם פרסום רע.
"""

from __future__ import annotations

from ...hebrew.patterns import rx
from .. import sense
from ..business import Offer
from ..plan import Plan

_REASONS = {
    "price": rx(r"יקר|מחיר|כסף|תקציב|זול|התייקר|העל(?:יתם|ו) (?:לי )?(?:את )?(?:ה)?מחיר|לשלם"),
    "not_using": rx(r"לא (?:כל כך )?(?:משתמש|מגיע|מנצל|מספיק|הולך|הולכת|באה|בא )|אין לי זמן|לא יוצא לי|עמוס|לא צריכ|לא צריך"),
    "moving": rx(r"עובר(?:ת|ים)? (?:דירה|לגור|עיר)|עברתי|מעבר דירה|רחוק"),
    "unhappy": rx(r"לא (?:מרוצה|מרוצים|עובד|טוב|אהבתי|נהנית|נהנה)|שירות גרוע|תקלות|מאוכזב|נמאס|בעיות|איטי|מתנתק|גרוע"),
    "competitor": rx(r"הצעה|מתחר|חברה אחרת|ספק אחר|במקום אחר|עובר(?:ת|ים)? ל|מצאתי"),
    "pause": rx(r"פציעה|נפצעתי|ניתוח|הריון|בהיריון|לידה|מילואים|נוסע|טס|חו\"ל|חופש|תקופה|בינתיים|חולה|מחלה"),
}
_INSISTS = rx(r"פשוט (?:ת)?בטל|רק (?:ל)?בטל|תבטלו? (?:לי )?(?:את זה |את המנוי |בבקשה )?(?:ו)?(?:זהו|כבר|עכשיו|ודי|וזהו)|בטל[יו]? (?:ו)?(?:זהו|די|כבר|עכשיו)|"
                      r"לא (?:רוצה|מעוניינת?) (?:לשמוע|הצעות|להישאר|כלום)|החלטתי|סופית?|בלי (?:הצעות|שכנועים|משחקים)|תבטלי? (?:ו)?די")
_OUT = rx(r"(?<![א-ת])(?:ת|ל|נ|א)בטלי?ו?(?![א-ת])|(?<![א-ת])ביטול|להתנתק|לעזוב")
_STAY = rx(r"להשאיר|להישאר|נשאר(?:ת|ים)?|תשאיר|תשאירי|תשאירו|נמשיך|ממשיכה?|תקפיא|להקפיא|בואי? ננסה|ניתן לזה")
_SENSED = {"obj:price": "price", "obj:competitor": "competitor", "obj:time": "not_using"}      # מה שהמודל הבין, בשפה של השימור
_REASON_NAMES = {"price": "המחיר", "not_using": "לא משתמשים בשירות", "moving": "מעבר דירה או מרחק", "unhappy": "חוסר שביעות רצון",
                 "competitor": "הצעה של מישהו אחר", "pause": "הפסקה זמנית"}


class Retention:
    def _retention(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if s.stage in ("kept", "wrap"):
            return self._chat(text, sig)
        if s.stage == "process" or _INSISTS.search(text) or "firm_no" in sig:
            return self._cancel()
        reason = next((k for k, pattern in _REASONS.items() if pattern.search(text)), None) or next((r for k, r in _SENSED.items() if k in sig), None)
        short = len(text.split()) <= 12 and "question" not in sig and not sig & {"mood:angry", "mood:sad"}

        if s.stage == "reason":
            if not reason and not s.tries.get("reason"):
                s.tries["reason"] = 1
                if short:
                    return Plan(scripted=self.line("retention_reason"))
                p = self._llm(self._stage_note("reason", "retention"), text, sig)
                p.ask = "אפשר לשאול מה קרה?"
                return p
            s.cancel_reason = reason or "other"
            s.stage = "offer"
            return self._offer(text, sig, short)

        out = "cancel" in sig or bool(_OUT.search(text)) and not _STAY.search(text)
        wants_out = out or "no" in sig
        if (_STAY.search(text) or "stay" in sig) and not wants_out or "yes" in sig and not wants_out and s.stage == "offer":
            return self._keep()
        if "question" in sig and not wants_out:
            if answer := self._known_answer(text, sig):
                return Plan(scripted=f"{answer} {self.line('retention_check')}")
            p = self._llm(self._stage_note("offer", "retention", facts=s.released[-1:]), text, sig)
            p.ask = self.line("retention_check")
            return p
        if s.stage == "decide":
            return self._cancel() if wants_out or s.tries.get("decide", 0) > 1 else self._decide(text, sig)
        if reason and reason != s.cancel_reason and len(s.offers_used) < 2 and not out:
            s.cancel_reason = reason
            return self._offer(text, sig, short)
        if out:
            return self._cancel()
        plan = self._decide(text, sig)
        plan.sense = not sense.clear(sig)
        return plan

    def _offer(self, text: str, sig: set[str], short: bool) -> Plan:
        """הבנה, הצעה אחת, ושאלה. ההצעה נאמרת בדיוק כמו שהעסק אישר אותה."""
        s = self.s
        left = [o for o in self.b.offers if o.id not in s.offers_used]
        offer: Offer | None = next((o for o in left if s.cancel_reason in o.reasons), None) or next((o for o in left if not o.reasons), None)
        if not offer:
            return self._decide(text, sig) if self.b.arguments.get(s.cancel_reason or "") else self._cancel()
        s.offers_used.append(offer.id)
        s.released.append(offer.say)
        tail = f"{self.fill(offer.say)} {self.line('retention_check')}"
        if short:
            return Plan(scripted=f"{self.line(f'retention_{s.cancel_reason}')} {tail}")
        p = self._llm(self._stage_note("empathy", "support"), text, sig - {"question", "price_question"})
        p.suffix = tail
        return p

    def _decide(self, text: str, sig: set[str]) -> Plan:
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
