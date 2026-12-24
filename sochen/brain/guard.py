"""בדיקת כל משפט של המודל לפני שהוא נאמר בקול.

מודל שפה מקומי הוא דברן מצוין ועד לא אמין: הוא ימציא הנחה, יבטיח מועד שלא קיים, ויכחיש שהוא בוט.
מה שלא מופיע במידע של העסק לא יוצא מהפה.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..hebrew.parse import find_when, number_words
from .business import Business, fill
from .state import State

_MONEY = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:₪|ש\"ח|שקל)|₪\s*(\d[\d,]*(?:\.\d+)?)")
_MONEY_WORD = re.compile(r"₪|ש\"ח|שקל|אחוז|%|מחיר|עולה|תשלום של")
_DEAL = {"הנחה": r"הנח(?:ה|ות|ת)", "מבצע": r"מבצע(?:ים)?", "חינם": r"(?:ב?חינם|ללא (?:עלות|תשלום)|בלי (?:עלות|תשלום)|במתנה|מתנה|עלינו)",
         "זיכוי": r"זיכוי|החזר כספי|החזר מלא", "קופון": r"קופון", "הטבה": r"הטב(?:ה|ות|ת)"}
# נושאים שטעות בהם עולה לעסק כסף או תביעה: מותר לדבר עליהם רק אם הם כתובים במידע
_TOPICS = {"החזר כספי": r"כסף (?:ב)?חזרה|(?:החזר|זיכוי) (?:כספי|מלא|חלקי)|מחזיר(?:ים|ה)? (?:לך |לכם )?(?:את )?(?:ה)?כסף|(?:את )?הכסף (?:שלך )?(?:חוזר|יוחזר)",
           "אחריות": r"אחריות (?:ל|של|מלאה|יצרן)", "ביטוח": r"(?:ה)?ביטוח(?: ה)?(?:מכסה|משתתף|מחזיר)|מכוסה ב(?:ה)?ביטוח", "קנס": r"קנס|דמי ביטול"}
_SCARCITY = re.compile(r"רק היום|רק (?:ל)?(?:24|עשרים וארבע) שעות|(?:נגמר|מסתיים|נסגר)(?:ת)? (?:היום|מחר|הלילה)|מקומות אחרונים|"
                       r"נשארו? (?:רק |לנו )*(?:\d+|מקום|כמה|מעט|שני|שלושה|מקומות)|הזדמנות (?:אחרונה|חד פעמית)|לפני שייגמר|המחיר (?:יעלה|עולה) (?:מחר|בקרוב)")
_DENIAL = re.compile(r"(?:אני|אנחנו) (?:ממש )?(?:לא|אינני|איני) (?:סתם )?(?:רובוט|בוט|מחשב|מכונה|תוכנה)|(?<!לא )אני (?:בן[- ]?אדם|בת[- ]?אדם|אנושית?|אדם אמיתי|אישה אמיתית|בחורה אמיתית)(?! דיגיטלי)|^לא, אני [א-ת]+,")
_SECRET = re.compile(r"מספר (?:ה)?(?:כרטיס|אשראי)|(?:ספרות|קוד) (?:ש)?בגב|CVV|תוקף (?:של )?(?:ה)?כרטיס|פרטי (?:ה)?אשראי|סיסמ[הא]|קוד (?:ה)?אימות", re.I)
_PROMISE = re.compile(r"(?:אני |אנחנו )?מבטיח(?:ה|ים)? (?:לך |לכם )?ש|(?:מאה|100) ?(?:אחוז|%) (?:ש|בטוח)|(?:ירפא|יעלים|יפתור לך) (?:את )?(?:הכאב|הבעיה)")
_FOREIGN = re.compile("[\u0370-\u052F\u0600-\u06FF\u0900-\u0E7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]")
_NEG = re.compile(r"(?:אין|לא|בלי|אף פעם|אסור)\b")

# פעולות שהסוכן לא באמת עושה. "רגע, בודקת במערכת" נשמע טוב, ואחריו אין כלום
_FAKE = re.compile(r"(?:תמתינ[יו]|תמתין|להמתין|חכ[יה]|תחכ[יוה]|לחכות) (?:לי )?(?:רגע|דקה|שני[יה]ה?|על הקו|בזמן|כמה)|(?:ה)?המתנה על הקו|"
                   r"(?:בודקת?|אבדוק|מסתכלת?|אסתכל) (?:לך |רגע |עכשיו |את זה )*(?:ב|מול ה)(?:מערכת|מחשב)|אני רואה (?:כאן |פה )?(?:במערכת|אצלי|ש)|נכנסת? למערכת|"
                   r"אני (?:אפתח|פותחת?) (?:לך )?(?:פקודה|קריאה|פנייה|הזמנה)")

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


@dataclass
class Violation:
    kind: str
    detail: str
    fix: str            # הוראת תיקון למודל, בניסיון השני


class Guard:
    def __init__(self, business: Business):
        self.b = business
        text = " ".join([*business.facts(), business.about, business.cancel_policy, business.outbound_reason, business.emergencies,
                         *business.arguments.values(), business.pitch, *business.discovery, *(s for p in business.problems for s in (*(x for st in p.steps for x in st.parts), p.solved, p.escalate))])
        self.base = text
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
            return Violation("fake_action", m.group(0), "אין לך גישה למערכת ואין מה לבדוק ברקע. לא לבקש להמתין ולא לתאר פעולה. פשוט לענות.")

        if _LINK.search(s) and not _LINK.search(allowed_text) and not _NEG.search(s) and not (state.did("payment_link") or state.did("send_info")):
            return Violation("link", s, "אין לך איך לשלוח קישור. לא להבטיח אותו.")
        for kind, rx in _CLAIMS.items():
            if rx.search(s) and not any(state.did(a) for a in _CLAIM_ACTIONS[kind]) and "?" not in s:
                return Violation("claim", kind, "עוד לא בוצעה פעולה כזאת. אסור לומר שהיא בוצעה.")

        if now and self.b.goal == "book" and not state.slots and not state.booked and _VACANT.search(s) and not _NEG.search(s) \
                and ((w := find_when(s, now)).day or w.hour is not None or w.part):
            return Violation("slot", s, "לא לומר מה פנוי. את השעות הפנויות אומרת המערכת.")
        if now and self.b.goal == "book" and state.mode == "sales" and (state.slots or state.booked):
            w = find_when(s, now)
            if w.hour is not None and w.day:
                known = [x.start for x in state.slots] + ([state.booked.start] if state.booked else [])
                if not any(w.matches(k) for k in known) and not find_when(customer_said, now).hour == w.hour:
                    options = " או ".join(state_phrases(state, now))
                    return Violation("slot", s, f"המועד הזה לא פנוי. להציע רק: {options}.")
        return None

    def allowed_latin(self, word: str) -> bool:
        return word.lower() in self.latin


def state_phrases(state: State, now) -> list[str]:
    from .calendar import phrase
    return [phrase(s, now) for s in state.slots]
