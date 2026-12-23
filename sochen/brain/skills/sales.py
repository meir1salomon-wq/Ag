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
_ORDER = ("not_interested", "time", "send_info", "price", "trust", "commitment", "consult", "competitor", "think", "no_need", "later")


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

    def _fit(self) -> Product | None:
        """המוצר להמליץ עליו: הצעד הראשון שהעסק הגדיר, ואם אין אז מה שהכי מתאים למה שהלקוח סיפר."""
        main = [p for p in self.b.products if not p.addon]
        if not main:
            return None
        if self.b.first_step:
            return next(p for p in main if p.id == self.b.first_step)
        said = set(tokens(" ".join(self.said)))
        return max(main, key=lambda p: len(said & set(tokens(f"{p.fits} {p.name}"))))

    def _recommend(self, text: str, sig: set[str]) -> Plan:
        """המודל אומר משפט אחד שמראה שהקשיב, וההמלצה עצמה נאמרת בדיוק כמו שהעסק הגדיר."""
        s = self.s
        s.stage = "match"
        s.pitched += 1
        product = self._fit()
        if s.pitched > 1 or not product:
            return self._toward(text, sig)
        price = f"{product.price:g} ₪ {product.per}".strip() if product.price else "ללא עלות"
        parts = [*[x for x in self._needs(" . ".join(self.said)) if x not in s.used_needs][:1],
                 self.line("recommend_first" if product.id == self.b.first_step else "recommend", product=product.name, price=price),
                 product.details, self.line("how_sounds")]
        if "question" in sig:
            n = Note(goal="לענות על השאלה של הלקוח.", do=["לענות ישר ובקצרה, מתוך המידע. בלי שאלה בסוף, כי ההמלצה תיאמר מיד אחריך."], words=18)
        else:
            n = self._stage_note("reflect")
            n.words = 14
            if s.learned:
                n.do.append("מה הלקוח סיפר: " + "; ".join(f"\"{a}\"" for _, a in s.learned[-3:]))
        p = self._llm(n, text, sig)
        p.suffix = self.fill(" ".join(x for x in parts if x))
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

    def _refused(self) -> Plan:
        """סירוב שני. מכבדים ונפרדים."""
        self.s.outcome = self.s.outcome or "not_interested"
        return Plan(scripted=self.fill(OBJECTIONS["not_interested"]["steps"][-1]["say"]), end=True)

    def _discount(self) -> Plan:
        """אין הנחות שלא כתובות במידע. אומרים את זה ישר, ורושמים את הבקשה לעסק."""
        s = self.s
        first = not s.tries.get("discount")
        s.tries["discount"] = 1
        s.stage = "close"
        if first:
            self.store.add_gap(self.b.id, self.said[-1], self.call_id, self.now())
        if arg := self.b.arguments.get("discount"):
            return Plan(scripted=f"{self.fill(arg)} {self._advance()}")
        return Plan(scripted=self.line("discount" if first else "discount_again"))

    # ---- התנגדויות

    def _objection(self, kind: str, text: str, sig: set[str]) -> Plan:
        s, o = self.s, OBJECTIONS[kind]
        nth = s.objections.get(kind, 0)
        s.objections[kind] = nth + 1
        if kind in ("not_interested", "no_need"):
            s.refusals += 1
        steps = o["steps"]
        step = steps[min(nth, len(steps) - 1)]

        if s.refusals >= 2 or kind == "not_interested" and nth >= 1:
            return self._refused()
        if kind == "time":
            if find_when(text, self.now()):
                s.waiting = "callback"
                return self._collect_callback(text, sig)
            return self._ask("callback", "אין בעיה, לא אעכב.")
        if kind == "send_info":
            if not s.did("send_info"):
                self.act("send_info", topic=s.topic)
                self.store.open_ticket(self.b.id, "send_info", "לשלוח פרטים ללקוח", s.topic, self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "info_sent"
            if s.phone:
                self._lead("נשלחו פרטים")
            elif nth >= 1 or s.learned:
                return self._ask("phone", "בשמחה, נשלח לך בהודעה.")
        if nth >= len(steps) - 1 and kind in ("think", "consult", "later"):
            return self._ask("callback", "אין שום לחץ.")

        arg = self.b.arguments.get(kind, "")
        many = len([k for k in sig if k.startswith("obj:")]) > 1
        asks = "question" in sig and not (kind in ("commitment", "trust") and arg)
        says = step.get("say") or []
        says = [x for x in ([says] if isinstance(says, str) else says) if arg or not step.get("needs_argument")]
        if says and not many and not asks and len(text.split()) <= 10 and not sig & {"mood:angry", "mood:sad"}:
            # התנגדות נקייה: התשובה כבר כתובה היטב, ונאמרת בלי להמתין למודל
            if step.get("then"):
                s.waiting = step["then"]
            return Plan(scripted=self.fill(self._pick(f"obj_{kind}_{nth}", says), argument=arg))

        n = Note(goal=f"הלקוח מעלה התנגדות: {o['label']}.", do=[step["do"]], avoid=o.get("avoid", ""), words=30,
                 say=self.fill(says[0], argument=arg) if says else "")
        if arg and (nth or kind in ("trust", "commitment", "competitor")):
            n.facts.append(arg)
        if s.learned and nth:
            n.do.append("מה שחשוב ללקוח לפי דבריו: " + "; ".join(f"\"{a}\"" for _, a in s.learned[-2:]))
        return self._llm(n, text, sig)

    @staticmethod
    def _wants(text: str) -> bool:
        return bool(_INTEREST.search(text))
