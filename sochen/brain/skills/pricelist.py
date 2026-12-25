"""מחיר של דבר שלא כתוב במחירון: "כמה עולה מגבר?".

מי ששאל על מגבר ושמע "סיב 600 מגה זה 99 ₪" מבין שלא הקשיבו לו. לכן בודקים קודם על מה בדיוק הוא שאל:
אם זה משהו שהעסק לא כתב עליו, אומרים את זה ורושמים את השאלה, ואם זה כלול במחיר, אומרים שזה כלול.
"""

from __future__ import annotations

import re

from ...hebrew.parse import number_words
from ...hebrew.patterns import rx
from ..business import Product
from ..catalog import mentions
from ..knowledge import roots, tokens
from ..plan import Plan

_FILL = r"(?:לי|לנו|אצלכם|אצלך|בערך|בדיוק|בעצם|היום|זה|אתם|את|אתה|כסף|בממוצע|ממני|מאיתנו)"
_PRICE_OF = rx(rf"(?P<how>ב?כמה (?:{_FILL} )*(?:עולה|עולים|עולות|יעלה|תעלה|יעלו|לוקחים|לוקחת|גובים|תיקחו|תגבו)|(?:מה|מהו) (?:ה)?(?:מחיר|עלות|תעריף|מחירים)(?: של| על)?|(?<=את )המחיר(?: של| על))"
               rf"(?P<rest>(?: {_FILL})*(?: (?:על|עבור|בשביל))?(?: {_FILL})*) (?P<what>[^?.!,;]+)")
# כאן נגמר הדבר שעליו שאלו: "כמה עולה מגבר | אם אני לוקח גם אינטרנט"
_NOT_A_THING = rx(r"^(?:אם|כש|כדי|אלא|אחרי|לפני|בלי|עם|בשוק|באזור|האחרון|הסופי|הכולל|בפועל|באמת|בסוף|בסך|ביחד|הכו?ל|סופית)(?![א-ת])")      # "רק כמה זה עולה לי בפועל?"
_ENDS = re.compile(r" (?:אם|כש|אצלכם|אצלך|בערך|בדיוק|בסוף|בבקשה|עכשיו|היום|מחר|אבל|ו?כמה|ומה|ויש|ואפשר|ואם|או|תגידי?|לחודש|בחודש|לשנה|בשנה|לשבוע|בשבוע|ליום|לי|לנו|לך|לכם|שאתם|שראיתי|שיש)(?![א-ת]).*$")
# מילים שאומרים על כל דבר, ולא מוצר מסוים
_ANY = set(tokens("""שירות שירותים מנוי מנויים חבילה חבילות מסלול תוכנית מוצר מוצרים דבר דברים כזה כזאת כאלה האלה הזה הזאת להצטרף להתחיל להירשם לקנות להזמין לקחת לעשות לעשות
    לבוא להגיע לקבל לרכוש להיות לשלם לנסות הכול הכל משהו מה שהוא ממוצע חודש חודשי חודשית שנה שנתי שנתית שבוע שבועי יום יומי שעה דקות פעם פעמיים פעמים אחד אחת שני שניים שתיים שלושה ארבעה חמישה
    רגיל רגילה בודד בודדת ראשון ראשונה שני שנייה קטן קטנה גדול גדולה בינוני בינונית זול זולה יקר יקרה בסיסי בסיסית פשוט פשוטה מלא מלאה שלם שלמה סטנדרטי סטנדרטית
    אדם איש אישה זוג זוגי משפחה ילד ילדה ילדים אנשים מבוגר מבוגרים חברים בית הביתה מקום יותר פחות עוד גם רק הכי חדש חדשה ביותר סופי כולל מעם נוסף נוספת תוספת אופציה אפשרות
    צבע מידה גודל משלוח שליח איסוף כמות יחידה יחידות סוג סוגים דגם דגמים שלכם שלך שלו שלה אותו אותה אותם זאת זו העסק תשלום תשלומים מתחיל התחלה""" ))
# למי זה: "תספורת לילדים" היא לא "תספורת גברים". אבל "שני מבוגרים וילד" זה רק כמה באים
WHOM = rx(r"(?:ילדים|ילדות|ילדה?|תינוקות|תינוקת?|פעוטות|נוער|נערים|נערות|גברים|גבר|נשים|אישה|מבוגרים|קשישים|קשישות|גיל השלישי|כלות|כלה|חתנים|חתן|הריון|היריון|כלבים|חתולים|גורים|סטודנטים|חיילים)(?![א-ת])")
_INCLUDES = re.compile(r"(?<![א-ת])(?:כולל|כוללת|כוללים|כלול|כלולה|כלולים|יחד עם|ביחד עם)(?![א-ת])")
# "ועם הסרה?", "זה כולל התקנה?"
_WITH_IT = rx(r"^(?:ו|אז |וזה |זה |גם |המחיר )*(?:עם|כוללת?|ומה עם|מה עם|וכולל)(?: גם| את)? ?(?P<what>ה?[א-ת]{3,}(?: [א-ת]{2,}){0,2})\s*\?*$")
# "כמה עולה הבדיקה?", כשמדברים על "אבחון תקלה": כך קוראים לזה כולם. "כמה עולה מנה?" באולם אירועים: לאורח
_THE_VISIT = rx(r"^(?<![א-ת])ה(?:בדיקה|אבחון|ביקור|פגישה|תור|שיעור|ייעוץ|הגעה|טיפול|מפגש|אימון|ראשונה?)(?: הזאת| הזה| עצמה| עצמו| הזאתי)?$")
_PET = rx(r"(?:כלבה?|כלבים|כלבות|חתולה?|חתולים|חתולות|גורה?|גורים|ארנבת?|ארנבים|חיה|חיות)(?![א-ת])")
_ANIMALS = rx(r"וטרינר|חיות מחמד|בעלי חיים|מרפאת חיות|כלבים|חתולים")
_A_HEAD = rx(r"^ה?(?:מנה|ראש|אדם|בן אדם|איש|אורח|סועד)(?: אחד| אחת)?$")
_PER_HEAD = rx(r"ל(?:אורח|אדם|סועד|איש|ראש|משתתף|מנה)(?![א-ת])")
_NOT_IN = rx(r"(?<![א-ת])(?:לא|בלי|ללא|בתוספת|בנפרד)(?![א-ת])")
_MONEY = rx(r"₪|שקל|חינם|(?:בלי|ללא) (?:תוספת|עלות|תשלום|חיוב)|כלול(?:ה|ים|ות)?(?![א-ת])|מחיר|עולה|עולים|עלות|הצעה|הנחה|ריבית")
_YES_FIRST = re.compile(r"^(?:כן|לא|ברור|בטח)[,.] (?!אבל|רק|ו)")


def priced_thing(text: str) -> tuple[str, str]:
    """על מחיר של מה שאלו: (איך שאלו, על מה). "וכמה עולה לי מגבר?" הוא ("כמה עולה", "מגבר")."""
    m = _PRICE_OF.search(text)
    if not m:
        return "", ""
    what = _ENDS.sub("", f" {m['what']} ").strip(" -\"'")
    how = re.sub(rf"(?: {_FILL})+(?= )", "", re.sub(r"^ו", "", m["how"]))
    return (how, what) if what and not _NOT_A_THING.match(what) else ("", "")


_IS_FREE = rx(r"חינם|(?:ללא|בלי) (?:עלות|תשלום)")
COST = rx(r"(?<![א-ת])ה?(?:מחיר(?:ים)?|עול(?:ה|ים|ות)|עלות|תעריף)(?![א-ת])")
_COSTS = rx(r"(?:עולה|יעלה|עולים) (?:לי |לנו )?(?:כסף|משהו)|(?:צריכה?|צריכים) לשלם|משלמים|בתשלום(?![א-ת])")
# "אז זה בחינם?", "וזה עולה כסף?": בלי שום דבר אחר שעליו הוא שואל
_JUST_THIS = rx(r"^(?:(?:אז|אוקיי|רגע|סליחה|תגיד[יו]?|ו)[ ,]*)*(?:כל )?(?:זה|הכול|זאת)?(?: בעצם| באמת| לגמרי| גם)* ?(?:ב?חינם|(?:ללא|בלי) (?:עלות|תשלום)|(?:עולה|יעלה) (?:לי |לנו )?(?:כסף|משהו)|(?:צריכה?|צריכים) לשלם(?: משהו| על זה)?|משלמים(?: על זה)?|בתשלום)(?: או מה| או לא)?\s*[?.!]*$")

_OFTEN = rx(r"(?P<n>פעם|פעמיים|שלוש פעמים|ארבע פעמים|חמש פעמים|שש פעמים|[3-6] פעמים)(?: אחת)? (?:ב|ל)(?:כל )?ה?שבוע(?![א-ת])")
_TIMES = {"פעם": 1, "פעמיים": 2, "שלוש": 3, "ארבע": 4, "חמש": 5, "שש": 6}
# "פעם בשבוע זה מספיק?" לא שואל אם יש מנוי כזה
_IS_IT_ENOUGH = rx(r"(?<![א-ת])(?:יספיק|מספיק|מספיקה|יעזור|עוזר|כדאי|עדיף|מומלץ|מומלצת|תוצאות|שינוי|מרגישים|ארגיש|לראות)(?![א-ת])")


def often(text: str) -> int:
    """כמה פעמים בשבוע: "פעמיים בשבוע" הוא 2. אפס כשלא נאמר."""
    n = m["n"].split()[0] if (m := _OFTEN.search(text)) else ""
    return _TIMES.get(n) or (int(n) if n else 0)


class PriceList:
    def _how_often(self, text: str) -> str:
        """"אפשר לבוא פעם בשבוע?": המנוי שבנוי לקצב הזה, ואם אין כזה אז מה שהכי קרוב לזה."""
        n = often(text)
        if n and _IS_IT_ENOUGH.search(text):                 # "פעם בשבוע זה מספיק?": מה שבעל העסק כתב על הקצב הזה
            return self.fill(next((a for a in self.b.arguments.values() if often(a) == n), ""))
        if not n:
            return ""
        plans = [(k, p) for p in self.b.products if p.price and not p.addon and (k := often(f"{p.name}. {p.say}. {p.fits}"))]
        if not plans:
            return ""
        if exact := next((p for k, p in plans if k == n), None):
            self.s.focus = exact.id
            return f"{exact.spoken}." if "כמה" in text.split() else f"כן, {exact.spoken}."
        said = f"{_OFTEN.search(text)['n']} בשבוע"
        card = next((p for p in self.b.products if p.price and p.units > 1 and not p.monthly and not p.addon), None)
        if card and n < min(k for k, _ in plans):
            self.s.focus = card.id
            return self.line("how_often_card", often=said, card=card.at)
        near = min(plans, key=lambda x: abs(x[0] - n))[1]
        self.s.focus = near.id
        return self.line("how_often_near", often=said, plan=near.spoken)

    def _is_it_free(self, text: str) -> str:
        """"השיעור הראשון בחינם?", "זה עולה כסף?": כן או לא, ומיד המחיר עצמו."""
        s, free, costs = self.s, _IS_FREE.search(text), _COSTS.search(text)
        if not (free or costs) or s.offers_used:
            return ""
        named = self._named(text)
        if not named and _JUST_THIS.search(text):
            now = next((p for key in (s.service, s.focus, self.b.first_step if s.waiting or s.booked else "") for p in self.b.products if p.id == key and p.price is not None), None)
            if not now:                                      # עוד לא דיברנו על שום דבר מסוים
                price = self._price(text)
                return price if not price or any(p.free for p in self.b.products) else f"{'לא' if free else 'כן'}, {price}"
            named = [now]
        if len(named) != 1:
            return ""
        s.focus = named[0].id
        return f"{'כן' if named[0].free == bool(free) else 'לא'}, {named[0].spoken}."

    def _with_it(self, text: str) -> str:
        """"ועם הסרה?", "זה כולל את ההתקנה?": על מה שמדברים עליו עכשיו. מה שכתוב שהוא כלול, כלול."""
        if not (m := _WITH_IT.search(text)):
            return ""
        s, what = self.s, roots(m["what"])
        if inside := next((x for x in self._sentences() if _INCLUDES.search(x) and what <= roots(x)), ""):
            return self._once(self.fill(inside), text)
        now = next((p for key in (s.service, s.focus, s.recommended) for p in self.b.products if p.id == key and p.details), None)
        return f"{self.line('price_included')} {self.fill(now.details)}" if now and what and what <= roots(now.details) and not _NOT_IN.search(now.details) else ""

    def _other_price(self, text: str, sig: set[str]) -> Plan | None:
        """שאלו כמה עולה משהו שאין במחירון."""
        s = self.s
        if "price_question" not in sig or s.mode not in ("", "sales", "service") or s.leaving or sig & {"cancel", "billing", "problem", "discount", "obj:competitor"}:
            return None
        _, what = priced_thing(text)
        if not what or len(what.split()) > 5 or self._by_quote_named(what) or self._thing_now(what) or self._by_the_head(what):
            return None
        words = [(w, t[0]) for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}", what) if (t := tokens(w)) and not number_words(w)]
        said = [(w, t) for w, t in words if (t not in _ANY or WHOM.search(w) and not number_words(what)) and not self._patient(w)]
        if not said:
            return None
        sold = set(tokens(" ".join([self.b.category, *(f"{p.name} {p.per} {p.say} {p.unit} {p.fits} {' '.join(p.match)}" for p in self.b.products)])))
        if all(t in sold for _, t in said) or any(m.sure and not self._leftover(what, m) and not (m.one and self._for_others(what, m.one)) for m in mentions(self.b.products, what)):
            return None
        inside = next((x for p in self.b.products for x in re.split(r"(?<=[.!?])\s+", p.details)
                       if _INCLUDES.search(x) and roots(" ".join(w for w, _ in said)) <= roots(_INCLUDES.split(x, maxsplit=1)[1])), "")
        if inside:                                           # "כמה עולה הנתב?": כתוב שהוא כלול
            p = next(p for p in self.b.products if inside in p.details)
            price = "" if p.price is None or p.id in s.priced else f" {p.spoken}."
            answer = f"{self.line('price_included')} {self.fill(inside)}{price}"
            if not self._drafting():
                s.mode, s.stage = "sales" if "sales" in self.b.modes else s.mode, "discover" if s.stage in ("open", "answer") else s.stage
                return self._answered(answer, text)
        elif self._price_told(text):
            return None
        else:
            answer = self._unknown(text, self.line("price_other", what=what))
        if self._drafting():
            if s.tries.get(s.waiting or ""):                 # הוא שאל, ולא סירב לענות
                s.tries[s.waiting] -= 1
            return self._order_next(answer)
        s.mode = "sales" if "sales" in self.b.modes else s.mode
        return Plan(scripted=answer, open=True)

    def _by_quote_named(self, what: str) -> Product | None:
        """"כמה עולה עיקור לחתולה?", כשעיקור כתוב אצלנו בלי מחיר."""
        called, others = set(tokens(what)), {t for p in self.b.products if p.price is not None for t in tokens(p.name)}
        return next((p for p in self.b.products if p.price is None and called & (set(tokens(p.name)) - others)), None)

    def _thing_now(self, what: str) -> Product | None:
        """"כמה עולה הבדיקה?", "כמה עולה מנה?": שם כללי למה שמדברים עליו עכשיו."""
        s, priced = self.s, [p for p in self.b.products if p.price is not None]
        if _THE_VISIT.match(what) and (now := next((p for key in (s.service, s.recommended, s.focus) for p in priced if p.id == key), None)):
            return now
        return next((p for p in self._by_the_head(what) if p.id in (s.focus, s.recommended)), None)

    def _by_the_head(self, what: str) -> list[Product]:
        """מה שנמכר לפי אורח, כששאלו "כמה עולה מנה?"."""
        return [p for p in self.b.products if p.price is not None and not p.addon and _PER_HEAD.search(p.per)] if self.b.goal == "lead" and _A_HEAD.match(what) else []

    def _patient(self, word: str) -> bool:
        """"כמה עולה חיסון לכלב?", אצל וטרינר: בשביל מי זה, ולא משהו שלא מצאנו במחירון. אלא אם המחירון עצמו מבדיל בין כלב לחתול."""
        return bool(_PET.search(word) and _ANIMALS.search(f"{self.b.category} {self.b.about}")) and not any(_PET.search(f"{p.name} {p.fits} {p.say}") for p in self.b.products)

    def _for_others(self, text: str, p: Product) -> bool:
        """הוא שאל על ילדים, והשירות הזה כתוב לגברים (או שלא כתוב למי). על זה לא אומרים "כן"."""
        if number_words(text):
            return False
        whom = set(tokens(" ".join(m[0] for m in WHOM.finditer(text))))
        return bool(whom - set(tokens(f"{p.name} {p.fits} {p.say} {p.details} {' '.join(p.match)}")))

    def _price_told(self, text: str) -> str:
        """מה שהעסק כתב על המחיר מחוץ למחירון: "כמה עולה טסט?" כשכתוב "אתם עושים טסט? כן, 180 ₪". תשובה בלי מחיר היא לא תשובה לזה."""
        for question in (text, priced_thing(text)[1]):
            answer = self.know.answer(question) if question else ""
            if answer and self._listed_better(question, answer):
                continue
            if answer and (_MONEY.search(answer) or any(_MONEY.search(q) or "כמה" in q for q, a in self.b.faq if a == answer)):
                return self.fill(_YES_FIRST.sub("", answer))
        return ""

    def _some_of(self, asked: str) -> bool:
        """"תספורת", "אירוע": מילה שמופיעה בשם של כמה דברים במחירון."""
        thing = set(tokens(COST.sub(" ", asked)))
        return bool(thing) and sum(thing <= set(tokens(p.name)) for p in self.b.products if p.price is not None) > 1

    def _listed_better(self, asked: str, answer: str) -> bool:
        """"כמה עולה תספורת?": במחירון יש תספורת נשים ותספורת גברים, ומה שנכתב על "תספורת לילד" הוא על מישהו אחר."""
        if not self._some_of(asked):
            return False
        thing = set(tokens(COST.sub(" ", asked)))
        costs = [x for q, a in self.b.faq if a == answer for x in q.split("?") if COST.search(x)]
        return not any(set(tokens(COST.sub(" ", x))) <= thing for x in costs)

    def _leftover(self, what: str, m) -> list[str]:
        """מה עוד נאמר חוץ משם המוצר: ב"אייפון 15 יד שנייה" נשאר "יד שנייה", וב"ניקוי אבן" לא נשאר כלום אם כתוב שהניקוי כולל הסרת אבן."""
        rest, known = f"{what[:m.start]} {what[m.end:]}", set(tokens(f"{m.one.details} {m.one.fits}")) if m.one else set()
        return [w for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}", rest) if (t := tokens(w)) and t[0] not in _ANY and t[0] not in known and not number_words(w) and not self._patient(w)]
