"""סכנה: מי שמתאר מצב חירום לא צריך תור ולא מבצע. אומרים לו מיד למי להתקשר, ורק אחר כך חוזרים לעניינים.

סכנת חיים, ומי שמדבר על לפגוע בעצמו, מזוהים בכל עסק. מצבים שמיוחדים לעסק, כמו ריח גז או נפיחות עם חום,
נלקחים ממה שהוא כתב ב-emergencies, ומזוהים לפי המילים שלו.
"""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from ..knowledge import roots
from ..plan import Plan
from ..signals import detect

_LIFE = rx(r"(?:לא|בקושי) (?:נושמת?|נושמים|מצליחה? לנשום|יכולה? לנשום|מצליחים לנשום)|קשה (?:לי|לו|לה) (?:[א-ת]+ )?לנשום|קוצר נשימה|(?:איבדה?|מאבדת?|בלי|ללא|חסרת?) (?:את )?ה?הכרה|"
           r"(?:לחץ|לחצים|כאב|כאבים) (?:[א-ת]+ )?ב(?:תוך ה)?חזה|(?:כואב|לוחץ|דוקר|שורף) (?:לי|לו|לה|לאבא|לאמא|לאימא)(?: [א-ת]+){0,2} ב(?:תוך ה)?חזה|התקף לב|אירוע (?:לב|לבבי|מוחי)|(?<![א-ת])שבץ|(?:אני|הוא|היא|אבא|אימא|אמא|הילדה?|התינוקת?|הבן|הבת|אשתי|בעלי|אחי|אחותי) (?:(?!לא )[א-ת]+ )?(?:התעלפה?|נחנקת?|מפרכסת?)|פרכוסים|"
           r"(?:דימום|מדממת?|דם) (?:[א-ת]+ ){0,3}?(?:לא (?:נעצר|מפסיק|נגמר)|בלי הפסקה)|(?:בלעה?|שתתה|שתה) (?:[א-ת]+ ){0,2}?(?:סוללה|אקונומיקה|רעל|כדורים|חומר ניקוי|אקמול)")
# "קשה לי לנשום בשיעור", "היה לי התקף לב לפני שנה, מותר לי?": מספר על עצמו, ולא מזעיק עזרה
_HISTORY = rx(r"(?<![א-ת])(?:לפעמים|בדרך כלל|לפני (?:[א-ת]+ )?(?:שנה|שנתיים|שנים|חודש|חודשיים|חודשים|שבוע|שבועיים)|בעבר|פעם|הי(?:יתה|יה|תה|ה) (?:לי|לו|לה)|עברתי|כשאני)(?![א-ת])")
_CONTEXT = rx(r"(?:אימון|אימונים|שיעור|שיעורים|ריצה|מאמץ|מדרגות|אסתמה|יקר|מחיר|מחירים|שקל)(?![א-ת])")
_ANIMAL = rx(r"(?:כלב|כלבה|חתול|חתולה|גור|גורה|ארנב|תוכי)(?: שלי| שלנו)?(?![א-ת])")      # להם לא מזמינים אמבולנס
_DESPAIR = rx(r"להתאבד|(?<![א-ת])אתאבד(?![א-ת])|(?:לא|כבר לא) (?:רוצה|בא לי|יש לי כוח) (?:יותר )?לחיות|(?:לשים|אשים) (?:סוף|קץ) (?:לחיים|לחיי|לעצמי)|לפגוע בעצמי|(?:רוצה|בא לי|עדיף לי) למות(?! (?:מ|על))|אין (?:לי )?(?:טעם|סיבה|בשביל מה) לחיות")
_THEN = re.compile(r"(?<![א-ת])(?:צריכים?|חייבים|יש ל|יוצאים|לצאת|פונים|לפנות|ללכת|הולכים|מתקשרים|להתקשר|לגשת|ניגשים|נוסעים|לנסוע|מיד|לא מחכים|סוגרים|לסגור|מנתקים|לנתק)")
_LEADS = re.compile(r"^(?:ו?(?:אם|כש|במקרה של|במקרה ש|במצב של|אצל) ?)?(?:יש )?")


_CLAUSE = re.compile(r"[.,!?;\n]+|(?<![א-ת])(?:אבל|אולם|ואילו) |(?=ו(?:עכשיו|כרגע|פתאום) )")
_DENIED = re.compile(r"(?<![א-ת])(?:אין (?:לי|לו|לה|לנו|להם)|ללא|אין|לא|לא היו לי|לא היה לי)(?: שום| בכלל)? $")
_PET_SUBJECT = re.compile(r"(?:כלב[הי]?|חתול[הי]?|גור[הי]?|ארנב|תוכי)(?: שלי| שלנו)?(?: הוא| היא)? $")
_PRICE = rx(r"יקר|מחיר|מחירים|שקל")
_DURING = rx(r"באימון|בשיעור|במאמץ|בריצה|במדרגות")
_NOW = rx(r"עכשיו|כרגע|פתאום|ברגע זה")
_PERSON = rx(r"אבא|אמא|אימא|אני|הבן|הבת|הילדה?|התינוקת?|אשתי|בעלי|אחי|אחותי")


def _life_now(text: str) -> bool:
    """שלילה נבחנת ליד התסמין. תקופה, נושא ומצב נבחנים בכל פסוקית בנפרד."""
    for clause in _CLAUSE.split(text):
        for symptom in _LIFE.finditer(clause):
            before = clause[:symptom.start()]
            if _DENIED.search(before) or _PET_SUBJECT.search(before):
                continue
            if _ANIMAL.search(clause) and not _PERSON.search(clause):
                continue
            if _HISTORY.search(clause) and not _NOW.search(clause):
                continue
            if _CONTEXT.search(clause) and not _NOW.search(clause):
                # הקשר של מחיר או אימון אינו שולל אוטומטית סכנה אחרת באותו משפט.
                if symptom[0] == "התקף לב" and _PRICE.search(clause):
                    continue
                if symptom[0].startswith("קשה ") and _DURING.search(clause):
                    continue
            return True
    return False


class Safety:
    def _danger(self, text: str, sig: set[str]) -> Plan | None:
        """המשפט האחד שאסור לטעות בו."""
        key = "despair" if _DESPAIR.search(text) else "life" if _life_now(text) else ""
        own = self._own_emergency(text)
        if not key and not own and not ("emergency" in sig and self.b.emergencies):
            return None
        if not self.s.did("emergency"):
            self.act("emergency")
            self.store.open_ticket(self.b.id, "callback", "תיאר מצב חירום. לוודא שהכול בסדר", text[:200], self.call_id, self.now(), self.s.name, self.s.phone)
        if key:
            return Plan(scripted=" ".join(f"{self.line(f'emergency_{key}')} {self.fill(own) if key == 'life' else ''}".split()), open=True, again=True)
        if own and "emergency" not in sig:                    # נפיחות עם חום: אין מאיפה להתרחק
            return Plan(scripted=f"{self.line('emergency_own')} {self.fill(own)}", open=True, again=True)
        related = own or (self.b.emergencies if "emergency" in detect(self.b.emergencies) else "")
        return Plan(scripted=self.line("emergency", extra=related), open=True, again=True)

    def _own_emergency(self, text: str) -> str:
        """המשפט שהעסק כתב על מצב כזה: "בנפיחות עם חום או קושי לנשום צריך לגשת עכשיו למיון"."""
        said = roots(text)
        if _HISTORY.search(text) or _CONTEXT.search(text):
            return ""
        for rule in re.split(r"(?<=[.!])\s+", self.b.emergencies.strip()):
            when = rule[:m.start()] if (m := _THEN.search(rule)) else rule
            for case in re.split(r",| או ", when):
                need = roots(_LEADS.sub("", case.strip()))
                if need and need <= said:
                    return rule if rule.endswith((".", "!")) else f"{rule}."
        return ""
