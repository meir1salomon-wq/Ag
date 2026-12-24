"""שיחת התאמה קצרה על סמך הקטלוג. המחיר, ההפרש והעובדות באים מהעסק."""

from __future__ import annotations

import re
from decimal import Decimal

from ...hebrew.parse import number_words
from ...hebrew.patterns import rx
from ..business import Product, _num
from ..plan import Plan
from ..knowledge import tokens
from .orders import approval, named, quote

_BUDGET = re.compile(r"(?<![א-ת])(?:[בהל]?תקציב(?: שלי| שלנו)?(?: הוא| של| זה)?(?: עד)?|מקסימום|גג|עד|לא יותר מ|יכול(?:ה)? לשלם עד)[ -]*")
_CURRENCY = re.compile(r"^(?:[0-9,.]+|[א-ת ]{2,55}?)\s*(?:₪|שקלים|שקל|ש[״\"]?ח|לחודש)(?![א-ת])")
_NUM = re.compile(r"^(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?(?![\d.,])")
_MONTH = rx(r"לחודש|בחודש|חודשי|כל חודש")
_UNLIMITED = rx(r"אין (?:לי |לנו )?מגבלת תקציב|בלי הגבלת תקציב|התקציב פתוח")
_WHY = rx(r"למה (?:דווקא |בעצם )?(?:זה|זאת|זו|אותו|אותה|החבילה הזאת|כדאי לי|שווה לי|המלצת)|מה (?:אני |אנחנו )?מרוויח(?:ה|ים)? מזה|מה היתרון (?:שלו|שלה)")
_COMPARE = rx(r"מה ההבדל בין (?:שתי|שני|ה) ?(?:ה?חבילות|ה?מסלולים|ה?מוצרים|ה?דגמים|ה?אפשרויות)|תשוו?י? לי בין|תשוו לי|אפשר השוואה")
_SAVINGS = rx(r"כמה (?:זה |אני |אנחנו )?(?:יותר |פחות |אחסוך|נחסוך|חוסכים|חוסך|ההפרש)|מה (?:הפער|ההפרש) במחיר")
_COST_DELIVERY = rx(r"כמה (?:זה )?עולה (?:ה)?משלוח|כמה (?:ה)?משלוח עולה|מה (?:מחיר|עלות) (?:ה)?משלוח")
_PER_UNIT = re.compile(r"(?:כמה|מה) (?:זה )?(?:יוצא|עולה|העלות|המחיר) (?:לי )?ל")
_TOTAL = rx(r"(?:מה|כמה) עולה עם|כמה (?:זה |עולה |יצא |יוצא |יעלה |לי |לנו |הכל |הכול )*(?:יחד|ביחד|בסך הכל|כולל|עם)|מה הסכום הכולל")
_GO = rx(r"אני רוצה את (?:זה|זאת|זו)|נלך על (?:זה|זאת)|בואי? נתקדם|אקח את זה|אני לוקח[ת]? את זה")
_AGAIN = rx(r"בתקציב|במסגרת התקציב|בלי לחרוג|בתוך התקציב")
_REJECT = rx(r"יקר לי|יקר מדי|זה יקר|מעל התקציב")
_THINK = rx(r"אפשר לחשוב על זה|אני (?:רק )?(?:רוצה|צריכה?) לחשוב על זה")
_SKIP = {"problem", "existing", "cancel", "firm_no", "opt_out", "complaint", "wrong_number", "bye", "billing", "want_human", "obj:not_interested"}


def budget(text: str) -> float | None:
    for m in _BUDGET.finditer(text):
        tail = text[m.end():]
        if found := _CURRENCY.match(tail):
            amounts = number_words(found[0])
            if len(amounts) == 1 and 0 < amounts[0] < 10_000_000:
                return amounts[0]
        elif "תקציב" in m[0] or "מקסימום" in m[0] or "גג" in m[0]:
            if found := _NUM.match(tail):
                value = float(found[0].replace(",", ""))
                if 0 < value < 10_000_000:
                    return value
    return None


def facts(p: Product) -> str:
    return (p.benefit or p.details or (f"מתאים למי שמחפש {p.fits}" if p.fits else "")).rstrip(".")


def compare(a: Product, b: Product) -> str:
    def describe(p: Product) -> str:
        reason = p.fits or facts(p)
        if not reason:
            return f"{p.spoken}. "
        return f"{p.spoken}. מתאים ל{reason.rstrip('.')}. " if p.fits else f"{p.spoken}. {reason}. "

    lines = describe(a) + describe(b)
    if a.per == b.per and a.price is not None and b.price is not None:
        gap = abs(Decimal(str(a.price)) - Decimal(str(b.price)))
        lines += f"ההפרש הוא {_num(gap)} ₪ {a.per}".rstrip() + "." if gap else "המחיר זהה."
    return lines.strip()


class Advice:
    def _read_budget(self, text: str) -> float | None:
        if (limit := budget(text)) is not None:
            self.s.compared.clear()
            self.s.budget, self.s.monthly_budget = limit, bool(_MONTH.search(text))
            self.s.approved_overage = ""
        return limit

    def _delivery(self, text: str) -> str:
        if not _COST_DELIVERY.search(text):
            return ""
        if self.b.delivery_fee is not None and self.b.goal == "order":
            return f"משלוח עולה {_num(self.b.delivery_fee)} ₪. איסוף עצמי בחינם." if self.b.delivery_fee else "גם המשלוח וגם האיסוף ללא עלות."
        return self.fill(self.know.answer("משלוח עולה?") or self.know.answer(text))

    def _advice(self, text: str, sig: set[str]) -> Plan | None:
        s, b = self.s, self.b
        if (s.mode not in ("", "sales", "service") or "sales" not in b.modes or s.waiting or s.order_step or s.booked
                or s.did("payment_link") or s.client or sig & _SKIP or not b.products):
            return None
        if delivery := self._delivery(text):
            return Plan(scripted=delivery, open=True)
        if _UNLIMITED.search(text):
            s.budget, s.monthly_budget = None, False
            return Plan(scripted="בסדר. מה הכי חשוב לך בבחירה?", again=True)
        limit = self._read_budget(text)
        main = [p for p in b.products if not p.addon]
        if not main:
            return None
        if limit is not None or (s.budget is not None and (_AGAIN.search(text) or _REJECT.search(text) or "advice" in sig)):
            return self._budget_plan(text, main)
        if s.compared:
            if selection := self._select_compared(text, sig, main):
                return selection
        if _COMPARE.search(text) or (_SAVINGS.search(text) and (s.priced or s.pitched)) or (
                s.tries.get("over_budget") == s.turn - 1 and approval(text) and s.recommended):
            pair = named(main, text) or [p for p in main if p.id in s.priced] or main
            if len(pair) != 2 and s.monthly_budget:
                pair = [p for p in main if p.monthly]
            if len(pair) == 2:
                s.mode = "sales"
                return self._comparison(*pair)
            return Plan(scripted="בין אילו שתי אפשרויות לערוך את ההשוואה?", again=True)
        if (s.budget is None and not sig & {"question", "buy", "no", "price_question", "discount"}
                and not _GO.search(text) and not re.search(r"(?<![א-ת])(?:לא|בלי|רק אם|אין|אל)(?![א-ת])", text)):
            # העסק ניסח תועלת ומילות התאמה. כשיש התאמה בודדת עונים ישירות, גם בלי תקציב.
            matches = [p for p in main if p.benefit and any(self._means(text, m) for m in p.match if re.search("[א-ת]", m))]
            if len(matches) == 1 and matches[0].id != s.recommended:
                choice = matches[0]
                s.mode, s.stage, s.focus, s.recommended = "sales", "match", choice.id, choice.id
                s.pitched += 1
                s.addon_id = ""
                s.service = choice.id if choice.minutes else ""
                return Plan(scripted=self.fill(f"{choice.spoken}. {facts(choice)}."), ask=self.line("how_sounds"), again=True)
        focus = next((p for key in (s.focus, s.recommended) for p in main if p.id == key), None)
        if not focus:
            return None
        if focus.unit and focus.unit_price() and _PER_UNIT.search(text) and focus.unit in text:
            return Plan(scripted=f"{focus.spoken}. בחלוקה ל-{focus.units} זה יוצא {_num(focus.unit_price())} ₪ ל{focus.unit}.", again=True)
        if (s.budget is not None or focus.benefit) and not sig & {"question", "no", "buy"} and not _GO.search(text):
            words = set(tokens(text))
            addon = next((p for p in b.products if p.addon and p.price is not None and
                          (any(self._means(text, m) for m in p.match) or len(set(tokens(p.fits)) & words) >= 2)), None)
            if addon and focus.price is not None:
                s.addon_id = addon.id
                _, total = quote(b.products, {focus.id: 1, addon.id: 1})
                return Plan(scripted=f"{addon.spoken}. {addon.details} עם {focus.name} זה {total}.{self._over_budget([focus, addon])}", open=True)
        if _WHY.search(text) and (s.priced or s.pitched):
            return self._explain_choice(focus)
        if _THINK.search(text) and s.pitched:
            s.outcome = "undecided"
            return Plan(scripted=f"בטח. לסיכום, {focus.spoken}. אפשר לחזור אלינו כשזה יתאים.", open=True)
        if _GO.search(text) and not sig & {"no", "question"} and not re.search(r"לא |אולי|אבל|אם |בלי |\?", text):
            s.focus = focus.id
            return self._close(text, sig | {"buy"})
        if _TOTAL.search(text) and focus.price is not None:
            extras = [p for p in b.products if p.addon and p.price is not None]
            picked = named(extras, text) or [p for p in extras if p.id == s.addon_id]
            if picked:
                basket = {p.id: 1 for p in [focus, *picked]}
                lines, total = quote(b.products, basket)
                note = self._over_budget([focus, *picked])
                return Plan(scripted=f"{lines}. יחד {total}.{note}", again=True, open=True)
        return None

    def _comparison(self, first: Product, second: Product) -> Plan:
        self.s.compared = [first.id, second.id]
        self.s.tries["compared"] = self.s.turn
        return Plan(scripted=self.fill(compare(first, second)), open=True, again=True)

    def _select_compared(self, text: str, sig: set[str], main: list[Product]) -> Plan | None:
        """״השני״ מתייחס לסדר ההקראה, ו״את זה״ אינו בוחר בין שתי אפשרויות."""
        s = self.s
        pair = [p for key in s.compared for p in main if p.id == key]
        s.compared.clear()
        if (len(pair) != 2 or s.tries.get("compared") != s.turn - 1 or sig & {"no", "question"}
                or re.search(r"לא |אולי|אבל|אם |בלי |\?", text)):
            return None
        chosen = named(pair, text)
        selected = chosen[0] if len(chosen) == 1 else None
        if not chosen:
            plain = re.sub(r"^(?:(?:אני )?(?:אקח|אלך על|רוצה|לוקח[ת]?|מעדיפה|מעדיף)|נלך על) (?:את )?", "", text.strip(" .!,"))
            plain = plain.removesuffix(" בבקשה")
            if plain in {"הראשון", "הראשונה", "האפשרות הראשונה"}:
                selected = pair[0]
            elif plain in {"השני", "השנייה", "השניה", "האפשרות השנייה", "האפשרות השניה"}:
                selected = pair[1]
            elif (plain in {"הזול", "הזולה", "היותר זול", "היותר זולה", "הזול יותר", "הזולה יותר"}
                    and pair[0].per == pair[1].per and all(p.price is not None for p in pair)
                    and pair[0].price != pair[1].price):
                selected = min(pair, key=lambda p: p.price)
        if not selected and (_GO.search(text) or approval(text)):
            s.compared = [p.id for p in pair]
            s.tries["compared"] = s.turn
            return Plan(scripted=f"רק כדי לדייק, לבחור ב{pair[0].name} או ב{pair[1].name}?", again=True)
        if not selected or (chosen and "buy" not in sig and not re.search(r"רוצה|אקח|נלך על|אלך על", text)):
            return None
        s.focus = selected.id
        s.service = selected.id if selected.minutes else ""
        if selected.price is None:
            return Plan(scripted=f"{selected.spoken}. אפשר לבקש הצעה מהצוות.", open=True)
        if over := self._over_budget([selected]):
            return Plan(scripted=f"{selected.spoken}.{over} להמשיך עם האפשרות הזאת?", again=True)
        return self._close(text, sig | {"buy"})

    def _over_budget(self, items: list[Product], quantities: dict[str, int] | None = None, fee: float = 0) -> str:
        if self.s.budget is None:
            return ""
        if self.s.monthly_budget:
            items = [p for p in items if p.monthly]
        elif len({p.per for p in items}) > 1:
            return ""  # לא ברור לאיזו תקופה התייחס הלקוח
        if not items:
            return ""
        subtotal = sum(Decimal(str(p.price)) * (quantities or {}).get(p.id, 1) for p in items)
        if not items[0].monthly:
            subtotal += Decimal(str(fee))
        gap = subtotal - Decimal(str(self.s.budget))
        return f" זה {_num(gap)} ₪ מעל התקציב שציינת." if gap > 0 else ""

    def _budget_plan(self, text: str, main: list[Product]) -> Plan:
        s = self.s
        s.mode = "sales"
        options = [p for p in main if p.price is not None and (not s.monthly_budget or p.monthly)]
        within = [p for p in options if p.price <= s.budget]
        if not options:
            return Plan(scripted="אין לי מחיר מתאים להשוואה. אפשר לבדוק עם הצוות הצעת מחיר מדויקת.", open=True)
        direct = named(main, text)
        best = direct[0] if len(direct) == 1 else self._fit(asked=True, sure=True, unrestricted=True)
        if best and best not in within:
            s.recommended = s.focus = None
            s.stage = "discover"
            if best not in options:
                return Plan(scripted=f"ל{best.name} אין לי מחיר שמתאים לחישוב הזה. צריך לברר עם הצוות.", open=True)
            other = min((p for p in within if p.per == best.per), key=lambda p: p.price, default=None)
            alternative = other if other and best.monthly else None
            if alternative:
                s.focus = s.recommended = alternative.id
                s.pitched += 1
                extra = f" {alternative.spoken}. לבדוק יחד מה ההבדל?"
            else:
                extra = " אין לי כרגע אפשרות שעונה על שתי הדרישות."
            if s.tries.get("over_budget") == s.turn - 1 and budget(text) is None:
                if alternative:
                    return self._comparison(alternative, best)
                return Plan(scripted=self.fill("אני מבינ<|ה> את המגבלה. לא אציע משהו שלא מתאים רק בגלל המחיר."), open=True)
            s.tries["over_budget"] = s.turn
            return Plan(scripted=f"{best.spoken}.{self._over_budget([best])}{extra}", again=True)
        if not within:
            cheap = min(options, key=lambda p: p.price)
            s.recommended = s.focus = None
            price = f"{_num(cheap.price)} ₪ {cheap.per}".strip()
            return Plan(scripted=f"האפשרות הכי זולה היא {cheap.name} ב-{price}. אין לי הצעה במסגרת התקציב הזה.", open=True, again=True)
        if not best and len(within) > 1 and (q := self._discovery(text)):
            return Plan(scripted=f"יש כמה אפשרויות בתקציב הזה. {self.fill(q)}")
        choice = best or min(within, key=lambda p: p.price)
        s.focus, s.recommended, s.stage = choice.id, choice.id, "match"
        s.pitched += 1
        s.addon_id = ""
        s.service = choice.id if choice.minutes else ""
        why = self.fill(facts(choice))
        phrase = f"בתקציב הזה, {choice.spoken}." + (f" {why}." if why else "")
        return Plan(scripted=phrase, ask=self.line("how_sounds"), again=True)

    def _explain_choice(self, p: Product) -> Plan:
        need = next((x for x in self._needs(" . ".join(self.said)) if x not in self.s.used_needs), "")
        if need:
            self.s.used_needs.append(need)
        reason = next((self.fill(x).rstrip(".") for x in (need, p.benefit, p.details)
                       if x and self.fill(x).rstrip(".") not in self.last_reply), "")
        fits = f"בחרתי ב{p.name} כי זה מתאים ל{p.fits.rstrip('.')}." if p.fits else ""
        if p.benefit and p.benefit.rstrip(".") in self.last_reply and p.details:
            mentioned = next((m for m in p.match if self._means(" ".join(self.said), m)), "")
            if mentioned:
                fits = f"הזכרת {mentioned}. לכן חשבתי על {p.name}."
        if not fits and not reason:
            return Plan(scripted="כדי לדייק בהמלצה, מה חשוב לך יותר מכול?", again=True)
        return Plan(scripted=" ".join(x for x in (fits, f"{reason}." if reason else "") if x), open=True)
