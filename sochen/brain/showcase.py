"""A local practice call. No lead collection, callbacks, orders or transfers."""

from __future__ import annotations

import re

from ..hebrew.parse import number_words
from .business import Business
from .director import Director
from .knowledge import Knowledge
from .plan import Plan

_ROLE = re.compile(r"(?:ה)?תפקיד(?:ך|י|ה|כם)?\b|מה (?:את|עד|אט|עט|אתה) (?:בדיוק |יודעת |יכולה )?(?:עושה|לעשות|עושה פה)|מי את\b|איך .*עוזרת|עוזרת לעסק|מה היכולות")
_SHOW = re.compile(r"(?:ת|ל|מ|ק|ש)?דג[יא][מם]|הדגמ|תראי לי|דוגמ[אה]|תמכרי|תמכור לי|למכור לי|בואי נתחיל|בואי ננסה|בואי נשחק|אני הלקוח|תני דמו|כישורים")
_HELLO = re.compile(r"מה נשמע|מה שלומ|מה קורה|מה העניינים|^(?:איי|הי+|היי|שלום|אהלן|הלו|בוקר טוב|ערב טוב)$")
_END = re.compile(r"לא מעוניי?[נן]|לא תודה|עזבי אותי|אל תתקשר|אל תחזר|לא רוצה (?:עוד|להמשיך|שתתקשר|שתתקש)|תמחקי אותי|להתראות|ביי|סיימנו|תנתקי|זה הכל תודה")
_TRAVEL = re.compile("רכבת|נסיע|נוסע|טיס|אוטובוס|רעש|אלחוט|תחבורה")
_OFFICE = re.compile("משרד|עבודה|מחשב|זום|שיחות וידאו|מיקרופון")
_YES = re.compile(r"^(?:כן|בטח|יאללה|קדימה|סבבה|בשמחה|אוקיי|אוקי|בכיף|ברור|נו)(?: |$)")
_PRICE = re.compile("כמה עולה|מה המחיר|כמה זה|כמה עולות|מה העלות|מה התעריף|כמה הן עולות")
_AGAIN = re.compile("שוב|עוד פעם|לא שמעתי|לא הבנתי|תחזרי על")
_GREETING = "מצוין, תודה! רוצה לשמוע איך הייתי מוכרת לך אוזניות?"
_SKILLS = "אני עונה ללקוחות ועוזרת להם לבחור מה מתאים להם. למשל, בחנות אוזניות, הייתי שואלת קודם איפה משתמשים בהן."
_DEMO = "נניח שנכנסת לחנות אוזניות. מה חשוב לך יותר, שיחות ברורות בעבודה או שקט בנסיעות?"


class Showcase(Director):
    """State lives in State so an interruption before playback also rolls it back."""

    frequent = (_GREETING, _DEMO, _SKILLS)
    trial_price: float
    catalog: Business
    shop_faq: Knowledge

    def plan(self, text: str) -> Plan:
        s = self.s
        s.turn += 1
        self.said.append(text)
        q = " ".join(re.findall(r"[א-ת0-9]+", text))
        if _END.search(q) or q in ("מספיק", "לא רוצה", "די", "תפסיקי", "תודה זהו", "לא צריך תודה"):
            s.outcome = "not_interested"
            return Plan(scripted="בסדר, נעצור כאן. יום נעים!", end=True)
        if re.search(r"תעצרי|חכי|רק רגע|שנייה אחת", q):
            return Plan(scripted="בטח.", wait=25)
        if _AGAIN.search(q) and self.last_reply and not (_SHOW.search(q) or _ROLE.search(q)):
            return Plan(scripted=self.last_reply, again=True)
        if re.search(r"לא (?:רוצה |צריך )?(?:הדגמה|דוגמה|שתדגימי|לשמוע הדגמה)|בלי הדגמה|אל תדגימי", q):
            s.stage = "open"
            return Plan(scripted="בטח. מה מעניין אותך לדעת עליי?")
        if re.search("קישור|לינק", q) and not _SHOW.search(q):
            return Plan(scripted="אין לי אפשרות לשלוח קישור מההדגמה. אפשר לנסות שיחת מכירה כאן.")
        if re.search("במקביל|באותו זמן|בו זמנית|כמה שיחות", q):
            return Plan(scripted=self.know.exact("כמה שיחות במקביל?"))
        if re.search("מקליטה|פרטיות|נשמרת השיחה", q):
            return Plan(scripted=self.know.exact("האם את מקליטה?"))
        if _PRICE.search(q) and re.search("השירות|המערכת|הסוכן|הסוכנת|את עולה", q):
            return Plan(scripted=self.know.exact("כמה עולה השירות?"))
        if _ROLE.search(q) and not _SHOW.search(q):
            s.stage = "offered"
            return self._examples("role", _SKILLS,
                                  "התפקיד שלי הוא לברר מה הלקוח צריך, להסביר את המחיר ולטפל בהתלבטות שלו. אפשר לנסות עליי שאלה קשה.")
        if s.stage in ("open", "offered") and q in ("לא", "ממש לא", "לא עכשיו"):
            s.stage = "open"
            return Plan(scripted="בסדר. מה מעניין אותך לדעת עליי?")
        if s.stage == "studio" and re.search("אוזניות|מוצר אחר|להחליף דוגמה", q):
            s.stage = "open"
        if re.search("שפות|ללקוחות|מחייגת|לקוחות תביאי|הצלחה", q) and (answer := self.know.exact(text)):
            return Plan(scripted=answer)
        if re.search("פילאטיס|סטודיו|שיעור ניסיון", q) or s.stage == "studio":
            if _PRICE.search(q) or "ניסיון" in q:
                s.stage = "studio"
                return Plan(scripted=f"בדוגמה של הסטודיו, שיעור ניסיון עולה {self.trial_price:g} שקלים. מה נוח יותר, בוקר או ערב?")
            if s.stage == "studio" and re.search("בוקר|ערב", q):
                s.stage = "done"
                return Plan(scripted="עכשיו הייתי בודקת אילו שעות פנויות ביומן. זו רק הדגמה, לא קבענו תור.")
            if s.stage != "studio":
                s.stage = "studio"
                return Plan(scripted="ננסה שיחה בסטודיו לפילאטיס. כבר יצא לך להתאמן על מכשירים, או שזה שיעור ראשון?")
            if not _SHOW.search(q):
                return Plan(scripted=f"אפשר להתחיל בשיעור ניסיון ב־{self.trial_price:g} שקלים. בוקר או ערב?")
        if _SHOW.search(q) and (_TRAVEL.search(q) or _OFFICE.search(q)) and "אוזני" in q:
            s.stage = "needs"
            if product := self._shop(q):
                return product
        if _SHOW.search(q) or (_YES.match(q) and s.stage == "offered"):
            if s.stage == "needs":
                s.stage = "example"
                return Plan(scripted="נגיד שהמחיר יקר לך. לפני שאציע דגם זול יותר, מה הכי מפריע לך באוזניות שיש לך היום?")
            s.stage = "needs"
            return Plan(scripted=_DEMO)
        if re.search("אוזניות|דגם|שיחות עבודה|רכבת|נסיעות|אוזניו", q) and not _HELLO.fullmatch(q):
            if s.stage not in ("needs", "office", "travel"):
                s.stage = "needs"
        if _HELLO.search(q) and s.stage not in ("needs", "travel", "office"):
            if s.tries.get("hello"):
                return Plan(scripted="שמעתי את הברכה, אבל פספסתי את ההמשך. מה רצית לשאול?")
            s.tries["hello"] = 1
            s.stage = "offered"
            return Plan(scripted=_GREETING)
        if s.stage in ("needs", "travel", "office", "example") or "אוזני" in q:
            if product := self._shop(q):
                return product
        if answer := self.know.exact(text) or self.know.answer(text, rules=False):
            return Plan(scripted=answer)
        if _PRICE.search(q):
            return Plan(scripted=self.know.exact("כמה עולה השירות?"))
        if q in ("כן", "יאללה", "קדימה") and s.stage == "open":
            s.stage = "needs"
            return Plan(scripted=_DEMO)
        if re.search("לא הבנת|לא מבינה|לא שמעת|לא נכון|טעית", q):
            return Plan(scripted="פספסתי משהו. איזו מילה שמעתי לא נכון?")
        if re.search("תודה|מעולה|יפה מאוד", q):
            return Plan(scripted="בשמחה!")
        if re.search(r"^(?:יש לכם|מה הכתובת|איפה|איך מגיעים|מתי פתוח)", q):
            return Plan(scripted="אין לי את הפרט הזה בדוגמה. אפשר לחזור לשיחת המכירה?")
        if s.stage == "needs":
            return Plan(scripted="לא קלטתי מה חשוב לך יותר. שיחות או נסיעות?")
        return self._examples("unclear", "לא בטוחה שהבנתי. שאלת מה אני עושה, או רצית שאדגים?",
                              "אפשר לנסח את זה שוב בקצרה?")

    def _examples(self, key: str, first: str, second: str) -> Plan:
        index = self.s.tries.get(key, 0)
        self.s.tries[key] = index + 1
        return Plan(scripted=second if index % 2 else first)

    def _shop(self, q: str) -> Plan | None:
        s = self.s
        models = {p.id: p for p in self.catalog.products}
        office, travel = models["office"], models["travel"]
        if s.stage in models and re.search("כמה זמן.*(?:סוללה|טעינה)|חיבור|איך .*מתחבר", q):
            return Plan(scripted=models[s.stage].details)
        if re.search("אחריות|משלוח", q):
            answer = self.shop_faq.answer(q) or self.shop_faq.exact("יש אחריות?" if "אחריות" in q else "כמה עולה משלוח?")
            return Plan(scripted=answer)
        if re.search(r"תקציב|שקל|עד [0-9]|גג |מקסימום", q) or s.tries.get("budget") == s.turn - 1:
            amounts = number_words(q)
            if len(amounts) == 1 and not re.search(r"לא |שעות|דקות|חודשים|טלפון|\d{5}", q) and 0 < amounts[0] < 10000:
                budget = amounts[0]
                if budget < office.price:
                    return Plan(scripted=f"הדגם הכי זול אצלנו עולה {office.price:g} שקלים. לא הייתי מציעה לך לחרוג מהתקציב.")
                if budget < travel.price:
                    noisy = s.stage == "travel"
                    s.stage = "office"
                    tradeoff = "אבל הוא לא כולל את סינון הרעשים שרצית" if noisy else "ויש לו מיקרופון מתכוונן"
                    return Plan(scripted=f"הדגם המשרדי עולה {office.price:g} שקלים, {tradeoff}. כבל למחשב מתאים לך?")
                if s.stage == "travel":
                    return Plan(scripted=f"דגם הנסיעות מתאים לתקציב שלך. הוא עולה {travel.price:g} שקלים, כולל סינון רעשים.")
                return Plan(scripted="שני הדגמים בתקציב. איפה יהיה לך יותר שימוש באוזניות?")
        if re.search(r"\b(?:ה?יקר[הותים]*|זול[הותים]*|ה?תקציב)\b", q):
            s.tries["budget"] = s.turn
            if s.stage == "travel":
                return Plan(scripted=f"אפשר לחסוך {travel.price - office.price:g} שקלים עם הדגם המשרדי, אבל הוא עם כבל. מה התקציב שלך?")
            return Plan(scripted=f"הדגם המשרדי עולה {office.price:g} שקלים. איזה סכום נוח לך להוציא?")
        if "לא" in q.split() and not re.search(r"לא (?:ב)?(?:נסיעות|עבודה|משרד|רכבת)", q):
            return Plan(scripted="מה פחות מתאים לך, המחיר או הדגם עצמו?")
        use = re.sub(r"לא (?:ב)?(?:נסיעות|עבודה|משרד|רכבת)", "", q)
        office_use, travel_use = bool(_OFFICE.search(use)) or use in ("שיחות", "לשיחות"), bool(_TRAVEL.search(use))
        if office_use and travel_use:
            return Plan(scripted="יש דגם עם מיקרופון מתכוונן ודגם שמסנן רעשים. על מה קשה לך יותר לוותר?")
        if office_use or travel_use:
            key = "office" if office_use else "travel"
            s.stage = key
            item = models[key]
            if office_use:
                return Plan(scripted=f"הייתי הולכת על הדגם המשרדי. יש לו מיקרופון מתכוונן והוא עולה {item.price:g} שקלים. כבל למחשב מתאים לך?")
            return Plan(scripted=f"אז כדאי לשקול את דגם הנסיעות. יש לו סינון רעשים והוא עולה {item.price:g} שקלים. זה בתקציב שלך?")
        if "כבל" in q and "כן" in q.split() and s.stage == "office":
            s.stage = "done"
            return Plan(scripted="אז הדגם המשרדי מתאים. כאן הייתי מבקשת אישור להזמנה, אבל זו רק הדגמה.")
        if _PRICE.search(q):
            if s.stage in models:
                return Plan(scripted=f"{models[s.stage].name} עולות {models[s.stage].price:g} שקלים.")
            return Plan(scripted=f"אוזניות משרד עולות {office.price:g} שקלים, ואוזניות נסיעה {travel.price:g}. איפה הן ישמשו אותך יותר?")
        if s.stage in models and (_YES.match(q) or "לקנות" in q):
            s.stage = "done"
            return Plan(scripted="כאן הייתי מסכמת את הבחירה ומבקשת אישור לפני הזמנה. בהדגמה לא מתבצעת רכישה.")
        if "אוזני" in q:
            s.stage = "needs"
            return Plan(scripted="האוזניות בעיקר לעבודה או לנסיעות?")
        return None
