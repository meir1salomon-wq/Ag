"""מה שהלקוח מרגיש: כועס, ממהר, רוצה שיקשיבו לו, או מתרגש לפני הפעם הראשונה.

קודם כול מכירים בזה, ורק אז ממשיכים. "סליחה שתפסתי אותך באמצע" למי שאמר שהוא לחוץ לפני השיעור הראשון נשמע כמו מכונה.
"""

from __future__ import annotations

from ...hebrew.patterns import rx
from .. import signals
from ..knowledge import tokens
from ..plan import Plan

_SHORT = r"(?:מהר|קצר|בקצרה|בזריזות|זריז|בקטנה|תכלס)"
_HURRY = rx(r"(?<!לא )(?:ממהרת?|ממהרים|ממהרות)(?![א-ת])|(?<!לא )(?:לחוצה?|בלחץ|לחץ) (?:של |ב)?(?:זמן|זמנים|עכשיו|כרגע)|אין לי (?:עכשיו |כרגע |כל כך )*(?:הרבה|המון|יותר מדי) זמן|"
            r"יש לי (?:רק |בדיוק |בקושי |אולי |איזה )*(?:חצי דקה|דקה|שתי דקות|שלוש דקות|חמש דקות|כמה דקות|רגע|שנייה)(?: אחת)?(?=\s*(?:[.,!?]|$))|"
            rf"(?:אפשר|תעש[הי]|תעשו|תגיד[יו]?(?: לי)?|בבקשה|רק|נעשה|בוא[יו]?)(?: את זה| אבל| רק| לי| נעשה)* {_SHORT}(?![א-ת])|^{_SHORT}(?: בבקשה| רק)*\s*[.!]*$")

_STRESSED = rx(r"בלחץ|לחוצה?|מבוהלת?")
_BREATHE = rx(r"(?:צריכה?|תנ[יו] לי|תן לי|רוצה|רק|פשוט) (?:רק |קצת |עוד |פשוט |איזה )*(?:רגע|שנייה|דקה)(?: אחת| אחד| רק)* (?:לנשום|להירגע|להתאפס|לאסוף את עצמי|להתאושש)(?![א-ת])|"
              r"(?:צריכה?|רוצה) (?:רק |קצת |פשוט )*(?:לנשום|להירגע)(?: רגע| שנייה| קצת)?(?![א-ת])")


class Heart:
    def _hurry(self, text: str, sig: set[str]) -> Plan | None:
        """הוא התקשר, והוא ממהר. לא מתנצלים ש"תפסנו אותו באמצע", אלא מקצרים עד סוף השיחה."""
        s = self.s
        if self.direction == "outbound" or not _HURRY.search(text):
            return None
        s.hurry = True
        if s.leaving or len(tokens(_HURRY.sub(" ", text))) > 3 or {x for x in sig if x not in ("question", "obj:time", "obj:later", "greeting_only") and not x.startswith(("mood:", "life:"))}:
            return None                                      # אמר גם מה הוא צריך, ועל זה עונים
        if s.waiting == "slot" and s.slots:
            return Plan(scripted=f"{self.line('hurry_ok')} {self._options('slot_which')}")
        if s.waiting in ("name", "phone"):
            return Plan(scripted=f"{self.line('hurry_ok')} {self._question(s.waiting)}")
        if s.waiting or s.booked or s.mode in ("support", "retention"):
            return None
        if s.mode == "sales" and (step := self._next_question(text)):
            return Plan(scripted=self.line("hurry_ok"), ask=step)
        return Plan(scripted=self.line("hurry"))

    def _nervous(self, text: str, sig: set[str]) -> Plan | None:
        """"זה השיעור הראשון שלי, אני קצת לחוצה": מרגיעים במה שהעסק עצמו כתב, וממשיכים מאותו מקום."""
        s = self.s
        if "nervous" not in sig or s.tries.get("nervous") or s.leaving or s.mode in ("support", "retention") or sig & {"cancel", "problem", "billing", "danger"}:
            return None
        s.tries["nervous"] = s.turn
        calm = next((x for x in self._needs(text) if x not in s.used_needs), "")
        s.used_needs += [calm] if calm else []
        calm = self.fill(calm or self.b.arguments.get("not_for_me", ""))
        said = f"{self.line('nervous_first' if signals.FIRST_TIME.search(text) else 'stress_heard' if _STRESSED.search(text) else 'fear_heard')} {'' if self._told(calm) else calm}".strip()
        if s.waiting == "slot" and s.slots:
            return Plan(scripted=f"{said} {self._options('slot_which')}")
        if s.waiting in ("name", "phone"):
            return Plan(scripted=f"{said} {self._question(s.waiting)}")
        if s.waiting:
            return None
        if s.booked:
            return Plan(scripted=said, open=True)
        if "sales" in self.b.modes:
            s.mode, s.stage = s.mode or "sales", "discover" if s.stage in ("open", "answer") else s.stage
            q = self._next_question(text)
            return Plan(scripted=said, ask=q, open=not q)
        return Plan(scripted=said, open=True)

    def _feelings(self, text: str, sig: set[str]) -> Plan | None:
        """לקוח שמגיע כועס בלי לומר על מה. קודם מכירים בזה, ורק אז שואלים."""
        s = self.s
        if _BREATHE.search(text) and "question" not in sig:
            return Plan(scripted=self.line("take_time"), wait=45.0, open=True)
        if "listen" in sig and s.tries.get("listen", 0) < 2 and not {x for x in sig if x not in ("listen", "question", "no", "existing", "greeting_only", "membership", "praise") and not x.startswith(("mood:", "life:"))}:
            s.tries["listen"] = s.tries.get("listen", 0) + 1
            return Plan(scripted=self.line("listening"), open=True)
        if "mood:angry" not in sig or s.tries.get("calm") or sig & {"cancel", "billing"} or s.problem or self._find_problem(text):
            return None
        if s.offers_used and not s.leaving or s.client and s.did("ticket"):      # כבר סיפר מה קרה. "מה קרה, מההתחלה?" רק ירתיח אותו
            return None
        s.tries["calm"] = 1
        if not s.mode or s.mode == "service":
            s.mode = "support" if self.b.problems and "support" in self.b.modes else "service"
            s.stage = "identify" if s.mode == "support" else "answer"
        return Plan(scripted=self.line("calm_wait" if self._moment(sig) == "wait" else "calm"))
