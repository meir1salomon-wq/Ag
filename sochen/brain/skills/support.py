"""פתרון תקלות לפי עץ הצעדים של העסק. הצעדים נאמרים מילה במילה, והמודל רק מראה הבנה ועונה לשאלות."""

from __future__ import annotations

import re

from ...hebrew.patterns import rx
from .. import signals
from ..business import Problem, Step
from ..knowledge import roots, tokens
from ..plan import Plan
from .facts import fact

_LOST = rx(r"לא (?:יודעת?|רוא(?:ה|ים)|מוצאת?|מבינה?|בטוחה?|מכירה?|הבנתי|מצליחה?|הצלחתי|ברור|זוכרת?)|(?<![א-ת])(?:איפה|מאיפה|לאן|איזה|באיזה|איזו|איך|מה זה|מהו|ל?מה הכוונה|מה זאת אומרת|מה כוונתך)(?![א-ת])|התבלבלתי|מבולבלת?|"
           r"יש (?:פה |כאן |שם |לי )*(?:הרבה|מלא|המון|כמה|מיליון)(?: [א-ת]+)? ?(?:נוריות|נורות|כבלים|חוטים|קופסאות|מכשירים|כפתורים|שקעים|חורים)?")
_NOT_YET = rx(r"עוד לא|עדיין לא (?:סיימתי|הגעתי|עשיתי|מצאתי)|אני (?:הולכת?|בדרך|מגיעה?|עושה|מחפשת?|קמה?)|עוד (?:רגע|שנייה|דקה)")
# "עוד לא, זה עדיין מהבהב": המכשיר עוד עולה, וזה לא "לא עזר"
_BOOTING = rx(r"(?:עוד|עדיין) (?:לא (?:עלה|עלו|נדלק[א-ת]*|סיים|התייצב[א-ת]*|מוכן)|עולה|עולים|נדלק(?:ות|ים)?|מהבהב(?:ת|ות|ים)?|נטען|טוען|עושה|מתחמם)|(?<![א-ת])(?:זה|הוא|הן|הם) (?:עוד |עדיין )*(?:עולה|נטען|טוען|מתחיל|מהבהב(?:ת|ות|ים)?)|"
              r"^(?:לא[\s,]+)?(?:עוד לא|עדיין לא|רגע)[\s.,!]*$|עוד (?:רגע|שנייה|דקה)(?![א-ת])")
_DID = rx(r"(?:אני |אנחנו )?(?:עכשיו )?(?:מחכה|מחכים|ממתינה?)(?: עכשיו)?[\s.!]*$|(?<![א-ת])(?:זהו|מוכן|בוצע|סיימתי|הנה|עשיתי|ניתקתי|חיברתי|כיביתי|הדלקתי|בדקתי|סגרתי|פתחתי|לחצתי|הוצאתי|הכנסתי|החזרתי|החלפתי|ספרתי|מנותק|מחובר|כבוי(?:ה|ות|ים)?|נ?כב(?:ה|תה|ו)|דולק|נדלק|עלה|למעלה|גם (?:פה|שם|את זה|זה|השני|בצד הזה))(?![א-ת])")
_DOING = rx(r"(?<![א-ת])(?:מחברת?|מנתקת?|מכבה|מדליקה?|לוחצת?|מחזירה?|מוציאה?|מכניסה?|סופרת?)(?![א-ת])")
# "עדיין לא מצליח להיכנס לאינטרנט": לא הלך לאיבוד בצעד, אלא אומר שזה לא עזר
_IN_USE = rx(r"לא (?:מצליחה?|מצליחים|הצלחתי) (?:להיכנס|להתחבר|לגלוש|לעלות|לפתוח|לראות|לצפות|להזרים|לעבוד)")
# עשה את כל הצעד, ולא רק את החלק הראשון שלו
_DID_ALL = rx(r"(?:כבר |אתמול |קודם |הרגע )(?:עשיתי|ניסיתי)|עשיתי (?:כבר |את )*(?:הכול|הכל|את זה כבר|ריסט|איפוס)|(?:כיביתי|ניתקתי|הוצאתי|סגרתי)[א-ת ,]{0,24} ו(?:הדלקתי|חיברתי|החזרתי|פתחתי|הכנסתי)|"
              r"(?:חיברתי|הדלקתי|החזרתי) (?:אותו |את הנתב )?(?:חזרה|בחזרה|שוב|מחדש)|(?:אתחלתי|איפסתי|ריסטתי)(?![א-ת])")
_SINCE = rx(r"פעם ה?(?:שנייה|שלישית|רביעית|חמישית|עשירית)|כל (?:יום|הזמן|שבוע|ערב)|מהבוקר|מאתמול|שוב(?= (?:אין|נפל|התנתק|לא|פעם))|(?:כבר )?(?:שלושה ימים|יומיים|(?<!ה)(?:שבוע(?:יים)?|חודש(?:יים)?))(?! ה)")


# "ניסיתי לכבות ולהדליק את הראוטר וזה לא עזר": הצעד הזה כבר נעשה, ולא מבקשים אותו שוב
_RESTARTED = rx(r"(?:כבר |גם |אפילו )*(?:ניסיתי|עשיתי|עשינו|ניסינו)(?: [א-ת]+){0,3} (?:ל?כבות ו(?:ל?הדליק|ל?הפעיל)|ל?נתק ו(?:ל?חבר|ל?החזיר)|ל?אתחל|ל?הפעיל [א-ת ]{0,12}מחדש|ריסט(?:ארט|רט)?|איפוס|אתחול)|"
                r"(?:כיביתי|ניתקתי|הוצאתי)[א-ת ,]{0,24} ו(?:הדלקתי|חיברתי|החזרתי|הפעלתי|הכנסתי)|(?:אתחלתי|איפסתי|ריסטתי|הפעלתי מחדש|עשיתי ריסט(?:ארט|רט)?)(?![א-ת])")
_RESTART = rx(r"נאתחל|מחדש|מנתקים [^.]*מהחשמל")
_WIFI = rx(r"וויי ?פיי|ווי ?פי|וואי ?פיי|טלפון|מחשב|טלוויזיה")

# לא מוכן לעשות עוד בדיקות. לא מתווכחים, שולחים מישהו
_LIT = rx(r"(?:נורות?|נורית|נוריות|אור|אורות|לד)(?: [א-ת]+){0,3} (?:דולק(?:ת|ות|ים)?|נדלק(?:ה|ו)?|ירוק(?:ה|ות|ים)?|התחלפ(?:ה|ו)|השתנ(?:ה|תה|ו)|חזר(?:ה|ו)?)(?![א-ת])|(?:נדלק(?:ה|ו)|התחלפ(?:ה|ו)|השתנ(?:ה|תה|ו)) (?:לי |שם |פה |כאן )*(?:ה?נור|ה?אור|ה?צבע)")
_WHATS_UP = rx(r"מה (?:קורה|אמור|אמורה|אמורים|אני אמורה?)(?! (?:אם|עם (?:ה?הנחה|ה?מחיר)))|כמה זמן (?:זה|לוקח|ייקח|צריך|לחכות)|זה (?:אמור|נורמלי|תקין שזה)|למה זה לוקח")
_ENOUGH = rx(r"לא רוצה (?:לעשות|לבדוק|לנתק|להתעסק|לגעת|את כל)|(?:עשיתי|ניסיתי|בדקתי) (?:כבר )?(?:את )?(?:הכול|הכל)(?![א-ת])|אין לי (?:כוח|סבלנות|עצבים|זמן) (?:ל(?!דבר)|עכשיו ל|לזה|לשטויות)|"
              r"(?:מישהו|טכנאי)(?: כבר| פשוט)? ש?יבוא|ש?יבוא (?:כבר |לפה |לכאן |פשוט )*(?:מישהו|טכנאי)|(?:תשלחו?|תשלחי|תביאו|שיבואו?|שיגיעו?|צריכה?|רוצה|מבקשת?) (?:לי |כבר |כאן |פה |פשוט |ש?יבוא )*(?:מישהו|טכנאי|בן אדם)")
_WILL_SAY = rx(r"(?:אומרת?|אגיד|אעדכן|מעדכנת?|אודיע) לך (?:כש|ברגע|איך|אם)|(?<![א-ת])כש(?:זה|הוא|אסיים|אגיע|יהיה)")
_CANT_FIND = rx(r"לא (?:מוצאת?|רוא(?:ה|ים))|אין (?:פה|כאן|שם|לי) (?:דבר )?(?:כזה|נתב|כלום)")
# "הגעתי", "אני ליד הנתב": הגיע למקום, ועוד לא ענה על השאלה
_THERE = rx(r"^(?:אוקיי|טוב|הנה|כן|אז)?[\s,.]*(?:הגעתי|מצאתי(?: אותו| את זה| את הנתב)?|אני (?:פה|שם|כאן|לידו|ליד(?: ה?[א-ת]+)?|מול(?:ו| ה?[א-ת]+)?|עומדת? (?:ליד|מול)[א-ת ]*)|רוא(?:ה|ים) אותו)[\s.,!]*$")


# נשמע כמו שאלה, ולא מחכה לתשובה
_RHETORICAL = rx(r"(?:תגיד[יו]?(?: לי)? )?(?:מה|איך|ככה) (?:אתם )?(?:עושים|מתנהגים|מתייחסים|מתנהלים) (?:עם|ל|אל) ?(?:ה?לקוחות|אנשים)|(?:בשביל|על) מה (?:אני|אנחנו) (?:משלמת?|משלמים)|"
                 r"(?:זה )?(?:נראה|נשמע) לכם (?:הגיוני|נורמלי|סביר|בסדר)|(?:אתם|אתה|את) שואל(?:ים|ת)? אותי(?: [א-ת]+){0,3}|מה זה (?:השירות|הדבר|השטויות) (?:הזה|האלה)|איזה מין (?:שירות|דבר)|מה (?:קורה|נסגר|הולך) (?:איתכם|אצלכם|פה)|איך (?:זה )?(?:יכול להיות|ייתכן)|אתם (?:נורמליים|רציניים)|כמה אפשר|למה זה (?:תמיד|כל הזמן|שוב)")
_WHATS_WITH = rx(r"מה (?:קורה|המצב|נסגר|קרה|יש) עם ה([א-ת]+)(?: ה[א-ת]+)?(?: שלי| שלנו| אצלי| אצלנו)?(?![א-ת])")
_URGENT = rx(r"לא (?:יכולה?|יכולים|אוכל) לחכות|(?:זה|לי|לנו) (?:מאוד |ממש |ממש ממש )?דחוף|דחוף (?:לי|לנו|מאוד)|(?:צריכה?|חייבת?|צריכים) את זה (?:היום|עכשיו|דחוף|מהר)|(?:אני )?עובדת? מהבית|(?:יותר מדי|המון) זמן(?![א-ת])")
_UNCLEAR = rx(r"לא (?:מבינה?|ברור)|(?:מה|על מה) (?:זה|ה)|לא יודעת? (?:מה|על מה|למה)")
_HELPERS = roots("נותן מצליח מצליחה יכול יכולה רוצה")      # "לא נותן לי להתחבר" ו"קשה לי להתחבר" הם אותה תקלה
_DENIES = re.compile(r"(?<![א-ת])(?:לא|אין|בלי|בקושי|מסרבת?|הפסיקה?|מתקשה|קשה)((?: [א-ת]+){1,4})")
_OTHERS = rx(r"(?<![א-ת])ה?קודמ?(?:ת|ים)?(?![א-ת])|אצל(?!כם)|(?:ספק|חברה|מקום) אחרת?")
_SOME_PROBLEM = rx(r"(?<![א-ת])ה?(?:בעיה|בעיות|תקלה|תקלות|עזרה|תמיכה)(?![א-ת])")
_ABOUT = {"billing": "בירור חיוב", "late_order": "הזמנה שעוד לא הגיעה", "faulty": "משהו שקנה אצלנו לא תקין", "claim": "מקרה ביטוח. לחזור כמה שיותר מהר", "return": "החזרה או החלפה", "status": "לקוח שואל אם זה מוכן", "again": "חזר עם בעיה אחרי טיפול אצלנו", "request": "בקשה של לקוח קיים", "complaint": "תלונה של לקוח", "no_show": "חיכה, ואף אחד לא הגיע", "upgrade": "לקוח רוצה לשדרג",
          "go_on": "לקוח רוצה להמשיך למנוי", "gift": "רוצה לקנות מתנה", "group": "קבוצה גדולה. לתאם מועד", "account": "לבדוק בחשבון של הלקוח", "price": "לקוח קיים מבקש לבדוק את המחיר שלו", "lost_item": "שכח אצלנו משהו"}


class Support:
    def _find_problem(self, text: str) -> Problem | None:
        words, best, score = roots(text), None, 0
        denied = roots(" ".join(m[1] for m in _DENIES.finditer(text)))      # מה שאחרי ה"לא": "לא מניע" הוא לא "ריח מהמנוע"
        for p in self.b.problems:
            sc = 0
            for m in p.match:
                before, no, after = m.partition("לא ") if re.search(r"(?<![א-ת])לא ", m) else (m, "", "")
                if (t := roots(m)) and roots(before) <= words and (not no or (roots(after) - _HELPERS or roots(after)) <= denied):
                    sc += len(t)
            if sc > score:
                best, score = p, sc
        return best

    def _whats_with(self, text: str) -> bool:
        """"מה קורה עם האינטרנט שלי?": שואל על משהו שיש לנו עליו פתרון תקלות, ועוד לא אמר מה הבעיה."""
        m = _WHATS_WITH.search(text)
        return bool(m and any(roots(m[1]) & roots(x) for p in self.b.problems for x in p.match))

    def _problem(self) -> Problem | None:
        return next((p for p in self.b.problems if p.id == self.s.problem), None)

    def _support(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if s.stage in ("solved", "wrap", "escalate"):
            if s.stage == "solved" and signals.fixed(text) is False and self._problem():
                s.stage = "steps"
                return self._go(self._problem(), "")
            if _URGENT.search(text) and s.did("ticket") and not s.tries.get("urgent"):      # "אני לא יכול לחכות יומיים"
                s.tries["urgent"] = 1
                self.store.add_to_ticket(self.call_id, "support", f'דחוף ללקוח: "{text}"')
                return Plan(scripted=self.line("urgent_noted"), open=True)
            fresh = self._find_problem(text) if "problem" in sig else None
            if not fresh or fresh.id == s.problem:
                return self._chat(text, sig)
            s.problem, s.step, s.part, s.visited, s.already = None, -1, 0, [], []
        problem = self._problem()
        if not problem:
            return self._identify(text, sig)

        if _ENOUGH.search(text) and signals.fixed(text) is not True:
            tried = len(s.visited) > 1 or s.part or signals.fixed(text) is False
            plan = self._escalate(problem)
            plan.lead = self.line("support_enough" if tried else "support_send")      # מי שביקש טכנאי מיד עוד לא "עבר על זה מספיק"
            return plan
        step = problem.steps[s.step]
        part = step.parts[min(s.part, len(step.parts) - 1)]
        if _RHETORICAL.search(text) and not _SINCE.search(text):      # "לא, היא לא דולקת! מה אתם עושים עם הלקוחות?": התשובה היא העיקר
            rest = " ".join(_RHETORICAL.sub(" ", text).split()).strip(" ,.!?")
            if signals.yes_no(rest) is None and signals.fixed(rest) is None and not _DID.search(rest) and s.tries.get("vent", 0) < 2:
                s.tries["vent"] = s.tries.get("vent", 0) + 1
                return Plan(lead=self.line("agree_angry"), scripted=self.fill(part))
            text, sig = rest or text, sig - {"question", "lost"}
        if signals.wants_it(text) and signals.yes_no(text) is not True and not _DID.search(text):      # "אני צריך אינטרנט עובד!". לא תשובה, ולא "הסתדר"
            return Plan(lead=self.line("support_want"), scripted=" ".join(re.split(r"(?<=[.!?])\s+", self.fill(step.check or part) if s.part >= len(step.parts) - 1 else self.fill(part))[-2:]))
        if (since := _SINCE.search(text)) and s.tries.get("since", 0) < 2 and not (_DID.search(text) or "did" in sig) and signals.yes_no(text) is None:      # "זו כבר הפעם השלישית החודש!"
            s.tries["since"] = s.tries.get("since", 0) + 1
            return Plan(lead=self.line("support_since", since=since[0]) if s.tries["since"] == 1 else self.line("agree_angry"), scripted=self.fill(part))
        last = s.part >= len(step.parts) - 1
        told = self._restarted(problem, text)
        if told and step.ask and signals.yes_no(_RESTARTED.sub(" ", text).replace("לא עזר", "")) is not False and not any(self._means(text, m) for m in self._shades(step)):
            return Plan(lead=self.line("support_tried"), scripted=re.split(r"(?<=[.!?])\s+", self.fill(step.ask))[-1])      # ענה על מה שעשה, ולא על מה ששאלנו
        if step.do and not _BOOTING.search(text) and not _DID.search(text) and (back := self._correction(problem, text)):
            return self._go(problem, back)
        if step.ask and (known := next((t for words, t in step.answers for m in words if m not in ("כן", "לא") and self._means(text, m)), None)):
            return self._go(problem, known)                    # "אולי ירוק? קשה לראות" היא תשובה, גם אם נשמעה כמו שאלה
        will_say = bool(_WILL_SAY.search(text))                # "אני מנתקת אותו, ואומר לך כשזה כבה": עוד לא סיימה
        did = not will_say and ("did" in sig or bool(_DID.search(text)))
        doing = will_say or not did and bool(_DOING.search(text))
        if "what_now" in sig and not (did or doing):                    # "אז מה עושים?": אומרים שוב את מה שמבקשים ממנו, בלי ההסבר
            return Plan(scripted=" ".join(re.split(r"(?<=[.!?])\s+", self.fill(part))[-2:]))
        asks_us = signals.asks_if_ok(text)
        if asks_us:                                           # "אז זה עובד עכשיו?" שואל, ולא מודיע
            sig -= {"fixed"}
        verdict = False if "not_fixed" in sig else True if "fixed" in sig else signals.fixed(text)
        works, still = verdict is True, verdict is False       # "עדיין לא עובד" הוא לא סתם "לא"
        if verdict is None:
            verdict = signals.yes_no(text)
        if verdict is None and not (did or doing) and "question" not in sig and s.tries.get("fact", 0) < 3 and (told := fact(text)) and told.sure and len(text.split()) <= 6:      # "אני בפתח תקווה", "2012": פרט, ולא תשובה למה שביקשנו לבדוק
            s.tries["fact"] = s.tries.get("fact", 0) + 1
            s.learned.append(("עוד פרט", text.strip(" .,!")))
            return Plan(lead=self.line("noted_echo", it=told.echo) if told.echo else self.line("heard"), scripted=" ".join(re.split(r"(?<=[.!?])\s+", self.fill(part))[-1:]), again=True)
        lost = bool(sig & {"question", "lost"}) or bool(_LOST.search(text))
        if "what_now" in sig or still and _IN_USE.search(text):      # "חיברתי, מה עכשיו?"
            lost = False
        busy = doing and not still and "what_now" not in sig or last and _BOOTING.search(text) and not works
        if "question" not in sig and (not last and _NOT_YET.search(text) or step.do and busy and not s.tries.get("busy")):
            s.tries["busy"] = 1
            return Plan(scripted=self.line("hold"), wait=45.0)
        s.tries["found"] = s.tries.get("found") or int(did or doing or verdict is not None and not lost)
        if _THERE.search(text):
            return Plan(scripted=f"{self.line('support_part')} {re.split(r'(?<=[.!?])\s+', self.fill(part))[-1]}")
        if last and step.check and _WHATS_UP.search(text) and not s.tries.get("waited") and not works and not still:
            s.tries["waited"] = 1                             # עשה, ומחכה איתנו: "אז מה קורה עם הנורות?"
            return Plan(scripted=f"{self.line('support_wait')} {self.fill(step.check)}")
        if verdict is None and asks_us and step.check and not _LOST.search(text) and s.tries.get("only_you", 0) < 2:
            s.tries["only_you"], s.part = s.tries.get("only_you", 0) + 1, len(step.parts) - 1      # מהצד שלנו לא רואים. הוא יכול לבדוק
            return Plan(scripted=f"{self.line('support_only_you')} {self.fill(step.check)}")
        if verdict is None and (_LIT.search(text) or asks_us) and step.do and not _LOST.search(text) and s.tries.get("sign", 0) < 2:
            s.tries["sign"] = s.tries.get("sign", 0) + 1                               # "נדלקו נורות אחרות, זה טוב?", "אז זה עובד עכשיו?"
            return Plan(scripted=f"{self.line('support_sign') if _LIT.search(text) else ''} {self.line('support_try')}".strip())
        if lost and not works:
            return self._puzzled(problem, step, text, sig, self.fill(step.check or step.ask) if last else "")
        if not last and not works:
            if _DID_ALL.search(text) and step.do and (still or s.part < len(step.parts) - 2):      # לפני החלק האחרון פשוט ממשיכים אליו
                if still or not step.check:
                    return self._go(problem, step.next)
                s.part = len(step.parts) - 1
                return Plan(scripted=f"{self.line('support_part')} {self.fill(step.check)}")
            if still and s.tries.get("early"):                 # אומר פעם שנייה שזה לא עוזר. לא מתווכחים, ממשיכים לצעד אחר
                return self._go(problem, step.next)
            if still or verdict is not False:                  # עשה את מה שביקשנו, אז ממשיכים לחלק הבא
                s.part += 1
                s.tries |= {"early": int(still), "helped": 0, "busy": 0}
                return Plan(scripted=f"{self.line('support_more' if still else 'support_part')} {self.fill(step.parts[s.part])}",
                            sense=verdict is None and not (did or doing) and self._unclear(sig))
            if verdict is False and len(text.split()) <= 3 and not s.tries.get("stuck"):       # "לא", "לא מצליח"
                s.tries["stuck"] = 1
                return Plan(scripted=self.line("support_stuck"))
        else:
            for match, target in step.answers:
                if any(self._means(text, m, verdict) for m in match):
                    return self._go(problem, target)
            if step.do and verdict is not None:
                return self._go(problem, "solved" if verdict else step.next)
            if step.ask:
                return self._go(problem, step.next)
            if step.check and (did or doing) and s.tries.get("checked", 0) < 2:       # "לחצתי": עשה, ועוד לא אמר אם זה עזר
                s.tries["checked"] = s.tries.get("checked", 0) + 1
                return Plan(scripted=f"{self.line('support_part')} {self.fill(step.check)}")
        return self._puzzled(problem, step, text, sig, self.fill(step.check or step.ask) if last else "")

    def _restarted(self, problem: Problem, text: str) -> bool:
        """הלקוח מספר שכבר כיבה והדליק. רושמים את הצעד הזה כדבר שנעשה, כדי לא לבקש אותו שוב."""
        s = self.s
        if not (m := _RESTARTED.search(text)) or _WIFI.search(text[m.start():]) or s.step < 0:
            return False
        did = [i for i, x in enumerate(problem.steps) if x.do and _RESTART.search(x.do) and i != s.step and i not in s.visited]
        s.already += [i for i in did if i not in s.already]
        return bool(did)

    @staticmethod
    def _shades(step: Step) -> list[str]:
        """התשובות של הצעד שהן יותר מ"כן" ו"לא": צבע של נורה, חדר בבית."""
        return [m for words, _ in step.answers for m in words if not re.match(r"(?:כן|לא|יש|אין)(?![א-ת])", m)]

    def _on_step(self, text: str) -> bool:
        problem = self._problem()
        return bool(problem and (_RESTARTED.search(text) or _LIT.search(text)
                                 or any(self._means(text, m) for i in self.s.visited for m in self._shades(problem.steps[i]))))

    def _correction(self, problem: Problem, text: str) -> str | None:
        """"יש שם נורה אדומה", כשכבר עברנו הלאה: תשובה מדויקת יותר לשאלה קודמת. חוזרים למסלול שלה."""
        s = self.s
        if any(self._means(text, m) for m in self._shades(problem.steps[s.step])):
            return None
        for i in reversed([i for i in s.visited if i != s.step and problem.steps[i].ask]):
            for words, target in problem.steps[i].answers:
                if any(self._means(text, m) for m in words if m in self._shades(problem.steps[i])) and (to := problem.index(target)) is not None and to != s.step and to not in s.visited:
                    return target
        return None

    def _puzzled(self, problem: Problem, step: Step, text: str, sig: set[str], ask: str) -> Plan:
        """הלקוח שואל, לא מוצא או לא מבין. קודם ההסבר שהעסק כתב לצעד. מי שגם זה לא עזר לו לא נגרר: ממשיכים למשהו אחר."""
        s = self.s
        if "price_question" in sig and (offered := next((p for p in self.b.products if p.price and set(tokens(p.name)) <= set(tokens(step.ask))), None)):
            return Plan(scripted=f"{offered.spoken}.", ask=re.split(r"(?<=[.!?])\s+", self.fill(step.ask))[-1])      # "להוסיף לך מגדיל טווח?" "כמה זה?"
        if answer := self._known_answer(text, sig):
            return Plan(scripted=answer, ask=ask)
        lost = "lost" in sig or bool(_LOST.search(text))
        s.tries["step"] = s.tries.get("step", 0) + 1
        if s.tries.get("skips") and not s.tries.get("found") and _CANT_FIND.search(text):       # לא מוצא את המכשיר עצמו. אין מה להסביר לו איך מנתקים אותו
            return self._escalate(problem, first="support_stop")
        if lost and (hint := step.hint(s.part)) and not s.tries.get("helped"):
            s.tries["helped"] = 1
            return Plan(scripted=self.fill(hint))
        if s.tries["step"] > (1 if lost else 2):
            s.tries["skips"] = s.tries.get("skips", 0) + 1
            if s.tries["skips"] > 1:                          # פעמיים לא הסתדר. לא משאירים אדם על הברכיים מאחורי הטלוויזיה
                return self._escalate(problem, first="support_stop")
            return self._go(problem, step.next, say="support_skip")
        n = self._stage_note("help", "support")
        n.do.insert(0, f"הצעד הנוכחי: \"{self.fill(step.parts[min(s.part, len(step.parts) - 1)])}\"")
        n.facts += [x for x in (step.action, self.fill(step.hint(s.part))) if x]
        n.words = 22
        return self._llm(n, text, sig, ask=ask)

    def _identify(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        problem = self._find_problem(text)
        if "existing" in sig and "problem" not in sig and not s.unclear and (not problem or self._whats_with(text)) and _WHATS_WITH.search(text):      # "מה קורה עם האינטרנט שלי?"
            s.unclear = 1
            return Plan(scripted=f"{self.line('support_see')} {self.line('support_what')}")
        if problem and problem.steps:
            s.problem, s.stage, s.unclear, s.step, s.part, s.visited = problem.id, "steps", 0, 0, 0, [0]
            first = self.fill(problem.steps[0].parts[0])
            if self._restarted(problem, text) and not self._moment(sig):
                return Plan(lead=self.line("support_tried"), scripted=first)
            if self._moment(sig):                            # התגובה למה שסיפר תיאמר לפני הצעד, וזה מספיק
                return Plan(scripted=first)
            since = _SINCE.search(text)
            s.tries["since"] = int(bool(since))
            if _ENOUGH.search(text) and len(text.split()) <= 14:      # "אין אינטרנט, תשלחו מישהו": אומרים שאפשר, ולמה קודם בודקים
                return Plan(lead=self.line("support_first"), scripted=first)
            if since or len(text.split()) <= 12 and ("question" not in sig or _RHETORICAL.search(text)):
                return Plan(lead=self.line("support_since", since=since[0]) if since else self.line("support_start"), scripted=first)
            n = self._stage_note("empathy", "support")
            n.words = 12
            return self._llm(n, text, sig - {"question", "price_question"}, suffix=first)
        if answer := self._known_answer(text, sig):
            return self._more(answer)
        if "billing" in sig and not problem and not signals.IF.search(text):       # חיובים הסוכן לא רואה, אז אין טעם לתחקר
            return self._escalate(None, "billing")
        s.unclear += 1
        described = "problem" in sig and len(text.split()) >= 4 and not (_SOME_PROBLEM.search(text) or _OTHERS.search(text))      # כבר סיפר מה קורה, ואין לנו צעדים לזה
        if s.unclear > 2 or not self.b.problems or described:
            return self._escalate(problem)
        if "question" not in sig and not self._moment(sig):
            return Plan(scripted=f"{self.line('support_start')} {self.line('support_what')}")
        n = self._stage_note("identify", "support")
        n.do.append("תקלות מוכרות: " + ", ".join(p.name for p in self.b.problems) + ".")
        return self._llm(n, text, sig, ask=self.line("support_what"))

    def _go(self, problem: Problem, target: str, say: str = "support_next") -> Plan:
        """מעבר לצעד הבא. צעד שכבר ניסינו לא חוזר, אלא מעבירים לטיפול."""
        s = self.s
        s.tries |= {"step": 0, "early": 0, "stuck": 0, "helped": 0, "busy": 0, "checked": 0, "waited": 0, "sign": 0}
        offered = target == "solved" and any(t == "order" for _, t in problem.steps[s.step].answers)
        if target == "order":                # הפתרון הוא מוצר, והלקוח אמר כן
            s.mode, s.stage, s.outcome = "sales", "close", "lead"
            self.act("solved", problem=problem.id)
            return self._close("", set())
        if offered:                          # הצענו מוצר שפותר את זה, והלקוח ויתר. אין מה לחגוג
            s.stage, s.outcome = "wrap", s.outcome or "info"
            return self._more(self.line("support_declined"))
        if target == "solved":
            s.stage, s.outcome = "solved", "solved"
            self.act("solved", problem=problem.id)
            return Plan(scripted=" ".join(f"{self.line('support_solved')} {self.fill(problem.solved)} {self.line('anything_else')}".split()))
        i = problem.index(target) if target and target != "escalate" else s.step + 1
        while target != "escalate" and i is not None and i in s.already and i not in s.visited:      # הלקוח כבר עשה את זה לפני שהתקשר
            s.visited.append(i)
            target = problem.steps[i].next
            i = problem.index(target) if target and target != "escalate" else i + 1
        if target == "escalate" or i is None or i >= len(problem.steps) or i in s.visited:
            return self._escalate(problem, first="support_all_done" if any(problem.steps[i].do for i in s.visited) else "")
        s.step, s.part = i, 0
        s.visited.append(i)
        return Plan(scripted=f"{self.line(say)} {self.fill(problem.steps[i].parts[0])}")

    def _came_back(self) -> Plan:
        """פתחנו פנייה, ובאותה שיחה זה הסתדר. אין טעם לבקש שם וטלפון לטכנאי."""
        self.s.waiting, self.s.promised = None, False
        self.store.add_to_ticket(self.call_id, "support", "הלקוח עדכן באותה שיחה שזה הסתדר.")
        return self._go(self._problem(), "solved")

    def _escalate(self, problem: Problem | None, about: str = "", first: str = "", lead: str = "") -> Plan:
        """פותחים פנייה ואומרים מה יקרה עכשיו. ``first``: מה אומרים לפני זה, למשל שעשינו את כל מה שאפשר מרחוק."""
        s = self.s
        s.stage, s.outcome, s.promised = "escalate", "ticket", True
        if about in ("complaint", "no_show"):
            s.tries["upset"] = 1
        if not s.did("ticket"):
            self.act("ticket", problem=problem.id if problem else None)
            tried = [problem.steps[i].action for i in s.visited if problem.steps[i].do] if problem else []
            said = f"הלקוח סיפר: \"{s.topic}\". " if s.topic else ""
            self.store.open_ticket(self.b.id, {"complaint": "complaint", "no_show": "complaint", "late_order": "complaint", "faulty": "complaint", "upgrade": "callback", "go_on": "callback", "gift": "callback", "group": "callback"}.get(about, "support"),
                                   problem.name if problem else _ABOUT.get(about, "פנייה לתמיכה"),
                                   f"{said}{'כבר ניסינו: ' + ' '.join(f'({i}) {t}' for i, t in enumerate(tried, 1)) if tried else ''}".strip(), self.call_id, self.now(), s.name, s.phone)
        text = self.fill(problem.escalate) if problem and problem.escalate else self.line(f"support_{about or 'escalate'}")
        if about == "billing":
            text = f"{self.line('billing_unclear' if _UNCLEAR.search(self.said[-1]) else 'billing_sorry')} {text}"
        s.promise = text
        if first or lead:
            text = f"{lead or self.line(first)} {text}"
        if about in ("upgrade", "go_on", "gift", "group"):
            s.outcome = "lead"
        if s.name and s.phone:
            s.stage = "wrap"
            return Plan(scripted=f"{text} {self.line('anything_else')}")
        return Plan(scripted=f"{text} {self._ask('name' if not s.name else 'phone').scripted}")
