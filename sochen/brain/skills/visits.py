"""מי שכבר קבע אצלנו: להזיז, לבטל, או רק להיזכר מתי זה. הכול בקוד, מול היומן האמיתי.

המועד הישן נשאר שמור עד שנקבע חדש. מי שהשיחה שלו נקטעה באמצע לא מאבד את התור.
"""

from __future__ import annotations

import re
from datetime import timedelta

from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from .. import signals
from ..calendar import Slot, confirm_phrase, phrase
from ..plan import Plan

_TO_IT = rx(r"(?<![א-ת])ל(?:שיעור|תור|פגישה|אימון|טיפול|ביקור|תספורת|בדיקה|ייעוץ)|(?:הזמנתי|הזמנו|קבעתי|קבענו|שמרתם|יש לי|יש לנו) (?:אצלכם )?(?:שולחן|מקום|הזמנה|שיעור|תור|פגישה|אימון|טיפול)")
_JUST_CANCEL = rx(r"(?:לבטל|ביטול|לבטל משהו|לבטל את זה|לבטל לי)[\s.!]*(?:בבקשה)?[\s.!]*$")
_THE_VISIT = rx(r"^(?:(?:לא|אה|אז|כן|פשוט|רק|בעצם|אוקיי|טוב)[\s,.]+)*(?:לבטל )?(?:רק )?(?:את |של )?ה?(?:תור|שיעור|פגישה|אימון|מועד|ביקור|טיפול|טכנאי|ייעוץ|בדיקה|תספורת|שולחן|הזמנה|מקום)"
                r"(?: (?:ה?ניסיון|ה?קרוב|שלי|שלנו|שקבעתי|שקבענו|ששמרתי|אצלכם|היום|מחר|מחרתיים|הערב|בבקשה|בערב|בבוקר|של [א-ת]+|[לב]?(?:יום )?(?:ראשון|שני|שלישי|רביעי|חמישי|שישי)))*[\s.!]*$|(?:מועד |תור |שיעור )?(?:שקבעתי|שקבענו|קבעתי)(?![א-ת])")
_NO_MORE = rx(r"(?<![א-ת])(?:לבטל|ביטול|תבטל[ויי]?|מבטלת?|בטל[ויי]?)(?![א-ת])")


class Visits:
    def _visit(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח מדבר על מועד שכבר קבע."""
        s = self.s
        if s.moving and ("visit_cancel" in sig or _NO_MORE.search(text)):      # באמצע חיפוש מועד אחר: "בעצם תבטלי"
            self.settle()
            return self._drop()
        if s.waiting in ("who", "slot", "drop", "late", "visit_ok"):
            return None
        want = next((k for k in ("cancel", "move", "when") if f"visit_{k}" in sig), "")
        if "visit_have" in sig:
            s.tries["has_visit"] = 1
        mine = "existing" in sig or s.tries.get("has_visit") or self._known_visit() or "visit_late" in sig and _TO_IT.search(text) and "question" not in sig
        if not want and sig & {"visit_miss", "visit_late", "cancel"} and "membership" not in sig and mine:
            if "visit_late" in sig:
                return self._running_late(text)
            # "אני לא אוכל להגיע מחר", ו"אני רוצה לבטל" של מי שיש לו מועד ביומן
            want = "move" if "visit_miss" in sig else "cancel" if s.mode != "retention" and self._known_visit() else ""
        if not want and (plan := self._cancel_which(text, sig)):
            if isinstance(plan, Plan):
                return plan
            want = "cancel"
        if not want and "visit_have" in sig and "question" not in sig and not s.waiting and s.mode in ("", "service"):      # "יש לי שיעור מחר בשש", ועוד לא אמר מה הוא צריך
            s.mode, s.client = "service", True
            return Plan(scripted=self.line("visit_what"))
        if not want:
            return None
        s.visit, s.visit_said = want, text
        return self._visit_go(text)

    def _cancel_which(self, text: str, sig: set[str]) -> Plan | bool:
        """"אני רוצה לבטל", בלי לומר מה. במסעדה זה השולחן, ובסטודיו זה יכול להיות השיעור או המנוי. לא מתחילים לשמר מי שרק רצה להזיז ערב."""
        s = self.s
        if s.tries.get("cancel_which") == s.turn - 1 and "question" not in sig and not _THE_VISIT.search(text) and not sig & {"visit_cancel", "visit_move", "visit_miss", "want_human"}:
            s.client, s.tries["cancel_which"] = True, 0          # "את המנוי", או מיד הסיבה: "פשוט לא מגיעה"
            return self._decide_move(text, sig | {"cancel"})
        if s.tries.get("cancel_which") == s.turn - 1 and "question" in sig and not signals.is_echo_question(text) and not self._known_answer(text, sig):
            s.tries["cancel_which"] = s.turn                     # "מה זה משנה?"
            return Plan(scripted=self.line("cancel_which_why"))
        if s.tries.get("no_plans") == s.turn - 1 and "question" not in sig:      # "אולי הכוונה לשולחן ששמרנו לך?"
            if "yes" in sig or _THE_VISIT.search(text):
                return True
            if "no" in sig and len(text.split()) <= 4:
                return Plan(scripted=self.line("how_help"))
        if self.b.goal == "book" and {"cancel", "membership"} <= sig and not self._plans() and not s.did("cancel") and not s.tries.get("no_plans"):
            s.tries["no_plans"], s.mode, s.client = s.turn, "service", True
            return Plan(scripted=self.line("no_plans", what=self.calendar().what))
        if self.b.goal != "book" or "membership" in sig or s.did("cancel"):
            return False
        if len(text.split()) <= 10 and _THE_VISIT.search(text) and (s.tries.get("cancel_which") == s.turn - 1 or s.mode == "retention" and s.tries.get("cancel_why") == s.turn - 1):
            return True
        if "cancel" not in sig or s.mode == "retention":
            return False
        if self.b.goal == "book" and not self._plans():
            return True
        if self.b.goal == "book" and _JUST_CANCEL.search(text) and not s.tries.get("cancel_which") and not s.client and not s.phone:
            s.tries["cancel_which"], s.mode, s.client = s.turn, "service", True
            return Plan(scripted=self.line("cancel_which"))
        return False

    def _plans(self) -> bool:
        """האם אצל העסק הזה יש בכלל מנויים."""
        return bool(self.b.offers or self.b.cancel_policy or any(p.monthly for p in self.b.products))

    def _running_late(self, text: str) -> Plan:
        s = self.s
        self.act("ticket", topic="מאחר")
        self.store.open_ticket(self.b.id, "question", "לקוח הודיע שהוא מאחר", text, self.call_id, self.now(), s.name, s.phone)
        s.outcome = s.outcome or "ticket"
        rule = self.fill(self.know.answer("מה קורה אם אני מאחר"))
        if not s.name and not s.booked and (self.b.calendar.get("people") or not rule):      # שולחן שמור על שם מישהו, ובלי השם אין את מי לעדכן
            s.mode, s.client, s.tries["old_order"], s.tries["on_the_way"] = "service", True, 1, 1
            return self._ask("name", rule)
        return Plan(scripted=f"{rule} {self.line('running_late_told' if rule else 'running_late')}".strip(), end=True)

    def _known_visit(self) -> bool:
        return bool(self.s.booked or self.s.phone and self.store.next_booking(self.b.id, self.s.phone, self.now()))

    def _visit_go(self, text: str = "") -> Plan:
        """מוצאים את המועד. מספר שנמסר בעל פה, ולא זה שממנו מתקשרים, מאמתים מול השם."""
        s = self.s
        if not s.booked:
            if not s.phone:
                s.waiting = "phone"
                s.tries["phone"] = 1
                return Plan(scripted=self.line("visit_phone"))
            found = self.store.next_booking(self.b.id, s.phone, self.now())
            if not found:
                return self._visit_lost(sure=self.b.goal != "book")       # העסק לא מנהל כאן יומן, אז אין מה לחפש
            if s.phone != self.caller and found["name"] and not s.tries.get("visit_name"):
                s.waiting, s.tries["visit_name"] = "visit_name", 1
                return Plan(scripted=self.line("visit_name"))
            if s.waiting == "visit_name" and not self._same_name(found["name"], text):
                return self._visit_lost(sure=True)
            s.booking_id, s.name, s.people = found["id"], s.name or found["name"], found["people"] or 1
            s.service = next((p.id for p in self.b.products if p.minutes and p.name == found["what"]), "")
            s.booked = Slot.at(found["slot"], self.calendar().minutes)
        s.waiting, s.phone_confirmed = None, True
        return getattr(self, f"_visit_{s.visit}")(text if find_when(text, self.now()) else s.visit_said or text)

    @staticmethod
    def _same_name(saved: str, said: str) -> bool:
        return bool(set(re.findall(r"[א-ת]{2,}", saved)) & set(re.findall(r"[א-ת]{2,}", said)))

    def _visit_lost(self, sure: bool = False) -> Plan:
        """לא מצאנו. פעם אחת מנסים מספר אחר, ואז בן אדם מטפל בזה."""
        s = self.s
        if not sure and not s.tries.get("visit_other"):
            s.visit_phone, s.tries["visit_other"], s.phone, s.waiting, s.tries["phone"] = s.phone or "", 1, None, "phone", 1
            return Plan(scripted=self.line("visit_other_phone"))
        what = {"move": "לשנות מועד", "cancel": "לבטל מועד", "when": "לברר מתי המועד"}[s.visit]
        self.act("ticket", topic=what)
        self.store.open_ticket(self.b.id, "callback", f"לקוח ביקש {what}", " ".join(self.said[-3:])[:300], self.call_id, self.now(), s.name, s.phone)
        s.outcome, s.visit, s.waiting, s.stage = "callback", "", None, "wrap"
        s.phone = s.phone or s.visit_phone or self.caller
        if not s.phone:
            return self._ask("phone", self.line("visit_lost"))
        return Plan(scripted=f"{self.line('visit_lost')} {self.line('anything_else')}")

    # ---- מה עושים עם המועד

    def _first_mention(self) -> bool:
        """את המועד אומרים פעם אחת. מי שקבע לפני רגע, או כבר שמע מתי זה, לא צריך לשמוע שוב "מצאתי"."""
        new = not self.s.tries.get("visit_told") and not self.s.did("book")
        self.s.tries["visit_told"] = 1
        return new

    def _visit_when(self, text: str) -> Plan:
        s = self.s
        s.tries["visit_told"] = 1
        s.waiting, s.outcome = "visit_ok", s.outcome or "booked"
        return Plan(scripted=self.line("visit_when", what=self._what(), slot=confirm_phrase(s.booked, self.now())))

    def _visit_move(self, text: str) -> Plan:
        """כשכבר נאמר מתי נוח, מציעים מיד. אחרת אומרים מה מצאנו ושואלים."""
        s = self.s
        old, when, new = s.booked, find_when(text, self.now()), self._first_mention()
        if when and when.day == old.start.date() and when.hour in (None, old.start.hour):
            when = None                                          # "לא אוכל להגיע מחר בשמונה": זה המועד הישן, ולא החדש
        plan = self._rebook(when) if when else None
        if not plan:
            s.moving, s.booked, s.waiting, s.pref, s.slots = old, None, "slot", None, []
            s.declined_slots |= {old.key}
            plan = Plan(scripted=self.line("visit_to_when"))
        if new:
            plan.lead = f"{self.line('visit_found', what=self._what(), slot=phrase(old, self.now()))} {plan.lead}".strip()
        return plan

    def _visit_cancel(self, text: str) -> Plan:
        s = self.s
        s.waiting = "drop"
        if not self._first_mention():
            return Plan(scripted=self.line("visit_drop_short"))
        return Plan(scripted=self.line("visit_drop", what=self._what(), slot=phrase(s.booked, self.now())))

    def _collect_visit_name(self, text: str, sig: set[str]) -> Plan:
        return self._visit_go(text)

    def _collect_visit_ok(self, text: str, sig: set[str]) -> Plan | None:
        """"זה מחר בשמונה, מסתדר לך?"."""
        s = self.s
        s.waiting = None
        if "no" in sig or "visit_move" in sig:
            return self._visit_move(text)
        if "yes" in sig or not sig - {"mood:happy"}:
            s.stage = "wrap"
            return Plan(scripted=self.line("anything_else"))
        return None

    def _collect_drop(self, text: str, sig: set[str]) -> Plan | None:
        """"להעביר ליום אחר במקום לבטל?" """
        s = self.s
        when = find_when(text, self.now())
        if "membership" in sig:                                  # "לא, את המנוי"
            s.waiting, s.booked, s.booking_id, s.visit = None, None, None, ""
            return self._decide_move(text, sig | {"cancel"})
        if _NO_MORE.search(text) or "no" in sig and not when:
            return self._drop()
        if "yes" in sig or when or "visit_move" in sig:
            s.visit = "move"
            return self._visit_move(text)
        if "question" in sig:
            return None
        return Plan(scripted=self.line("visit_drop_again"))

    def _collect_late(self, text: str, sig: set[str]) -> Plan | None:
        """"לבטל בכל זאת?" """
        s = self.s
        if "yes" in sig or _NO_MORE.search(text) and "no" not in sig:
            return self._drop()
        if "question" in sig:
            return None
        s.waiting, s.visit, s.stage = None, "", "wrap"
        return Plan(scripted=f"{self.line('visit_kept')} {self.line('anything_else')}")

    def _drop(self) -> Plan:
        """מבטלים. כשזה כבר מאוחר מדי לביטול בלי חיוב, אומרים את זה לפני, ולא מפתיעים בחשבון."""
        s = self.s
        if unsure := self._guess():
            return unsure
        hours = float(self.b.calendar.get("cancel_hours") or 0)
        if hours and s.booked.start - self.now() < timedelta(hours=hours):
            if not s.tries.get("late"):
                s.tries["late"], s.waiting = 1, "late"
                return Plan(scripted=self.line("visit_late", hours=f"{hours:g}"))
            self.store.open_ticket(self.b.id, "callback", "ביטול ברגע האחרון. להחליט אם לחייב", confirm_phrase(s.booked, self.now()), self.call_id, self.now(), s.name, s.phone)
        self.store.update_booking(s.booking_id, status="cancelled")
        self.act("visit_cancelled", slot=s.booked.key)
        s.booked = s.booking_id = s.waiting = None
        s.visit, s.outcome, s.stage, s.tries["more"] = "", "visit_cancelled", "wrap", 1
        return Plan(scripted=f"{self.line('visit_dropped')} {self.line('anything_else')}")
