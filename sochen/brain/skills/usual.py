"""השאלות ששואלים כל עסק: חניה, תשלום, נגישות, ותק, משלוחים. לכולן יש תשובה מיד, בלי לחכות למודל.
וגם השאלות של הענף שלו: קרטונים אצל מוביל, צום לפני ניתוח אצל וטרינר (asks בתוך kinds/).

מה שהעסק כתב נאמר גם כשהשאלה מנוסחת במילים אחרות לגמרי. ומה שהוא לא כתב נאמר ביושר ובשם הדבר
("לגבי החניה, אברר"), והשאלה מגיעה לבעל העסק. הרשימה עצמה ב-playbooks/topics.yaml.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from ...hebrew.numbers import spell_digits
from ...hebrew.parse import find_when
from ...hebrew.patterns import rx
from ...hebrew.places import place_in
from ...kinds import kinds
from ..calendar import hours_answer
from ..knowledge import suited, tokens
from ..plan import Plan
from ..playbook import TOPICS
from .orders import _ARRIVAL, _SHIPPING_COST


@dataclass(frozen=True)
class Topic:
    key: str
    about: str
    says: re.Pattern
    written: str                  # ביטוי, "$what", או "-"
    goals: tuple[str, ...]
    asked: tuple[str, ...]        # כך השאלה כתובה אצל עסקים
    trade: bool = False           # שאלה של ענף אחד
    more: bool = False            # כדי לברר צריך עוד פרטים: "יש מקום בסוף השבוע?" "...וכמה תהיו?"
    tells: bool = False           # עונים עליה גם כשהיא לא שאלה: "אני מתעניין בדירה שפרסמתם", "תספורת לילד"


_LETTERS = "(?:ו?[השבכלמ]|ו|ש[הבכלמ]|כש|מה|בה|כה)?"       # ב"עבודה בשבת" המילה היא "שבת"
_NEXT_WORD = re.compile(r" (?=\((?:\?:|\?P<what>)(?!\[| ))|(?<=\}) (?=[א-ת])")


def _topic(key: str, t: dict, trade: bool = False) -> Topic:
    says = _NEXT_WORD.sub(f" {_LETTERS}", t["says"]) if trade else t["says"]      # "עובדים (?:לילה|שבת)" הוא גם "עובדים בלילה"
    return Topic(key, t.get("about", ""), rx(says), t.get("written") or t["says"], tuple(t.get("goals") or ()), tuple(f"{q.strip()}?" for q in t.get("q", "").split("?") if q.strip()), trade, bool(t.get("more")), bool(t.get("tells")))


TOPICS_BY_KEY = {k: _topic(k, t) for k, t in TOPICS.items()}
_NOT_NOW = {"discount", "promo", "cancel", "billing", "problem", "ask_bot", "want_human", "compare"}
_NO_SUCH = rx(r"^(?:אין|לא)(?![א-ת])|חינם|ללא עלות|בלי תוספת|כלול|כלולה|בתשלום|₪|שקל|שקלים")      # תשובה טובה גם ל"כמה עולה החניה?"
_IF_IT = {"problem", "cancel", "billing"}                 # "מה קורה אם משהו נשבר?" היא שאלה, ולא תקלה
_HAS_A_PRICE = {"parking", "delivery", "home_visit", "events"}
_SHIPS = rx(r"(?:יש|עושים|עושה|מציעים|אפשר|ניתן|מה עם|אתם)(?: [א-ת]+){0,2} משלוח(?:ים)?|(?:שולחים|תשלחו|מביאים|תביאו|מגיע|מגיעים|יגיע|לשלוח)(?: [א-ת]+){0,2} (?:עד |ל)?(?:ה)?(?:בית|הביתה|אליי|אלינו|דלת)|"
            r"(?:שולחים|מגיעים|משלוחים|משלוח) (?:גם )?(?:ל|עד )[א-ת]+")
_COLLECT = rx(r"(?:לאסוף|איסוף|לבוא לקחת|לקחת (?:בעצמי|לבד|מ[א-ת]+)|לקנות (?:אצלכם|במקום|בחנות)|לבוא (?:לחנות|אליכם|לקנות))")
# חנות שמזמינים ממנה בטלפון, והוא רוצה לבוא בעצמו
_COME_IN = rx(r"(?:אפשר|רוצה|רוצים|רצינו|רציתי|בא לי|בא לנו|אשמח|נשמח|צריכה?|חשבתי|מעדיפה?) (?:אולי |פשוט |גם |קודם )*(?:לבוא|להגיע|להיכנס|לקפוץ|לבקר)(?! (?:להסכמה|לתוצאה|למסקנה))|"
              r"(?:אגיע|אבוא|אקפוץ|נגיע|נבוא|נקפוץ)(?: אליכם| לחנות| אולי| כבר)* (?:היום|מחר|מחרתיים|השבוע|הערב|בבוקר|בערב|ביום)|"
              r"לראות (?:את )?(?:ה?מכשיר|ה?מוצר|ה?מזרן|ה?סחורה|אותו|אותה|אותם|זה)(?: [א-ת]+)? ?(?:לפני|קודם|במקום|בחנות|פיזית)")
_SHOP = rx(r"אולם תצוגה|חנות(?! שמור)|לבוא (?:לראות|לנסות)")
_TODAY = rx(r"(?:לקבל|מקבלים|אקבל|יגיע|מגיע|תגיע|להגיע|שיגיע)(?: [א-ת]+){0,3} (?P<when>היום|מחר|עד מחר|עד הערב|הערב)|(?P<fast>משלוח (?:מהיר|אקספרס|דחוף)|אקספרס)")
_LENGTHS = {15: "רבע שעה", 20: "עשרים דקות", 30: "חצי שעה", 40: "ארבעים דקות", 45: "שלושת רבעי שעה", 50: "חמישים דקות", 60: "שעה", 75: "שעה ורבע", 90: "שעה וחצי", 120: "שעתיים",
            150: "שעתיים וחצי", 180: "שלוש שעות", 240: "ארבע שעות", 300: "חמש שעות", 360: "שש שעות", 480: "יום שלם"}


@cache
def of_trade(kind: str) -> tuple[Topic, ...]:
    return tuple(_topic(f"{kind}_{i}", a, trade=True) for i, a in enumerate(kinds()[kind].asks) if a.get("says")) if kind in kinds() else ()


def topic_of(text: str, goal: str = "", kind: str = "") -> tuple[Topic, str] | None:
    """על מה השאלה: (הנושא, המילה שהלקוח אמר כשיש כמה אפשרויות, כמו "ביט"). קודם השאלות של הענף, כי הן מדויקות יותר."""
    for t in (*of_trade(kind), *TOPICS_BY_KEY.values()):
        if (not t.goals or not goal or goal in t.goals) and (m := t.says.search(text)):
            return t, next((x for x in m.groupdict().values() if x), "")
    return None


class Usual:
    def _is_usual(self, text: str) -> bool:
        """אחת השאלות ששואלים כל עסק: חניה, תשלום, שעות."""
        return bool(topic_of(text, self.b.goal, self.b.kind))

    def _told_topic(self, text: str, sig: set[str]) -> str:
        """"אני מתעניין בדירה שפרסמתם ברחוב הרצל", "תספורת לילד": לא נשאלה שאלה, ובכל זאת יש לעסק מה לומר על זה. ריק כשהוא לא כתב."""
        hit = topic_of(text, self.b.goal, self.b.kind)
        if not hit or not hit[0].tells:
            return ""
        return self.fill(self._wrote(*hit, text) or self._somewhere(*hit, text))

    def _topic_words(self, text: str) -> str:
        """המילים של הלקוח על הנושא: "תספורת לילד". כך זה נרשם ביומן."""
        hit = topic_of(text, self.b.goal, self.b.kind)
        return hit[0].says.search(text)[0].strip() if hit else ""

    def _usual(self, text: str, sig: set[str]) -> str:
        """תשובה לשאלה ששואלים כל עסק. ריק כשזו שאלה אחרת, או כשזה בדיוק מה שהעסק עושה."""
        b = self.b
        hit = topic_of(text, b.goal, b.kind)
        if sig & (_NOT_NOW - _IF_IT if hit and hit[0].trade else _NOT_NOW):
            return ""
        if (b.goal == "order" or b.delivery_fee is not None) and (said := self._about_shipping(text)):
            return said
        if not hit:
            return ""
        topic, what = hit
        if topic.key == "events" and b.calendar.get("people") and not re.search("אירוע|לסגור", text):      # "לעשות אצלכם יום הולדת" במסעדה הוא שולחן
            return ""
        if "price_question" in sig:                          # "כמה עולה החניה?" נענית ב"יש חניה חינם", ולא במחירון
            said = self._wrote(topic, what, text) or self._somewhere(topic, what, text)
            if _NO_SUCH.search(said) or said and topic.trade and not self._named(text, sure=True) and not self._some_of(text):
                return self._once(self.fill(said), text)
            if topic.key not in _HAS_A_PRICE or self._named(text, sure=True) or self._some_of(text):
                return ""
        if topic.key == "hours" and (told := hours_answer(b.calendar, text, self.now())):
            return self._once(told, text)
        if topic.key == "cancel_rules" and self.s.booked and (hours := b.calendar.get("cancel_hours")):      # על המועד שקבענו עכשיו, ולא על מנוי
            return self.line("visit_terms", hours=f"{float(hours):g}")
        own = getattr(self, f"_usual_{topic.key}", None)
        if said := self._wrote(topic, what, text) or topic.key == "cancel_rules" and own(text, what) or self._somewhere(topic, what, text):
            return self._once(self.fill(said), text)
        if own and (said := own(text, what)):
            return said
        asked = set(tokens(what or topic.about))
        if topic.trade:                                      # "אתם גם אורזים?", כש"שירות אריזה" כתוב במחירון
            ours = any(asked <= set(tokens(f"{p.name} {' '.join(p.match)}")) for p in b.products)
        else:                                                # סוכן ביטוח לא עונה "לגבי ביטוח, אברר"
            ours = asked & set(tokens(f"{b.category} {b.name} {' '.join(p.name for p in b.products)}"))
        if not topic.about or ours:
            return ""
        if topic.more:                                       # מה שפנוי משתנה כל יום. אומרים מי בודק, ושואלים מה שהוא יצטרך לדעת
            self.s.tries["need_more"], when = self.s.turn, find_when(text, self.now())
            return self._unknown(text, f"{self._how_soon(text, when, asked=True) if when else ''} {self.line('free_unknown')}".strip())
        self.s.tries["usual"] = self.s.tries.get("usual", 0) + 1
        named, _, general = topic.about.partition(" | ")     # "תשלום במזומן", ומי ששאל "איך משלמים?" שומע "אמצעי התשלום"
        about = (named if what or not general else general).replace("$what", what)
        return self._unknown(text, self.line("topic_unknown" if self.s.tries["usual"] == 1 else "topic_unknown_more", about=about))

    def _wrote(self, topic: Topic, what: str, text: str) -> str:
        """מה שהעסק כתב על זה: באותה שאלה, או בשאלה אחרת על אותו נושא."""
        found = self._pattern(topic, what)

        def about_it(q: str, a: str) -> bool:                # "אפשר בתשלומים?" לא נענית ב"אין תשלום על הציוד"
            same = topic_of(q, self.b.goal, self.b.kind)
            return bool(same and same[0] is topic and (not what or same[1] in ("", what) or what in a)) or bool(found and found.search(a))
        for asks in (text, *topic.asked):
            q, a = self.know.match(asks, rules=False)
            if a and about_it(q, a) and (asks is text or (not what or what in a) and not self.know.rival(text, q, a)):
                return a
        return next((suited(text, a) for q, a in self.b.faq if a and any(about_it(x, a) and not self.know.rival(text, x, a) for x in q.split("?") if x.strip())), "")

    @staticmethod
    def _pattern(topic: Topic, what: str) -> re.Pattern | None:
        """לפי מה מזהים שמשפט של העסק עונה על זה."""
        if topic.written == "-" or topic.written == "$what" and not what:
            return None
        return rx(re.escape(what) if topic.written == "$what" else topic.written)

    def _somewhere(self, topic: Topic, what: str, text: str) -> str:
        """כתוב, אבל לא כתשובה לשאלה: בפרטים של מוצר, בכללים, או במה שהעסק מספר על עצמו."""
        found = self._pattern(topic, what)
        return (self._in_products(found, text) or next((x for x in self._sentences() if found.search(x)), "")) if found else ""

    def _in_products(self, found: re.Pattern, text: str) -> str:
        """"יש אחריות?": כתוב בפרטים של המוצרים. אומרים רק את החלק הזה, ואם הוא שונה ממוצר למוצר אומרים למי מה."""
        s, said = self.s, {}
        have = [(p, re.sub(r"^ו?עם ", "", c.strip())) for p in self.b.products for c in re.split(r"[.;] ?|, ", f"{p.details}. {p.benefit}") if found.search(c) and not self.know.rival(text, f"כמה זמן לוקח {p.name}", c)]
        for p, clause in [x for x in have if x[0].id in s.basket or x[0].id in (s.focus, s.recommended)] or have:
            said.setdefault(clause, p)
        if not said or len(said) > 3:
            return ""
        return f"{next(iter(said))}." if len(said) == 1 else f"{', ו'.join(f'ב{p.name} {clause}' for clause, p in said.items())}."

    def _sentences(self) -> list[str]:
        """כל מה שהעסק כתב, משפט משפט."""
        if not hasattr(self, "_written_lines"):
            b = self.b
            whole = [x for x in (*b.policies, *(a for _, a in b.faq)) if x]
            parts = [*(say for _, say in b.needs), *b.arguments.values(), b.cancel_policy, b.pitch, b.about, *(ln.strip("-• \t") for ln in b.knowledge.splitlines() if not ln.startswith("#"))]
            split = [x for part in (*(x for x in whole if len(x.split()) > 30), *parts) if part for x in re.split(r"(?<=[.!?])\s+", part)]
            self._written_lines = [f"{x.rstrip('.!? ')}." for x in (*(x for x in whole if len(x.split()) <= 30), *split) if len(x.split()) > 1]
        return self._written_lines

    # ---- משלוח ואיסוף, אצל מי שמזמינים אצלו בטלפון

    def _coming(self, text: str, sig: set[str]) -> Plan | None:
        """"בא לי לקפוץ אליכם מחר", לחנות: אומרים לאן, ולא מוכרים לו בטלפון."""
        s = self.s
        if self.b.goal != "order" or s.basket or s.waiting or s.did("payment_link") or not _COME_IN.search(text) or _COLLECT.search(text) \
                or sig & {"return_item", "problem", "existing", "billing", "cancel", "want_human"} or any(k.startswith("obj:") for k in sig):
            return None
        if told := next((a for q, a in self.b.faq if a and _SHOP.search(q)), ""):      # "אין אולם תצוגה. בשביל זה יש מאה לילות בבית"
            s.mode = s.mode or "sales"
            s.stage = "discover" if s.stage in ("open", "answer") else s.stage
            return self._answered(self._once(self.fill(told), text), text)
        place = self.fill(self.know.answer("איפה אתם נמצאים?", rules=False))
        if hours := hours_answer(self.b.calendar, "מתי אתם פתוחים?", self.now()):
            return Plan(scripted=f"{self.line('come_by')} {place} {hours}".replace("  ", " "), open=True)
        if place and not (re.search("מתי", text) or find_when(text, self.now())):
            return Plan(scripted=f"{self.line('come_by')} {place}", open=True)
        return Plan(scripted=self._unknown(text, self.line("topic_unknown", about="שעות הפתיחה" if place else "הגעה לחנות"), place), open=True)

    def _about_shipping(self, text: str) -> str:
        b, s = self.b, self.s
        if _SHIPPING_COST.search(text):
            return "" if b.delivery_fee is None else self._shipping_cost()
        time = self._delivery_time("מתי זה מגיע?")
        if m := _TODAY.search(text):                         # "אפשר לקבל את זה היום?"
            return f"{self.line('not_today', when=m['when'] or 'משלוח מהיר')} {time}" if time else self._unknown(text, self.line("topic_unknown", about="מועד המשלוח"))
        if _ARRIVAL.search(text) and (told := self._delivery_time(text)):
            return told
        if _COLLECT.search(text):
            place = self.fill(self.know.answer("איפה אתם נמצאים?", rules=False))
            if b.delivery_fee is not None:
                return f"{self.line('collect_yes')} {place}".strip()
            told = next((x for x in self._sentences() if re.search("איסוף|לאסוף|אולם תצוגה|אין חנות", x)), "")
            return self.fill(told) or self._unknown(text, self.line("topic_unknown", about="איסוף עצמי"))
        if not _SHIPS.search(text):
            return ""
        told = next((x for x in self._sentences() if re.search("לכל הארץ|בכל הארץ|משלוחים רק|שולחים רק|אזור החלוקה", x)), "")
        if told:
            return self.fill(told)
        if where := place_in(text):                          # "אתם שולחים לאילת?"
            return self._unknown(text, self.line("topic_unknown", about=f"משלוח ל{where}"))
        cost = self._shipping_cost() if b.delivery_fee is not None else self.fill(next((x for x in self._sentences() if re.search("משלוח", x) and re.search("כלול|חינם|ללא עלות|בלי תוספת|₪|שקל", x)), ""))
        cost = re.sub(r"^(?:כן|לא), ", "", cost)
        if cost.startswith("משלוח עד הבית"):                 # "משלוח עד הבית ללא עלות, תוך חמישה ימי עסקים."
            return f"כן, {cost}"
        if cost or time:
            s.tries["ships"] = 1
            return f"{self.line('ships_yes')} {cost or time}"
        return self._unknown(text, self.line("topic_unknown", about="משלוחים"))

    # ---- תשובות שלא תלויות במה שהעסק כתב

    def _usual_hours(self, text: str, what: str) -> str:
        """אין שעות קבלה, אבל ידוע מתי הצוות עובד."""
        staff = self.fill(str(self.b.handoff.get("hours_text") or "")).strip().rstrip(".")
        return f"{staff}. {self.line('me_always')}" if staff else ""

    def _usual_pay_how(self, text: str, what: str) -> str:
        """בחנות שמזמינים ממנה בטלפון ידוע דבר אחד: הצוות שולח קישור לתשלום."""
        if self.b.goal != "order":
            return ""
        if not what or "אשראי" in what:
            return self.line("pay_by_link")
        return self._unknown(text, self.line("topic_unknown", about=f"תשלום ב{what}"), self.line("pay_usually"))

    def _usual_our_phone(self, text: str, what: str) -> str:
        phone = str(self.b.handoff.get("phone") or "")
        return self.line("our_number_is", digits=spell_digits(phone)) if phone else self.line("our_number_out" if self.direction == "outbound" else "our_number")

    def _usual_language(self, text: str, what: str) -> str:
        return self._unknown(text, self.line("only_hebrew", what=what))

    def _usual_location(self, text: str, what: str) -> str:
        """"איפה החנות?", אצל מי שכתב שאין לו חנות."""
        return self.fill(next((a for q, a in self.b.faq if a and _SHOP.search(q)), "")) if _SHOP.search(text) else ""

    def _usual_remind(self, text: str, what: str) -> str:
        return self.line("we_remind") if self.b.calendar.get("reminder") else ""

    def _usual_owner(self, text: str, what: str) -> str:
        return self._unknown(text, self.line("who_owns"))

    def _usual_staff(self, text: str, what: str) -> str:
        return self._unknown(text, self.line("who_is_it"))

    def _usual_stock(self, text: str, what: str) -> str:
        return self.line("stock_checked")

    def _usual_reviews(self, text: str, what: str) -> str:
        trust = self.fill(self.b.arguments.get("trust", ""))
        return self._unknown(text, self.line("topic_unknown", about="ביקורות של לקוחות"), "" if self._told(trust) else trust)

    def _usual_cancel_rules(self, text: str, what: str) -> str:
        b, hours = self.b, self.b.calendar.get("cancel_hours") if self.b.goal == "book" else None
        ways = (b.cancel_policy, b.arguments.get("commitment", "")) if self.s.client else (b.arguments.get("commitment", ""), b.cancel_policy)      # מי שעוד לא לקוח שואל אם הוא מתחייב
        return self.line("visit_terms", hours=f"{float(hours):g}") if hours and not self.s.client else self.fill(ways[0] or ways[1])

    def _usual_duration(self, text: str, what: str) -> str:
        """"כמה זמן זה לוקח?": לפי מה שהעסק רשם ביומן."""
        if self.b.goal == "book" and self._one_for_all():
            return ""
        now = next((p for key in (self.s.service, self.s.focus, self.b.first_step) for p in self.b.products if p.id == key and p.minutes), None)
        if self.know.rival(text, f"כמה זמן לוקח {now.name if now else self.b.calendar.get('what', '')}", ""):      # "כמה זמן לוקח טסט?": היומן יודע רק כמה לוקח טיפול
            return ""
        minutes = now.minutes if now else int(self.b.calendar.get("minutes") or 0) if not any(p.minutes for p in self.b.products) else 0
        return self.line("takes_about", what=now.name if now else "זה", long=_LENGTHS[minutes]) if minutes in _LENGTHS else ""
