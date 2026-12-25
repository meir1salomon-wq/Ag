"""לקוח קיים שלא בא לבטל, ואין לו תקלה: אף אחד לא הגיע אליו, הוא משלם יותר מדי, עובר דירה, רוצה לשדרג, או מתלונן."""

from __future__ import annotations

from ...hebrew.patterns import rx
from .. import signals
from ..business import Product
from ..plan import Plan
from .advice import FINER, SPECIAL
from .outbound import _GO
from .money import MY_CASE, figures
from .usual import topic_of

_COMPLAIN = rx(r"להתלונן|תלונה|מתלוננת?")
# "השירות היה נוראי": עוד לא סיפר מה קרה. "חיכינו שעה לאוכל": כבר סיפר
_VAGUE = rx(r"(?:שירות|יחס|ביקור|חוויה|אירוח|אוכל|ארוחה|טיפול)(?: [א-ת]+){0,2} (?:נוראי?ת?|נוראה|גרועה?|גרוע|על הפנים|מזעזעת?|איום|איומה|מתחת לכל ביקורת|מביישת?|מאכזבת?)|מאוכזב|התאכזב|אכזבתם")
_WHAT_HAPPENED = rx(r"חיכי|המתנ|התעלמ|צעק|שבור|קרוע|פגום|מלוכלך|קר(?![א-ת])|שרוף|מצאתי|שברתם|הרסתם|לא (?:הגיע|קיבלתי|חזרו|ענו)|אמרו לי|אמרה לי|אמר לי")
_PICK_UP = rx(r"מתי (?:אפשר |אני יכולה? |נוכל |אוכל )(?:לבוא )?(?:לאסוף|לקחת) (?:את ה|אות)")      # מי ששואל מתי לאסוף כבר השאיר אצלנו משהו
_COVER = rx(r"אחריות(?! (?:של הלקוח|הלקוח|המזמין))")
_BY_US = rx(r"(?<![א-ת])(?:אצלכם|מכם|שלכם|תיקנתם|טיפלתם|התקנתם|החלפתם|עשיתם|הרכבתם|צבעתם|ניקיתם|סידרתם)(?![א-ת])")
_WRONG_SINCE = rx(r"(?<![א-ת])ו?(?:עכשיו|מאז|שוב|עדיין|היום|אתמול|אחרי (?:יום|יומיים|שבוע|חודש)|אבל|כבר)(?: [א-ת]+){0,4}? (?:עוש(?:ה|ים) רעש|מרעיש(?:ה|ים)?|כואב(?:ת|ים|ות)?|נשבר(?:ה|ו)?|התקלקל(?:ה|ו)?|דולפ?ת?|נוזלת?|נופלת?|נפל(?:ה|ו)?|רועדת?|מצפצפת?|מהבהבת?|נדלק(?:ה|ת)?|"
                  r"התנפח(?:ה)?|נפוח(?:ה)?|מדממת?|מתקלפת?|התקלפה?|נסדקה?|לא (?:עובדת?|מניע|נדלקת?|נסגרת?|מחזיקה?|בסדר|טובה?|תקינ?ה?|יוצאת?)|יש (?:לי |לו |לה |שם )?(?:בעיה|רעש|רעשים|נזילה|נפיחות|כאבים|כאב|סדק)|אותה (?:בעיה|תקלה)|אותו (?:דבר|רעש)|חזר(?:ה|ו)?)(?![א-ת])")
_READY = rx(r"(?:ה[א-ת]+|הוא|היא|הם|הן|זה)(?: שלי| שלנו)? (?:כבר )?(?:מוכנה?|מוכנים|מוכנות)[\s?.!]*$|מתי (?:אפשר |אני יכולה? |נוכל )?(?:לאסוף|לבוא לקחת|לקחת אות|יהיה מוכן|תהיה מוכנה|יהיו מוכנים|זה יהיה מוכן|הוא יהיה מוכן|היא תהיה מוכנה)")
_RETURNS = rx(r"להחזיר|מחזירים|החזרה|החזר|להחליף|מחליפים|החלפה|בחזרה")
_ELSEWHERE = rx(r"(?<![א-ת])ה?קודמ?(?:ת|ים)?(?![א-ת])|אצל(?!כם)|(?:מקום|סטודיו|ספק|חברה|מכון) אחרת?")
_MOVING = rx(r"(?<![א-ת])(?:עובר(?:ת|ים)?|עברתי|עברנו|לעבור) (?:עכשיו |בקרוב |החודש |השבוע |בחודש הבא )*(?:דירה|בית|כתובת|לגור)|מעבר דירה|כתובת חדשה|(?:החלפתי|החלפנו|לשנות|לעדכן) (?:את ה)?כתובת")
_WHAT_TO_DO = rx(r"מה (?:עושים|קורה|אני עושה|צריך לעשות|עליי לעשות)|איך (?:מעבירים|אני מעבירה?|עושים|זה עובד)|(?:אפשר|צריכה?|רוצה|רציתי) (?:להעביר|לעדכן|לשנות|להזיז)")
_LOOKING = rx(r"מחפשת?|מחפשים|מתעניינ|להצטרף|להזמין|מה יש לכם|מה אתם מציעים")
_TOP = rx(r"הכי (?:גדול|מהיר|טוב|יקר|חזק)|(?<![א-ת])ה(?:גדול|מהיר|יקר)(?:ה|ת)?(?![א-ת])")
_LOW = rx(r"הכי (?:זול|קטן|פשוט)|(?<![א-ת])ה(?:קטן|זול)(?:ה|ת)?(?![א-ת])")
_BIGGER = rx(r"(?:יותר|הכי) (?:גדול|גדולה|גדולות|מהיר|מהירה|חזק|מקיף)(?![א-ת])|(?:גדול|גדולה|גדולות|גדולים|מהיר|מהירה) יותר|(?<!לא )(?<!עולה )יותר (?:שיעורים|פעמים|אימונים|מגה)")
_CHEAPER = rx(r"(?:יותר (?:זול|זולה|סביר|סבירה|קטן|קטנה|פשוט)|(?:זול|זולה|סביר|סבירה|קטן|קטנה) יותר|פחות יקר|(?:קצת|די|נורא|ממש) (?:הרבה|יקר))(?![א-ת])")
_LEANS = rx(r"(?<![א-ת])(?:אולי|נראה|נשמע|הכי טוב|חשבתי על|מעדיפה?|הולכת? על|ניקח|אקח|לוקחת?|מתאים|מעניינת? אותי|מה שמעניין)(?![א-ת])")
_NTH = {0: rx(r"(?<![א-ת])הראשונה?(?![א-ת])"), 1: rx(r"(?<![א-ת])השני(?:ה|יה|יי?ה)?(?![א-ת])"), 2: rx(r"(?<![א-ת])השלישית?(?![א-ת])"), -1: rx(r"(?<![א-ת])האחרונה?(?![א-ת])")}

_GIFT = rx(r"(?:לקנות|להזמין|לתת|להביא|לקחת|מחפשת?|רוצה|רציתי|צריכה?|יש לכם|אפשר|זו|זאת|זה) (?:[א-ת]+ ){0,3}?(?:במתנה|מתנה|שובר(?:י מתנה)?|גיפט)(?! (?:אם|כש|לחצי|ל?חודש))")
_VOUCHER = rx(r"(?:שובר|שוברים|כרטיס) ?(?:מתנה)?|גיפט")      # "יש לכם שובר מתנה?" שואל אם יש דבר כזה, ועוד לא מה לקנות
_AGE = rx(r"(?<![א-ת])(?:בת|בן|בני) ה?[א-ת0-9]+(?: ו[א-ת]+)?")
_HOW_GIVEN = rx(r"איך (?:היא |הוא |הם |הן |זה |את זה |אני )?(?:מקבל|נות|מגיע|עובד|מוסר|מביא|נראה|נראית)|(?:יש|זה|מקבלים) (?:[א-ת]+ )?(?:שובר|כרטיס|מודפס|מעטפה|גיפט)")
_MY_PLAN = rx(r"מה (?:קורה|המצב|נסגר) עם ה[א-ת]+ (?:שלי|שלנו)[\s?.!]*$")
_WHERE_IS = rx(r"(?:מה (?:קורה|נסגר) עם|איפה) ה(?:טכנאי|שליח|מתקין|משלוח|נציג)(?: (?:שלי|שלכם|שהיה אמור [א-ת ]+|שאמור [א-ת ]+))?(?![א-ת])")
_WHAT_ELSE = rx(r"(?:מה|יש) (?:לכם )?(?:עוד|אחר)|אפשרויות|מה (?:בעצם |עוד |כן )?יש(?: לכם| לך)?(?![א-ת])")
_BEGINNER = rx(r"אף פעם|פעם ראשונה|מעולם לא|(?:לא|בלי) (?:עשתה|עשה|ניסתה|ניסה|התאמנה|התאמן|ניסיון)|מתחילה?(?![א-ת])")
_UNFAIR = rx(r"לא (?:כל כך |ממש |כזה )?(?:הוגן|פייר|צודק|יפה|בסדר|מכבד)(?![א-ת])|חוצפה|מעליב|נעלבתי|פראיירי?ת?(?![א-ת])|מנצלים")
_ELSE = rx(r"(?:מה|יש) (?:כן|עוד|אחר|משהו אחר|עוד משהו) ?(?:אפשר|יש|אתם|אפשרי|תוכל)?|(?:אפשרות|הצעה|דרך|משהו) אחרת?(?![א-ת])")
_MINE = rx(r"(?<![א-ת])(?:שלי|שלנו|לי|אותי|קיבלתי)(?![א-ת])")


class Service:
    def _client_call(self, text: str, sig: set[str]) -> Plan | None:
        if sig & {"cancel", "bye", "want_human", "visit_cancel", "visit_move"}:
            return None
        return self._after_sale(text, sig) or self._came_undone(text, sig) or self._complain(text, sig) or self._nobody_came(text, sig) or self._better(text, sig) or self._choose(text, sig) or self._errand(text, sig)

    # ---- משהו אצלנו לא היה בסדר

    def _complain(self, text: str, sig: set[str]) -> Plan | None:
        """תלונה על מה שקורה אצלנו. קודם מקשיבים, אחר כך מתנצלים ורושמים. לא מסבירים ולא מתווכחים."""
        s = self.s
        told = s.tries.get("complaint") == s.turn - 1        # אמר שהוא רוצה להתלונן, ועכשיו הוא מספר
        if not (told or "complaint" in sig) or s.waiting or s.mode in ("retention", "support") or s.did("ticket") or "obj:competitor" in sig \
                or s.mode == "sales" and not _COMPLAIN.search(text) or _ELSEWHERE.search(text) or "billing" in sig or "question" in sig and not told:
            return None
        s.mode, s.client = "service", True
        if not told and (len(text.split()) <= 6 and _COMPLAIN.search(text) or _VAGUE.search(text) and not _WHAT_HAPPENED.search(text)):
            s.tries["complaint"] = s.turn
            return Plan(scripted=self.line("complaint_open"))
        s.topic = ". ".join(self.said[-2:] if told else [text])[:200]
        return self._escalate(None, "complaint")

    def _came_undone(self, text: str, sig: set[str]) -> Plan | None:
        """"עשיתי אצלכם טיפול לפני שבוע, ועכשיו האוטו עושה רעש". לא מוכרים לו עוד טיפול: מתנצלים, מזכירים את האחריות, ומעבירים."""
        s = self.s
        if s.did("ticket") or not (_BY_US.search(text) and _WRONG_SINCE.search(text)) or self._find_problem(text) or sig & {"cancel", "billing", "return_item"}:
            return None
        s.mode, s.client, s.topic = "service", True, text[:200]
        cover = next((self.fill(x) for x in self.b.policies if _COVER.search(x)), "")
        return self._escalate(None, "again", lead=f"{self.line('sorry_again')} {cover.rstrip('.')}{'.' if cover else ''}".strip())

    def _apologise(self, text: str, sig: set[str]) -> Plan | None:
        """"אני צריכה התנצלות אמיתית". אומרים סליחה, פשוט ובלי להסביר."""
        s = self.s
        if "sorry" not in sig or not (s.client or s.did("ticket") or s.tries.get("calm")) or s.tries.get("sorry"):
            return None
        s.tries["sorry"] = 1
        rest = self._question(s.waiting) if s.waiting in ("name", "phone") else ""
        return Plan(scripted=f"{self.line('sorry_truly')} {rest}".strip(), open=not rest)

    def _nobody_came(self, text: str, sig: set[str]) -> Plan | None:
        """"הטכנאי לא הגיע", "אף אחד לא חזר אליי". לא חוקרים אותו: מתנצלים ומטפלים."""
        s = self.s
        if not sig & {"no_show", "no_call"} or s.did("ticket") or s.mode in ("support", "retention") or "obj:competitor" in sig or _ELSEWHERE.search(text) \
                or s.mode == "sales" and (s.pitched or s.learned):
            return None
        if "no_show" not in sig:                             # חיכה לשיחה, ועכשיו יש מי שמדבר איתו
            if s.tries.get("no_call") or self.direction == "outbound" and _GO.search(text):      # "חיכיתי שתתקשרו"
                return None
            s.tries["no_call"] = 1
            return Plan(scripted=self.line("no_call"), ask=self._resume())
        s.mode, s.client, s.waiting, s.topic = "service", True, None, text[:200]
        return self._escalate(None, "no_show")

    # ---- יש לעסק מה לתת לו, ולא צריך לאיים בעזיבה כדי לקבל את זה

    def _better(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if "retention" not in self.b.modes or s.waiting or s.mode not in ("", "service") or s.offers_used or s.did("ticket") or _LOOKING.search(text):
            return None
        client = s.client or "existing" in sig
        if _MOVING.search(text) and (client or _WHAT_TO_DO.search(text)):
            reason = "moving"
        elif client and (sig & {"loyal", "obj:price", "discount", "cheapest", "obj:cheaper"} or {"pays", "theirs"} <= figures(text).keys()) or "loyal" in sig and "existing" in sig:
            reason = "price"
        else:
            return None
        s.client, s.topic = True, s.topic or text[:200]
        if not self._answers(reason):
            s.mode = "service"
            return self._escalate(None, "request")
        if reason == "price" and "loyal" in sig and not any(self._monthly(o) for o in self.b.offers if "price" in o.reasons):
            s.mode = "service"                                  # ההצעה היחידה היא לעבור למוצר אחר, והוא ביקש יחס הוגן למה שיש לו
            return self._escalate(None, "price", first="loyal_first")
        s.mode, s.stage, s.cancel_reason = "retention", "offer", reason
        self._figures(text)
        return self._offer(text, sig, True)

    def _staying(self, text: str, sig: set[str]) -> Plan:
        """קיבל הצעה בלי שדיבר על עזיבה. לא שואלים אותו "להישאר, או לבטל?", כי הוא לא ביקש לבטל."""
        s = self.s
        asks = "question" in sig
        if s.tries.get("thinking") == s.turn - 1 and (sig & {"yes", "mood:happy"} or self._send_it(text)):
            return self._in_writing()
        if s.cancel_reason == "moving" and not asks and not sig & {"no", "obj:think", "obj:consult", "obj:not_interested", "obj:no_need", "obj:price"}:
            plan = self._keep()                              # "לרמת גן", "בחודש הבא": כבר מוסר פרטים
            self.store.add_to_ticket(self.call_id, "retention", f'הלקוח אמר: "{text}"')
            return plan
        if plan := self._about_money(text, sig):
            return plan
        if MY_CASE.search(text):                              # "שיתחשבו במקרה שלי": רוצה תשובה מהצוות, ולא עוד הצעה
            s.mode = "service"
            return self._escalate(None, "price", first="my_case")
        if not asks and (self._takes_it(text) or sig & {"yes", "buy", "mood:happy"} and "no" not in sig):
            return self._keep()
        if "what_now" in sig:
            return Plan(scripted=self.line("retention_activate"))
        if self._wants_more(text) or sig & {"discount", "cheapest", "obj:price"}:
            return self._more_than_that(text)
        if _UNFAIR.search(text) and not s.tries.get("unfair"):      # נעלב. ההצעה היא בדיוק התשובה לזה, אבל קודם מכירים בזה
            s.tries["unfair"] = 1
            return Plan(scripted=f"{self.line('fair_point')} {self.line('retention_activate')}")
        if s.cancel_reason == "price" and self._not_that(text, sig):
            return self._price_check()
        if sig & {"obj:think", "obj:later", "obj:consult"}:
            if s.tries.get("thinking"):
                return self._leave_open()
            s.tries["thinking"], s.outcome = s.turn, s.outcome or "undecided"
            return Plan(scripted=self.line("retention_think"))
        if asks:
            return self._terms(text, sig)
        if sig & {"no", "obj:not_interested", "obj:no_need"}:
            s.stage, s.outcome = "wrap", s.outcome or "info"
            return Plan(scripted=self.line("offer_declined"), open=True)
        return self._llm(self._stage_note("offer", "retention", facts=s.released[-1:]), text, sig, ask=self.line("retention_activate"))

    def _not_that(self, text: str, sig: set[str]) -> bool:
        """לא מה שהצענו, אבל כן רוצה שיתחשבו בו: "אני לא רוצה פחות שיעורים", "אז מה כן אפשר?"."""
        s = self.s
        return bool(s.offers_used) and not s.leaving and not s.did("ticket") and bool(_ELSE.search(text) or sig & {"no", "obj:no_need", "obj:not_interested"} and len(text.split()) > 3)

    def _price_check(self) -> Plan:
        self.s.mode = "service"
        return self._escalate(None, "price", first="price_first")

    # ---- לבחור מוצר ולסגור: שדרוג, המשך אחרי ניסיון, או מתנה

    def _choose(self, text: str, sig: set[str]) -> Plan | None:
        """אומרים מחיר, הלקוח בוחר, והצוות סוגר. לא מתחילים איתו מכירה מההתחלה."""
        s = self.s
        if "upgrade" in sig and s.focus and s.tries.get("choose") and not s.waiting:      # "סבבה, תשדרג אותי", אחרי ששאל כמה זה
            return self._collect_choice(text, sig)
        kind = "gift" if _GIFT.search(text) and not s.pitched and not ("question" in sig and _VOUCHER.search(text)) else "go_on" if s.client and "buy" in sig and self.b.goal == "book" else "upgrade" if "upgrade" in sig else ""
        if not kind or s.waiting or s.mode in ("retention", "support") or s.did("ticket") or s.mode == "sales" and (s.learned or s.pitched or "question" in sig):
            return None
        if kind == "gift" and "question" in sig and self.know.answer(text):
            return None
        s.mode, s.client, s.topic, s.picking = "service", kind != "gift" or s.client, text[:200], kind
        if kind == "gift":
            s.themes.append("gift")
        choices = self._choices()
        if not choices and kind == "gift" and self.b.goal == "lead" and "question" not in sig:      # עוד אין מחירון. שואלים למי המתנה, והצוות סוגר
            s.mode, s.picking = "sales", ""
            return self._close(text, sig | {"buy"})
        if not choices:
            return self._escalate(None, "request")
        s.waiting = "choice"
        named = [p for p in self._named(text) if p in choices]
        if len(named) == 1:
            return self._propose(named[0], f"{self.line(f'{kind}_open')} {named[0].spoken}.")
        if "advice" in sig:                                  # "מה את ממליצה לקחת במתנה?": ממליצים, ולא מקריאים לו רשימה
            return self._recommend_one(self.line(f"{kind}_open"))
        listed = ", ו".join(p.spoken for p in choices[:2])
        return Plan(scripted=f"{self.line(f'{kind}_open')} {listed}.", ask=self.line("choice_which" if len(choices) > 1 else "choice_ok"))

    def _choices(self) -> list[Product]:
        """למי שכבר לקוח לא מציעים שיעור ניסיון."""
        priced = sorted((p for p in self.b.products if p.price and not p.addon), key=lambda p: p.price)
        lasting = [p for p in priced if "חד פעמי" not in p.per]
        return priced if self.s.picking == "gift" else lasting or priced

    def _recommend_one(self, lead: str = "") -> Plan:
        """הוא שואל מה כדאי לו: דבר אחד, והמחיר שלו."""
        choices, gift = self._choices(), self.s.picking == "gift"
        fit = self._fit(sure=True) if gift else self._fit(asked=True)
        if gift and fit not in choices:                      # מתנה היא לא מנוי חודשי, וגם לא הדבר הכי קטן שיש
            choices = [p for p in choices if not p.monthly] or choices
            fit = choices[len(choices) // 2]
        pick = fit if fit in choices else choices[0]
        name = pick.name if pick.spoken in self.last_reply or pick.price is None else pick.at      # המחיר באותו משפט, ולא אותו שם פעמיים
        return self._propose(pick, f"{lead} {self.line('choice_pick', name=name)}".strip())

    def _nth(self, text: str, choices: list[Product]) -> Product | None:
        """"השני", "היקר יותר": מתוך מה שאמרנו עכשיו, ולפי הסדר שבו זה נאמר."""
        told = sorted((p for p in choices if p.spoken in self.last_reply), key=lambda p: self.last_reply.index(p.spoken))
        if _TOP.search(text) or _LOW.search(text):
            by_price = sorted(told if len(told) > 1 else choices, key=lambda p: p.price or 0)
            return by_price[-1 if _TOP.search(text) else 0]
        for i, pattern in _NTH.items():
            if pattern.search(text):
                order = told if len(told) > max(i, 0) and len(told) > 1 else choices
                return order[i] if len(order) > max(i, 0) else None
        return None

    def _propose(self, p: Product, say: str) -> Plan:
        """מוצר אחד על הפרק, והשאלה אם הולכים עליו."""
        self.s.focus, self.s.waiting, self.s.tries["one"] = p.id, "choice", 1
        return Plan(scripted=say, ask=self.line("choice_ok"))

    def _other_size(self, text: str, sig: set[str], one: Product | None) -> Plan | None:
        """"יש משהו גדול יותר?", "זה קצת הרבה": הצעד הבא למעלה, או הכי קטן שיש."""
        choices = sorted(self._choices(), key=lambda p: p.price)
        finer = FINER.search(text) or SPECIAL.search(text)
        bigger = _BIGGER.search(text) or finer
        if not bigger and not (_CHEAPER.search(text) or sig & {"obj:price", "cheapest"}) or not choices:
            return None
        told = [p for p in choices if p.spoken in self.last_reply]
        now = one or (told[-1] if told else None)
        if bigger:
            alike = [p for p in choices if not now or p.per == now.per]      # "מנוי גדול יותר" הוא לא כרטיסייה
            p = next((p for p in alike if now and p.price > now.price), alike[-1])
            if p is one:                                     # כבר על הכי גדול, והוא מבקש עוד יותר
                s = self.s
                s.waiting = "choice"
                return Plan(scripted=self.line("choice_no_finer" if finer else "choice_no_bigger"))
            most = p is alike[-1]
        else:
            p, most = choices[0], True
            if one is p:
                return None
        up = ("choice_finest", "choice_finer") if finer else ("choice_biggest", "choice_bigger")
        return self._propose(p, f"{self.line(up[0 if most else 1] if bigger else 'choice_smaller')} {p.spoken}.")

    def _collect_choice(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        s.waiting = None
        one = next((p for p in self.b.products if p.id == s.focus and p.price), None) if s.tries.get("one") else None
        named = self._named(_AGE.sub(" ", text))
        if len(named) == 1 and _LEANS.search(text) and not sig & {"price_question", "whats_in"}:      # "אולי הכרטיסייה? זה נראה הכי טוב": בחר, ורק לא בטוח
            sig = sig - {"question"} | {"yes"}
        if not named and not self._nth(text, self._choices()) and (plan := self._other_size(text, sig, one)):
            return plan
        if "advice" in sig and not named:
            return self._recommend_one()
        if {"question", "buy"} <= sig:                       # "איך קונים?", "אז איך עושים את זה": כבר החליט
            if not one:
                s.waiting = "choice"
                return Plan(scripted=self.line("choice_how"), ask=self.line("choice_which"))
            sig = sig - {"question"}
        if "question" in sig and "what_offer" in sig | {"what_offer" if _WHAT_ELSE.search(text) else ""} and not self._named(text):      # "מה עוד יש?"
            s.waiting = "choice"
            told, choices = self.last_reply, self._choices()
            rest = [p for p in choices if p.spoken not in told] or choices
            return Plan(scripted=self.line("more_options", what=", ו".join(p.spoken for p in rest[:2])), ask=self.line("choice_which"))
        if "question" in sig and not any(k.startswith("obj:") for k in sig):
            p = next(iter(self._named(text) if len(self._named(text)) == 1 else []), None) or one
            ask = self.line("choice_ok" if p else "choice_which")
            s.focus, s.waiting = p.id if p else s.focus, "choice"
            s.tries |= {"one": 1} if p else {}
            if s.picking == "gift" and _HOW_GIVEN.search(text):
                return Plan(scripted=self.line("gift_how"), ask=ask)
            if answer := f"{p.spoken}." if p and "price_question" in sig else self._known_answer(text, sig):
                return Plan(scripted=answer, ask=ask)
            return self._llm(self._stage_note("answer", "service"), text, sig, ask=ask)
        if any(k.startswith("obj:") for k in sig) and not (len(text.split()) <= 5 and (_TOP.search(text) or _LOW.search(text))):      # "היקר יותר" הוא בחירה, ולא "יקר לי"
            return None
        priced = self._choices()
        pick = named[0] if len(named) == 1 else self._nth(text, priced)
        if "no" in sig and not pick:
            return Plan(scripted=self.line("offer_declined"), open=True)
        if not pick and sig & {"yes", "buy", "mood:happy", "upgrade"}:
            pick = next((p for p in priced if p.id == s.focus), None)
        if pick and pick.id not in s.priced and pick.spoken not in self.last_reply:      # בחר משהו שעוד לא שמע כמה הוא עולה
            return self._propose(pick, f"{pick.spoken}.")
        if pick and self.b.goal == "order" and s.picking == "gift":      # מתנה מחנות היא הזמנה רגילה
            s.mode, s.picking, s.focus = "sales", "", pick.id
            s.order_notes.append("זו מתנה")
            return self._start_order("", {"buy"})
        if pick:
            s.focus, s.topic = pick.id, f"{self.said[-1]}. נבחר: {pick.name}"
            return self._escalate(None, s.picking or "upgrade", lead=self.line("choice_taken", name=pick.name))
        if s.tries.get("choose"):
            return self._escalate(None, s.picking or "request")
        s.tries["choose"] = 1
        if one:                                              # כבר יש משהו על הפרק, והוא מספר עוד: "היא בת ארבעים"
            s.waiting = "choice"
            return Plan(scripted=f"{self.line('support_part')} {self.line('choice_ok')}")
        first = next((p for p in priced if p.id == self.b.first_step), None) if _BEGINNER.search(text) else None
        pick = first or self._fit(asked=True)                # "יש לי 100 מגה", "היא אף פעם לא עשתה": ממליצים, ולא שואלים שוב
        pick = pick if pick in priced else priced[0]
        return self._propose(pick, self.line("choice_first" if pick is first else "choice_pick", name=pick.name))

    # ---- סידורים: החשבון שלו, קבלה, משהו ששכח, ומילה טובה

    def _errand(self, text: str, sig: set[str]) -> Plan | None:
        """דברים שרק הצוות יכול לסגור. אומרים את זה ישר, ורושמים, במקום לשאול "איך אפשר לעזור?"."""
        s = self.s
        if s.waiting or s.did("ticket") or s.mode in ("retention", "support") or s.mode == "sales" and (s.learned or s.pitched):
            return None
        if "existing" in sig and "support" in self.b.modes and not sig & {"problem", "billing", "no_show"} and self._whats_with(text):
            s.mode, s.client, s.stage = "support", True, "identify"
            return self._support(text, sig)
        if _MY_PLAN.search(text) and not self.know.answer(text):      # "מה קורה עם המנוי שלי?"
            s.mode, s.client = "service", True
            return Plan(scripted=f"{self.line('support_see')} {self.line('what_about_it')}")
        if _WHERE_IS.search(text) and not self.b.calendar.get("what"):      # "מה קורה עם הטכנאי?". אנחנו לא רואים איפה הוא, וזה מה שצריך לומר
            s.mode, s.client, s.topic = "service", True, text[:200]
            return self._escalate(None, "no_show", first="where_is")
        if "return_item" in sig and not ("question" in sig and not s.client and "existing" not in sig):      # "אני רוצה להחזיר את המזרן, הוא קשה לי"
            rule = next((self.fill(x) for x in (self.know.answer(text), *self.b.policies) if x and _RETURNS.search(x)), "")
            s.mode, s.client, s.topic = "service", True, text[:200]
            return self._escalate(None, "return", lead=rule if not rule or rule.endswith((".", "!")) else f"{rule}.")
        if _READY.search(text) and "question" in sig and (_PICK_UP.search(text) or s.client or "existing" in sig or _BY_US.search(text)) and not self.know.answer(text):      # "האוטו שלי אצלכם מאתמול, הוא מוכן?"
            s.mode, s.client, s.topic = "service", True, text[:200]
            return self._escalate(None, "status")
        if s.tries.get("lost_item") == s.turn - 1:
            s.topic = ". ".join(self.said[-2:])[:200]
            return self._escalate(None, "lost_item")
        if "praise" in sig and "question" not in sig and "buy" not in sig and s.tries.get("praise", 0) < 2:
            s.mode, s.client, s.tries["praise"] = "service", True, s.tries.get("praise", 0) + 1
            return Plan(scripted=self.line("praise" if s.tries["praise"] == 1 else "praise_again"), open=True)
        if "account" in sig and "existing" not in sig and not s.client and "question" in sig and "לקבל" not in text and (hit := topic_of(text)) and hit[0].key == "invoice":
            return None                                      # "אפשר חשבונית?" של מי שעוד לא קנה
        ordered = bool(signals.ORDERED.search(text)) and self.b.goal != "book"
        kind = next((k for k in ("lost_item", "account") if k in sig), "") or ("request" if "request" in sig and (_MINE.search(text) or ordered) else "")
        if kind == "request" and ordered:                    # "הזמנתי עוגה לשישי, אפשר לשנות את הכיתוב?": אם זה אפשרי, ומי מסדר את זה
            s.mode, s.client, s.topic = "service", True, text[:200]
            return self._escalate(None, kind, lead=self.fill(self.know.answer(text)))
        if not kind or self.know.answer(text):
            return None
        s.mode, s.client = "service", True
        if kind == "lost_item":
            s.tries["lost_item"] = s.turn
            return Plan(scripted=self.line("lost_item"))
        s.topic = text[:200]
        return self._escalate(None, kind)
