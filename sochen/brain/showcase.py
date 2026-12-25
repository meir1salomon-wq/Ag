"""A local practice call. No lead collection, callbacks, orders or transfers."""

from __future__ import annotations

import re

from ..hebrew.parse import number_words
from ..kinds import kind
from .business import Business
from .director import Director
from .knowledge import Knowledge
from .plan import Plan

_ROLE = re.compile(r"(?:ה)?תפקיד(?:ך|י|ה|כם)?\b|מה (?:את|עד|אט|עט|אתה) (?:בדיוק |יודעת |יכולה )?(?:עושה|לעשות|עושה פה)|מי את\b|איך .*עוזרת|עוזרת לעסק|מה היכולות")
_SHOW = re.compile(r"(?:ת|ל|מ|ק|ש)?דג[יא][מם]|הדגמ|תראי לי|דוגמ[אה]|תמכרי|תמכור לי|למכור לי|לנסות שיחה|ננסה שיחה|בואי נתחיל|בואי ננסה|בואי נשחק|אני הלקוח|תני דמו|כישורים")
_HELLO = re.compile(r"מה נשמע|מה שלומ|מה קורה|מה העניינים|^(?:איי|הי+|היי|שלום|אהלן|הלו|בוקר טוב|ערב טוב)$")
_END = re.compile(r"לא מעוניי?[נן]|לא תודה|עזבי אותי|אל תתקשר|אל תחזר|לא רוצה (?:עוד|להמשיך|שתתקשר|שתתקש)|תמחקי אותי|להתראות|ביי|סיימנו|תנתקי|זה הכל תודה")
_TRAVEL = re.compile("רכבת|נסיע|נוסע|טיס|אוטובוס|רעש|אלחוט|תחבורה|שקט")
_OFFICE = re.compile("משרד|עבודה|מחשב|זום|שיחות|מיקרופון")
_YES = re.compile(r"^(?:כן|אני אשמח|אשמח|בשמחה|בטח|יאללה|קדימה|סבבה|אוקיי|אוקי|בכיף|ברור|נו)(?: |$)")
_PRICE = re.compile("כמה עולה|כמה יעלה|מה המחיר|כמה זה|כמה עולות|מה העלות|מה התעריף|כמה הן עולות")
_AGAIN = re.compile(r"\bשוב\b|עוד פעם|לא שמעתי|לא הבנתי|תחזרי על")
_CHANGE = re.compile(r"עסק אחר|עסק שונה|להתנהג כמו עסק|תתנהגי כמו עסק|להחליף עסק|תחליפי עסק|עסקים אחרים|דוגמה אחרת|להחליף דוגמה|מוצר אחר|משהו אחר במקום")
_DECLINE = re.compile(r"\b(?:לא|בלי|אל|עזבי)\b")
_EXPENSIVE = re.compile(r"\b(?:ה?יקר[הותים]*|זול[הותים]*|ה?תקציב)\b")
_SHOP = ("needs", "office", "travel")
_GREETING = "מצוין, תודה! רוצה לשמוע איך הייתי מוכרת לך אוזניות?"
_SKILLS = "אני עונה ללקוחות ועוזרת להם לבחור מה מתאים להם. למשל, בחנות אוזניות, הייתי שואלת קודם איפה משתמשים בהן."
_DEMO = "נניח שנכנסת לחנות אוזניות. מה חשוב לך יותר, שיחות ברורות בעבודה או שקט בנסיעות?"


class Showcase(Director):
    """State lives in State so an interruption before playback also rolls it back."""

    frequent = (_GREETING, _DEMO, _SKILLS)
    studio: Business
    studio_faq: Knowledge
    catalog: Business
    shop_faq: Knowledge

    def plan(self, text: str) -> Plan:
        s = self.s
        s.turn += 1
        self.said.append(text)
        q = " ".join(re.findall(r"[א-ת]+|[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?", text.replace("₪", " שקל ").replace("ש״ח", "שקל").replace('ש"ח', "שקל")))
        if _END.search(q) or q in ("מספיק", "לא רוצה", "די", "תפסיקי", "תודה זהו", "לא צריך תודה"):
            s.outcome = "not_interested"
            return Plan(scripted="בסדר, נעצור כאן. יום נעים!", end=True)
        if re.search(r"תעצרי|חכי|רק רגע|שנייה אחת|תהיי בשקט|תשתקי", q) or (q == "שקט בבקשה" and s.stage not in _SHOP):
            return Plan(scripted="בטח.", wait=25)
        if _AGAIN.search(q) and self.last_reply and not (_SHOW.search(q) or _ROLE.search(q) or self._destination(q)):
            return Plan(scripted=self.last_reply, again=True)
        if re.search(r"לא (?:רוצה |צריך )?(?:הדגמה|דוגמה|שתדגימי|לשמוע הדגמה)|בלי הדגמה|אל תדגימי", q):
            self._reset("open")
            return Plan(scripted="בטח. מה מעניין אותך לדעת עליי?")
        if re.search("קישור|לינק", q) and not _SHOW.search(q):
            return Plan(scripted="אין לי אפשרות לשלוח קישור מההדגמה. אפשר לנסות שיחת מכירה כאן.")
        if re.search("במקביל|באותו זמן|בו זמנית|כמה שיחות", q):
            return Plan(scripted=self.know.exact("כמה שיחות במקביל?"))
        if re.search("מקליטה|פרטיות|נשמרת השיחה", q):
            return Plan(scripted=self.know.exact("האם את מקליטה?"))
        if _PRICE.search(q) and re.search("השירות|המערכת|הסוכן|הסוכנת|את עולה", q):
            return Plan(scripted=self.know.exact("כמה עולה השירות?"))
        if re.search("שפות|ללקוחות|מחייגת|לקוחות תביאי|הצלחה", q) and (answer := self.know.exact(text)):
            return Plan(scripted=answer)

        # Explicit destinations override a generic request to demonstrate or switch.
        target = self._destination(q)
        if target and target != s.stage and not (target == "needs" and s.stage in _SHOP):
            self._reset(target)
            if target == "studio":
                return self._studio(q, entering=True)
            if target == "restaurant":
                return self._restaurant(q, entering=True)
            return self._shop(q) or Plan(scripted=_DEMO)
        if _ROLE.search(q) and not _SHOW.search(q):
            self._reset("offered")
            return self._examples("role", _SKILLS,
                                  "התפקיד שלי הוא לברר מה הלקוח צריך, להסביר את המחיר ולטפל בהתלבטות שלו. אפשר לנסות עליי שאלה קשה.")
        if s.stage == "studio":
            return self._studio(q)
        if s.stage == "restaurant":
            return self._restaurant(q)
        if s.stage in ("open", "offered") and _DECLINE.search(q):
            self._reset("open")
            return Plan(scripted="בסדר. מה מעניין אותך לדעת עליי?")
        if s.stage in _SHOP:
            if product := self._shop(q):
                return product
        if _SHOW.search(q) or (s.stage in ("open", "offered") and _YES.match(q) and not _PRICE.search(q)):
            if s.stage == "needs":
                return Plan(scripted="נתחיל במה שחשוב לך. עדיף שישמעו אותך ברור בשיחות, או שיהיה לך שקט בנסיעות?")
            self._reset("needs")
            return self._shop(q) or Plan(scripted=_DEMO)
        if _HELLO.search(q) and s.stage not in _SHOP:
            if s.tries.get("hello"):
                return Plan(scripted="שמעתי את הברכה, אבל פספסתי את ההמשך. מה רצית לשאול?")
            s.tries["hello"] = 1
            s.stage = "offered"
            return Plan(scripted=_GREETING)
        if answer := self.know.exact(text) or self.know.answer(text, rules=False):
            return Plan(scripted=answer)
        if _PRICE.search(q):
            return Plan(scripted=self.know.exact("כמה עולה השירות?"))
        if re.search("לא הבנת|לא מבינה|לא שמעת|לא נכון|טעית", q):
            return Plan(scripted="פספסתי משהו. איזו מילה שמעתי לא נכון?")
        if re.search("תודה|מעולה|יפה מאוד", q):
            return Plan(scripted="בשמחה!")
        if re.search(r"^(?:יש לכם|מה הכתובת|איפה|איך מגיעים|מתי פתוח)", q):
            return Plan(scripted="אין לי את הפרט הזה בדוגמה. אפשר לחזור לשיחת המכירה?")
        if s.stage == "needs":
            return Plan(scripted="מה עדיף לך, מיקרופון לשיחות או סינון רעשים?")
        if s.stage in ("office", "travel"):
            return Plan(scripted="מה עוד חשוב לך לדעת על הדגם, המחיר או איך הוא מתחבר?")
        return self._examples("unclear", "לא בטוחה שהבנתי. שאלת מה אני עושה, או רצית שאדגים?",
                              "אפשר לנסח את זה שוב בקצרה?")

    def _examples(self, key: str, first: str, second: str) -> Plan:
        index = self.s.tries.get(key, 0)
        self.s.tries[key] = index + 1
        return Plan(scripted=second if index % 2 else first)

    def _reset(self, stage: str) -> None:
        self.s.stage = stage
        self.s.asking = self.s.topic = ""
        self.s.budget = None

    def _destination(self, q: str) -> str:
        if re.search("לא (?:רוצה )?(?:לעבור|להחליף|עסק אחר|שתחליפי|שתתנהגי|להתנהג)|אל (?:תחליפי|תעברי)", q):
            return ""
        # Don't switch back to the rejected business in "לא אוזניות, בואי נעבור לפילאטיס".
        wanted = re.sub(r"(?:לא|בלי) (?:רוצה )?[לב]?(?:אוזניות|מסעדה|פילאטיס|סטודיו)", "", q)
        if re.search("פילאטיס|פילטיס|סטודיו|שיעור ניסיון", wanted):
            return "studio"
        if re.search("מסעדה|מסעדת|ארוחה עסקית|ארוחת טעימות", wanted):
            return "restaurant"
        if "אוזניו" in wanted or (self.s.stage in ("open", "offered", "done") and re.search("דגם|שיחות עבודה|רכבת|נסיעות", wanted)):
            return "needs"
        if _CHANGE.search(q):
            return {"studio": "restaurant", "restaurant": "needs"}.get(self.s.stage, "studio")
        return ""

    def _studio(self, q: str, entering: bool = False) -> Plan:
        products = {p.id: p for p in self.studio.products}
        trial = products["trial"]
        if answer := self.studio_faq.exact(q) or self.studio_faq.answer(q, rules=False):
            return Plan(scripted=answer)
        if re.search("פעמיים|שלוש", q) and not _DECLINE.search(q):
            return Plan(scripted=products["m8" if "פעמיים" in q else "m12"].spoken + ".")
        if "מנוי" in q or "בשבוע" in q:
            return Plan(scripted=f'{products["m8"].spoken}. {products["m12"].spoken}.')
        if _PRICE.search(q) or "ניסיון" in q:
            return Plan(scripted=f"שיעור ניסיון עולה {trial.price:g} שקלים. מה נוח יותר, בוקר או ערב?")
        if entering:
            return Plan(scripted="נעבור לסטודיו לפילאטיס. זו הפעם הראשונה שלך על מכשירים או שכבר התאמנת?")
        if _EXPENSIVE.search(q):
            return Plan(scripted=f"אפשר לנסות שיעור אחד בלי מנוי. אם גם {trial.price:g} שקלים זה יותר מדי, נעצור כאן.")
        if re.search(r"\b[בל]?(?:בוקר|ערב)\b", q) and not _DECLINE.search(q):
            return Plan(scripted="כאן הייתי בודקת מה פנוי ביומן. זו רק הדגמה, לא קבענו תור.")
        if re.search("כמה זמן|מה כולל|כמה אנשים", q):
            return Plan(scripted=trial.details)
        if re.search("ראשו|אף פעם|מתחיל|לא התאמנתי", q):
            return Plan(scripted=f"בשיעור הראשון המדריכה תראה לך איך להשתמש במכשיר. זה עולה {trial.price:g} שקלים. נוח לך בבוקר או בערב?")
        if re.search("התאמנתי|כבר|ותיק|מנוסה", q):
            return Plan(scripted="איזה קצב יתאים לך, פעמיים או שלוש בשבוע?")
        return Plan(scripted="מה מעניין אותך בסטודיו, שיעור ניסיון או מנוי?")

    def _restaurant(self, q: str, entering: bool = False) -> Plan:
        # Only fictional example menu data. No live availability or bookings.
        lunch, tasting = kind("restaurant").services
        if "איפה" in q or "כתובת" in q:
            return Plan(scripted=f'ב{kind("restaurant").area}, {kind("restaurant").address}')
        if re.search("אלרג|גלוטן|צליאק|כשר", q):
            return Plan(scripted="אין לי מידע מאומת על זה. צריך לבדוק ישירות מול המסעדה.")
        if _EXPENSIVE.search(q):
            return Plan(scripted=f'אפשר לשקול עסקית בצהריים במחיר של {lunch["price"]} שקלים לאדם, בימים ראשון עד חמישי.')
        if _DECLINE.search(q):
            return Plan(scripted="מה פחות מתאים לך, המחיר או סוג הארוחה?")
        if re.search("צהר|עסקית|טעימות|ערב", q):
            dish = tasting if re.search("טעימות|ערב", q) else lunch
            self.s.topic = dish["name"]
            return Plan(scripted=f'{dish["name"]} עולה {dish["price"]} שקלים לאדם. {dish["details"]} לכמה אנשים?')
        if self.s.topic:
            dish = next(d for d in (lunch, tasting) if d["name"] == self.s.topic)
            count = [2.0] if q in ("זוג", "לזוג", "אנחנו זוג") else number_words(q)
            if len(count) == 1 and 1 <= count[0] <= 10 and count[0].is_integer() and not re.search(r"שעה|מחר|היום|יום |שקל|דקות|[0-9]+ [0-9]+|בערב|בבוקר", q):
                return Plan(scripted=f'יחד זה יוצא {int(count[0]) * dish["price"]} שקלים. זו הדגמה, לא הוזמן שולחן.')
        if _PRICE.search(q) or "מחיר" in q:
            return Plan(scripted=f'עסקית בצהריים עולה {lunch["price"]} שקלים לאדם וארוחת טעימות עולה {tasting["price"]}.')
        if entering:
            return Plan(scripted="נעבור למסעדה לדוגמה. מה נשמע לך טוב, עסקית בצהריים או ארוחת טעימות?")
        return Plan(scripted="אפשר לבחור עסקית או ארוחת טעימות. מה מתאים לך?")

    def _shop(self, q: str) -> Plan | None:
        s = self.s
        models = {p.id: p for p in self.catalog.products}
        office, travel = models["office"], models["travel"]
        if s.stage in models and re.search("סוללה|טעינה|חיבור|איך .*מתחבר", q):
            return Plan(scripted=models[s.stage].details)
        if re.search("אחריות|משלוח", q):
            answer = self.shop_faq.answer(q) or self.shop_faq.exact("יש אחריות?" if "אחריות" in q else "כמה עולה משלוח?")
            return Plan(scripted=answer)

        choice = _preference(q, s.stage == "needs")
        # Repeated numbers are common in speech. Only deduplicate within a
        # price answer, never in the transcript or general number parser.
        if s.asking == "budget" or re.search(r"תקציב|שקל|\bשח\b|עד [0-9]|גג |מקסימום", q) or re.fullmatch(r"[0-9 ]+", q):
            # A merged objection can start with "no, that's expensive"
            # followed by the actual amount. Keep negation on any amount.
            quote = re.sub(r"^לא (?:זה )?יקר(?: לי)?(?: מאוד)? ", "", q)
            amounts = set(number_words(quote))
            if amounts and not re.search(r"שעות|דקות|חודשים|טלפון|\d{5}", q):
                if len(amounts) > 1 or _DECLINE.search(quote) or not 0 < min(amounts) < 10000:
                    s.asking = "budget"
                    return Plan(scripted="כדי שלא אציע משהו יקר מדי, מה הסכום המקסימלי בשקלים?")
                repeated = s.budget in amounts
                s.budget = amounts.pop()
                s.asking = ""
                if choice in models:
                    s.topic = choice
                if s.budget < office.price:
                    s.stage = "needs"
                    if repeated:
                        return Plan(scripted=f"הבנתי, {s.budget:g} שקלים. אין לנו אוזניות בסכום הזה. אפשר לנסות עסק אחר.")
                    return Plan(scripted=f"בסכום הזה אין לנו דגם מתאים. הכי זול עולה {office.price:g} שקלים, ולא כדאי לחרוג מהתקציב.")
                if s.budget < travel.price:
                    s.stage = "office"
                    tradeoff = "אבל בלי סינון הרעשים שרצית" if s.topic == "travel" else "עם מיקרופון מתכוונן"
                    return Plan(scripted=f"במחיר של {office.price:g} שקלים יש דגם משרדי, {tradeoff}. כבל למחשב מתאים לך?")
                if s.topic in models:
                    s.stage = s.topic
                    return Plan(scripted=f"{models[s.stage].name} בתקציב שלך. הן עולות {models[s.stage].price:g} שקלים.")
                return Plan(scripted="שני הדגמים בתקציב. מה חשוב יותר, שיחות או שקט בנסיעות?")
        if _EXPENSIVE.search(q) or (s.stage == "travel" and q == "לא"):
            s.asking = "budget"
            if s.stage == "travel":
                return Plan(scripted=f"אפשר לחסוך {travel.price - office.price:g} שקלים, אבל אז מוותרים על סינון הרעשים. מה התקציב שלך?")
            return Plan(scripted=f"הדגם המשרדי עולה {office.price:g} שקלים. איזה סכום נוח לך להוציא?")
        if choice == "both":
            return Plan(scripted="יש דגם עם מיקרופון מתכוונן ודגם שמסנן רעשים. על מה קשה לך יותר לוותר?")
        if choice:
            s.topic = choice
            item = models[choice]
            if s.budget is not None and item.price > s.budget:
                s.stage = "needs"
                return Plan(scripted=f"{item.name} עולות {item.price:g} שקלים. זה מעבר לתקציב שלך.")
            if s.stage == choice:
                if choice == "travel":
                    return Plan(scripted="בדיוק. סינון הרעשים מפחית את רעש הרקע ברכבת. המחיר מתאים לך?")
                return Plan(scripted="המיקרופון מתכוונן, ואפשר להשתיק אותו בכפתור על האוזנייה. מתאים לך חיבור בכבל?")
            s.stage = choice
            s.asking = ""
            if choice == "office":
                return Plan(scripted=f"לשיחות הייתי בוחרת בדגם המשרדי עם המיקרופון המתכוונן. הוא עולה {item.price:g} שקלים. כבל למחשב מתאים לך?")
            return Plan(scripted=f"בשביל השקט הייתי בוחרת בדגם הנסיעות עם סינון רעשים. הוא עולה {item.price:g} שקלים. זה בתקציב שלך?")
        if _DECLINE.search(q):
            if s.stage == "office" and "כבל" in q:
                if s.budget is not None and s.budget < travel.price:
                    return Plan(scripted="יש לנו רק דגם אחד בלי כבל, והוא מעבר לתקציב שלך.")
                s.stage = s.topic = "travel"
                return Plan(scripted=f"דגם הנסיעות אלחוטי ועולה {travel.price:g} שקלים. זה מתאים לתקציב?")
            return Plan(scripted="מה פחות מתאים לך, המחיר או הדגם עצמו?")
        if _PRICE.search(q):
            if s.stage in models:
                return Plan(scripted=f"{models[s.stage].name} עולות {models[s.stage].price:g} שקלים.")
            return Plan(scripted=f"אוזניות משרד עולות {office.price:g} שקלים, ואוזניות נסיעה {travel.price:g}. איפה הן ישמשו אותך יותר?")
        if s.asking == "budget":
            return Plan(scripted="כמה שקלים לכל היותר נוח לך להוציא?")
        if s.stage == "needs" and s.budget is not None and s.budget < office.price:
            if _YES.match(q) and "עסק אחר" in self.last_reply:
                self._reset("studio")
                return self._studio("", entering=True)
            return Plan(scripted="אין לנו דגם בתקציב הזה. שננסה עסק אחר?")
        if s.stage in models and (_YES.match(q) or "לקנות" in q):
            item = models[s.stage]
            self._reset("done")
            return Plan(scripted=f"אז בחרנו {item.name} במחיר של {item.price:g} שקלים. זו הדגמה בלבד, לא בוצעה רכישה.")
        return None


def _preference(q: str, choosing: bool) -> str:
    """Interpret features and use cases in the context of the two spoken options."""
    positive = re.sub(r"\b(?:לא|בלי) (?:רוצה |צריך |בשביל )?[בל]?(?:שקט|נסיעות|עבודה|משרד|רכבת|שיחות|מיקרופון|סינון רעשים)\b", "", q)
    if _DECLINE.search(positive):
        return ""
    office, travel = bool(_OFFICE.search(positive)), bool(_TRAVEL.search(positive))
    if choosing:
        office |= bool(re.search(r"\bה?ראשו(?:ן|נה)\b", positive))
        travel |= bool(re.search(r"\b(?:ה?שני(?:ה|יה)?|שיקט|שיקת)\b", positive))
    if office and travel:
        return "both"
    return "office" if office else "travel" if travel else ""
