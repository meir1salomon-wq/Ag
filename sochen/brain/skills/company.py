"""לא באים לבד: "אפשר לבוא עם חברה?", "אני ואשתי רוצים להתחיל", "שולחן לארבעה, מחר בשמונה".

שומרים מקום לכולם ביומן האמיתי, ומציעים רק שעות שיש בהן מקום לכולם.
"""

from __future__ import annotations

import re

from ...hebrew.parse import find_when, number_words
from ...hebrew.patterns import rx
from ..business import Product, _num
from ..calendar import phrase, when_phrase
from ..plan import Plan

_NUM = {"שני": 2, "שתי": 2, "שניים": 2, "שתיים": 2, "זוג": 2, "שנינו": 2, "שתינו": 2, "שלושה": 3, "שלוש": 3, "שלושת": 3, "שלושתנו": 3,
        "ארבעה": 4, "ארבע": 4, "ארבעתנו": 4, "חמישה": 5, "חמש": 5, "חמישתנו": 5, "שישה": 6, "שש": 6, "שבעה": 7, "שבע": 7, "שמונה": 8,
        "תשעה": 9, "תשע": 9, "עשרה": 10, "עשר": 10}
_TEENS = r"(?:אחד|אחת|שנים|שתים|שלושה|שלוש|ארבעה|ארבע|חמישה|חמש|שישה|שש|שבעה|שבע|שמונה|תשעה|תשע) עשרה?|(?:עשרים|שלושים|ארבעים|חמישים|שישים|שבעים|שמונים|תשעים)(?: ו(?:אחד|אחת|שניים|שתיים|שלושה|שלוש|ארבעה|ארבע|חמישה|חמש|שישה|שש|שבעה|שבע|שמונה|תשעה|תשע))?|מאה"
_N = rf"(?:{_TEENS}|{'|'.join(sorted(_NUM, key=len, reverse=True))}|\d{{1,3}})"
_WHO = r"(?:אנשים|איש|נפשות|מקומות|נשים|בנות|חברות|חברים|סועדים|אורחים|משתתפים|מבוגרים|משתתפות|חבר'ה)"
_LENGTH = r"(?! (?:שעות|ימים|שבועות|חודשים|שנים|דקות|פעמים|ילדים|וחצי|בערב|בבוקר|בצהריים))"
_SEATS = rx(rf"(?<![א-ת])(?P<a>{_N}) {_WHO}|(?<![א-ת])(?:שולחן|מקום|מקומות|שיעור|תור|כרטיסים|חדר|צימר)(?: אחד| פנוי| היום| מחר| מחרתיים| הערב| הלילה| בערב| בצהריים)* ל(?:-)?(?P<b>{_N})(?![א-ת\d:]){_LENGTH}|"
            rf"(?<![א-ת])(?:אנחנו|נהיה|נבוא|נגיע|באים|באות|מגיעים|מגיעות) (?:בערך |רק |כבר )?(?P<c>{_N})(?![א-ת\d:]){_LENGTH}|(?<![א-ת])ל?(?P<d>שנינו|שתינו|שלושתנו|ארבעתנו|חמישתנו)|"
            rf"(?<![א-ת])(?:בשביל|עבור) (?P<e>{_N})(?![א-ת\d:]){_LENGTH}(?! ב[-\d])|"
            r"(?<![א-ת])ל(?P<f>שניים|שלושה|ארבעה|חמישה|שישה|שבעה|תשעה|עשרה)(?=\s*(?:[.,!?]|$|בבקשה(?![א-ת])|על שם(?![א-ת])|תודה(?![א-ת])))")      # "שולחן למחר בשמונה בערב לארבעה"
_COUPLE = rx(r"^(?:היי|שלום|אהלן|אז|כן|טוב|אוקיי)?[\s,]*(?:אנחנו )?(?:זוגי|לזוג|לשניים|לשתיים|זוג(?=[\s.!]*$))(?![א-ת])|(?:שולחן|מקום|חדר|צימר) (?:זוגי|לזוג)(?![א-ת])")
_FRIEND = r"(?:אי?מא|סבתא|אי?שתי|אחותי|חמותי|חברה|בת הזוג|כלתי|הדודה|אבא|סבא|בעלי|אח שלי|אחי|חבר|בן הזוג|חתני|הבת|הבן|בת שלי|בן שלי|מישהי|מישהו)"
_GO = r"(?:לבוא|להגיע|להצטרף|להתאמן|להירשם|אבוא|אגיע|אצטרף|נבוא|באה|בא|מגיעה|מגיע|להתחיל|להיכנס|יחד|ביחד)"
_NOT_HERS = r"(?! (?:אחרת|מתחרה|גדולה|קטנה|כמוכם|כמו))"          # "עם חברה אחרת" היא חברה עסקית
_WITH = rx(rf"(?<![א-ת]){_GO}(?: [א-ת]+){{0,2}}? עם (?:עוד )?(?:(?P<more>{_N}) (?:חברות|חברים|אנשים)|{_FRIEND}(?: שלי| מהעבודה| טובה?)?){_NOT_HERS}(?![א-ת])|"
           rf"(?<![א-ת])(?:להביא|אביא|מביאה?) (?:איתי )?(?:את )?(?:גם )?(?:עוד )?{_FRIEND}{_NOT_HERS}(?![א-ת])")
_US = rx(rf"(?<![א-ת])אני ו(?:גם )?{_FRIEND}(?: שלי| מהעבודה| טובה?)? (?:[א-ת]+ )?(?:רוצים|רוצות|נבוא|באים|באות|מתעניינים|מתעניינות|מעוניינים|מעוניינות|נרשם|נשמח|חושבים|חושבות|מחפשים|מחפשות|נגיע|מגיעים|מגיעות|צריכים|צריכות)(?![א-ת])")
_AND_KIDS = rx(rf"(?<![א-ת])ל?(?P<big>{_N})(?: (?:מבוגרים|גדולים|אנשים|הורים|סועדים))?,? (?:ו(?:עוד )?|עם )(?:(?P<small>{_N}) (?:ילדים|קטנים|ילדות|תינוקות|פעוטות)|(?:ילד|ילדה|תינוק|תינוקת|פעוט|פעוטה)(?![א-ת]))")
_ME_AND = rx(rf"(?<![א-ת])(?:לי|אותי|עליי) ו(?:גם )?(?:את |על )?ל?{_FRIEND}(?![א-ת])")      # "תור לי ולבעלי"
_WITH_THEM = rx(r"(?<![א-ת])(?:אבוא|לבוא|נבוא|להגיע|אצטרף|להצטרף|להתאמן|להיכנס) (?:גם )?(?:איתה|איתו|יחד|ביחד)(?![א-ת])")
_START = rx(r"(?<![א-ת])(?:להתחיל|לנסות|לקבוע|להירשם|לבוא|להגיע|להצטרף|נבוא|נגיע|להזמין)(?![א-ת])")
_ALONE = rx(r"(?<![א-ת])(?:לבד|רק אני|רק לי|אחד|אחת|אדם אחד)(?![א-ת])")
_PLACES = {2: "שני", 3: "שלושה", 4: "ארבעה", 5: "חמישה", 6: "שישה", 7: "שבעה", 8: "שמונה", 9: "תשעה", 10: "עשרה"}
_HOW_MUCH = rx(r"(?<![א-ת])כמה (?:זה|יוצא|יעלה|עולה|עולים|נשלם|משלמים)(?![א-ת])")
_FINE = re.compile(r"^(?:מעולה|יופי|מצוין)[,.] ")
_ONE_FOR_ALL = ("שולחן", "חדר", "צימר", "מגרש", "סיור", "סדנה", "אולם")      # "שולחן לארבעה", ולא "ארבעה מקומות לשולחן"


def how_many(text: str) -> int:
    """כמה באים, כולל מי שמדבר. 0 כשלא נאמר."""
    m = _WITH.search(text)
    if m and (more := m["more"]):                            # "עם שתי חברות": היא, ועוד שתיים
        return 1 + _count(more)
    if (k := _AND_KIDS.search(text)):                        # "שלושה מבוגרים ושני ילדים"
        return _count(k["big"]) + (_count(k["small"]) if k["small"] else 1)
    if s := _SEATS.search(text):
        return _count(next(x for x in (s["a"], s["b"], s["c"], s["d"], s["e"], s["f"]) if x))
    if m:
        return 2
    return 2 if _US.search(text) or _ME_AND.search(text) or _COUPLE.search(text) else 0


def _count(word: str) -> int:
    return int(word) if word.isdigit() else _NUM.get(word) or next((int(n) for n in number_words(word)), 0)


def for_people(n: int) -> str:
    """"לשניים", "לארבעה", "ל-14"."""
    return f"ל{'שניים' if n == 2 else _PLACES.get(n, f'-{n}')}"


def seats(n: int) -> str:
    return f"{_PLACES.get(n, n)} מקומות" if n > 1 else "מקום אחד"


# "שניים, אולי שלושה": שומרים מקום לכולם, ופחות זה תמיד אפשרי
_OR_MORE = rx(r"(?<![א-ת])(?:אולי|או|עד|בין|יכול להיות|אפשר ש)(?![א-ת])")
_PER_HEAD = rx(r"ל(?:אדם|סועדת?|אורחת?|משתתפת?|ילדה?|נפש|איש)")
_FOR_ALL = rx(r"ל(?:כל ה?(?:שולחן|קבוצה|משפחה|חבורה|אנשים|חבר'ה|חברים|חברות)|כולם|כולנו|שנינו|שתינו|שלושתנו|ארבעתנו)(?![א-ת])|(?:ב?סך הכו?ל|ביחד|הכו?ל ביחד)(?![א-ת])")


class Company:
    def _what(self) -> str:
        """על מה קבענו: "שיעור ניסיון", "שני מקומות לשיעור ניסיון", "שולחן לארבעה"."""
        what, n = self.calendar().what, self.s.people
        about = self.s.about if self.s.about and self.s.tries.get("service") == self.s.about_at else ""
        if about and len(about.split()) <= 3:                # "תור לתספורת לילד"
            what = f"{what} ל{about}"
        if n < 2:
            return what
        return f"{what} {for_people(n)}" if self._one_for_all() else f"{seats(n)} ל{what}"

    def _company(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח אמר עם מי הוא בא. מי ששואל אם אפשר ביחד מקבל "בטח" ושעות עם מקום לכולם."""
        s = self.s
        if self.books and self.b.goal == "lead" and self._one_for_all() and s.mode in ("", "sales", "service") and not (s.waiting or s.leaving or s.client) and (n := how_many(text)) \
                and not sig & {"price_question", "whats_in", "fees", "compare", "discount", "what_offer"} and not any(k.startswith("obj:") for k in sig):
            s.people, s.mode = n, "sales"                        # "אפשר שולחן לשניים?", ועוד לא כתבו שעות. שואלים מתי, והצוות מאשר
            return self._close(text, sig | {"buy"})
        if self.b.goal != "book" or "sales" not in self.b.modes or s.mode not in ("", "sales", "service") or s.leaving or s.visit or s.waiting == "people":
            return None
        n = how_many(text) or (2 if s.other and _WITH_THEM.search(text) else 0)
        if not n or n == s.people:
            return None
        room, most = self.calendar().capacity, self._most()
        if n > most > 1:                                         # יותר ממה שנכנס בפעם אחת
            s.tries["group"], s.mode, s.topic = n, "sales", text[:200]
            return self._escalate(None, "group", lead=self.line("feast") if s.wish == "joy" else "")
        if room == 1 and not self._one_for_all():                    # תור לאדם אחד, כמו תספורת. השני נקבע צמוד אליו, וזה כבר עניין לצוות
            if s.tries.get("pair"):
                return None
            s.tries["pair"] = n
            self.store.open_ticket(self.b.id, "callback", f"לתאם תורים צמודים ל-{n} אנשים", text, self.call_id, self.now(), s.name, s.phone)
            if s.booked:
                return Plan(scripted=f"{self.line('one_each')} {self._go_on()}")
            s.mode = "sales"
            plan = self._close(text, sig | {"buy"})
            plan.lead = self.line("one_each")
            return plan
        if s.booked and s.booking_id:
            return self._one_more(n)
        s.people = n
        if s.waiting == "slot":
            if find_when(text, self.now(), bare=True) or self._given:
                return None
            open_now = {x.key for x in self.calendar().free(self.now())}
            s.slots = [x for x in s.slots if x.key in open_now]
            if s.slots:
                return Plan(scripted=f"{self.line('seats_ok', seats=seats(n))} {self._options('slot_which')}")
            plan = self._offer_slots(text, sig)
            plan.lead = self.line("seats_ok", seats=seats(n))
            return plan
        if s.waiting or sig & {"price_question", "whats_in", "fees", "compare", "discount", "what_offer"} or any(k.startswith("obj:") for k in sig):
            return None                                          # שאל משהו אחר, והמספר רק נרשם
        when = find_when(text, self.now())
        if not (when or sig & {"buy", "when", "vacancy"} or _US.search(text) and _START.search(text) or "question" in sig and (_WITH.search(text) or _WITH_THEM.search(text) or _SEATS.search(text))):
            return None
        s.mode = "sales"
        plan = self._close(text, sig | {"buy"})
        if not when and "question" in sig:
            plan.lead = self.line("table_for", seats=self._what()) if self._one_for_all() else self.line("together", seats=seats(n))
        elif not s.booked and s.waiting != "people":
            plan.lead = self.line("table_for", seats=self._what()) if self._one_for_all() else self.line("seats_ok", seats=seats(n))
        if plan.lead:
            plan.scripted = _FINE.sub("", plan.scripted)
        return plan

    def _one_for_all(self) -> bool:
        """שולחן אחד לכולם, ולא מקום לכל אחד."""
        return str(self.b.calendar.get("what", "")).split(" ")[0] in _ONE_FOR_ALL

    def _most(self) -> int:
        """כמה אנשים אפשר לקבוע בטלפון. יותר מזה, הצוות מתאם."""
        return int(self.b.calendar.get("max_people") or (0 if self._one_for_all() else self.calendar().capacity))

    def _table_total(self, text: str, sig: set[str]) -> Plan | None:
        """"כמה זה לכל השולחן?", כשהמחיר הוא לאדם: כופלים. מי שעוד לא אמר כמה הם נשאל, כי בלי זה אין תשובה."""
        s, n = self.s, how_many(text)
        if s.mode not in ("", "sales", "service") or s.leaving or s.waiting or not (_FOR_ALL.search(text) or n > 1) or not ("price_question" in sig or _HOW_MUCH.search(text)):
            return None
        p = self._per_head(text)
        if not p or (self._answer_about(text) and not _FOR_ALL.search(text)):
            return None
        s.focus = p.id
        if n := n or (s.people if s.people > 1 else 0):
            return self._total_for(p, n, text)
        s.waiting = "heads"
        return Plan(scripted=f"{p.spoken}. {self.line('ask_heads')}" if p.spoken not in self.last_reply else self.line("ask_heads"))

    def _per_head(self, text: str) -> Product | None:
        """המוצר שמדברים עליו, אם המחיר שלו הוא לאדם."""
        heads = [p for p in self.b.products if p.price and not p.addon and _PER_HEAD.search(p.per)]
        named = self._named(text, sure=True)
        about = named[0].id if len(named) == 1 else self.s.focus or next(iter(reversed(self.s.priced)), "")
        return next((p for p in heads if p.id == about), None) or (heads[0] if len(heads) == 1 and not named else None)

    def _answer_about(self, text: str) -> str:
        return self.know.exact(text)

    def _total_for(self, p: Product, n: int, text: str) -> Plan:
        s = self.s
        if not self._most() or n <= self._most():
            s.people = n                                         # מי שיזמין עכשיו לא יישאל שוב כמה הם
        s.mode, s.stage = s.mode or "sales", "discover" if s.stage in ("open", "answer") else s.stage
        who = "שניים" if n == 2 else _PLACES.get(n, f"-{n}")
        return self._answered(self.line("price_table", who=who, total=f"{_num(p.price * n)} ₪"), text)

    def _collect_heads(self, text: str, sig: set[str]) -> Plan | None:
        """כמה הם, למי ששאל כמה זה יוצא לכולם."""
        s, n = self.s, how_many(text) or next((int(x) for x in number_words(text) if 1 <= x <= 300), 0)
        s.waiting = None
        p = self._per_head("")
        return self._total_for(p, n, text) if n and p else None

    def _one_more(self, n: int) -> Plan:
        """כבר קבע, ועכשיו מצטרף עוד מישהו: באותה שעה אם יש מקום, ואם אין אז בשעה אחרת."""
        s, cal = self.s, self.calendar()
        left = cal.capacity - cal.load(s.booked.start) + s.people
        s.people = n
        if n <= left or self._one_for_all():
            self.store.update_booking(s.booking_id, people=n)
            told = self.line("seats_added", seats=seats(n), slot=phrase(s.booked, self.now()))
            return Plan(scripted=f"{told} {self._go_on()}")
        plan = self._rebook(None)
        if s.slots:
            plan.scripted = f"{self.line('seats_full')} {self._options()}"
        return plan

    def _go_on(self) -> str:
        """מה שחסר כדי לסיים, או "עוד משהו?"."""
        s = self.s
        if not s.name:
            return self._ask("name").scripted
        if s.waiting in ("phone", "phone_ok") or not s.phone:
            return self._after_details().scripted
        return self.line("anything_else")

    def _collect_people(self, text: str, sig: set[str]) -> Plan | None:
        """"לכמה אנשים?" """
        s, when = self.s, self.calendar().likely(find_when(text, self.now()))
        timed = when and when.hour is not None and not how_many(text)      # "מחר בשמונה" הוא שעה, ולא שמונה אנשים
        if timed and s.tries.get("people", 0) < 3:
            s.tries["people"] = s.tries.get("people", 0) + 1
            self._prefer(when)
            return Plan(scripted=f"{self.line('slot_heard', when=when_phrase(when, self.now()))} {self.line('and_people')}")
        counts = [int(x) for x in number_words(text) if 1 <= x <= 300]
        unsure = len(counts) > 1 and bool(_OR_MORE.search(text))
        n = max(counts) if unsure else how_many(text) or next(iter(counts), 0) or (1 if _ALONE.search(text) else 0)
        if not n:
            if first := self._known_answer(text, sig) if "question" in sig else self._noted() if self._given else "":      # שאל משהו או מסר שם, ועדיין צריך לדעת כמה
                return Plan(scripted=f"{first} {self.line('and_people')}")
            if "question" in sig or s.tries.get("people", 0) > 1 and "תודה" not in text:
                s.waiting = None
                return None
            s.tries["people"] = s.tries.get("people", 0) + 1
            return Plan(scripted=self.line("ask_people"))
        s.waiting = None
        if n > self._most() > 1:
            s.tries["group"] = n
            return self._escalate(None, "group")
        s.people = n
        # "לשישי בערב" נאמר לפני ששאלנו כמה הם. הבקשה הזאת עדיין מחכה לתשובה
        said = text if len(text.split()) > 3 and find_when(text, self.now()) else next((x for x in reversed(self.said[:-1]) if find_when(x, self.now())), "")
        plan = self._offer_slots(said, set())
        if unsure and not s.booked:
            plan.lead = self.line("seats_up_to", seats=self._what() if self._one_for_all() else seats(n))
            plan.scripted = _FINE.sub("", plan.scripted)
        return plan
