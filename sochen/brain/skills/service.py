"""לקוח קיים שלא בא לבטל, ואין לו תקלה: אף אחד לא הגיע אליו, הוא משלם יותר מדי, עובר דירה, רוצה לשדרג, או מתלונן."""

from __future__ import annotations

from ...hebrew.patterns import rx
from ..business import Product
from ..plan import Plan

_COMPLAIN = rx(r"להתלונן|תלונה|מתלוננת?")
_ELSEWHERE = rx(r"(?<![א-ת])ה?קודמ?(?:ת|ים)?(?![א-ת])|אצל(?!כם)|(?:מקום|סטודיו|ספק|חברה|מכון) אחרת?")
_MOVING = rx(r"(?<![א-ת])(?:עובר(?:ת|ים)?|עברתי|עברנו|לעבור) (?:עכשיו |בקרוב |החודש |השבוע |בחודש הבא )*(?:דירה|בית|כתובת|לגור)|מעבר דירה|כתובת חדשה|(?:החלפתי|החלפנו|לשנות|לעדכן) (?:את ה)?כתובת")
_WHAT_TO_DO = rx(r"מה (?:עושים|קורה|אני עושה|צריך לעשות|עליי לעשות)|איך (?:מעבירים|אני מעבירה?|עושים|זה עובד)|(?:אפשר|צריכה?|רוצה|רציתי) (?:להעביר|לעדכן|לשנות|להזיז)")
_LOOKING = rx(r"מחפשת?|מחפשים|מתעניינ|להצטרף|להזמין|מה יש לכם|מה אתם מציעים")
_TOP = rx(r"הכי (?:גדול|מהיר|טוב|יקר|חזק)|(?<![א-ת])ה(?:גדול|מהיר|יקר|שני|אחרון)(?:ה|ת)?(?![א-ת])")
_LOW = rx(r"הכי (?:זול|קטן|פשוט)|(?<![א-ת])ה(?:קטן|זול|ראשון)(?:ה|ת)?(?![א-ת])")

_GIFT = rx(r"(?:לקנות|להזמין|לתת|להביא|מחפשת?|רוצה|רציתי|צריכה?|יש לכם|אפשר|זו|זאת|זה) (?:[א-ת]+ ){0,3}?(?:במתנה|מתנה|שובר(?:י מתנה)?|גיפט)(?! (?:אם|כש|לחצי|ל?חודש))")
_AGE = rx(r"(?<![א-ת])(?:בת|בן|בני) ה?[א-ת0-9]+(?: ו[א-ת]+)?")
_MINE = rx(r"(?<![א-ת])(?:שלי|שלנו|לי|אותי|קיבלתי)(?![א-ת])")


class Service:
    def _client_call(self, text: str, sig: set[str]) -> Plan | None:
        if sig & {"cancel", "bye", "want_human", "visit_cancel", "visit_move"}:
            return None
        return self._complain(text, sig) or self._nobody_came(text, sig) or self._better(text, sig) or self._choose(text, sig) or self._errand(text, sig)

    # ---- משהו אצלנו לא היה בסדר

    def _complain(self, text: str, sig: set[str]) -> Plan | None:
        """תלונה על מה שקורה אצלנו. קודם מקשיבים, אחר כך מתנצלים ורושמים. לא מסבירים ולא מתווכחים."""
        s = self.s
        told = s.tries.get("complaint") == s.turn - 1        # אמר שהוא רוצה להתלונן, ועכשיו הוא מספר
        if not (told or "complaint" in sig) or s.waiting or s.mode in ("retention", "support") or s.did("ticket") or "obj:competitor" in sig \
                or s.mode == "sales" and not _COMPLAIN.search(text) or _ELSEWHERE.search(text) or "billing" in sig or "question" in sig and not told:
            return None
        s.mode, s.client = "service", True
        if not told and len(text.split()) <= 6 and _COMPLAIN.search(text):
            s.tries["complaint"] = s.turn
            return Plan(scripted=self.line("complaint_open"))
        s.topic = ". ".join(self.said[-2:] if told else [text])[:200]
        return self._escalate(None, "complaint")

    def _nobody_came(self, text: str, sig: set[str]) -> Plan | None:
        """"הטכנאי לא הגיע", "אף אחד לא חזר אליי". לא חוקרים אותו: מתנצלים ומטפלים."""
        s = self.s
        if not sig & {"no_show", "no_call"} or s.did("ticket") or s.mode in ("support", "retention") or "obj:competitor" in sig or _ELSEWHERE.search(text) \
                or s.mode == "sales" and (s.pitched or s.learned):
            return None
        if "no_show" not in sig:                             # חיכה לשיחה, ועכשיו יש מי שמדבר איתו
            if s.tries.get("no_call"):
                return None
            s.tries["no_call"] = 1
            return Plan(scripted=self.line("no_call"), ask=self._resume())
        s.mode, s.client, s.waiting, s.topic = "service", True, None, text[:200]
        return self._escalate(None, "no_show")

    # ---- יש לעסק מה לתת לו, ולא צריך לאיים בעזיבה כדי לקבל את זה

    def _better(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if "retention" not in self.b.modes or s.waiting or s.mode not in ("", "service") or s.offers_used or s.did("ticket") or _LOOKING.search(text):
            return None
        client = s.client or "existing" in sig
        if _MOVING.search(text) and (client or _WHAT_TO_DO.search(text)):
            reason = "moving"
        elif client and sig & {"loyal", "obj:price", "discount", "cheapest", "obj:cheaper"} or "loyal" in sig and "existing" in sig:
            reason = "price"
        else:
            return None
        s.client, s.topic = True, s.topic or text[:200]
        if not self._answers(reason):
            s.mode = "service"
            return self._escalate(None, "request")
        s.mode, s.stage, s.cancel_reason = "retention", "offer", reason
        return self._offer(text, sig, True)

    def _staying(self, text: str, sig: set[str]) -> Plan:
        """קיבל הצעה בלי שדיבר על עזיבה. לא שואלים אותו "להישאר, או לבטל?", כי הוא לא ביקש לבטל."""
        s = self.s
        asks = "question" in sig
        if s.tries.get("thinking") == s.turn - 1 and (sig & {"yes", "mood:happy"} or self._send_it(text)):
            return self._in_writing()
        if s.cancel_reason == "moving" and not asks and not sig & {"no", "obj:think", "obj:consult", "obj:not_interested", "obj:no_need", "obj:price"}:
            plan = self._keep()                              # "לרמת גן", "בחודש הבא": כבר מוסר פרטים
            self.store.add_to_ticket(self.call_id, "retention", f'הלקוח אמר: "{text}"')
            return plan
        if not asks and (self._takes_it(text) or sig & {"yes", "buy", "mood:happy"} and "no" not in sig):
            return self._keep()
        if "what_now" in sig:
            return Plan(scripted=self.line("retention_activate"))
        if self._wants_more(text) or sig & {"discount", "cheapest", "obj:price"}:
            return self._more_than_that(text)
        if sig & {"obj:think", "obj:later", "obj:consult"}:
            if s.tries.get("thinking"):
                return self._leave_open()
            s.tries["thinking"], s.outcome = s.turn, s.outcome or "undecided"
            return Plan(scripted=self.line("retention_think"))
        if asks:
            return self._terms(text, sig)
        if sig & {"no", "obj:not_interested", "obj:no_need"}:
            s.stage, s.outcome = "wrap", s.outcome or "info"
            return Plan(scripted=self.line("offer_declined"), open=True)
        return self._llm(self._stage_note("offer", "retention", facts=s.released[-1:]), text, sig, ask=self.line("retention_activate"))

    # ---- לבחור מוצר ולסגור: שדרוג, המשך אחרי ניסיון, או מתנה

    def _choose(self, text: str, sig: set[str]) -> Plan | None:
        """אומרים מחיר, הלקוח בוחר, והצוות סוגר. לא מתחילים איתו מכירה מההתחלה."""
        s = self.s
        if "upgrade" in sig and s.focus and s.tries.get("choose") and not s.waiting:      # "סבבה, תשדרג אותי", אחרי ששאל כמה זה
            return self._collect_choice(text, sig)
        kind = "gift" if _GIFT.search(text) and not s.pitched else "go_on" if s.client and "buy" in sig and self.b.goal == "book" else "upgrade" if "upgrade" in sig else ""
        if not kind or s.waiting or s.mode in ("retention", "support") or s.did("ticket") or s.mode == "sales" and (s.learned or s.pitched or "question" in sig):
            return None
        if kind == "gift" and "question" in sig and self.know.answer(text):
            return None
        s.mode, s.client, s.topic, s.picking = "service", kind != "gift" or s.client, text[:200], kind
        if kind == "gift":
            s.themes.append("gift")
        choices = self._choices()
        if not choices:
            return self._escalate(None, "request")
        s.waiting = "choice"
        named = [p for p in self._named(text) if p in choices]
        if len(named) == 1:
            s.focus = named[0].id
            return Plan(scripted=f"{self.line(f'{kind}_open')} {named[0].spoken}.", ask=self.line("choice_ok"))
        listed = ", ו".join(p.spoken for p in choices[:2])
        return Plan(scripted=f"{self.line(f'{kind}_open')} {listed}.", ask=self.line("choice_which" if len(choices) > 1 else "choice_ok"))

    def _choices(self) -> list[Product]:
        """למי שכבר לקוח לא מציעים שיעור ניסיון."""
        priced = sorted((p for p in self.b.products if p.price and not p.addon), key=lambda p: p.price)
        lasting = [p for p in priced if "חד פעמי" not in p.per]
        return priced if self.s.picking == "gift" else lasting or priced

    def _collect_choice(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        s.waiting = None
        if "question" in sig and not any(k.startswith("obj:") for k in sig):
            p = next(iter(self._named(text) if len(self._named(text)) == 1 else []), None) or next((p for p in self.b.products if p.id == s.focus and p.price), None)
            s.focus = p.id if p else s.focus
            answer = f"{p.spoken}." if p and "price_question" in sig else self._known_answer(text, sig)
            s.waiting = "choice" if answer else None
            return Plan(scripted=answer, ask=self.line("choice_ok" if s.focus else "choice_which")) if answer else None
        if any(k.startswith("obj:") for k in sig):
            return None
        priced = self._choices()
        named = self._named(_AGE.sub(" ", text))
        pick = named[0] if len(named) == 1 else priced[-1] if _TOP.search(text) else priced[0] if _LOW.search(text) else None
        if "no" in sig and not pick:
            return Plan(scripted=self.line("offer_declined"), open=True)
        if not pick and sig & {"yes", "buy", "mood:happy", "upgrade"}:
            pick = next((p for p in priced if p.id == s.focus), None)
        if pick and pick.id not in s.priced and pick.spoken not in self.last_reply:      # בחר משהו שעוד לא שמע כמה הוא עולה
            s.focus, s.waiting = pick.id, "choice"
            return Plan(scripted=f"{pick.spoken}.", ask=self.line("choice_ok"))
        if pick:
            s.focus, s.topic = pick.id, f"{self.said[-1]}. נבחר: {pick.name}"
            return self._escalate(None, s.picking or "upgrade")
        if s.tries.get("choose"):
            return self._escalate(None, s.picking or "request")
        s.waiting, s.tries["choose"] = "choice", 1
        if s.focus:                                          # כבר יש משהו על הפרק, והוא מספר עוד: "היא בת ארבעים"
            return Plan(scripted=f"{self.line('support_part')} {self.line('choice_ok')}")
        pick = self._fit(asked=True) or priced[0]            # "יש לי 100 מגה": ממליצים, ולא שואלים שוב
        s.focus = pick.id
        return Plan(scripted=self.line("choice_pick", what=pick.spoken), ask=self.line("choice_ok"))

    # ---- סידורים: החשבון שלו, קבלה, משהו ששכח, ומילה טובה

    def _errand(self, text: str, sig: set[str]) -> Plan | None:
        """דברים שרק הצוות יכול לסגור. אומרים את זה ישר, ורושמים, במקום לשאול "איך אפשר לעזור?"."""
        s = self.s
        if s.waiting or s.did("ticket") or s.mode in ("retention", "support") or s.mode == "sales" and (s.learned or s.pitched):
            return None
        if s.tries.get("lost_item") == s.turn - 1:
            s.topic = ". ".join(self.said[-2:])[:200]
            return self._escalate(None, "lost_item")
        if "praise" in sig and "question" not in sig and "buy" not in sig and s.tries.get("praise", 0) < 2:
            s.mode, s.client, s.tries["praise"] = "service", True, s.tries.get("praise", 0) + 1
            return Plan(scripted=self.line("praise" if s.tries["praise"] == 1 else "praise_again"), open=True)
        kind = next((k for k in ("lost_item", "account") if k in sig), "") or ("request" if "request" in sig and _MINE.search(text) else "")
        if not kind or self.know.answer(text):
            return None
        s.mode, s.client = "service", True
        if kind == "lost_item":
            s.tries["lost_item"] = s.turn
            return Plan(scripted=self.line("lost_item"))
        s.topic = text[:200]
        return self._escalate(None, kind)
