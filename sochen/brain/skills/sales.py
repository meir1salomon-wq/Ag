"""מכירה: לברר, להמליץ על דבר אחד, לענות להתנגדויות, ולהתקדם. בלי לחץ ובלי המצאות."""

from __future__ import annotations

from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from ..business import Product
from ..knowledge import tokens
from ..plan import Note, Plan
from ..playbook import OBJECTIONS

_WHY = rx(r"מה גרם|מה (?:ה)?ביא|למה |מה הסיבה|מאיפה הגיע")
_INTEREST = rx(r"מתעניינת?|מתעניינים|מעוניינת?(?! לבטל)|מעוניינים(?! לבטל)|מחפש|ראיתי (?:פרסום|מודעה|אתכם|שאתם)|שמעתי עליכם|לפרטים|"
               r"רוצה (?:פרטים|לשמוע|לדעת|לנסות)|לשמוע (?:עוד |קצת )?(?:על|פרטים)")
# כשיש כמה התנגדויות במשפט אחד עונים על הראשונה כאן. מי שלוחצים עליו או שנפגע, קודם כול מקשיבים לו
_ORDER = ("not_interested", "pressure", "bad_experience", "time", "send_info", "human", "bad_reviews", "no_money", "price", "trust", "commitment",
          "consult", "tried_before", "not_for_me", "shopping_around", "competitor", "busy_life", "distance", "think", "no_need", "later")
_BORROW = {"shopping_around": "competitor", "bad_reviews": "trust"}          # תשובה קרובה, אם העסק לא כתב אחת משלו
_PARTNER = rx(r"(?<![א-ת])(?:ל|ב|מ|עם |את )?(אשתי|בעלי|ה?אישה(?! ש)|ה?בעל(?! ש)|ה?שותפה?(?: שלי)?|ה?הורים(?: שלי)?|אמא(?: שלי)?|אבא(?: שלי)?|בן ה?זוג|בת ה?זוג|"
              r"ה?חברה? שלי|ה?בוס(?:ית)?(?: שלי)?|ה?מנהלת?(?: שלי)?|ה?ילדים|ה?בת שלי|ה?בן שלי)(?![א-ת])")
_YOURS = {"אשתי": "אשתך", "בעלי": "בעלך", "אישה": "אשתך", "בעל": "בעלך"}


class Sales:
    def _sales(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if "firm_no" in sig and (s.refusals or s.objections or s.pitched):
            return self._refused()
        kind = next((k for k in _ORDER if f"obj:{k}" in sig), None)
        if kind:
            return self._objection(kind, text, sig)
        if "discount" in sig and not self.know.search(text, must="הנח"):
            return self._discount()
        if "advice" in sig and (product := self._fit(asked=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id
            return Plan(scripted=self._recommendation(product))
        if s.did("send_info") and not s.phone and not s.tries.get("phone") and "question" not in sig:
            return self._ask("phone", self.line("send_ok"))          # אמר מה חשוב לו לקבל, ועכשיו צריך לדעת לאן לשלוח
        if s.stage == "wrap":
            return self._chat(text, sig)
        if self._about_time(text, sig):
            return self._close(text, sig)
        if "what_offer" in sig and self.b.pitch and not s.tries.get("pitch"):
            s.tries["pitch"] = 1
            lead = self.line("outbound_go") if self.direction == "outbound" and s.turn == 1 else ""
            return Plan(scripted=f"{lead} {self.fill(self.b.pitch)} {self._next_question(text)}".strip())
        if "buy" in sig:
            return self._close(text, sig)
        if s.stage in ("match", "close") and "question" not in sig:
            if sig & {"yes", "mood:happy"}:
                return self._close(text, sig)
            if "no" in sig:
                s.refusals += 1
                return self._refused() if s.refusals > 1 else Plan(scripted=self.line("soft_no"))
        if answer := self._known_answer(text, sig):
            return self._answered(answer, text)
        if s.stage == "close":
            return self._toward(text, sig)
        if s.stage == "discover" and (q := self._discovery(text)):
            n = self._stage_note("discover")
            if "question" in sig:
                n.do.insert(0, "קודם לענות על השאלה של הלקוח מתוך המידע, במשפט אחד.")
            n.do.append(f"השאלה לשאול עכשיו: \"{q}\"")
            if need := self._needs(text):
                n.do.insert(0, f"הלקוח חשף צורך. להגיב אליו בחום, ולהזכיר בקצרה: \"{need[0]}\"")
                s.used_needs.append(need[0])
            p = self._llm(n, text, sig)
            p.ask = q
            return p
        return self._recommend(text, sig)

    def _about_time(self, text: str, sig: set[str]) -> bool:
        """הלקוח מדבר על מועד. בשיחה שמטרתה פגישה זה כבר צעד קדימה, ולא נושא לשיחה."""
        s = self.s
        if self.b.goal != "book" or s.booked:
            return False
        return "when" in sig or s.stage in ("match", "close") and len(text.split()) <= 12 and bool(find_when(text, self.now()))

    def _answered(self, answer: str, text: str) -> Plan:
        """אחרי תשובה לא חייבים לשאול. מי ששואל בסוף כל משפט נשמע כמו טופס, אז לפעמים פשוט משאירים מקום."""
        if self.s.asks_in_row >= 2:
            return Plan(scripted=answer, open=True)
        return Plan(scripted=f"{answer} {self._next_question(text)}".strip())

    def _toward(self, text: str, sig: set[str]) -> Plan:
        """שיחה חופשית אחרי ההמלצה: עונים, ומציעים את הצעד הבא רק כשלא הצענו אותו ממש עכשיו."""
        rest = self.s.asks_in_row >= 2
        n = self._stage_note("answer" if rest else "close", extra="" if rest else "הצעד הבא: " + self._next_step())
        p = self._llm(n, text, sig)
        if rest:
            p.open = True
        else:
            p.ask = self._advance()
        return p

    # ---- שאלות בירור

    def _discovery(self, text: str) -> str:
        """שאלת הבירור הבאה, או ריק כשיודעים מספיק. שאלה שהלקוח כבר ענה עליה מעצמו לא נשאלת."""
        s = self.s
        needed = min(2, len(self.b.discovery))
        if len(s.learned) >= needed or len(s.asked) > needed:
            return ""
        said = set(tokens(" ".join(self.said)))
        for q in self.b.discovery:
            if q in s.asked:
                continue
            s.asked.append(q)
            # מי שכבר סיפר מה כואב לו לא צריך לשמוע "מה גרם לך לחפש?"
            told_why = _WHY.search(q) and self._needs(" . ".join(self.said))
            if told_why or len(set(tokens(q)) & said) >= 2 and len(s.asked) < len(self.b.discovery):
                s.learned.append((q, text.strip()))
                if len(s.learned) >= needed:
                    return ""
                continue
            return self.fill(q)
        return ""

    def _next_question(self, text: str) -> str:
        """השאלה שמקדמת את השיחה אחרי תשובה. לא מציעים להתקדם פעמיים ברצף, כי זה נשמע דוחק."""
        s = self.s
        if s.stage == "discover" and (q := self._discovery(text)):
            return q
        if s.stage == "discover":
            s.stage = "match"
        if s.tries.get("advance_turn", -9) >= s.turn - 1:
            return "מה עוד חשוב לך לדעת?"
        return self._advance()

    def _advance(self) -> str:
        self.s.tries["advance_turn"] = self.s.turn
        self.s.stage = "close"
        return self.line(f"advance_{self.b.goal}")

    def _next_step(self) -> str:
        return {"book": f"לקבוע {self.calendar().what}.", "order": "להזמין עכשיו.", "lead": "שנציג יחזור אליו עם כל הפרטים."}[self.b.goal]

    # ---- המלצה

    def _fit(self, asked: bool = False) -> Product | None:
        """המוצר להמליץ עליו: הצעד הראשון שהעסק הגדיר, ואם אין אז מה שהכי מתאים למה שהלקוח סיפר.

        ``asked``: הלקוח ביקש המלצה בעצמו, אז מה שהוא סיפר חשוב יותר מהצעד הראשון.
        """
        main = [p for p in self.b.products if not p.addon]
        said = set(tokens(" ".join(self.said)))
        score = {p.id: len(said & set(tokens(f"{p.fits} {p.name}"))) for p in main}
        first = next((p for p in main if p.id == self.b.first_step), None)
        if first and not (asked and max(score.values()) >= 2):
            return first
        return max(main, key=lambda p: score[p.id]) if main else None

    def _recommendation(self, product: Product) -> str:
        """דבר אחד שמתאים, במילים של העסק: מה חשוב ללקוח הזה, מה ממליצים, ושאלה."""
        price = f"{product.price:g} ₪ {product.per}".strip() if product.price else "ללא עלות"
        need = [x for x in self._needs(" . ".join(self.said)) if x not in self.s.used_needs][:1]
        self.s.used_needs += need
        parts = [*need, self.line("recommend_first" if product.id == self.b.first_step else "recommend", product=product.name, price=price),
                 product.details, self.line("how_sounds")]
        return self.fill(" ".join(x for x in parts if x))

    def _recommend(self, text: str, sig: set[str]) -> Plan:
        """המודל אומר משפט אחד שמראה שהקשיב, וההמלצה עצמה נאמרת בדיוק כמו שהעסק הגדיר."""
        s = self.s
        s.stage = "match"
        s.pitched += 1
        product = self._fit()
        if s.pitched > 1 or not product:
            return self._toward(text, sig)
        if "question" in sig:
            n = Note(goal="לענות על השאלה של הלקוח.", do=["לענות ישר ובקצרה, מתוך המידע. בלי שאלה בסוף, כי ההמלצה תיאמר מיד אחריך."], words=18)
        else:
            n = self._stage_note("reflect")
            n.words = 14
            if s.learned:
                n.do.append("מה הלקוח סיפר: " + "; ".join(f"\"{a}\"" for _, a in s.learned[-3:]))
        p = self._llm(n, text, sig)
        p.suffix = self._recommendation(product)
        return p

    # ---- סגירה

    def _close(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        s.stage = "close"
        s.closes += 1
        if s.booked:
            return self._after_details()
        if self.b.goal == "book":
            return self._offer_slots(text, sig)
        if focus := next((p for p in self.b.products if p.id == s.focus), None):
            s.topic = f"{focus.name}. {s.topic}" if focus.name not in s.topic else s.topic
        if self.b.goal == "order" and not s.did("payment_link"):
            self.act("payment_link", topic=s.topic)
            self.store.open_ticket(self.b.id, "order", "לשלוח קישור לתשלום", s.topic, self.call_id, self.now(), s.name, s.phone)
            s.outcome = "ordered"
        s.outcome = s.outcome or "lead"
        if s.phone and s.name:
            return self._after_details()
        return self._ask("phone" if s.name else "name", self.line("close_order" if self.b.goal == "order" else "close_lead"))

    def _said(self, kind: str, nth: int) -> str:
        """השורה הבאה של ההתנגדות הזאת, במדרגה הזאת."""
        steps = OBJECTIONS[kind]["steps"]
        says = steps[min(nth, len(steps) - 1)]["say"]
        return self.fill(self._pick(f"obj_{kind}_{nth}", [says] if isinstance(says, str) else says), argument=self._argument(kind))

    def _argument(self, kind: str) -> str:
        return self.b.arguments.get(kind) or self.b.arguments.get(_BORROW.get(kind, ""), "")

    def _refused(self) -> Plan:
        """סירוב שני. מכבדים ונפרדים."""
        self.s.outcome = self.s.outcome or "not_interested"
        return Plan(scripted=self._said("not_interested", 1), end=True)

    def _discount(self) -> Plan:
        """אין הנחות שלא כתובות במידע. אומרים את זה ישר, ורושמים את הבקשה לעסק."""
        s = self.s
        nth = s.objections.get("discount", 0)
        s.objections["discount"] = nth + 1
        s.stage = "close"
        if not nth:
            self.store.add_gap(self.b.id, self.said[-1], self.call_id, self.now())
        elif nth >= 2:
            s.waiting = "callback"
        return Plan(scripted=self._said("discount", nth), beat=0.5)

    # ---- התנגדויות

    def _objection(self, kind: str, text: str, sig: set[str]) -> Plan:
        s, o = self.s, OBJECTIONS[kind]
        nth = s.objections.get(kind, 0)
        s.objections[kind] = nth + 1
        if kind in ("not_interested", "no_need"):
            s.refusals += 1
        if s.refusals >= 2 or kind == "not_interested" and nth >= 1:
            return self._refused()
        if kind == "human" and nth:
            return self._handoff()
        if kind == "time" and find_when(text, self.now()):
            s.waiting = "callback"
            return self._collect_callback(text, sig)
        if kind == "send_info":
            if not s.did("send_info"):
                self.act("send_info", topic=s.topic)
                self.store.open_ticket(self.b.id, "send_info", "לשלוח פרטים ללקוח", s.topic, self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "info_sent"
            if s.phone:
                self._lead("נשלחו פרטים")
            elif nth or s.learned:
                return self._ask("phone", self.line("send_ok"))
        if kind == "bad_experience" and nth and not s.did("ticket"):
            self.act("ticket", topic="לקוח לשעבר שנפגע")
            self.store.open_ticket(self.b.id, "callback", "לחזור ללקוח שהייתה לו חוויה רעה", text, self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "callback"

        step = o["steps"][min(nth, len(o["steps"]) - 1)]
        then, arg = step.get("then"), self._argument(kind)
        if then == "phone" and s.phone:
            s.stage = "wrap"
            return Plan(scripted=self.line("callback_known"), beat=0.5)
        partner = self._partner(text) if kind == "consult" and not nth else ""
        many = len([k for k in sig if k.startswith("obj:")]) > 1
        asks = "question" in sig and not (kind in ("commitment", "trust") and arg)
        ready = step.get("say") and (arg or not step.get("needs_argument"))
        if ready and not many and not asks and len(text.split()) <= 10 and not sig & {"mood:angry", "mood:sad"}:
            # התנגדות נקייה: התשובה כבר כתובה היטב, ונאמרת בלי להמתין למודל. רגע של שתיקה לפניה, כמו מי ששקל את הדברים
            if then:
                s.waiting = then
                s.tries[then] = s.tries.get(then, 0) + 1
            said = self.line("consult_partner", partner=partner) if partner else self._said(kind, nth)
            return Plan(scripted=said, beat=0.6, end=kind == "pressure" and bool(nth))

        n = Note(goal=f"הלקוח מעלה התנגדות: {o['label']}.", do=[step["do"]], avoid=o.get("avoid", ""), words=30,
                 say=self._said(kind, nth) if ready else "")
        if arg and (nth or kind in ("trust", "commitment", "competitor", "shopping_around", "bad_reviews")):
            n.facts.append(arg)
        if s.learned and nth:
            n.do.append("מה שחשוב ללקוח לפי דבריו: " + "; ".join(f"\"{a}\"" for _, a in s.learned[-2:]))
        plan = self._llm(n, text, sig)
        plan.beat = 0.5
        return plan

    @staticmethod
    def _partner(text: str) -> str:
        """עם מי הלקוח רוצה להתייעץ, בלשון פנייה אליו: "אשתי" ← "אשתך"."""
        m = _PARTNER.search(text)
        if not m:
            return ""
        who = m[1].removeprefix("ה") if m[1].removeprefix("ה") in _YOURS else m[1]
        return _YOURS.get(who) or who.replace("שלי", "שלך")

    @staticmethod
    def _wants(text: str) -> bool:
        return bool(_INTEREST.search(text))
