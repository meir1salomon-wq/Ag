"""עצה לפי הצורך והכיס: כמה הלקוח מוכן לשלם, מה ההבדל בין שניים, ולמה דווקא זה.

המספרים מחושבים כאן. מה טוב בכל מוצר ולמי הוא מתאים כתוב אצל העסק, והמשפטים עצמם ב-lines.yaml.
"""

from __future__ import annotations

import re
from decimal import Decimal

from ...hebrew.parse import number_words
from ...hebrew.patterns import rx
from ..business import Product, _num
from ..catalog import mentions
from ..discovery import PEOPLE
from ..knowledge import tokens
from ..plan import Plan
from .orders import TAKING_IT, _SHIPPING_COST, _TOTAL, approval, instead, look_of, quote

# "תקציב של", "לא יותר מ": אחרי אלה גם מספר בלי "שקל" הוא כסף. אחרי "עד" ו"יש לי" לא: "עד 4 אנשים", "יש לי 100 מגה"
_LIMIT = rx(r"[בהל]?תקציב(?: שלי| שלנו| שלי הוא)?(?: הוא| זה| של| עד| בערך| סביב| בסביבות| איזה)*|מקסימום|גג|(?:לא|בלי|אין) (?:[א-ת]+ ){0,2}(?:יותר מ|לעבור את ה?|לחרוג מ)|"
            r"(?:לשלם|להוציא|להשקיע|להגיע)(?: עד| בערך| סביב| ל?בסביבות| ל?איזה)+|(?:באזור|בסביבות|סביב)(?: ה)?")
_MAYBE = rx(r"(?<![א-ת])(?:עד|יש (?:לי|לנו)(?: רק| בערך| איזה| סביב| כרגע)*|משהו ב|בערך)")
_NOT_HIS = rx(r"שילמתי|שילמנו|משלמת?|משלמים|הציעו|אמרו|אמרתם|ראיתי|מצאתי|עולה|עלה|חייבתם|חויבתי|הנחה|אין (?:לי|לנו)")
_SUM = re.compile(r"^[ -]*(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?|[א-ת]+(?: [א-ת]+){0,4}?)[ -]*(?P<c>₪|שקלים|שקל|ש[״\"]?ח|לחודש|בחודש)(?![א-ת])")
_BARE = re.compile(r"^[ -]*(?P<n>\d{1,3}(?:,\d{3})+|\d+|(?:[א-ת]+ )?(?:ו?מאות|מאתיים|אלף|אלפיים|אלפים)(?: ו?[א-ת]+(?: מאות)?)?)(?=\s*(?:[.,!?]|$|בערך|פלוס|אבל|ו?לא|ו?זה(?:ו)?(?![א-ת])|בכיס|לזה|על זה))")
_MONTH = rx(r"לחודש|בחודש|חודשי|כל חודש")
_NO_LIMIT = rx(r"אין (?:לי |לנו )?(?:מגבלת תקציב|מגבלה של תקציב|הגבלה|תקרה)|בלי הגבלת תקציב|ה?תקציב (?:לא|פחות) (?:משנה|בעיה|מגביל)|ה?תקציב פתוח|ה?כסף לא (?:בעיה|משנה)")
_SOLVE = rx(r"מה (?:אפשר|עושים|כדאי(?! (?:לנו )?(?:להביא|ללבוש|להכין))|יש לכם|אתם מציעים|תציע[יו]?|אני עושה)|יש (?:לכם )?(?:פתרון|משהו)|איך (?:פותרים|אפשר)|אפשר לפתור|מה הפתרון")
_JUST_NUMBER = re.compile(r"^\W*(?:(?:בערך|עד|סביב|אולי|משהו כמו|נגיד) )?(\d{2,3}(?:,\d{3})*|\d{2,6})\W*$")
_MONEY_TALK = rx(r"תקציב|יקר|סכום|לשלם|מחיר")
_WITHIN = rx(r"(?:ב|בתוך ה|במסגרת ה|מעל ה|חורג מה?)תקציב|(?:ב|בתוך ה)סכום הזה|בלי לחרוג|מה (?:כן )?(?:יש|אפשר) בסכום")
_FLEXIBLE = rx(r"(?:יש|קצת|אפשר|יכולה?|נוכל|אוכל)(?: [א-ת]+){0,2} (?:גמישות|להתגמש|למתוח|להוסיף|לעלות)|תלוי (?:ב?מה|על מה|כמה)|אם זה שווה|לא נורא|נסתדר|(?:יש|אפשר|תהיה) (?:לי |לנו |אולי )?(?:קצת |מעט |איזו )?(?:גמישות|יותר|מעבר)|קצת (?:יותר|מעל)(?: זה)? ?(?:אפשר|בסדר|לא נורא)|אפשר(?:י)?(?: קצת)?[\s.!]*$")
_FINAL = rx(r"זה (?:ה?סכום|מה שיש|המקסימום|הגג|מה שאני יכולה?)|סופי|סגור|אין גמישות|לא יותר|מקסימום|לא יכולה? (?:יותר|מעבר)")
_COMPARE = rx(r"(?:מה|איזה|יש) ה?הבדל(?:ים)?(?:$|[\s?]+(?:ל|מ|בין|לעומת))|(?:במה|איך) (?:זה|הוא|היא|הם|הן) שונ|"
              r"תשוו[ה]?(?: לי| לנו)?|תשוו?י? (?:לי |לנו )?בין|אפשר השוואה|השוואה בין|מה (?:יותר )?(?:עדיף|כדאי(?! (?:לנו )?(?:להביא|ללבוש|להכין))|טוב)[, ]")
_BETTER = rx(r"(?:מה|מי|איזה(?: מהם)?)(?: [א-ת]+)? (?:עדיף|יותר טוב|טוב יותר|הכי טוב)(?: מהם| מביניהם| לדעתך| בעיניך)?[\s?.!]*$")
_TORN = rx(r"(?:מתלבטת?|מתלבטים|התלבטתי|מתחבטת?|לא (?:סגורה?|בטוחה?|יודעת?)(?: עדיין)?) (?:בין|איזה|מה מהם|אם (?:לקחת|לבחור))|(?:לבחור|להחליט|בחירה) בין")
_SAVES = rx(r"כמה (?:אני |אנחנו |זה )?(?:אחסוך|נחסוך|חוסכת?|חוסכים|ההפרש|ה?הבדל|יותר יקר|פחות)|מה (?:הפער|ה?הפרש)(?: ביניהם| במחיר)?")
_WHY = rx(r"^(?:ו?אז |אבל )*(?:למה|מדוע)(?: (?:דווקא|בעצם))*(?: (?:זה|זאת|זו|אותו|אותה|הוא|היא|ה?[א-ת]+ ה(?:זה|זאת)|(?:אני )?צריכה? (?:את )?(?:זה|אותו)|המלצת(?: עליו| עליה| על זה)?|(?:כדאי|שווה) לי(?: (?:את )?זה)?))[\s?.!]*$|"
          r"מה (?:אני |אנחנו )?מרוויח(?:ה|ים)? מזה|מה היתרון(?: שלו| שלה)?[\s?.!]*$")
_THIS = rx(r"(?:אני )?(?:רוצה|לוקחת?|אקח|בוחרת?|הולכת? על|מעדיפה?|נלך על|אלך על)(?: (?:את|על))?(?: ה)? ?(?:זה|זאת|זו|אותו|אותה)(?![א-ת])")
_FINE = r"(?:מפנק|מיוחד|מושקע|יוקרתי|חגיגי|מרשים)(?:ת|ה|ים|ות)?"
FINER = rx(rf"{_FINE}[\s.,]+יותר(?![א-ת])|(?:יותר|הכי)[\s.,]+{_FINE}(?![א-ת])")      # "יש משהו יותר מפנק?"
SPECIAL = rx(rf"(?:משהו|מתנה)[\s.,]+(?:ממש |קצת |באמת |שיהיה )*{_FINE}(?![א-ת])")
_SKIP = {"problem", "existing", "cancel", "firm_no", "opt_out", "complaint", "wrong_number", "bye", "billing", "want_human", "obj:not_interested", "no_show", "return_item"}


def budget(text: str) -> float | None:
    """כמה הלקוח מוכן לשלם. לא מה ששילם, לא מה שהציעו לו, ולא "עד 100 מגה"."""
    text = re.sub(r"(\d+(?:\.\d+)?) ?(?:אלף|K|k)(?![א-תA-Za-z])", lambda m: f"{float(m[1]) * 1000:g}", text)      # "3 אלף"
    for pattern, strong in ((_LIMIT, True), (_MAYBE, False)):
        for m in pattern.finditer(text):
            clause = re.split(r"[.,!?]", text[:m.start()])[-1]
            found = _SUM.match(text[m.end():]) or (_BARE.match(text[m.end():]))
            if not found or _NOT_HIS.search(clause):
                continue
            values = number_words(found["n"])
            sure = strong or "c" in found.groupdict() or values[0:1] >= [200] and not 2020 <= values[0] <= 2040      # "עד 2026" זו שנה
            if len(values) == 1 and sure and 0 < values[0] < 10_000_000:
                return values[0]
    return None

_TWO_PLANS = rx(r"(?:החבילות|המסלולים|המנויים|התוכניות|האפשרויות)")

class Advice:
    def _read_budget(self, text: str) -> bool:
        limit = budget(text)
        if limit is None and (m := _JUST_NUMBER.match(text)) and _MONEY_TALK.search(" ".join(self.said[-2:-1])):      # "זה מעל התקציב שלי". "כמה תכננת?" "200"
            limit = float(m[1].replace(",", ""))
        if limit is None:
            return False
        main = [p for p in self.b.products if p.price and not p.addon]
        self.s.budget, self.s.monthly_budget = limit, bool(_MONTH.search(text)) or bool(main) and all(p.monthly for p in main)
        return True

    def _gap(self, basket: dict[str, int], fee: float = 0) -> float:
        """כמה זה מעל הסכום שהלקוח אמר. אפס כשזה נכנס, או כשלא ברור על איזו תקופה הוא דיבר."""
        if self.s.budget is None:
            return 0
        items = [(p, basket[p.id]) for p in self.b.products if p.id in basket and p.price is not None]
        if self.s.monthly_budget:
            items, fee = [(p, n) for p, n in items if p.monthly], 0
        elif len({p.per for p, _ in items}) > 1:
            return 0
        total = sum((Decimal(str(p.price)) * n for p, n in items), Decimal(str(fee)))
        return float(max(total - Decimal(str(self.s.budget)), Decimal(0))) if items else 0

    def _good(self, p: Product) -> str:
        """מה טוב בו, במילים של העסק. ריק כשהלקוח כבר שמע."""
        return next((f"{x.rstrip('.')}." for x in (self.fill(p.benefit), self.fill(p.details)) if x and not self._told(x, 0.6)), "")

    def _advice(self, text: str, sig: set[str]) -> Plan | None:
        s, b = self.s, self.b
        if s.mode not in ("", "sales", "service") or "sales" not in b.modes or s.waiting or s.booked or s.basket or s.client or s.did("payment_link") or sig & _SKIP or not b.products:
            return None
        if _NO_LIMIT.search(text):
            s.budget = None
            sig -= {"no"}
        stated = self._read_budget(text)
        if not stated and s.tries.get("flex") == s.turn - 1 and (plan := self._flexible(text, sig)):
            return plan
        if s.tries.get("compared") == s.turn - 1 and len(s.choices) > 1 and (plan := self._chosen(text, sig)):
            return plan
        if stated:
            return self._for_budget(text)
        if plan := self._priced_together(text, sig):
            return plan
        if s.budget is not None and _WITHIN.search(text) and (plan := self._inside()):
            return plan
        if pair := self._pair(text, sig):
            return self._comparison(*pair)
        if b.goal == "order" and b.delivery_fee is not None and _SHIPPING_COST.search(text):
            return self._answered(self._shipping_cost(), text)
        focus = next((p for key in (s.focus, s.recommended) for p in b.products if p.id == key and not p.addon), None)
        if not focus and FINER.search(text) and (told := [p for p in b.products if p.id in s.priced and p.price and not p.addon]):      # שמע כמה מחירים, ורוצה את המפנק
            p = max(told, key=lambda p: p.price)
            s.focus = p.id
            return self._answered(f"{self.line('choice_finest')} {p.spoken}. {self._good(p)}".strip(), text)
        if not focus and _SOLVE.search(text) and (extra := self._described_addon(text)):      # "יש לי חדר בלי קליטה, מה אפשר לעשות?"
            s.addon_id, s.mode, s.stage = extra.id, "sales", "discover"
            s.priced.append(extra.id)
            return self._answered(f"{self.line('addon_need', name=extra.name, price=f'{_num(extra.price)} ₪ {extra.per}'.strip())} {self._good(extra)}".strip(), text)
        if not focus or focus.price is None:
            return None
        if s.recommended and (plan := self._new_need(text, sig)):
            return plan
        if FINER.search(text) and focus.price and not self.know.answer(text):
            dearer = sorted((p for p in b.products if p.price and not p.addon and p.per == focus.per and p.price > focus.price and instead(focus, p)), key=lambda p: p.price)
            if not dearer:
                return Plan(scripted=self.line("finest_already"), ask="" if self._offered_now() else self._advance(), open=True)
            p = dearer[-1 if "הכי" in text else 0]
            s.focus = p.id
            s.priced.append(p.id)
            return self._answered(f"{self.line('choice_finest' if p is dearer[-1] else 'choice_finer')} {p.spoken}. {self._good(p)}".strip(), text)
        if b.goal == "order" and ("question" in sig or "?" in text) and (look := look_of(text, focus)) and not self.know.answer(text):      # "יש לכם את זה בשחור?"
            s.look = look
            return Plan(scripted=self.line("look_check", look=look), ask="" if self._offered_now() else self._advance(), open=True)
        if _WHY.search(text) and (s.priced or s.pitched) and (why := self._why_this(focus)):
            return Plan(scripted=why, ask="" if self._offered_now() else self._advance(), open=True)
        named = next((m.one for m in mentions(b.products, text) if m.one and m.one.addon and m.one.price is not None), None)
        if _TOTAL.search(text) and (extra := named or next((p for p in b.products if p.id == s.addon_id), None)):      # "כמה זה יחד?", "כמה זה עם הכיסוי?"
            s.addon_id = extra.id
            return Plan(scripted=self.line("total_with", extra=extra.name, total=quote(b.products, {focus.id: 1, extra.id: 1})), ask="" if self._offered_now() else self._advance(), open=True)
        if s.pitched and not sig & {"question", "no", "buy"} and (extra := self._described_addon(text)):
            s.addon_id = extra.id
            s.priced.append(extra.id)
            return Plan(scripted=f"{self.line('addon_need', name=extra.name, price=f'{_num(extra.price)} ₪ {extra.per}'.strip())} {self._good(extra)} {self.line('total_both', total=quote(b.products, {focus.id: 1, extra.id: 1}))}",
                        open=True)
        if _THIS.search(text) and "question" not in sig and "?" not in text and not re.search(r"(?<![א-ת])(?:לא|אולי|אבל|אם)(?![א-ת])", text) and (s.priced or s.pitched):
            return self._close(text, sig | {"buy"})
        return None

    def _priced_together(self, text: str, sig: set[str]) -> Plan | None:
        """"כמה עולה גלקסי עם כיסוי?": כמה זה ביחד, ולא שני מחירים בנפרד."""
        s = self.s
        if self.b.goal != "order" or "price_question" not in sig and not _TOTAL.search(text):
            return None
        found = {m.one.id: m.count or 1 for m in mentions(self.b.products, text) if m.one and m.one.price is not None}
        main = [k for k in found if not self._item(k).addon]
        extra = [k for k in found if self._item(k).addon]
        if len(main) != 1 or not extra:
            return None
        s.mode, s.stage, s.pitched, s.focus, s.recommended = "sales", "match", s.pitched + 1, main[0], main[0]
        s.addon_id, s.tries["with"] = extra[0], s.turn
        s.priced += [k for k in found if k not in s.priced]
        return Plan(scripted=self.line("order_sum", what=self._items(found), total=quote(self.b.products, found)), ask=self._advance(), open=True)

    def _new_need(self, text: str, sig: set[str]) -> Plan | None:
        """המלצנו על דבר אחד, ועכשיו הוא מספר משהו שמתאים דווקא לאחר: "אני נוסע הרבה באוטובוס". משנים את ההמלצה, ואומרים למה."""
        s = self.s
        p = self._meant(text)
        if self.b.goal == "book" or not p or p.addon or p.price is None or p.id in (s.recommended, s.focus) or s.tries.get("switched") \
                or sig & {"question", "buy", "no", "yes"} or any(k.startswith("obj:") for k in sig):
            return None
        s.focus = s.recommended = p.id
        s.stage, s.pitched, s.tries["switched"], s.addon_id = "match", s.pitched + 1, 1, ""
        if gap := self._gap({p.id: 1}):
            s.tries["flex"] = s.turn
            parts = self.line("rather", product=p.name), self._good(p), self.line("rather_above", price=f"{_num(p.price)} ₪ {p.per}".strip(), gap=f"{_num(gap)} ₪")
            return Plan(scripted=" ".join(filter(None, parts)), ask=self.line("budget_flex"))
        return Plan(scripted=f"{self.line('rather', product=p.at)} {self._good(p)}".strip(), ask=self.line("how_sounds"))

    def _described_addon(self, text: str) -> Product | None:
        """"יש לי חדר שהקליטה בו חלשה": הלקוח תיאר בעצמו למה הוא צריך את התוספת."""
        words = set(tokens(text))
        return next((p for p in self.b.products if p.addon and p.price and p.id not in self.s.priced and (len(words & set(tokens(p.fits))) >= 2 or any(self._means(text, m) for m in p.match))), None)

    # ---- לפי תקציב

    def _for_budget(self, text: str) -> Plan | None:
        """הלקוח אמר כמה יש לו. ממליצים על מה שנכנס, ואם מה שהוא צריך עולה יותר, אומרים את זה ישר ולא מחליפים לו מוצר בשקט."""
        s = self.s
        s.mode = "sales"
        main = [p for p in self.b.products if p.price and not p.addon and (not s.monthly_budget or p.monthly)]
        if not main:
            return None
        named = list({m.one.id: m.one for m in mentions(main, text) if m.one and m.sure}.values())
        best = named[0] if len(named) == 1 else self._fit(asked=True, sure=True, unrestricted=True)
        inside = [p for p in main if not self._gap({p.id: 1})]
        if best not in main:
            best = None
        heard = [p for p in inside if p.id in s.priced]
        if not best and len(heard) == 1 and len(s.priced) > 1:      # שמע שני מחירים, ורק אחד מהם בסכום שלו
            best = heard[0]
        if best in inside or len(inside) == 1 and not best:
            return self._suggest(best or inside[0], "budget_fits")
        if not best and inside:
            if q := self._discovery(text):
                return Plan(scripted=self.line("budget_some"), ask=self.fill(q))
            return self._suggest(self._fit(asked=True) or max(inside, key=lambda p: p.price), "budget_fits")
        best = best or min(main, key=lambda p: p.price)
        s.focus, s.stage, s.pitched = best.id, "match", s.pitched + 1
        gap = f"{_num(self._gap({best.id: 1}))} ₪"
        # ישמח לשמוע מה כן נכנס, חוץ ממי שסיפר כמה אנשים הם: לזוג לא מציעים מזרן יחיד
        soft = named or best.monthly or not PEOPLE.search(" . ".join(self.said))
        other = max((p for p in inside if p.per == best.per and p is not best and instead(best, p)), key=lambda p: p.price, default=None) if soft else None
        above = self.line("budget_above", name=best.name, price=f"{_num(best.price)} ₪ {best.per}".strip(), gap=gap)
        if other:
            s.choices, s.tries["compared"] = [best.id, other.id], s.turn
            return Plan(scripted=f"{above} {self.line('budget_instead', product=other.at)}", ask=self.line("compare_ask"))
        s.tries["flex"] = s.turn
        if s.monthly_budget and (once := next((p for p in self.b.products if p.price and not p.addon and not p.monthly and (p.units or 0) > 1), None)):
            above = f"{above} {self.line('budget_once', product=once.spoken)}"      # מנוי לא נכנס, ויש כרטיסייה בלי תשלום חודשי
        return Plan(scripted=f"{above} {self._can_split()}".strip(), ask=self.line("budget_flex"))

    def _can_split(self) -> str:
        """מי שאין לו את הסכום עכשיו ישמח לדעת שאפשר לפרוס. רק אם העסק כתב שאפשר."""
        said = self.fill(self.know.answer("אפשר לשלם בתשלומים?"))
        if re.match(r"(?:לא|אין)(?![א-ת])", said):
            return ""
        said = re.sub(r"^(?:כן|בטח|ודאי|בוודאי)[,.]? ", "", said)
        return f"ואפשר לפרוס את זה, {said}" if re.match(r"(?:עד|ב|ל)", said) else said

    def _inside(self) -> Plan | None:
        """"ומה יש בתקציב?": רק מה שנכנס, עם המחירים."""
        s = self.s
        now = next((p for p in self.b.products if p.id == s.focus and p.price), None)
        inside = sorted((p for p in self.b.products if p.price and not p.addon and (not s.monthly_budget or p.monthly) and not self._gap({p.id: 1})), key=lambda p: -p.price)[:3]
        if now and inside and not [p for p in inside if instead(now, p)]:      # לזוג לא מציעים מזרן יחיד
            return Plan(scripted=self.line("budget_none"), open=True)
        if len(inside) < 2:
            return self._suggest(inside[0], "budget_fits") if inside else None
        s.mode, s.stage, s.pitched = "sales", "match", s.pitched + 1
        s.choices, s.tries["compared"] = [p.id for p in inside], s.turn
        return Plan(scripted=self.line("budget_list", list=self._listed(inside)), ask=self.line("compare_ask"))

    def _suggest(self, p: Product, how: str) -> Plan:
        s = self.s
        s.focus, s.recommended, s.stage, s.pitched, s.addon_id = p.id, p.id, "match", s.pitched + 1, ""
        s.service = p.id if p.minutes else s.service
        return Plan(scripted=f"{self.line(how, product=p.at)} {self._good(p)}".strip(), ask=self.line("how_sounds"))

    def _flexible(self, text: str, sig: set[str]) -> Plan | None:
        """התשובה ל"יש קצת גמישות?"."""
        s = self.s
        p = next((p for p in self.b.products if p.id == s.focus), None)
        if not p or "question" in sig and not _FLEXIBLE.search(text):      # "יש קצת גמישות" נשמע כמו שאלה, והוא תשובה
            return None
        if _FINAL.search(text) or sig & {"no", "obj:price", "obj:no_money"}:
            inside = [x for x in self.b.products if x.price and not x.addon and x.per == p.per and not self._gap({x.id: 1}) and instead(p, x)]
            s.stage = "match"
            if inside:
                other = max(inside, key=lambda x: x.price)
                s.focus = s.recommended = other.id
                return Plan(scripted=f"{self.line('budget_only', product=other.at)} {self._fits(other)}".strip(), ask=self.line("budget_ok"))
            return Plan(scripted=self.line("budget_none"), open=True)
        if _THIS.search(text) or "buy" in sig:               # "טוב, הולכת על זה"
            s.budget = None
            return self._close(text, sig | {"buy"})
        if approval(text) or _FLEXIBLE.search(text):
            s.budget = None
            return Plan(scripted=f"{self.line('ack')} {self._good(p)}".strip(), ask=self.line("how_sounds")) if self._good(p) else self._close(text, sig | {"buy"})
        return None

    def _fits(self, p: Product) -> str:
        return self.line("suits_who", fits=p.fits.rstrip(".")) if p.fits else ""

    # ---- השוואה

    def _pair(self, text: str, sig: set[str]) -> list[Product]:
        """על אילו שניים הוא שואל. ריק כשלא ביקש השוואה, או כשלא ברור בין מה למה."""
        s = self.s
        asks = _TORN.search(text) or "compare" in sig or _COMPARE.search(text) or _SAVES.search(text) and (s.priced or s.pitched) or _BETTER.search(text) and "question" in sig
        main = [p for p in self.b.products if not p.addon and (p.price or p.fits)]
        named = list({m.one.id: m.one for m in mentions(main, text, picking=bool(asks)) if m.one}.values())      # "בין שמונה שיעורים לשנים עשר"
        if len(named) == 2 and (asks or sig & {"best_value", "advice", "question"} and re.search(r"(?<![א-ת])או(?![א-ת])", text) and not sig & {"buy", "whats_in"}):
            return named
        if not asks:
            return []
        known = [p for p in main if p.id in s.priced or p.id == s.recommended]
        if len(known) != 2 and s.budget is not None:         # "ומה ההבדל ביניהם?": בין מה שנכנס בתקציב
            known = [p for p in main if p.price and not self._gap({p.id: 1})]
        about = next((p for p in main if p.id == s.focus), None)
        if len(named) == 1 and about and about is not named[0]:
            return [about, named[0]]
        if len(known) != 2 and len(main) > 2 and _TWO_PLANS.search(text):      # "מה ההבדל בין שתי החבילות?": שני המנויים, ולא הניסיון
            plans = [p for p in main if p.per and p.id != self.b.first_step]
            known = next((same[:2] for x in plans if len(same := [p for p in plans if p.per == x.per]) > 1), plans[:2])
        return known if len(known) == 2 else main if len(main) == 2 else []

    def _comparison(self, a: Product, b: Product) -> Plan | None:
        s = self.s
        if not (said := self._compare_two(a, b)):
            return None
        s.mode, s.stage, s.pitched = "sales", "match", s.pitched + 1
        s.choices, s.tries["compared"] = [a.id, b.id], s.turn
        return Plan(scripted=said, ask=self.line("compare_ask"))

    def _compare_two(self, a: Product, b: Product) -> str:
        """בשביל מי כל אחד, וכמה זה עולה יותר. המחירים עצמם נאמרים רק למי שעוד לא שמע אותם."""
        told = all(p.price is None or p.id in self.s.priced or p.spoken in self.last_reply for p in (a, b))
        price = {p.id: f"{_num(p.price)} ₪ {p.per}".strip() if p.price is not None else "" for p in (a, b)}
        if a.fits and b.fits:
            said = self.line("compare" if told else "compare_priced", a=a.name, b=b.name, fa=a.fits.rstrip("."), fb=b.fits.rstrip("."), pa=price[a.id], pb=price[b.id])
        elif (a.benefit or a.details) and (b.benefit or b.details):
            said = " ".join(f"{p.name if told else p.spoken}. {self.fill(p.benefit or p.details).rstrip('.')}." for p in (a, b))
        else:
            return ""
        if a.price is None or b.price is None or a.per != b.per:
            return said
        gap = abs(Decimal(str(a.price)) - Decimal(str(b.price)))
        return f"{said} {self.line('compare_gap', gap=f"{_num(gap)} ₪ {a.per if a.per.startswith('ל') else ''}".strip()) if gap else self.line('compare_same')}"

    def _chosen(self, text: str, sig: set[str]) -> Plan | None:
        """התשובה ל"מה יותר קרוב אליך?": שם, "השני", "הזול", או מה חשוב לו."""
        s = self.s
        pair = [self._item(k) for k in s.choices]
        found = [m for m in mentions(pair, text, picking=True) if m.op != "remove"]
        p = found[0].one if len(found) == 1 else None
        p = p or self._nth(text, pair)
        if not p and "question" in sig or p and "question" in sig and "buy" not in sig:
            return None
        if not p and not sig & {"no"}:                       # "הסוללה הכי חשובה לי"
            words = set(tokens(text)) - set(tokens(self.b.category))
            score = [len(words & set(tokens(f"{x.fits} {x.benefit} {x.details}"))) + 2 * any(self._means(text, m) for m in x.match) for x in pair]
            p = pair[score.index(max(score))] if max(score) and score.count(max(score)) == 1 else None
            if p and not approval(text) and not TAKING_IT.search(text):
                s.choices, s.focus, s.recommended = [], p.id, p.id
                return Plan(scripted=f"{self.line('choice_pick', name=p.name)} {self._because(p, text, words)}".strip(), ask=self.line("how_sounds" if self.b.goal == "book" else "choice_ok"))
        if not p:
            if approval(text) or _THIS.search(text) or "buy" in sig:      # "אני רוצה את זה", אחרי ששמע על שניים
                s.tries["compared"] = s.turn
                return Plan(scripted=self.line("order_which", a=", ".join(x.name for x in pair[:-1]), b=pair[-1].name), again=True)
            return None
        s.focus = s.recommended = p.id
        s.choices, s.service = [], p.id if p.minutes else s.service
        if gap := self._gap({p.id: 1}):                      # אומרים פעם אחת שזה יותר ממה שתכנן, ומכבדים את הבחירה
            told = f"{_num(gap)} ₪" in self.last_reply
            if not told:
                s.tries["flex"] = s.turn
                return Plan(scripted=self.line("budget_above", name=p.name, price=f"{_num(p.price)} ₪ {p.per}".strip(), gap=f"{_num(gap)} ₪"), ask=self.line("budget_sure"))
            s.budget = None
        return self._close(text, sig | {"buy"})

    def _because(self, p: Product, text: str, words: set[str]) -> str:
        """הסיבה היא מה שהוא אמר שחשוב לו: מה שהעסק כתב על צורך כזה, ואם לא כתב אז מה שמדבר על זה בפרטים."""
        s = self.s
        if need := next((x for x in self._needs(text) if x not in s.used_needs), ""):
            s.used_needs.append(need)
            return self.fill(need)
        why = max((x for x in (self.fill(p.benefit), self.fill(p.details), p.fits) if x), key=lambda x: len(words & set(tokens(x))), default="")
        if not words & set(tokens(why)):
            return self._good(p) or self._fits(p)
        return self._fits(p) if why == p.fits else f"{why.rstrip('.')}."

    # ---- למה דווקא זה

    def _why_this(self, p: Product) -> str:
        """הסיבה באה ממה שהלקוח סיפר וממה שהעסק כתב. בלי אחת מהשתיים אין מה להמציא."""
        s = self.s
        need = next((self.fill(x) for x in self._needs(" . ".join(self.said)) if x not in s.used_needs), "")
        if need:
            s.used_needs.append(need)
        reason = need or self._good(p)
        told = need or any(self._means(" . ".join(self.said), m) for m in p.match)      # "בגלל מה שסיפרת לי" אומרים רק למי שסיפר
        fits = self.line("why_fits" if told else "suits_who", name=p.name, fits=p.fits.rstrip(".")) if p.fits else ""
        return " ".join(x for x in ("" if self._told(p.fits, 0.9) else fits, reason) if x) or fits

