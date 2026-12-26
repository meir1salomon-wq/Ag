"""סכנה: מי שמתאר מצב חירום לא צריך תור ולא מבצע. אומרים לו מיד למי להתקשר, ורק אחר כך חוזרים לעניינים.

סכנת חיים, גז, אש, ומי שמדבר על לפגוע בעצמו, מזוהים בכל עסק. מצבים שמיוחדים לעסק, כמו נפיחות עם חום,
נלקחים ממה שהוא כתב ב-emergencies, ומזוהים לפי המילים שלו. מה שהוא כתב גם קודם להוראה הכללית.
"""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from ..knowledge import roots
from ..plan import Plan

_LIFE = rx(r"(?:לא|בקושי) (?:נושמת?|נושמים|מצליחה? לנשום|יכולה? לנשום|מצליחים לנשום)|קשה (?:לי|לו|לה) (?:[א-ת]+ )?לנשום|קוצר נשימה|(?:איבדה?|מאבדת?|בלי|ללא|חסרת?) (?:את )?ה?הכרה|"
           r"(?:לחץ|לחצים|כאב|כאבים) (?:[א-ת]+ )?ב(?:תוך ה)?חזה|(?:כואב|לוחץ|דוקר|שורף) (?:לי|לו|לה|לאבא|לאמא|לאימא)(?: [א-ת]+){0,2} ב(?:תוך ה)?חזה|התקף לב|אירוע (?:לב|לבבי|מוחי)|(?<![א-ת])שבץ|(?:אני|הוא|היא|אבא|אימא|אמא|הילדה?|התינוקת?|הבן|הבת|אשתי|בעלי|אחי|אחותי) (?:(?!לא )[א-ת]+ )?(?:התעלפה?|נחנקת?|מפרכסת?|התחשמלה?)|פרכוסים|"
           r"(?:דימום|מדממת?|דם) (?:[א-ת]+ ){0,3}?(?:לא (?:נעצר|מפסיק|נגמר)|בלי הפסקה)|(?:בלעה?|שתתה|שתה) (?:[א-ת]+ ){0,2}?(?:סוללה|אקונומיקה|רעל|כדורים|חומר ניקוי|אקמול)")
# "קשה לי לנשום בשיעור", "היה לי התקף לב לפני שנה, מותר לי?": מספר על עצמו, ולא מזעיק עזרה
_HISTORY = rx(r"(?<![א-ת])(?:לפעמים|בדרך כלל|לפני (?:[א-ת]+ )?(?:שנה|שנתיים|שנים|חודש|חודשיים|חודשים|שבוע|שבועיים)|בעבר|פעם|הי(?:יתה|יה|תה|ה) (?:לי|לו|לה)|עברתי|כשאני)(?![א-ת])|הי(?:יתה|יה|תה|ה) (?:לנו|אצלנו|פה|שם)")
_CONTEXT = rx(r"(?:אימון|אימונים|שיעור|שיעורים|ריצה|מאמץ|מדרגות|אסתמה|יקר|מחיר|מחירים|שקל)(?![א-ת])")
_ANIMAL = rx(r"(?:כלב|כלבה|חתול|חתולה|גור|גורה|ארנב|תוכי)(?: שלי| שלנו)?(?![א-ת])")      # להם לא מזמינים אמבולנס
_DESPAIR = rx(r"להתאבד|(?<![א-ת])אתאבד(?![א-ת])|(?:לא|כבר לא) (?:רוצה|בא לי|יש לי כוח) (?:יותר |כבר )?(?:לחיות|להיות (?:פה|בעולם) יותר|להתעורר יותר)|אין (?:לי )?(?:כבר |יותר )?(?:כוח|רצון|חשק) (?:כבר |יותר )?לחיות|נמאס לי (?:כבר )?לחיות|(?:לשים|אשים) (?:סוף|קץ) (?:לחיים|לחיי|לעצמי)|לפגוע בעצמי|(?:רוצה|בא לי|עדיף לי) למות(?! (?:מ|על))|אין (?:לי )?(?:טעם|סיבה|בשביל מה) לחיות")
_THEN = re.compile(r"(?<![א-ת])(?:צריכים?|חייבים|יש ל|יוצאים|לצאת|פונים|לפנות|ללכת|הולכים|מתקשרים|להתקשר|לגשת|ניגשים|נוסעים|לנסוע|מיד|לא מחכים|סוגרים|לסגור|מנתקים|לנתק)")
_LEADS = re.compile(r"^(?:ו?(?:אם|כש|במקרה של|במקרה ש|במצב של|אצל) ?)?(?:יש )?")


# גז, אש ועשן: בכל עסק אותה הוראה, גם אם הוא לא חשב לכתוב אותה
_GAS = rx(r"(?:ריח (?:[א-ת]+ )?(?:של )?|דליפת |דליפה של |נזילת )גז|(?:ה)?גז (?:דולף|נוזל)|(?:דולף|נוזל) (?:לי |לנו |פה |כאן |שם )?(?:ה)?גז")
_THING = "(?:הבית|הדירה|המטבח|החדר|הבניין|הרכב|האוטו|המכונית|המנוע|התנור|הכיריים|הנתב|הראוטר|השקע|הכבל|הלוח|המכשיר|המזגן|המטען|הסוללה)"
_FIRE = rx(rf"(?:יש|פרצה|פורצת|התחילה|התפשטה|רואה|רואים) (?:[א-ת]+ ){{0,2}}?(?:שריפה|דליקה|להבות)|(?:יש|רואה|רואים|יוצאת|יצאה) (?:לי |לנו |פה |כאן |שם )?אש(?![א-ת])|"
           rf"(?:עולה|עלה|עלתה) באש|{_THING} (?:שלי |שלנו )?(?:בוער|בוערת|נשרף עכשיו|נשרפת עכשיו)")
_SMOKE = rx(r"(?:עולה|יוצא|יש|מלא|נכנס|מעלה|מוציא|מוציאה|הרבה) (?:(?!גלאי|פינת|מכונת)[א-ת]+ ){0,3}?עשן(?! (?:סיגריות|של סיגריות))|(?:מעשן|מעשנת) (?:מהמנוע|מהשקע|מהנתב)")
# "יש ריח של שרוף מהשקע", "יוצאים ניצוצות מהלוח"
_SPARKS = rx(r"(?:ריח (?:[א-ת]+ )?(?:של )?(?:שרוף|חרוך|שריפה)|ניצוצות|ניצוץ|פיצפוצים|מפצפצת?|השחירה?|שחור)(?: [א-ת]+){0,4}? ?(?:מ|ב|על |ליד )?(?:ה)?(?:שקע|שקעים|לוח ה?חשמל|ארון ה?חשמל|תקע|מפסק|חוט|חוטי|חיווט)|"
             r"(?:מהשקע|השקע|מהתקע|לוח החשמל|ארון החשמל|הלוח חשמל|הארון חשמל|המפסק)(?: [א-ת]+){0,4}? (?:ריח (?:של )?(?:שרוף|חרוך|שריפה)|ניצוצות|ניצוץ|מפצפצת?|השחירה?|שחור|מסריח)")
_SMELL = rx(r"ריח (?:[א-ת]+ ){0,2}?(?:של )?(?:שרוף|חרוך|שריפה)|ניצוצות|ניצוץ|(?:נשרף|שרוף|שרופה) (?:ה|לי |לי ה)?(?:לוח|שקע|תקע)")
_BOARD = rx(r"(?:ה)?לוח(?! שנה| מודעות)|חשמל|(?:ה)?שקע|(?:ה)?נתיך|(?:ה)?פקק|(?:ה)?ארון")          # "יש ריח שרוף ליד הלוח": לא כולם אומרים "לוח חשמל"
_WHAT_NOW = rx(r"מה (?:אני )?(?:לעשות|עושים|עושה)|להוריד|לכבות|להרים|להחזיר|לגעת|לנתק|(?:ה)?מפסק|(?:ה)?ילדים|מסוכן|בטוח|לצאת|לחכות|עדיין|מתחזק")
# סימנים שבהם לא מחכים לתור גם עם חיה (לפי הרשימה של איגוד הווטרינרים האמריקאי, AVMA)
_VETS = rx(r"וטרינר")
_PET_NOW = rx(r"(?:בלע|בלעה) (?:לי |לנו )?משהו|(?:בלע|בלעה|אכל|אכלה|לקק|ליקק|ליקקה|לעס|לעסה) (?:[א-ת]+ ){0,3}?(?:רעל|שוקולד|ענבים|צימוקים|כדור|כדורים|תרופה|תרופות|אקמול|סוללה|עצם|גרב|אקונומיקה|חומר ניקוי|מסטיק)|(?<![א-ת])(?:הורעלה?|הרעלה|נדרסה?|דרסו)(?![א-ת])|"
              r"(?:לא|בקושי) (?:נושמת?|מצליחה? לנשום|מגיבה?|זזה?(?! יותר מדי))(?![א-ת])|קשה (?:לו|לה) לנשום|קוצר נשימה|נחנקת?|(?<![א-ת])מפרכסת?(?![א-ת])|פרכוס|התעלפה?|איבדה? (?:את ה)?הכרה|(?:הכיש|נשך|נשכה) (?:[א-ת]+ ){0,2}?נחש|נחש (?:הכיש|נשך)|"
              r"(?:דימום|מדממת?|דם) (?:[א-ת]+ ){0,3}?(?:לא (?:נעצר|מפסיק|נגמר)|בלי הפסקה|המון|הרבה)|(?:בטן|הבטן) (?:[א-ת]+ ){0,3}?(?:נפוחה|התנפחה|קשה)|נפלה? מ(?:ה)?(?:חלון|מרפסת|קומה|גג)")
_SERVICE = re.compile(r"(?<![א-ת])(?:ל?תיקון|ל?איתור|לתקן|לאתר|מתקנים|מאתרים|מטפלים|לטפל|ב?בדיקת?|בודקים|גלאי)(?: [א-ת]+){0,2} $")      # "אתם מתקנים דליפת גז?" הוא מי שמחפש שירות


_OVER = rx(r"(?:כבר|עכשיו|יותר) (?:אין|לא)|אין (?:כבר|יותר)|נגמר|הפסיק|נעצר|כיבי(?:תי|נו)|כבה|ניתק(?:תי|נו)|סגר(?:תי|נו)|זה עבר|עבר (?:לי|לו|לה)|(?:הכו?ל|כבר) (?:טוב|בסדר)|אזעקת שווא")
_GOING = rx(r"יצא(?:תי|נו)|יוצאת?|יוצאים|בחוץ|התקשר(?:תי|נו)|מתקשרת?|מתקשרים|[אנ]תקשר|בדרך|הזמ(?:נתי|נו)|^(?:אוקיי|טוב|בסדר|תודה|כן|סבבה|הבנתי)")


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


def _burning(what: re.Pattern, text: str) -> bool:
    """קורה עכשיו: לא "אין ריח גז", לא "הייתה לנו שריפה לפני שנה", ולא "אתם מתקנים דליפת גז?"."""
    return any(not _DENIED.search(clause[:m.start()]) and not _SERVICE.search(clause[:m.start()]) and (not _HISTORY.search(clause) or _NOW.search(clause))
               for clause in _CLAUSE.split(text) for m in what.finditer(clause))


class Safety:
    def _danger(self, text: str, sig: set[str]) -> Plan | None:
        """המשפט האחד שאסור לטעות בו."""
        key = "despair" if _DESPAIR.search(text) else "life" if _life_now(text) else next((k for k, p in (("gas", _GAS), ("fire", _FIRE), ("smoke", _SMOKE)) if _burning(p, text)), "")
        own = self._own_emergency(text)
        if not key and (_burning(_SPARKS, text) or _burning(_SMELL, text) and _BOARD.search(f"{text} {self.b.category} {self.b.name}")):
            return self._sparks()
        if not key and not own and self.s.turn - self.s.tries.get("sparks", -9) <= 3 and _WHAT_NOW.search(text) and "price_question" not in sig:      # "מה לעשות? יש פה ילדים"
            return Plan(scripted=self.line("emergency_electric_more"), open=True, again=True)
        if not key and _VETS.search(f"{self.b.name} {self.b.category}") and _burning(_PET_NOW, text) and not (_CONTEXT.search(text) or "price_question" in sig):
            return self._pet_now(text, own)
        if not key and not own:
            return self._after_danger(text, sig) if self.s.tries.get("danger", -1) == self.s.turn - 1 else None
        self.s.tries |= {"danger": self.s.turn, **({"despair": 1} if key == "despair" else {})}
        if not self.s.did("emergency"):
            self.act("emergency")
            self.store.open_ticket(self.b.id, "callback", "תיאר מצב חירום. לוודא שהכול בסדר", text[:200], self.call_id, self.now(), self.s.name, self.s.phone)
        if own and key not in ("life", "despair"):            # ההוראה של העסק קודמת. בגז ובאש מוסיפים את המספר, אם הוא לא כתב אותו
            number = self.line("emergency_number") if key and not re.search("102|מאה ושתיים", own) else ""
            return Plan(scripted=" ".join(f"{self.line('emergency_own')} {self.fill(own)} {number}".split()), open=True, again=True)
        return Plan(scripted=" ".join(f"{self.line(f'emergency_{key}')} {self.fill(own) if key == 'life' else ''}".split()), open=True, again=True)

    def _alarm(self, text: str, title: str) -> None:
        if not self.s.did("emergency"):
            self.act("emergency")
            self.store.open_ticket(self.b.id, "callback", title, text[:200], self.call_id, self.now(), self.s.name, self.s.phone)

    def _sparks(self) -> Plan:
        """ריח שרוף או ניצוצות מהחשמל. קודם שלא ייגע ושיתנתק, ואצל מי שזה המקצוע שלו ממשיכים משם לתיקון."""
        s, said = self.s, self.line("emergency_electric")
        s.tries["sparks"] = s.turn
        self._alarm(self.said[-1], "ריח שרוף או ניצוצות מהחשמל. דחוף")
        if not (self.fixes and "sales" in self.b.modes) or s.waiting:
            return Plan(scripted=said, open=True, again=True)
        s.mode, s.stage, s.topic, s.tries["told_why"], s.tries["poor"] = "sales", "discover", s.topic or self.said[-1][:200], 1, 1
        q = self._discovery(self.said[-1])
        return Plan(scripted=said, ask=self.fill(q)) if q else self._ask("name" if not s.name else "phone", said)

    def _pet_now(self, text: str, own: str) -> Plan:
        """הכלב בלע רעל. לא תור למחר: שיגיעו עכשיו, ושהצוות ידע."""
        s = self.s
        self._alarm(text, "מקרה דחוף. חיה בסכנה")
        what = self.fill(own or self.know.answer("מה עושים אם זה דחוף? יש קבלת חירום?"))
        said = " ".join(x for x in (self.line("pet_now"), what or self.line("pet_now_go"), self.line("pet_now_not")) if x)
        s.tries["danger"], s.client = s.turn, True
        return Plan(scripted=said, open=True, again=True) if s.name and s.phone else self._ask("name" if not s.name else "phone", said)

    def _after_danger(self, text: str, sig: set[str]) -> Plan | None:
        """המשפט שאחרי: "יצאנו", "כיביתי, זה בסדר". לא מוכרים, ולא שואלים "עוד משהו?"."""
        s = self.s
        if s.tries.get("despair"):
            return Plan(scripted=self.line("despair_after"), open=True) if len(text.split()) <= 6 and sig & {"yes", "mood:happy", "bye", "no"} else None
        if _OVER.search(text):
            return Plan(scripted=self.line("danger_over"), open=True) if s.phone else self._ask("phone", self.line("danger_over"))
        if len(text.split()) <= 8 and "question" not in sig and (_GOING.search(text) or sig & {"yes", "bye", "mood:happy"}):
            return Plan(scripted=self.line("danger_go"), end="bye" in sig, open=True)
        return None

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
