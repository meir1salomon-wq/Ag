"""שימור לקוח: להבין את הסיבה, להציע פתרון אחד שמתאים לה, ולכבד את ההחלטה.

בקשת ביטול נרשמת תמיד. לקוח שביקש לעזוב ולא נותנים לו הוא גם בעיה חוקית וגם פרסום רע.
"""

from __future__ import annotations

from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from ..business import Offer
from ..plan import Plan
from .money import MY_CASE

_PLACES = (r"(?:ה?צפון|ה?דרום|ה?מרכז|ה?שרון|ה?גליל|ה?נגב|אילת|חיפה|ירושלים|תל אביב|באר שבע|אשדוד|אשקלון|נתניה|חולון|בת ים|ראשון|רחובות|פתח תקווה|רמת גן|גבעתיים|הרצליה|רעננה|כפר סבא|"
           r"הוד השרון|מודיעין|חדרה|עפולה|נהריה|עכו|טבריה|צפת|קריי?ת [א-ת]+|קיבוץ|מושב|יישוב|חו\"ל|אמריקה|אירופה|הורים|דירה|בית)")
# הסיבה המיוחדת קודמת לסיבה הכללית: "מצאתי יותר זול במקום אחר" הוא קודם כול מתחרה
_REASONS = {
    "pause": rx(r"פציעה|נפצעתי|ניתוח|הריון|בהיריון|לידה|ילדתי|מילואים|קיבלתי צו|נוסע|טס(?:ה|ים)?(?![א-ת])|חו\"ל|חופש|לתקופה|בינתיים|חולה|מחלה"),
    "moving": rx(rf"(?:עובר(?:ת|ים)?|עברתי|עברנו) (?:עכשיו |בקרוב |השבוע |החודש )?(?:לגור|עיר|כתובת|ל?{_PLACES})|מעבר דירה|רחוק"),
    "unhappy": rx(r"לא (?:כל כך |ממש |באמת |הכי |היה |הייתה |היו )*(?:מרוצה|מרוצים|עובד|טוב(?! לי המחיר)|אהבתי|נהנית|נהנה|משהו|נחמדה?|אדיבה?|מקצועית?|קשובה?|סבלנית?|נעימה?|הוגנת?|מתייחסים|מתייחסת?|התייחסו|התייחסה|"
                  r"חזרו אליי|חוזרים אליי|עונים|ענו לי)|שירות (?:גרוע|על הפנים|מזעזע)|תקלות|מאוכזבת?|אכזב(?:ה|תם|ו)|בעיות|איטי|מתנתק|גרוע|על הפנים|זלזול|מזלזלת?|מזלזלים|זלזלה?|צעקה? עליי|חוצפ(?:ה|נית?)|גסת?(?: רוח)?|"
                  r"יחס (?:גרוע|מזלזל|קר|לא)|נפגעתי|נעלבתי|פגעה? בי|התעלמ(?:ה|ו)|מתעלמים|נמאס|סיוט"),
    "competitor": rx(r"הצעה|מתחר|(?:חברה|ספק|סטודיו|מקום|מכון|רשת) אחרת?|(?:עובר(?:ת|ים)?|עברתי|עברנו) ל|מצאתי|נפתח(?:ה)? (?:לי |לנו |אצלי )?(?:ליד|מתחת|קרוב|סטודיו|מכון)|מציעים לי"),
    "not_using": rx(r"לא (?:כל כך |ממש |באמת )?(?:משתמש|מגיע|מנצל|מספיקה?(?= (?:להגיע|לבוא|ללכת|לנצל|להתאמן|להשתמש))|הולך|הולכת|באה|בא )|אין לי זמן|לא יוצא לי|בקושי|עמוס|לא צריכ|לא צריך|יושב שם"),
    "price": rx(r"יקר|מחיר|כסף|תקציב|זול|הוצאות|התייקר|העל(?:יתם|ו) (?:לי )?(?:את )?(?:ה)?מחיר|לשלם|משלמת? (?:יותר מדי|המון|סתם)"),
}
# "סתם", "סיבות אישיות": לא רוצה לספר, ולא חוקרים
_PRIVATE = rx(r"^(?:סתם|ככה|פשוט ככה|אין סיבה|בלי סיבה|זה אישי|סיבות? אישיות?|מסיבות? אישיות?|לא משנה|לא רוצה (?:להסביר|לפרט|להגיד))(?![א-ת])")
_FREEZE = rx(r"(?<![א-ת])(?:להקפיא|תקפיא[יו]?|הקפאה|הקפאת|לעצור לתקופה|הפסקה)(?![א-ת])")
_HOW_LONG = rx(r"(?<![א-ת])(?:כמה|מתי|איך|לכמה|מה|למה)(?![א-ת])")
_HOW = rx(r"איך (?:זה|את זה|זאת|עושים|מתקדמים|התהליך)|מה (?:צריך|צריכים|עושים|התהליך)|תהליך")
_DATE = rx(r"(?:ב|ל|עד |סוף |תחילת |אמצע |במהלך )(?:ה)?(?:חודש|שבוע|ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר|קיץ|חגים)(?: הבא| הקרוב)?(?![א-ת])|בעוד [א-ת]+")
_IS_IT_FREE = rx(r"בחינם|חינם|(?:בלי|ללא) (?:שום )?(?:תשלום|עלות)|לא (?:עולה|משלמ|צריך לשלם)")      # "אז כל זה בחינם?" "כן"
_FREE = rx(r"(?:בלי|ללא) (?:שום )?(?:תשלום|עלות)|לא משלמים|בחינם|לא עולה")
_COSTS = rx(r"עול(?:ה|ים) (?:לי )?(?:כסף|משהו|לי)|בתשלום|צריך לשלם|(?:יש|יהיו|אין)(?: לזה| על זה| פה| כאן)?(?: איזה| איזשהן| עוד)? (?:עלויות|עלות|תשלום|תשלומים|דמי)|תשלום על|משלמים על|כמה זה עולה|בחינם|יחייבו|תחייבו|חיוב")
_READY_BY = rx(r"(?:יהיה|תהיה|יהיו|יספיק|תספיקו|להספיק) (?:[א-ת]+ ){0,2}?(?:מוכן|מוכנה|מחובר|מסודר|לפני|עד|בזמן)|מתי ה?[א-ת]+ (?:יכולה?|יבואו?|תבוא|מגיעה?|יגיע|תגיע)")
_SPAN = r"(?:שבועיים|שלושה שבועות|חודש וחצי|חודשיים|שלושה חודשים|ארבעה חודשים|חמישה חודשים|חצי שנה|שנה)"
_LONGER = rx(rf"(?:אפשר|צריכה?|רוצה|תנו לי|עדיף|ומה עם|יש) (?:גם |עד |להקפיא |לעשות |את זה |ל)*(?:{_SPAN}|יותר(?! זול))|(?:חודש|שבוע|זה) (?:זה )?(?:ממש )?לא (?:מספיק|יספיק)|יותר (?:מחודש|משבוע|זמן|מזה)|לתקופה (?:יותר )?ארוכה")
# כבר נרשם ביטול, והוא מתחרט או רוצה לחשוב
_HOLD_ON = rx(r"(?<![א-ת])(?:נשקול|אשקול|אחשוב|נחשוב|לחשוב על זה|אדבר עם|נדבר עם|אתייעץ|להתייעץ|אולי (?:לא|אשאר|נשאר)|בעצם (?:לא|אשאר|נשאר)|תעצר[יו]?|תעצור|רגע לא|התחרטתי|חזרתי בי|תשאיר[יו]? את זה)(?![א-ת])|(?:אל|לא) (?:ת|ל)בטל[יו]?|(?:לא|בלי) (?:לסגור|סופי)")
# "המחיר ששם קבוע?" "רק להתחלה", "לא שאלתי"
_FOR_NOW = rx(r"להתחלה|בהתחלה|חצי שנה|שלושה חודשים|מבצע|אחר כך|אחרי זה|לא (?:יודעת?|בטוחה?|בדקתי|שאלתי|אמרו|ברור)|נראה לי")
# "לא" שהוא תשובה ל"להישאר, או לבטל?", ולא תחילתו של משפט אחר: "לא ענו לי בטלפון", "לא מספיק"
_PLAIN_NO = rx(r"^(?:אה+[, ]*|אממ*[, ]*|טוב[, ]*|אוקיי[, ]*|אז )*(?:ממש )?(?:לא|אין|שלילי|עזוב|עזבי)(?:[, ]+(?:לא|תודה|ממש|באמת|רוצה|מעוניינת?|צריך|צריכה|מתאים|לי|בשבילי|זה|עוזר|משנה|שווה|להישאר))*[\s.!]*$")
_NICE = rx(r"^(?:אה+[, ]*|וואו[, ]*|או+[, ]*)?(?:וואלה|באמת|יפה|נחמד|מעניין|לא רע|וואו|אשכרה|רציני)(?: מאוד| דווקא)?[\s.!]*$")
_THINK = rx(r"(?<![א-ת])(?:נשקול|אשקול|אחשוב|נחשוב|לחשוב|אדבר עם|נדבר עם|לדבר עם|אתייעץ|נתייעץ|להתייעץ|אבדוק|נבדוק)(?![א-ת])")
_WITH_SOMEONE = rx(r"(?<![א-ת])(?:(?:א|נ|ל)דבר עם|(?:את|נת|להת)ייעץ)(?![א-ת])")
_HAVENT = rx(r"^(?:אה+[, ]*|כן[, ]*|פשוט )?אין לי(?![א-ת])")
_NEED_TIME = rx(r"(?:תנ[יו]|תן) לי|(?:צריכה?|רוצה|אני) (?:רגע |קצת |עוד |יותר )*(?:לחשוב|זמן|להחליט|לעכל)|אחשוב|נחשוב|(?:עדיין|עוד) (?:לא )?(?:מחליט|החלטתי|החלטנו|מתלבט|חושב)|לא (?:החלטתי|החלטנו)|"
                r"אחזור אלי|נחזור אלי|אתקשר אלי|(?:אעדכן|אודיע|אגיד לך|אגיד לכם|אחליט|נחליט)(?![א-ת])")
_SEND_IT = rx(r"^(?:(?:כן|טוב|אוקיי|בסדר|יאללה|אז|סבבה|מעולה|אפשר|בבקשה|אולי)[, ]+)*(?:תשלח[יו]?|שלח[יו]?|לשלוח|אשמח|אפשר)(?![א-ת])")
_INSISTS = rx(r"פשוט (?:ת)?בטל|רק (?:ל)?בטל|תבטלו? (?:לי )?(?:את זה |את המנוי |בבקשה )?(?:ו)?(?:זהו|כבר|עכשיו|ודי|וזהו)|בטל[יו]? (?:ו)?(?:זהו|די|כבר|עכשיו)|"
                      r"לא (?:רוצה|מעוניינת?) (?:לשמוע|הצעות|להישאר|כלום)|החלטתי|סופית?|בלי (?:הצעות|שכנועים|משחקים)|תבטלי? (?:ו)?די")
_OUT = rx(r"(?<![א-ת])(?:ת|ל|נ|א)בטלי?ו?(?![א-ת])|(?<![א-ת])ביטול|להתנתק|לעזוב|(?<![א-ת])(?:ת|ל)נתקי?ו?(?![א-ת])|(?<![א-ת])(?:ת|ל)סגו?רי?ו? (?:לי )?(?:את )?(?:זה|המנוי|החשבון|הקו)")
_STAY = rx(r"להשאיר|להישאר|נשאר(?:ת|ים)?|תשאיר|תשאירי|תשאירו|נמשיך|ממשיכה?|(?<![א-ת])ת(?:עש[וי]|פעיל[יו]?)(?![א-ת])|תקפיא|להקפיא|בואי? ננסה|ניתן לזה")
_WRITTEN = rx(r"(?:לראות|לקבל|לקרוא|רוצה|תשלחו?|תשלחי|שלחו?|אפשר) (?:לי |לנו )?(?:את )?(?:כל )?(?:ה)?(?:פרטים|תנאים|הצעה|זה)(?: ה?[א-ת]+)?(?: של ההצעה)?(?: בכתב| במייל| בהודעה| בווטסאפ)|(?:לראות|לקבל|לקרוא) (?:קודם )?(?:את )?(?:כל )?ה(?:פרטים|תנאים|הצעה)|(?<![א-ת])בכתב(?![א-ת])")
_SENSED = {"obj:price": "price", "obj:competitor": "competitor", "obj:cheaper": "competitor", "obj:time": "not_using"}      # מה שהמודל הבין, בשפה של השימור
_REASON_NAMES = {"price": "המחיר", "not_using": "לא משתמשים בשירות", "moving": "מעבר דירה או מרחק", "unhappy": "חוסר שביעות רצון",
                 "competitor": "הצעה של מישהו אחר", "pause": "הפסקה זמנית"}


# "לא, תבטלי" הוא אישור אפשרי. "לא רוצה לבטל" שולל את הפעולה עצמה.
_DENY_CANCEL = rx(r"(?:לא|אין לי כוונה) (?:ממש |בכלל |כרגע |באמת )?"
                  r"(?:(?:רוצה|רוצים|רוצות|מעוניי?(?:ן|נת|נים|נות)|מתכוו(?:ן|נת|נים|נות)|ביקשתי|ביקשנו|צריך|צריכה|בא לי) )?"
                  r"(?:בכלל |כרגע |שתנסו )?(?:לבטל|להתנתק|לעזוב|בביטול|שתבטל[יו]?|שתנתק[יו]?)|"
                  r"(?:אל|לא) (?:תבטל[יו]?|תנתק[יו]?)|(?:החלטתי|החלטנו|מעדיפה?|רוצה) (?:שלא לבטל|לא להתנתק)")
_KEEP = rx(r"(?:החלטתי|החלטנו|בסוף אני רוצה|בעצם אני רוצה) (?:כן )?להישאר")


class Retention:
    def _declines_cancel(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if s.did("payment_link"):                            # "אל תבטלי את ההזמנה": זה על מה שהזמין עכשיו, ולא על מנוי
            return None
        if not (_DENY_CANCEL.search(text) or _KEEP.search(text) and (s.leaving or "cancel" in sig)):
            return None
        if s.waiting in ("drop", "late") and s.booked:
            s.waiting, s.visit, s.stage = None, "", "wrap"
            return Plan(scripted=self.line("visit_kept"), open=True, again=True)
        s.leaving = False
        if s.did("cancel"):
            return self._hold_on()
        if s.mode == "retention":
            s.waiting, s.stage, s.cancel_reason = None, "wrap", ""
        return Plan(scripted=self.line("no_cancel"), open=True, again=True)

    def _retention(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if not s.leaving and "לא" in text.split() and (unsure := self._guess()):      # "אני לא רוצה … לבטל": אולי דווקא להישאר
            return unsure
        s.leaving = s.leaving or "cancel" in sig or bool(_OUT.search(text)) and "question" not in sig
        self._figures(text)
        if s.stage in ("kept", "wrap"):
            if s.cancel_reason == "price" and self._not_that(text, sig):
                return self._price_check()
            if s.outcome == "undecided" and not s.did("cancel") and ("cancel" in sig or _OUT.search(text) and "question" not in sig):
                return self._cancel()                        # חשב, ובסוף החליט לעזוב
            return self._chat(text, sig)
        if not s.leaving:
            return self._staying(text, sig)
        insists = "firm_no" in sig or bool(_INSISTS.search(text)) and not _NEED_TIME.search(text)       # "החלטתי", ולא "עוד לא החלטתי"
        undecided = not insists and bool(sig & {"obj:think", "obj:later"} or _NEED_TIME.search(text)) and "cancel" not in sig and not _OUT.search(text)
        if s.did("send_info") and sig & {"obj:think", "obj:later"}:      # ההצעה נשלחת אליו, והוא רוצה לקרוא בנחת
            if not s.phone and s.tries.get("phone", 0) < 2:
                return self._ask("phone", self.line("no_rush"))
            s.stage = "wrap"
            return Plan(scripted=self.line("read_first"))
        if s.did("cancel") and s.stage == "process" and _HOLD_ON.search(text) and not _INSISTS.search(text):
            return self._hold_on()
        if s.stage == "process" or insists:
            return self._cancel()
        if not s.offers_used and _FREEZE.search(text) and (offer := next((o for o in self.b.offers if _FREEZE.search(o.say)), None)):
            s.cancel_reason, s.stage = "pause", "offer"          # מבקש להקפיא, ולא לעזוב. לא שואלים "מה קרה?", פשוט עושים
            s.offers_used.append(offer.id)
            s.released.append(offer.say)
            yes = "" if "question" in sig and _HOW_LONG.search(text) else self.line("freeze_ok")      # "לכמה זמן אפשר?" לא נענית ב"בטח, אין בעיה"
            return Plan(scripted=f"{yes} {self.fill(offer.say)} {self.line('retention_activate')}".strip())
        if s.offers_used and not _OUT.search(text) and s.stage in ("offer", "decide") and (plan := self._about_money(text, sig)):
            return plan
        reasons = [k for k, pattern in _REASONS.items() if pattern.search(text)] or [r for k, r in _SENSED.items() if k in sig]
        if sig & {"cheapest", "discount"} and "price" not in reasons:
            reasons.append("price")
        # כמה סיבות במשפט אחד: קודם זו שיש לנו מה להציע עליה
        reason = next((r for r in reasons if r != s.cancel_reason and self._answers(r)), None) or next(iter(reasons), None)
        short = len(text.split()) <= 12 and "question" not in sig and not sig & {"mood:angry", "mood:sad"}

        if s.stage == "reason":
            if not reason and s.tries.get("reason") and _PRIVATE.search(text):
                return self._cancel()
            if not reason and not s.tries.get("reason"):
                s.tries["reason"], s.tries["cancel_why"] = 1, s.turn
                if short:
                    return Plan(scripted=self.line("retention_reason"))
                return self._llm(self._stage_note("reason", "retention"), text, sig, ask=self.line("retention_why"))
            s.cancel_reason = reason or "other"
            s.stage = "offer"
            return self._offer(text, sig, short)

        if "what_now" in sig and s.offers_used:              # "אז מה עושים?"
            return Plan(scripted=self.line("retention_activate"))
        out = "cancel" in sig or bool(_OUT.search(text)) and not _STAY.search(text)
        no = "no" in sig and not undecided and not (reason and _HAVENT.match(text))      # "אין לי זמן לזה" הוא סיבה, ולא "לא"
        wants_out = out or no
        if s.offers_used and not out and "price_question" in sig:      # "לא צריך, אני רוצה לראות את המחיר המלא"
            return self._terms(text, sig)
        if not out and "question" not in sig and self._asked("probe_price", "probe_competitor", "probe_unhappy", "big_gap") \
                and (not undecided or _FOR_NOW.search(text) and self._asked("probe_competitor", "big_gap")):
            return self._after_probe(text, sig)
        if s.offers_used and not out and s.tries.get("thinking") == s.turn - 1:      # "לשלוח לך את ההצעה בכתב?"
            if "yes" in sig or _SEND_IT.search(text):        # "תשלח, אראה ואגיד לך"
                return self._in_writing()
            if no or sig & {"obj:think", "obj:later", "obj:consult", "mood:happy"}:
                return self._leave_open()
        if s.offers_used and not s.leaving and not wants_out and MY_CASE.search(text):      # "שיתחשבו במקרה שלי": לקוח שלא ביקש לעזוב, ורוצה תשובה מהצוות
            s.mode = "service"
            return self._escalate(None, "price", first="my_case")
        if s.offers_used and undecided and s.tries.get("thinking"):      # כבר הצענו לשלוח בכתב, והוא עדיין חושב. לא לוחצים, ושום דבר לא מתבטל
            return self._leave_open()
        if s.offers_used and not wants_out and "question" not in sig and not s.tries.get("thinking") and (undecided and _NEED_TIME.search(text) or _WITH_SOMEONE.search(text) or "obj:consult" in sig or s.tries.get("probe") and _THINK.search(text)):
            s.tries["thinking"], s.outcome = s.turn, s.outcome or "undecided"
            return Plan(scripted=self.line("retention_think"))
        if s.offers_used and not out and "cancel" not in sig and _LONGER.search(text):
            return self._more_than_that(text)
        if sig & {"discount", "cheapest"} and s.offers_used and not out and not self._answers("price"):      # "אין משהו יותר זול?"
            s.stage = "decide"
            return Plan(scripted=f"{self.line('retention_no_more')} {self.line('retention_decide')}")
        if s.offers_used and not wants_out and "existing" in sig and "question" not in sig and s.stage == "offer" and not s.tries.get("for_clients"):      # "זה מעניין, אבל אני כבר לקוח אצלכם"
            s.tries["for_clients"] = 1
            return Plan(scripted=f"{self.line('offer_for_clients')} {self.line('retention_activate')}")
        if s.offers_used and not wants_out and ("obj:send_info" in sig or _WRITTEN.search(text)):
            return self._in_writing()
        if "question" not in sig and (_STAY.search(text) or "stay" in sig) and not wants_out or "yes" in sig and not wants_out and s.stage == "offer" and self._asked("retention_check", "retention_activate", "offer_meanwhile"):
            return self._keep()
        if ("yes" in sig or _NICE.match(text)) and not wants_out and s.stage == "offer" and s.offers_used and "question" not in sig:      # "כן" על משהו אחר. לא מפעילים שום דבר בלי שהוא אמר
            return Plan(scripted=self.line("retention_activate"))
        if "question" in sig and not wants_out and "cheapest" not in sig:
            return self._terms(text, sig)
        if reason and reason != s.cancel_reason and self._answers(reason) and len(s.offers_used) < 2 and not out:      # "וזה גם יקר לי", אחרי שסיפר על הצעה אחרת
            s.cancel_reason, s.stage = reason, "offer"
            return self._offer(text, sig, short)
        if s.stage == "decide":
            if out or _PLAIN_NO.match(text):
                return self._cancel()
            if no:                                           # "לא ענו לי בטלפון" מתחיל ב"לא", ועדיין לא אמר לבטל
                s.waiting = "cancel_ok"
                return Plan(scripted=self.line("cancel_sure"))
            if s.tries.get("decide", 0) < 2:
                return self._decide()
            s.waiting = "cancel_ok"                          # שאלנו פעמיים ולא ברור. מבטלים רק כשהלקוח אומר שכן
            return Plan(scripted=self.line("cancel_sure"))
        if reason and reason != s.cancel_reason and len(s.offers_used) < 2 and not out:
            s.cancel_reason = reason
            return self._offer(text, sig, short)
        if out:
            return self._cancel()
        plan = self._probe() if not s.tries.get("probe") and not no else self._decide()
        plan.sense = self._unclear(sig)
        return plan

    @staticmethod
    def _out(text: str, sig: set[str]) -> bool:
        """אמר במפורש שהוא רוצה לבטל."""
        return "question" not in sig and ("cancel" in sig or bool(_OUT.search(text) or _INSISTS.search(text)))

    @staticmethod
    def _takes_it(text: str) -> bool:
        return bool(_STAY.search(text))

    @staticmethod
    def _wants_more(text: str) -> bool:
        return bool(_LONGER.search(text))

    @staticmethod
    def _send_it(text: str) -> bool:
        return bool(_SEND_IT.search(text) or _WRITTEN.search(text))

    def _leave_open(self) -> Plan:
        """לא החליט. ההצעה נשארת, המנוי נשאר, והוא יחזור כשיהיה מוכן."""
        self.s.stage, self.s.outcome = "wrap", "undecided"
        return Plan(scripted=self.line("no_rush_call"), open=True)

    def _collect_cancel_ok(self, text: str, sig: set[str]) -> Plan | None:
        """"רק שלא אטעה, לרשום את הביטול?" """
        s = self.s
        s.waiting = None
        if ("yes" in sig or "cancel" in sig or _OUT.search(text) or _INSISTS.search(text)) and not ("no" in sig or _STAY.search(text)):
            return self._cancel()
        return None if "question" in sig else self._leave_open()

    def _answers(self, reason: str) -> bool:
        """האם יש לעסק הטבה שעוד לא הוצעה, ומתאימה לסיבה הזאת."""
        return any(reason in o.reasons and o.id not in self.s.offers_used for o in self.b.offers)

    def _more_than_that(self, text: str) -> Plan:
        """רוצה יותר ממה שההצעה נותנת: "אפשר חודשיים?". לא ממציאים ולא מסרבים, שואלים את הצוות ומפעילים בינתיים את מה שיש."""
        s = self.s
        said = self.line("offer_limit_again" if s.owed else "offer_limit")
        s.stage, s.owed = "offer", " ".join(f"{s.owed}, {text}".strip(" ,").split())
        self.store.add_gap(self.b.id, text, self.call_id, self.now())
        return Plan(scripted=f"{said} {self.line('offer_meanwhile')}")

    def _hold_on(self) -> Plan:
        """הביטול כבר נרשם, והוא רוצה לחשוב. עוצרים אותו באמת, ולא רק אומרים."""
        s = self.s
        s.leaving = False
        s.actions = [a for a in s.actions if a["kind"] != "cancel"]
        self.act("cancel_held")
        self.store.withdraw_cancel(self.call_id)
        s.stage, s.outcome, s.waiting = "wrap", "undecided", None
        return Plan(scripted=self.line("cancel_held"), open=True)

    def _terms(self, text: str, sig: set[str]) -> Plan:
        """שאלה על ההצעה היא סימן טוב. את התנאים אומר הקוד, במילים שהעסק אישר, והמודל לא מנסח אותם."""
        s = self.s
        if s.offers_used and s.cancel_reason == "moving" and not s.leaving and s.tries.get("moving_asked", 0) >= 2:
            return self._when_done(text)                      # שאל, קיבל תשובות, ועדיין שואל. לוקחים פרטים, והצוות סוגר איתו
        activate = self._activate()
        if s.offers_used and self._is_so(text, " ".join(f"{o.say} {o.more}" for o in self.b.offers if o.id == s.offers_used[-1])):      # "זה קבוע לשנה, נכון?"
            return Plan(scripted=f"{self.line('right')} {activate}")
        offer = next((o for o in self.b.offers if s.offers_used and o.id == s.offers_used[-1]), None)
        if free := self._offer_free(text):                   # "וזה עולה כסף?", "יש עלויות? ואיך זה עובד?"
            how = self.fill(offer.more) if _HOW.search(text) and not s.tries.get("terms") else ""
            s.tries["terms"] = s.tries.get("terms") or int(bool(how))
            return Plan(scripted=" ".join(f"{free} {how} {activate}".split()))
        if offer and not s.leaving and self.b.goal != "book" and (self._when_is_it(text, sig) or _READY_BY.search(text)):      # "ומתי זה יהיה מוכן?": שואל כבר על הביצוע
            return self._when_done(text)
        if offer and "price_question" in sig and (price := self._offer_price(offer, text)):      # מחיר ההצעה, ולא מחיר המחירון
            return Plan(scripted=f"{price} {activate}")
        if answer := self._known_answer(text, sig):
            return Plan(scripted=f"{answer} {activate}")
        if offer:
            said = offer.more if offer.more and not s.tries.get("terms") else self.line("offer_terms", offer=offer.say.rstrip("."))
            s.tries["terms"] = 1
            return Plan(scripted=f"{self.fill(said)} {activate}")
        return self._llm(self._stage_note("offer", "retention", facts=s.released[-1:]), text, sig, ask=activate)

    def _offer_free(self, text: str) -> str:
        """האם ההצעה שעל השולחן עולה כסף. רק כשהעסק כתב שלא."""
        offer = next((o for o in self.b.offers if self.s.offers_used and o.id == self.s.offers_used[-1]), None)
        if not offer or not _COSTS.search(text) or not _FREE.search(f"{offer.say} {offer.more}"):
            return ""
        return self.line("offer_free_yes" if _IS_IT_FREE.search(text) else "offer_free")

    def _activate(self) -> str:
        """השאלה שאחרי ההצעה. מי שעובר דירה לא צריך "להפעיל" כלום, רק לומר מתי."""
        s = self.s
        if not s.offers_used:
            return self.line("retention_check")
        if s.cancel_reason != "moving" or s.leaving:
            return self.line("retention_activate")
        s.tries["moving_asked"] = s.tries.get("moving_asked", 0) + 1
        return self.line("moving_go" if s.tries.get("moving_date") else "moving_when")

    def _when_done(self, text: str) -> Plan:
        """מי ששואל מתי זה יקרה כבר החליט. את היום סוגר הצוות בטלפון, אז אומרים את זה ולוקחים פרטים, ולא שואלים שוב "להפעיל?"."""
        s = self.s
        if s.cancel_reason == "moving" and not s.tries.get("moving_date") and not s.tries.get("moving_when"):
            s.tries["moving_when"] = s.turn
            return Plan(scripted=f"{self.line('when_by_phone')} {self.line('moving_when')}")
        plan = self._keep()
        self._add(text)
        plan.lead = self.line("when_by_phone") if s.tries.get("moving_when", 0) != s.turn - 1 else ""
        return plan

    def _in_writing(self) -> Plan:
        """רוצה לראות את ההצעה כתובה לפני שהוא מחליט. זו בקשה של מי ששוקל להישאר, ולא לוחצים עליו לענות עכשיו."""
        s = self.s
        offer = next((o for o in self.b.offers if o.id == s.offers_used[-1]), None)
        if not s.did("send_info"):
            self.act("send_info", topic="הצעת שימור")
            self.store.open_ticket(self.b.id, "send_info", "לשלוח ללקוח את הצעת השימור בכתב", f"{offer.say} {offer.more}".strip() if offer else "", self.call_id, self.now(), s.name, s.phone)
        s.outcome = s.outcome or "info_sent"
        said = self.line("retention_written")
        if s.phone:
            s.stage = "wrap"
            return Plan(scripted=f"{said} {self.line('anything_else')}")
        return self._ask("phone", said)

    def _probe(self) -> Plan:
        """הלקוח מהסס. היסוס הוא לא ביטול: שואלים שאלה אחת על מה שמאחוריו, ולא מזכירים ביטול ראשונים."""
        self.s.tries["probe"] = 1
        return Plan(scripted=self.line(f"probe_{self.s.cancel_reason or 'other'}"), beat=0.4)

    def _after_probe(self, text: str, sig: set[str]) -> Plan:
        """התשובה לשאלה ששאלנו באמצע. "כן, היה לי טוב" הוא לא הסכמה להצעה, אבל הוא הרגע לחזור אליה."""
        s = self.s
        s.tries["probe"] = 1
        kind = "competitor" if self._asked("big_gap") else s.cancel_reason if s.cancel_reason in ("price", "competitor", "unhappy") else "price"
        if "yes" in sig and "no" not in sig:
            arg = self.b.arguments.get(kind, "") if kind == "competitor" else ""
            return Plan(scripted=" ".join(f"{self.line(f'probe_yes_{kind}')} {self.fill(arg)} {self.line('retention_activate')}".split()))
        plan = self._decide()
        if kind == "competitor":
            plan.scripted = f"{self.line('probe_not_sure' if _FOR_NOW.search(text) else 'probe_differs' if 'no' in sig else 'retention_other')} {plan.scripted}"
        plan.sense = self._unclear(sig)
        return plan

    def _offer(self, text: str, sig: set[str], short: bool) -> Plan:
        """הבנה, הצעה אחת, ושאלה. ההצעה נאמרת בדיוק כמו שהעסק אישר אותה."""
        s = self.s
        left = [o for o in self.b.offers if o.id not in s.offers_used]
        offer: Offer | None = next((o for o in left if s.cancel_reason in o.reasons), None) or next((o for o in left if not o.reasons), None)
        if not offer:
            if self.b.arguments.get(s.cancel_reason or ""):
                return self._decide()
            if s.tries.get("probe"):
                return self._cancel()
            s.tries["probe"], s.stage = 1, "decide"              # לפני שרושמים, מילה אנושית ושאלה אחת. מי שעונה "לא" מבוטל מיד
            return Plan(scripted=f"{self.line(f'retention_{s.cancel_reason}')} {self.line('retention_anything')}", beat=0.4)
        s.offers_used.append(offer.id)
        s.released.append(offer.say)
        if self._pays_less(offer):
            s.offers_used.pop()
            return self._too_little(text)
        s.tries["moving_date"] = int(s.cancel_reason == "moving" and bool(_DATE.search(text) or find_when(text, self.now())))      # "עוברים בחודש הבא": כבר אמר מתי
        said, check = f"{self.fill(offer.say)} {self._saving(offer)}".strip(), self.line("retention_check") if s.leaving else self._activate()
        if told := self._moment(sig):                        # "אמא שלי חולה": התגובה לזה באה במקום המשפט הרגיל
            return Plan(lead=self.line(f"lead_{told}"), scripted=f"{said} {check}")
        if short:
            return Plan(scripted=f"{self._offer_lead(offer) or self.line(f'retention_{s.cancel_reason}')} {said} {check}")
        return self._llm(self._stage_note("empathy", "support"), text, sig - {"question", "price_question"}, suffix=f"{said} {check}")

    def _decide(self) -> Plan:
        """הלקוח מתלבט. סיבה אמיתית אחת להישאר, ואז ההחלטה שלו."""
        s = self.s
        s.stage = "decide"
        s.tries["decide"] = s.tries.get("decide", 0) + 1
        arg = self.b.arguments.get(s.cancel_reason or "") if s.tries["decide"] == 1 else ""
        if not arg:
            return Plan(scripted=self.line("retention_decide"))
        return Plan(scripted=f"{self.fill(arg)} {self.line('retention_decide')}")

    def _keep(self) -> Plan:
        s = self.s
        s.stage, s.outcome = "kept", "retained" if s.leaving else "ticket"
        offer = next((o for o in self.b.offers if s.offers_used and o.id == s.offers_used[-1]), None)
        self.act("ticket", topic="הטבת שימור")
        asked = f' הלקוח ביקש: "{s.owed}"' if s.owed else ""
        self.store.open_ticket(self.b.id, "retention", "להפעיל הטבת שימור" if s.leaving else "להפעיל את מה שסוכם עם הלקוח", f"{offer.say if offer else ''}{asked}".strip(), self.call_id, self.now(), s.name, s.phone)
        kept = self.line("freeze_done" if s.cancel_reason == "pause" and offer and _FREEZE.search(offer.say) else "retention_kept" if s.leaving else "move_on" if s.cancel_reason == "moving" else "offer_on")
        if not s.name or not s.phone:
            return Plan(scripted=f"{kept} {self._ask('name' if not s.name else 'phone').scripted}")
        s.stage = "wrap"
        return Plan(scripted=f"{kept} {self.line('anything_else')}")

    def _cancel(self) -> Plan:
        s = self.s
        if unsure := self._guess():
            return unsure
        if not s.did("cancel"):
            self.act("cancel", reason=s.cancel_reason)
            self.store.open_ticket(self.b.id, "cancel", "בקשת ביטול", f"הסיבה: {why}" if (why := _REASON_NAMES.get(s.cancel_reason or "")) else "", self.call_id, self.now(), s.name, s.phone)
            s.outcome = "cancelled"
        s.mode, s.stage = "retention", "process"
        done = f"{self.line('cancel_done')} {self.fill(self.b.cancel_policy) or self.line('cancel_policy')}"
        if not s.name or not s.phone:
            return Plan(scripted=f"{done} {self._ask('name' if not s.name else 'phone').scripted}")
        s.stage = "wrap"
        return Plan(scripted=f"{done} {self.line('cancel_thanks')} {self.line('anything_else')}")
