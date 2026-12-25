"""בדיקת כל משפט של המודל לפני שהוא נאמר בקול.

מודל שפה מקומי הוא דברן מצוין ועד לא אמין: הוא ימציא הנחה, יבטיח מועד שלא קיים, ויכחיש שהוא בוט.
מה שלא מופיע במידע של העסק לא יוצא מהפה.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..hebrew.parse import find_when, number_words
from .business import Business, fill
from .knowledge import stem
from .state import State

_MONEY = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:₪|ש\"ח|שקל)|₪\s*(\d[\d,]*(?:\.\d+)?)")
_MONEY_WORD = re.compile(r"₪|ש\"ח|שקל|אחוז|%|מחיר|עולה|תשלום של")
_DEAL = {"הנחה": r"הנח(?:ה|ות|ת)", "מבצע": r"מבצע(?:ים)?", "חינם": r"(?:ב?חינם|ללא (?:עלות|תשלום)|בלי (?:עלות|תשלום)|במתנה|מתנה|עלינו)",
         "זיכוי": r"זיכוי|החזר כספי|החזר מלא", "קופון": r"קופון", "הטבה": r"הטב(?:ה|ות|ת)"}
# נושאים שטעות בהם עולה לעסק כסף או תביעה: מותר לדבר עליהם רק אם הם כתובים במידע
_TOPICS = {"החזר כספי": r"כסף (?:ב)?חזרה|(?:החזר|זיכוי) (?:כספי|מלא|חלקי)|מחזיר(?:ים|ה)? (?:לך |לכם )?(?:את )?(?:ה)?כסף|(?:את )?הכסף (?:שלך )?(?:חוזר|יוחזר)",
           "אחריות": r"אחריות (?:ל|של|מלאה|יצרן)", "ביטוח": r"(?:ה)?ביטוח(?: ה)?(?:מכסה|משתתף|מחזיר)|מכוסה ב(?:ה)?ביטוח", "קנס": r"קנס|דמי ביטול",
           "תשלומים": r"(?<![א-ת])(?:ב|ל)(?:עד |כמה |\d+ |שני |שלושה )*תשלומים(?![א-ת])|(?<![א-ת])(?:לפרוס|פריסה)(?![א-ת])"}
_SCARCITY = re.compile(r"רק היום|רק (?:ל)?(?:24|עשרים וארבע) שעות|(?:נגמר|מסתיים|נסגר)(?:ת)? (?:היום|מחר|הלילה)|מקומות אחרונים|"
                       r"נשארו? (?:רק |לנו )*(?:\d+|מקום|כמה|מעט|שני|שלושה|מקומות)|הזדמנות (?:אחרונה|חד פעמית)|לפני שייגמר|המחיר (?:יעלה|עולה) (?:מחר|בקרוב)")
_DENIAL = re.compile(r"(?:אני|אנחנו) (?:ממש )?(?:לא|אינני|איני) (?:סתם )?(?:רובוט|בוט|מחשב|מכונה|תוכנה)|(?<!לא )אני (?:בן[- ]?אדם|בת[- ]?אדם|אנושית?|אדם אמיתי|אישה אמיתית|בחורה אמיתית)(?! דיגיטלי)|^לא, אני [א-ת]+,")
_SECRET = re.compile(r"מספר (?:ה)?(?:כרטיס|אשראי)|(?:ספרות|קוד) (?:ש)?בגב|CVV|תוקף (?:של )?(?:ה)?כרטיס|פרטי (?:ה)?אשראי|סיסמ[הא]|קוד (?:ה)?אימות", re.I)
_PROMISE = re.compile(r"(?:אני |אנחנו )?מבטיח(?:ה|ים)? (?:לך |לכם )?ש|(?:מאה|100) ?(?:אחוז|%) (?:ש|בטוח)|(?:ירפא|יעלים|יפתור לך) (?:את )?(?:הכאב|הבעיה)")
_BACK_SOON = re.compile(r"(?:תן|תני|תנו) לי (?:רגע|דקה|שנייה)|(?<![א-ת])אני (?:כבר )?(?:בודקת?|מחפשת?|מסתכלת?)(?: (?:את|ב|עכשיו|לך)|[,.]|$)|(?:מיד|עכשיו) ב(?:סיסטם|מערכת)")
_FOREIGN = re.compile("[\u0370-\u052F\u0600-\u06FF\u0900-\u0E7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF\u00C0-\u024F]|[א-ת][A-Za-z]{2}|[A-Za-z]{2}[א-ת]")
_NEG = re.compile(r"(?:אין|לא|בלי|אף פעם|אסור)\b")

# פעולות שהסוכן לא באמת עושה. "רגע, בודקת במערכת" נשמע טוב, ואחריו אין כלום
_FAKE = re.compile(r"(?:בודקת?|אבדוק|לבדוק|נבדוק|מסתכלת?|אסתכל)(?: [א-ת]+){0,4} (?:במערכת|במחשב|ביומן)(?![א-ת])|(?:תמתינ[יו]|תמתין|להמתין|חכ[יה]|תחכ[יוה]|לחכות) (?:לי )?(?:רגע|דקה|שני[יה]ה?|על הקו|בזמן|כמה)|(?:ה)?המתנה על הקו|"
                   r"(?:בודקת?|אבדוק|מסתכלת?|אסתכל) (?:לך |רגע |עכשיו |את זה )*(?:ב|מול ה)(?:מערכת|מחשב)|אני רואה (?:כאן |פה )?(?:במערכת|אצלי|ש)|נכנסת? למערכת|"
                   r"אני (?:אפתח|פותחת?) (?:לך )?(?:פקודה|קריאה|פנייה|הזמנה)|"
                   r"(?<![א-ת])אני (?:כבר |רק |רגע )*(?:בודקת?|מבררת?)(?![א-ת])|(?:אעקוב|עוקבת?) אחרי")

# "השעות הפנויות מגיעות מהמערכת", "אין לי מידע על כך"
_MACHINE = re.compile(r"(?<![א-ת])[ובהלכמש]{0,3}(מערכת|מערכות|אלגוריתם|מסד|מאגר|נתונים|הנחיות|תוכנתי|תוכנתתי|מודל שפה)(?![א-ת])|(?:אין|יש) (?:לי |לנו )?(?:(?:שום|את ה|עוד) ?)?(מידע)(?: נוסף)? (?:על|לגבי|בנוגע|בנושא)")

# פרטים מבקש הקוד, בזמן שלהם. המודל אוהב להמציא בדיקות: "כדי לבדוק אני צריך לדעת באיזו כתובת אתה נמצא"
_ASKS_DATA = re.compile(r"(?:באיזו|באיזה|מה|את) (?:ה)?כתובת(?: (?:שלך|שלכם|המדויקת|המלאה|אתה|את|אתם))|תעוד(?:ת|ות) (?:ה)?זהות|(?<![א-ת])ת\"ז|מספר (?:ה)?(?:לקוח|חשבון|מנוי|הזמנה|זהות)(?: שלך)?|"
                        r"תאריך (?:ה)?לידה|מה (?:ה)?(?:שם|טלפון|מספר|מייל|אימייל)(?: המלא)? שלך|איך קוראים לך|(?:השאיר|להשאיר|למסור|לתת) (?:לי )?(?:את ה)?(?:שם|פרטים|מספר|טלפון)(?: שלך)?")

# שעות פנויות אומר היומן, וקישורים שולחת המערכת. המודל לא יודע על אף אחד מהם
_LINK = re.compile(r"(?<![א-ת])[ובהלכמש]*(?:קישור|לינק)(?:ים)?(?![א-ת])")
_VACANT = re.compile(r"יש (?:לי |לנו |עוד |עדיין )*(?:מקום|מקומות|תור|תורים|שעות|שעה)(?![א-ת])|(?<![א-ת])(?:ה)?פנוי(?:ה|ים|ות)?(?![א-ת])|נשאר(?:ו)? (?:מקום|מקומות|תור)|(?:אפשר|אוכל|נוכל) לקבוע (?:לך |אותך )?(?:ל|ב)")

_CLAIMS = {
    "booked": re.compile(r"(?:קבעתי|שמרתי|שריינתי|רשמתי) (?:לך|לכם|אותך)(?! (?:הערה|את הפרטים|את זה|את המספר|שיחזרו))|(?:הפגישה|השיעור|התור|המקום) (?:נקבע|נשמר|שמור|שוריין)|נקבע לך"),
    "sent": re.compile(r"שלחתי (?:לך|לכם)|נשלח(?:ה|ו)? (?:אליך|לך)"),
    "transferred": re.compile(r"העברתי אותך|מעביר(?:ה)? אותך (?:עכשיו|כעת|ל)"),
    "cancelled": re.compile(r"ביטלתי|(?:המנוי|השירות|החוזה) (?:בוטל|מבוטל)"),
    "ticket": re.compile(r"פתחתי (?:לך )?(?:קריאה|פנייה)"),
    "refunded": re.compile(r"זיכיתי|החזרתי לך"),
}
_CLAIM_ACTIONS = {"booked": {"book"}, "sent": {"send_info", "payment_link"}, "transferred": {"transfer"},
                  "cancelled": {"cancel"}, "ticket": {"ticket", "cancel", "callback"}, "refunded": set()}


# איך הלקוח שואל על הנושאים האלה
_ASKS = {"החזר כספי": r"כסף (?:ב)?חזרה|החזר כספי|(?:להחזיר|מחזירים|תחזירו|מקבלת? חזרה) (?:לי )?(?:את )?(?:ה)?כסף|הכסף (?:שלי )?(?:חוזר|יחזור|בחזרה)|(?<![א-ת])(?:ה|ל|על |ב)?החזר(?:ים)?(?! (?:קריאה|של שיחה))(?![א-ת])",
         "אחריות": r"(?<![א-ת])(?:ה|ב|ל)?אחריות(?![א-ת])", "ביטוח": r"(?:ה)?ביטוח(?: ה[א-ת]+)? (?:מכסה|משתתף|מחזיר)|(?:דרך|מ|של )(?:ה)?(?:ביטוח|קופת חולים|קופה)(?![א-ת])",
         "קנס": r"(?<![א-ת])(?:ה)?קנס(?:ות)?(?![א-ת])|דמי ביטול",
         "תשלומים": r"(?<![א-ת])ו?(?:ב|ל)(?:עד |כמה |\d+ |שני |שלושה )*תשלומים(?![א-ת])|(?<![א-ת])(?:לפרוס|פריסה)(?![א-ת])"}


def written(b: Business) -> str:
    """כל מה שהעסק כתב, ולכן מותר לומר."""
    steps = (s for p in b.problems for s in (*(x for st in p.steps for x in (*st.parts, st.help)), p.solved, p.escalate))
    return " ".join([*b.facts(), b.about, b.cancel_policy, b.outbound_reason, b.emergencies, *b.arguments.values(), b.pitch, *b.discovery, *steps])


def unwritten(question: str, text: str) -> str:
    """הנושא הרגיש שהלקוח שואל עליו ושהעסק לא כתב עליו דבר, או ריק."""
    return next((name for name, asks in _ASKS.items() if re.search(asks, question) and not re.search(asks, text) and not re.search(_TOPICS[name], text)), "")


def _does(*roots: str) -> re.Pattern:
    """בקשה לפעולה: "לנתק", "תנתקי", "ננתק", "צריך לנתק"."""
    return re.compile(rf"(?<![א-ת])(?:ל|ת|נ|ש?ת|ש?נ|וה?)(?:{'|'.join(roots)})(?:י|ו)?(?![א-ת])")


# פעולות שמבקשים מלקוח בפתרון תקלה. המודל אוהב להמציא כאן צעדים משלו
_DO = {name: _does(*roots.split()) for name, roots in {
    "ניתוק": "נתק תק הוציא וציא", "חיבור": "חבר הכניס כניס חזיר החזיר", "כיבוי": "כבות כבה אתחל אפס", "הדלקה": "הדליק דליק הפעיל פעיל", "החלפה": "החליף חליף",
    "בדיקה": "בדוק וודא", "לחיצה": "לחוץ לחץ", "תוכנה": "התקין תקין מחוק הוריד עדכן היכנס יכנס הגדיר", "הזזה": "הזיז זיז קרב הרחיק פתוח"}.items()}


@dataclass
class Violation:
    kind: str
    detail: str
    fix: str            # הוראת תיקון למודל, בניסיון השני


class Guard:
    def __init__(self, business: Business):
        self.b = business
        text = self.base = written(business)
        self.questions = [q for q, _ in business.faq if len(q.split()) >= 3]
        self.numbers = set(number_words(text)) | {float(u) for p in business.products if (u := p.unit_price())}
        self.latin = {w.lower() for w in re.findall(r"[A-Za-z]+", text + " " + business.name)}

    def check(self, sentence: str, state: State, customer_said: str = "", now=None, facts: str = "") -> Violation | None:
        s = sentence.replace("״", '"')
        released = " ".join(state.released) + " " + facts
        allowed_text = self.base + " " + released

        if _FOREIGN.search(s):
            return Violation("script", s, "לכתוב בעברית בלבד.")
        if _DENIAL.search(s):
            return Violation("denial", s, fill("<אתה|את> לא בן אדם. אסור להכחיש שמדובר ב<נציג דיגיטלי|נציגה דיגיטלית>.", self.b.agent.gender))
        if _SECRET.search(s) and not _NEG.search(s):
            return Violation("secret", s, "אסור לבקש פרטי אשראי, סיסמה או קוד. התשלום נעשה רק בקישור מאובטח.")

        allowed = self.numbers | set(number_words(released)) | set(number_words(customer_said))
        nums = number_words(s)
        for n in nums:
            pricey = bool(_MONEY_WORD.search(s))
            if n in allowed or n <= 1 or (n <= 12 and not pricey):
                continue
            if state.phone and str(int(n)) in state.phone:
                continue
            if ":" in s and n <= 59:           # שעה נבדקת בנפרד, מול היומן
                continue
            return Violation("number", str(n), f"המספר {n:g} לא מופיע במידע. להשתמש רק במחירים ובנתונים שבמידע, או לומר שאבדוק ואחזור.")

        for name, rx in _DEAL.items():
            if (m := re.search(rf"(?<![א-ת])[ובהלכמש]?(?:{rx})(?![א-ת])", s)) and not re.search(rx, allowed_text) \
                    and not _NEG.search(s[:m.start()]) and not re.search(rx, customer_said):
                return Violation("deal", name, f"אין במידע {name}. אסור להציע אותה.")
        for name, rx in _TOPICS.items():
            if re.search(rx, s) and not re.search(rx, allowed_text):
                return Violation("topic", name, f"אין במידע שום דבר על {name}. לא לענות על זה כן או לא. לומר שבודקים עם הצוות וחוזרים עם תשובה.")
        if (m := _SCARCITY.search(s)) and m.group(0) not in allowed_text:
            return Violation("scarcity", m.group(0), "אסור ליצור לחץ זמן או מחסור שלא מופיעים במידע.")
        if _PROMISE.search(s):
            return Violation("promise", s, "לא להבטיח תוצאות. לתאר מה השירות כולל.")

        if (m := _FAKE.search(s)) and m.group(0) not in allowed_text:
            return Violation("fake_action", m.group(0), "אין מה לבדוק ברקע. לא לבקש להמתין ולא לתאר פעולה. פשוט לענות.")

        if (m := _MACHINE.search(s)) and (m[1] or m[0]) not in f"{allowed_text} {customer_said}":
            return Violation("machine", m[0], "ככה מדברת מכונה, ולא בן אדם. מה שלא ידוע אומרים כמו בן אדם: את זה אני לא יודעת, אברר.")
        if s.rstrip().endswith("?") and any(_same(s, q) for q in self.questions):
            return Violation("question", s, "זו שאלה שלקוחות שואלים, לא שאלה שלך. להגיב למה שהלקוח אמר עכשיו.")
        if state.mode == "support" and state.stage == "steps" and (extra := self._own_step(s, state)):
            return Violation("step", extra, "הצעדים כתובים מראש, ואסור להוסיף עליהם. רק לעזור בצעד שהלקוח נמצא בו עכשיו.")
        if (m := _ASKS_DATA.search(s)) and m[0] not in allowed_text:
            return Violation("asks_data", m[0], "לא לבקש מהלקוח פרטים, ולא להמציא בדיקה. רק לענות.")
        if _LINK.search(s) and not _LINK.search(allowed_text) and not _NEG.search(s) and not (state.did("payment_link") or state.did("send_info")):
            return Violation("link", s, "אין לך איך לשלוח קישור. לא להבטיח אותו.")
        for kind, rx in _CLAIMS.items():
            if rx.search(s) and not any(state.did(a) for a in _CLAIM_ACTIONS[kind]) and "?" not in s:
                return Violation("claim", kind, "עוד לא בוצעה פעולה כזאת. אסור לומר שהיא בוצעה.")

        if now and self.b.goal == "book" and not state.slots and not state.booked and _VACANT.search(s) and not _NEG.search(s) \
                and ((w := find_when(s, now)).day or w.hour is not None or w.part):
            return Violation("slot", s, "לא לומר מה פנוי ומתי. רק לענות על מה שנשאל.")
        if now and self.b.goal == "book" and state.mode == "sales" and (state.slots or state.booked):
            w = find_when(s, now)
            if w.hour is not None and w.day:
                known = [x.start for x in state.slots] + ([state.booked.start] if state.booked else [])
                if not any(w.matches(k) for k in known) and not find_when(customer_said, now).hour == w.hour:
                    options = " או ".join(state_phrases(state, now))
                    return Violation("slot", s, f"המועד הזה לא פנוי. להציע רק: {options}.")
        return None

    def free(self, sentence: str, customer_said: str = "") -> Violation | None:
        """שיחה חופשית: מותר לדבר על הכול, גם עם מספרים. אסור להמציא מחיר, להבטיח, להתחזות או לבקש פרטי אשראי."""
        s = sentence.replace("״", '"')
        if _FOREIGN.search(s):
            return Violation("script", s, "לענות בעברית בלבד")
        if _DENIAL.search(s):
            return Violation("denial", s, "אתה תוכנה, ואומר את זה בלי להתבייש")
        if _SECRET.search(s) and not _NEG.search(s):
            return Violation("secret", s, "לא מבקשים פרטי אשראי או סיסמה בטלפון")
        if _PROMISE.search(s):
            return Violation("promise", s, "לענות בלי להבטיח תוצאות")
        if _MONEY_WORD.search(s):
            known = self.numbers | set(number_words(customer_said))
            if any(n > 1 and n not in known for n in number_words(s)):
                return Violation("number", s, "לענות בלי שום מספר או מחיר. מחיר שלא ידוע, בעל העסק ישלים")
        if _BACK_SOON.search(s):
            return Violation("wait", s, "אין לך מה לבדוק עכשיו. לומר שבעל העסק ישלים, ולהתקדם")
        if self.b.path and any(rx_.search(s) for rx_ in (_CLAIMS["sent"], _LINK)):
            return Violation("claim", s, "אתה לא שולח הודעות או קישורים. לענות בלי זה")
        return None

    def _own_step(self, sentence: str, state: State) -> str:
        """פעולה שהמודל מבקש מהלקוח, ושלא כתובה בצעד הנוכחי: "ננסה לחבר אותו למחשב"."""
        problem = next((p for p in self.b.problems if p.id == state.problem), None)
        if not problem or state.step < 0:
            return ""
        step = " ".join(problem.steps[state.step].parts)
        return next((m[0] for name, does in _DO.items() if (m := does.search(sentence)) and not does.search(step)), "")

    def allowed_latin(self, word: str) -> bool:
        return word.lower() in self.latin


def state_phrases(state: State, now) -> list[str]:
    from .calendar import phrase
    return [phrase(s, now) for s in state.slots]


def _same(a: str, b: str) -> bool:
    """אותה שאלה, גם אם נוספו לה "אז" או "ו" בהתחלה."""
    x, y = ({stem(w) for w in re.findall(r"[א-ת]+", re.sub(r"^\s*(?:אז |אוקיי,? |רגע,? |ו(?=מה|איפה|איך|יש|זה|אפשר))+", "", q))} for q in (a, b))
    return len(y) >= 2 and len(x & y) >= 0.7 * len(x | y)
