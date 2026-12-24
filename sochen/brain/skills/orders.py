"""הזמנה מקומית. טיוטה אינה משימת תשלום. כל שינוי מחייב הקראה ואישור חדשים."""

from __future__ import annotations

import re
from decimal import Decimal

from ...hebrew.parse import find_phone
from ...hebrew.patterns import rx
from ..business import Product, _num
from ..knowledge import tokens
from ..plan import Plan

_PRIVACY = rx(r"(?:לא|אין לי כוונה) (?:מוכנ(?:ה|ים)|מוכן|רוצה|רוצים|צריך|מתכוון)? ?(?:לתת|להשאיר|למסור|להגיד) (?:לך |לכם )?(?:את ה?)?(?:פרטים|טלפון|שם|מספר)|בלי (?:פרטים|טלפון)")
_STOP = rx(r"לא (?:רוצה |צריך |מעוניינת? )?(?:להזמין|לקנות|לרכוש|לסגור|להמשיך|כרגע|עכשיו)|"
           r"אל (?:תזמינ[וי]|תשלח[וי]?)|התחרטתי|עזב[יו]|לא משנה|ביטול ההזמנה|לבטל את ההזמנה|תבטל[יו]? את ההזמנה|"
           r"צריך ל?חשוב|צריכה לחשוב|רוצה לחשוב|אחשוב על זה|רק (?:שאלתי|ביררתי|מתעניין|מתעניינת)")
_WITHDRAW = rx(r"התחרטתי|לא רוצה (?:את ההזמנה|להזמין|לקנות)|אל תשלח[יו]? (?:לי )?(?:את )?ה?קישור|(?:לבטל|תבטל[יו]?) (?:לי )?(?:את )?ההזמנה")
_ADD = rx(r"תוסיפ[וי]?|להוסיף|גם את|בנוסף|יחד עם|עם ה|ועוד")
_REMOVE = rx(r"אין צורך|לא צריך|לא צריכה|לא רוצה|בלי|תוריד[וי]?|להוריד|תסיר[וי]?|להסיר|ללא")
_CHANGE = rx(r"בעצם|במקום|רק|תשנ[וי]|לשנות|תחליפ[וי]|תיקון")
_YES = re.compile(r"(?:כן(?: (?:כן|בבקשה|נכון|בדיוק|מאשר[ת]?|תשלח[יו]?|זה נכון|זה בסדר))?|"
                  r"(?:אני )?מאשר[ת]?(?: את ההזמנה)?|מאושר|נכון|בדיוק|זה נכון|תשלח[וי]?|סגור)")
_COUNTS = {"אחד": 1, "אחת": 1, "שני": 2, "שתי": 2, "שניים": 2, "שתיים": 2, "שלושה": 3,
           "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמש": 5, "חמישה": 5, "שש": 6, "שישה": 6,
           "שבע": 7, "שבעה": 7, "שמונה": 8, "תשע": 9, "תשעה": 9, "עשר": 10, "עשרה": 10}


def approval(text: str) -> bool:
    # ״כן אבל״, ״כן?״ ו״כן, רק רגע״ לא מאשרים פעולה.
    return bool(_YES.fullmatch(" ".join(re.sub(r"[,!.]", " ", text).split())))


def noun_forms(noun: str) -> set[str]:
    base = noun.removesuffix("ה").translate(str.maketrans("ךםןףץ", "כמנפצ"))
    forms = {noun, base + "ות", base + "ים", base + "י"}
    if noun.endswith("ית"):
        forms.add(noun[:-1] + "ות")
    return forms


def quantity(text: str, products: list[Product]) -> int | None:
    """רק מספר צמוד לפריט, ליחידות או כתיקון נפרד. מחיר, דגם וטלפון אינם כמות."""
    nouns = set()
    for product in products:
        nouns.update(noun_forms(product.name.split()[0]))
    words = re.findall(r"[א-ת]+|\d+(?:\.\d+)?|[a-zA-Z]+", text)
    for i, word in enumerate(words):
        w = word.removeprefix("ו")
        if w not in _COUNTS and not w.replace(".", "", 1).isdigit():
            continue
        after = words[i + 1] if i + 1 < len(words) else ""
        if after in {"יחידות", "יחידה", "פריטים"} or after in nouns:
            return _COUNTS.get(w, int(w) if w.isdigit() and len(w) < 10 else 0)
        if not after and all(t in {"רק", "בעצם", "אז", "תעשי", "תעשה", "לי", "בבקשה", "כמות"} for t in words[:i]):
            return _COUNTS.get(w, int(w) if w.isdigit() and len(w) < 10 else 0)
    return None


def named(products: list[Product], text: str) -> list[Product]:
    words = set(tokens(text))
    bare = re.sub(r"(?<![א-ת])ו?ה?(?=[א-ת]{3,})", "", text)
    words.update(tokens(bare))
    terms = set(bare.split())
    for p in products:
        noun = p.name.split()[0]
        if noun_forms(noun) & terms:
            words.update(tokens(noun))
    matches = [(p, set(tokens(p.name))) for p in products]
    exact = [(p, keys) for p, keys in matches if keys and keys <= words]
    return [p for p, keys in exact if not any(keys < other for _, other in exact)]


def quote(products: list[Product], basket: dict[str, int], fee: float = 0) -> tuple[str, str]:
    """סכומים נפרדים לכל בסיס חיוב. אין חיבור של תשלום חודשי וחד פעמי."""
    lines, totals = [], {}
    for p in products:
        if p.id not in basket:
            continue
        count = basket[p.id]
        subtotal = Decimal(str(p.price)) * count
        totals[p.per] = totals.get(p.per, Decimal(0)) + subtotal
        name = p.name if count == 1 else f"{p.name}, {count} יחידות"
        lines.append(f"{name} ב-{_num(subtotal)} ₪ {p.per}".strip())
    if fee:
        totals[""] = totals.get("", Decimal(0)) + Decimal(str(fee))
    total = " ועוד ".join(f"{_num(amount)} ₪ {per}".strip() for per, amount in totals.items())
    return ", ".join(lines), total


_PICKUP = rx(r"איסוף|לאסוף|אאסוף|אקח מהחנות|בלי משלוח")
_SHIP = rx(r"משלוח|שליח|עד הבית|תשלחו הביתה")


def fulfillment(text: str) -> str:
    if re.search(r"לא (?:משלוח|איסוף)|בלי איסוף", text):
        return ""
    pickup = bool(_PICKUP.search(text))
    ship = bool(_SHIP.search(text)) and "בלי משלוח" not in text
    return "" if pickup == ship else "pickup" if pickup else "delivery"


class Orders:
    def _delivery_cost(self) -> float:
        return (self.b.delivery_fee or 0) if self.s.delivery == "delivery" else 0

    def _recap(self) -> tuple[str, str]:
        s = self.s
        fee = self._delivery_cost()
        lines, total = quote(self.b.products, s.basket, fee)
        if s.delivery == "pickup":
            lines += ", באיסוף עצמי"
        elif s.delivery == "delivery":
            lines += f", ומשלוח ב-{_num(fee)} ₪" if fee else ", ומשלוח חינם"
        if len(s.basket) > 1 or fee:
            lines += f". יחד {total}"
        return lines + ".", total

    def _order_turn(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if self.b.goal != "order":
            return None
        if s.did("payment_link"):
            if _WITHDRAW.search(text) or re.fullmatch(r"תבטל[יו]?[.!]?", text):
                if "question" in sig or "?" in text or re.search(r"(?<![א-ת])(?:אם|אפשר|ניתן|מותר|מה קורה|איך|כמה|במקרה|אולי|רק אם|לא רוצה לבטל)(?![א-ת])", text):
                    return Plan(scripted="הבקשה עדיין רשומה. כדי לעצור אותה עכשיו אפשר לומר ״תבטלי את ההזמנה״.", again=True)
                if self.store.withdraw_order(self.call_id):
                    s.actions = [a for a in s.actions if a["kind"] != "payment_link"]
                    self.act("order_withdrawn")
                    s.outcome, s.basket = "not_interested", {}
                    self._lead("בקשת הזמנה שנמשכה")
                    return Plan(scripted="עצרתי את הבקשה הפתוחה אצלנו. אם כבר בוצע תשלום, צריך לבדוק אותו עם הצוות.", again=True)
                return Plan(scripted="הבקשה כבר עברה לטיפול. צריך לבדוק עם הצוות אם עוד אפשר לעצור אותה.", again=True)
            return None
        if not s.order_step:
            return None
        plain = text.strip(" .!,")
        decline = plain in {"לא", "לא תודה", "עזוב", "תבטלי", "תבטל", "לא מאשר", "לא מאשרת"}
        if _STOP.search(text) or _PRIVACY.search(text) or (decline and s.waiting != "phone_ok") or "firm_no" in sig:
            return self._pause_order()
        if re.search(r"(?<![א-ת])(?:רק אם|בתנאי|אך ורק אם|אם ורק אם|בתנאי ש)", text):
            self._pause_order()
            return Plan(scripted="את התנאי הזה צריך לבדוק עם הצוות קודם. עצרתי כאן, לא העברתי הזמנה.", again=True)
        if sig & {"bye", "leaving"} and "question" not in sig:
            return self._pause_order(end=True)
        if s.basket and self._read_budget(text) is not None:
            return self._order_prompt()
        items = named(self.b.products, text)
        count = quantity(text, self.b.products) if not find_phone(text) else None
        if "question" in sig or "?" in text or "אם זה לא" in text:
            if s.basket and _TOTAL.search(text):
                return self._order_prompt()
            question = re.sub(r"^(?:כן )?אבל אם זה לא", "מה אם זה לא", text)
            answer = self._delivery(text) or self._known_answer(question, sig | {"question"})
            if answer:
                return self._order_prompt(answer)
            s.order_step, s.waiting = "", None
            s.basket.clear()
            return Plan(scripted=self._unknown(text, self.line("fallback_unknown")), open=True)
        if self.b.delivery_fee is not None and s.basket:
            option = fulfillment(text)
            if option:
                s.delivery = option
                if not items and count is None:
                    return self._order_prompt()
        if s.order_step == "pick" and not items:
            items = self._named(text, sure=True)
        if items or count is not None or _ADD.search(text) or _REMOVE.search(text) or s.order_step == "pick":
            return self._edit_order(text, items, count)
        if s.order_step == "overage" and s.order_turn == s.turn - 1 and approval(text):
            s.approved_overage = self._recap()[0]
            return self._order_prompt()
        if s.waiting == "phone_ok":
            if phone := find_phone(text):
                s.phone, s.phone_confirmed = phone, False
                return self._order_prompt()
            if "no" in sig:
                s.phone, s.phone_confirmed = None, False
                return self._ask("phone", self.line("fix_phone"))
            if not approval(text) or s.order_turn != s.turn - 1:
                return self._order_prompt()
            s.phone_confirmed = True
        if s.order_step == "confirm" and s.order_turn == s.turn - 1 and approval(text) and not self._given:
            if s.phone_confirmed and s.name and s.phone and s.basket:
                return self._submit_order()
        if "obj:price" in sig and s.basket:
            extras = [p for p in self.b.products if p.addon and p.id in s.basket]
            base = {key: qty for key, qty in s.basket.items() if key not in {p.id for p in extras}}
            if extras and base and s.order_step != "trim":
                _, total = quote(self.b.products, base, self._delivery_cost())
                s.order_step, s.waiting, s.order_turn = "trim", None, s.turn
                names = " ו".join(p.name for p in extras)
                return Plan(scripted=f"בלי {names} זה יוצא {total}. להוריד את התוספות?", again=True)
            return self._pause_order()
        if s.order_step == "trim" and s.order_turn == s.turn - 1 and approval(text):
            s.basket = {p.id: s.basket[p.id] for p in self.b.products if not p.addon and p.id in s.basket}
            return self._order_prompt()
        if "obj:think" in sig:
            return self._pause_order()
        return self._order_prompt()

    def _pause_order(self, end: bool = False) -> Plan:
        s = self.s
        s.basket.clear()
        s.approved_overage, s.delivery = "", ""
        s.order_step, s.waiting, s.stage = "", None, "wrap" if end else "discover"
        return Plan(scripted="בסדר גמור, לא העברתי הזמנה לצוות.", open=not end, end=end, again=True)

    def _start_order(self, text: str) -> Plan:
        s = self.s
        s.order_started = True
        if s.did("payment_link"):
            return Plan(scripted=self.line("next_ordered"), again=True)
        if _STOP.search(text) or _PRIVACY.search(text) or re.search(r"(?<![א-ת])(?:רק אם|בתנאי)", text):
            return self._pause_order()
        items = named(self.b.products, text)
        main = [p for p in self.b.products if not p.addon]
        if not items and not _CHANGE.search(text):
            items = [p for p in main if p.id == s.focus] or (main if len(main) == 1 else [])
        if s.phone:
            s.phone_confirmed = False
        s.mode = "sales"
        s.approved_overage = ""
        s.delivery = fulfillment(text) if self.b.delivery_fee is not None else ""
        s.basket.clear()
        return self._edit_order(text, items, quantity(text, self.b.products))

    def _edit_order(self, text: str, items: list[Product], count: int | None) -> Plan:
        s = self.s
        if not items and count is not None and len(s.basket) == 1:
            items = [p for p in self.b.products if p.id in s.basket]
        quantities = {p.id: count or 1 for p in items}
        if len(items) > 1 and count is not None:
            quantities = {}
            for part in re.split(r"[,;]|\s+ו(?=[א-ת0-9])|\s+עם ", text):
                matched = named(items, part)
                if len(matched) == 1:
                    n = quantity(part, matched)
                    quantities[matched[0].id] = 1 if n is None else n
        if not items or len(quantities) != len(items) or count == 0 or any(n < 1 for n in quantities.values()):
            s.order_step, s.waiting = "pick", None
            names = ", ".join(p.name for p in self.b.products if not p.addon)
            return Plan(scripted=f"כדי לדייק, איזה פריט ובאיזו כמות? אפשר לבחור פריט אחד בכל פעם. {names}.", again=True)
        if any(p.price is None for p in items):
            s.order_step, s.waiting, s.basket = "", None, {}
            return Plan(scripted="למוצר הזה אין מחיר סופי במחירון. אפשר לבקש מהצוות הצעת מחיר לפני שמזמינים.", open=True)
        removal = _REMOVE.search(text.replace("בלי משלוח", ""))
        if removal and not s.basket:
            # "מזרן יחיד בלי כרית" אינו סל של שני מוצרים.
            included = named(items, _REMOVE.split(text, maxsplit=1)[0])
            if not included:
                s.order_step, s.waiting = "pick", None
                return Plan(scripted="איזה פריט כן לכלול בהזמנה?", again=True)
            items = included
        if removal and s.basket:
            for p in items:
                s.basket.pop(p.id, None)
            if not s.basket:
                return self._pause_order()
        else:
            add = bool(_ADD.search(text)) and not _CHANGE.search(text)
            if not add:
                s.basket.clear()
            for p in items:
                s.basket[p.id] = s.basket.get(p.id, 0) + quantities[p.id]
        s.focus = next(iter(s.basket))
        return self._order_prompt()

    def _order_prompt(self, lead: str = "") -> Plan:
        s = self.s
        if not s.basket:
            return Plan(scripted=f"{lead} מה לרשום בהזמנה?".strip(), again=True)
        recap, _ = self._recap()
        if self.b.delivery_fee is not None and not s.delivery:
            s.order_step, s.waiting = "delivery", None
            cost = f"ב-{_num(self.b.delivery_fee)} ₪" if self.b.delivery_fee else "בחינם"
            return Plan(scripted=f"{lead} {recap} איסוף עצמי בחינם או משלוח {cost}?".strip(), again=True)
        items = [p for p in self.b.products if p.id in s.basket]
        over = self._over_budget(items, s.basket, self._delivery_cost())
        prefix = f"{lead} {recap}{over}".strip()
        if over and s.approved_overage != recap:
            s.order_step, s.waiting, s.order_turn = "overage", None, s.turn
            alternative = " באיסוף עצמי אין דמי משלוח." if self._delivery_cost() else ""
            return Plan(scripted=f"{prefix}{alternative} להמשיך למרות החריגה?", again=True)
        s.order_step = "contact"
        if not s.name:
            plan = self._ask("name", prefix)
        elif not s.phone:
            plan = self._ask("phone", lead or (self._met() if "name" in self._given else recap))
        elif not s.phone_confirmed:
            s.order_turn = s.turn
            plan = self._confirm_phone(lead)
        else:
            s.order_step, s.waiting, s.order_turn = "confirm", None, s.turn
            plan = Plan(scripted=f"{prefix} להעביר לצוות בקשה לקישור לתשלום על שם {s.name}?")
        plan.again = True  # חזרה על סכום אחרי שינוי חיונית גם אם המחיר הזה כבר נאמר
        return plan

    def _submit_order(self) -> Plan:
        s = self.s
        s.topic, total = self._recap()
        self.store.open_ticket(self.b.id, "order", "לבדוק הזמנה ולשלוח קישור לתשלום", s.topic,
                               self.call_id, self.now(), s.name, s.phone)
        self.act("payment_link", items=dict(s.basket), total=total, topic=s.topic,
                 delivery=s.delivery, fee=self._delivery_cost())
        s.outcome, s.stage, s.waiting, s.order_step = "ordered", "wrap", None, ""
        self._lead("בקשה לתשלום")
        return Plan(scripted=self.line("done_payment"), again=True)


_TOTAL = rx(r"יחד|ביחד|בסך הכל|כמה זה יוצא|מה הסכום|כמה הכל")
