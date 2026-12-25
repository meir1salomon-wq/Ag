"""מכירה: לברר, להמליץ על דבר אחד, לענות להתנגדויות, ולהתקדם. בלי לחץ ובלי המצאות."""

from __future__ import annotations

import re

from ...hebrew.parse import find_when, number_words
from ...hebrew.patterns import rx
from .. import manners, signals, stories
from ..business import Product, _num
from ..catalog import mentions
from ..knowledge import tokens
from ..calendar import when_phrase
from ..plan import Note, Plan
from ..playbook import OBJECTIONS, STORIES
from .details import WILL_RETURN
from .orders import _ELSEWHERE, _TAKES, quote

_WHY = rx(r"מה גרם|מה (?:ה|מ)?ביא|למה |מה הסיבה|מאיפה הגיע")
# "הרופא המליץ לי", "אני רוצה לחזק את הרגליים", "יש לי פריצת דיסק": כבר אמר בשביל מה הוא כאן
_TOLD_WHY = rx(r"(?:רופאה?|אורתופדי?ת?|פיזיותרפיסטי?ת?|מיילדת|פסיכולוגי?ת?)(?: של[יהו]| שלנו)? (?:המליצה?|אמרה?|שלחה?|הציעה?|ביקשה?)|כוא(?:ב|בת|בים|בות) לי|"
               r"יש לי (?:כאבי|כאבים|בעיה|בעיות|פריצת|דלקת|מיגרנות|אירוע|מבחן|חתונה)|סובלת? מ|אחרי (?:לידה|ניתוח|פציעה|תאונה)|בעקבות|"
               r"(?:רוצה|רוצים|צריכה?|צריכים|מנסה|חשוב לי|חולמת?) ל(?!דעת|שאול|שמוע|ברר|קבוע|הזמין|בדוק|הבין|קבל|התחיל|נסות|דבר|קנות|תאם|הירשם|הצטרף|בוא|התייעץ|ראות|"
               r"שמור|הגיע|קחת|עשות|היות|חשוב|שלם|הכיר|תת|ומר|התקדם|החליט|מצוא|ספר)[א-ת]{3,}(?! (?:ל|ש)?(?:מנוי|שיעור|תור|מחיר))")
_ONLY_WHEN = rx(r"^(?:(?:אוקיי?|טוב|אז|ואם|סבבה|יופי|מעולה|בסדר|נגיד|אולי|אפשר|מה עם|ומה עם|יש|נגיד) ?,? ?)*(?:היום|מחר|מחרתיים|הערב|הבוקר|ב?יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי)|"
                r"השבוע|שבוע הבא)(?:,? (?:ב|אחרי ה?|לפני ה?)?(?:בוקר|צהריים|ערב|אחר הצהריים|(?:שעה )?(?:אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|\d{1,2}(?::\d\d)?)(?: וחצי| ורבע)?))*[\s?.!]*$")
_CHOICES = re.compile(r"(?:,|בין) (?:[א-ת'\"]+(?: [א-ת'\"]+)?,? )*(?:[א-ת'\"]+ )?או [א-ת'\"]+(?: [א-ת'\"]+)?\?$")      # ", בשיחות עבודה או בנסיעות?"
_WHAT_DATE = rx(r"לאיזה תאריך|לאיזה יום|(?<![א-ת])ומתי(?![א-ת])|^מתי(?![א-ת])")
_WHAT_FOR = rx(r"מה (?:צריך|צריכים|רוצים|תרצה|תרצי|בא לך|מחפשים|עושים)(?![א-ת])|(?:איזה|על איזה) (?:טיפול|שירות)|במה מדובר")      # מי שכבר אמר איזה טיפול הוא רוצה ענה על זה
_INTEREST = rx(r"(?:ראיתי|שמעתי|הבנתי|אמרו לי) ש(?:יש לכם|אתם|יש אצלכם)|לעבור אליכם|להחליף (?:ספק|חברה)|מתעניינת?|מתעניינים|מעוניינת?(?! לבטל)|מעוניינים(?! לבטל)|מחפש|ראיתי (?:פרסום|מודעה|אתכם|שאתם)|שמעתי עליכם|לפרטים|"
               r"(?:תעזור|תעזרי|תעזרו) לי (?:לבדוק|להבין|למצוא)|רוצה (?:פרטים|לשמוע|לדעת|לנסות)|לשמוע (?:עוד |קצת )?(?:על|פרטים)")
_NEEDS_IT = rx(r"(?<![א-ת])(?:צריכה?|צריכים|רוצה|רוצים|מחפשת?|מחפשים|חשבתי על|חשבנו על|רציתי|רצינו|אשמח ל|בא לי|בא לנו)")
_FOR_ME = rx(r"(?:להציע|למכור|לתת) (?:לי|לנו)")          # "מה את רוצה להציע לי?", אחרי ששמע מי אנחנו
_HELP = rx(r"עזרה|תמיכה|תקלה|בעיה|לתקן|לבטל|להתנתק|לעזוב|להחליף סיסמ")
# כשיש כמה התנגדויות במשפט אחד עונים על הראשונה כאן. מי שלוחצים עליו או שנפגע, קודם כול מקשיבים לו.
# "יקר, ויש לי כבר מנוי": קודם מה שמיוחד ללקוח הזה, ואחר כך המחיר, שאותו אומרים כולם
_ORDER = ("not_interested", "settled", "gone", "pressure", "bad_experience", "time", "send_info", "human", "bad_reviews", "no_money", "consult", "tried_before",
          "not_for_me", "cheaper", "shopping_around", "competitor", "distance", "busy_life", "trust", "commitment", "price", "think", "no_need", "later")
# "כמה אנשים אתם בבית?" כשהוא כבר אמר "אנחנו שניים". אין דבר שנשמע יותר כמו טופס
_HOW_MANY = rx(r"כמה (?:אנשים|נפשות|אתם|תהיו|סועדים|אורחים|משתתפים)(?![א-ת])")
_NOTHING = rx(r"^(?:(?:כן|לא|אה+|אוקיי|אוקי|טוב|בסדר|נו|מממ*|אממ*|הבנתי|סבבה|הלו)[\s,.!?]*)+$")      # מילה שלא עונה על "כמה" או על "מה"
_OPEN_Q = rx(r"(?:^|, )(?:ו|אז |ורק |רק )?(?:ל|ב|מ)?(?:כמה|מה|איך|איפה|מתי|איזה|איזו|מי)(?![א-ת])")
_WAS = rx(r"(?<![א-ת])(?:היה|הייתה|היו)(?![א-ת])|\.\.|…")      # "וואו, זה היה מטורף..." הוא סיפור
_YES_NO = rx(r"^(?:אה+[, ]*)?(?:כן|לא|אין|יש)(?![א-ת])(?! (?:יודעת?|בטוחה?))")
_N = r"(?:שני|שתי|שניים|שתיים|שלושה|שלוש|ארבעה|ארבע|חמישה|חמש|שישה|שש|שבעה|שבע|שמונה|תשעה|תשע|עשרה|עשר|\d+)"
_PEOPLE = rx(rf"(?:אנחנו|אנו|נהיה|נבוא|היינו) (?:רק |בערך |כבר )?(?:זוג|שנינו|שתינו|{_N})(?![א-ת])|(?<![א-ת])(?:זוג|לבד|משפחה של)(?![א-ת])|(?<![א-ת]){_N} (?:אנשים|נפשות|ילדים|סועדים|אורחים|שותפים|מבוגרים)|רק אני(?![א-ת])")
_PAYS = rx(r"(?<![א-ת])(?:ו)?(?:משלמת?|משלמים|עולה לי|עולה לנו|יורד לי|יורד לנו|גובים ממני|גובים מאיתנו|לוקחים ממני|לוקחים לי)(?![א-ת])")
_FOR_WHAT = rx(r"(?<![א-ת])(?:על |ב|ל)?מה (?:בדיוק |בעצם )?(?:אני |אנחנו )?(?:משלמת?|משלמים|מקבלת?|מקבלים)(?![א-ת])")
_PER_VISIT = rx(r"(?<![א-ת])(?:לשיעור|לטיפול|לפגישה|לביקור|לשעה|לשנה|לפעם|חד פעמי|בשנה)(?![א-ת])")
_RIGHT_NOW = rx(r"(?<![א-ת])(?:עכשיו|כבר היום|מיד|על המקום)(?![א-ת])")
_IS_IT_ENOUGH = rx(r"(?<![א-ת])(?:מספיק|מתאים|טוב|בסדר|כדאי|עדיף|מומלץ)(?:ה|ים)?(?![א-ת])")
_LIKES = rx(r"(?:נשמע|נראה)(?: לי)?(?: ממש| מאוד| די| באמת| סך הכול)* (?:מעניין|טוב|מעולה|נחמד|מדהים|מגניב|יפה|נהדר|מצוין|כיף|סבבה)(?![א-ת])|^(?:(?:זה|ממש|וואו|מאוד|אה)[ ,]+)*(?:מעניין|נחמד|יפה|מגניב)[\s.!]*$")
_ASKS_WHEN = rx(r"(?<![א-ת])(?:מתי|תוך כמה|כמה זמן|כמה מהר|באיזה יום|באיזו שעה|איזה (?:ימים|שעות))(?![א-ת])")
ARRIVAL = rx(r"(?<![א-ת])(?:ל|ש?ה|ש|מ|כשה)?(?:התקין|התקנה|מתקינים|תתקינו|יתקינו|טכנאי|שליח|משלוח|הגיע|מגיעים|יגיעו?|תגיעו|יבואו?|תבואו|תשלחו|שולחים|מתחילים|התחיל|מתחברים|התחבר|יחברו|תחברו)(?![א-ת])")
_LETS_GO = ("not_interested", "no_need", "gone", "settled")          # שאלה אחת לכל היותר, ואז נפרדים
_LACKING = rx(r"לא (?:כל כך|ממש|משהו|הכי)|ככה ככה|יש (?:קצת )?(?:בעיות|תקלות)|איטי|נתקע|יקר|חסר לי|הייתי רוצה|האמת ש(?:לא|יש)|מתחרטת?|חבל")
# תשובה במילה על "מה מפריע לך בזה?"
_BARE = {"price": rx(r"(?<![א-ת])ה?(?:מחיר|כסף|עלות|סכום|תשלום)(?![א-ת])"), "busy_life": rx(r"(?<![א-ת])ה?(?:זמן|זמנים|שעות|לו\"?ז|ימים)(?![א-ת])"),
         "distance": rx(r"(?<![א-ת])ה?(?:מרחק|מיקום|נסיעה|נסיעות|רחוק)(?![א-ת])"), "commitment": rx(r"(?<![א-ת])ה?(?:התחייבות|חוזה)(?![א-ת])")}
# אחרי "מה מפריע לך בזה?" באה תשובה, ולהתנגדויות האלה יש מדרגה שנייה שעונה לעניין
_DEEPER = ("price", "no_money", "think", "later", "competitor", "cheaper", "shopping_around", "busy_life", "distance", "trust", "bad_reviews", "tried_before", "not_for_me",
           "commitment", "bad_experience")
_JUST_ANSWERS = {"yes", "no", "unsure", "sounds_ok", "suits", "complaint", "greeting_only"}      # כל סימן אחר פותח נושא חדש, ועליו עונים קודם
_NOTHING_MORE = rx(r"^(?:(?:לא|אין|כלום|שום דבר|זהו|זה הכו?ל|משהו מיוחד|בסדר|תודה|נראה לי|זה|ש?עונה)(?![א-ת])[\s,.!]*)+$")
_ELSE_Q = rx(r"(?:יש|מה) עוד(?![א-ת])|עוד משהו")
_UNCLEAR_Q = rx(r"יש משהו (?:שלא|אחד)")
_ASIDE_Q = rx(r"זה מה שחיפשת")
_SMALLEST_Q = rx(r"הכי קטן")
_SMALLEST = rx(r"הכי קטן|ה?קטן(?![א-ת])|(?:לשמוע|תגיד[יו]?|ספר[יו]?|תספר[יו]?|מה זה)(?![א-ת])")
_BORROW = {"shopping_around": ("competitor", "price"), "cheaper": ("competitor", "price"), "bad_reviews": ("trust",)}          # תשובה קרובה, אם העסק לא כתב אחת משלו
_PARTNER = rx(r"(?<![א-ת])(?:ל|ב|מ|עם |את )?(אשתי|בעלי|ה?אישה(?! ש)|ה?בעל(?! ש)|ה?שותפה?(?: שלי)?|ה?הורים(?: שלי)?|אמא(?: שלי)?|אבא(?: שלי)?|בן ה?זוג|בת ה?זוג|"
              r"ה?חברה? שלי|ה?בוס(?:ית)?(?: שלי)?|ה?מנהלת?(?: שלי)?|ה?ילדים|ה?בת שלי|ה?בן שלי)(?![א-ת])")
_YOURS = {"אשתי": "אשתך", "בעלי": "בעלך", "אישה": "אשתך", "בעל": "בעלך"}
COST = rx(r"(?<![א-ת])ה?(?:מחיר(?:ים)?|עול(?:ה|ים|ות)|עלות|תעריף)(?![א-ת])")
# "יש הנחה לסטודנטים?" היא שאלה על קבוצה מסוימת, ולא התמקחות
_GROUP = rx(r"(?<![א-ת])(?:ל|ה|של |אני |אנחנו )*(סטודנט(?:ים|ית|יות)?|חייל(?:ים|ת|ות)?(?: משוחרר(?:ים|ת)?)?|גמלא(?:ים|י|ית)|פנסיונר(?:ים|ית|יות)?|אזרחים ותיקים|נכ(?:ים|ה)|"
            r"משפחות|זוגות|קבוצות|מורים|מורות|מילואימניק(?:ים)?|תושבי(?:ם| [א-ת]+)|אחים|עובדי [א-ת]+|ילדים|נוער|לקוחות (?:קיימים|חדשים|ותיקים))(?![א-ת])")
_GROUPS = {"סטודנט": "סטודנטים", "סטודנטית": "סטודנטים", "סטודנטיות": "סטודנטים", "חייל": "חיילים", "חיילת": "חיילים", "חיילות": "חיילים", "חייל משוחרר": "חיילים משוחררים",
           "חיילת משוחררת": "חיילים משוחררים", "גמלאי": "גמלאים", "גמלאית": "גמלאים", "פנסיונר": "פנסיונרים", "פנסיונרית": "פנסיונרים", "נכה": "נכים", "מילואימניק": "מילואימניקים"}


_ANSWER_NOW = rx(r"(?:רוצה|רוצים|צריכה?|אפשר|תגיד[יו]?|תנו?|תני|תענ[יו]|תענה) (?:לי |לקבל |לשמוע |לדעת )*(?:את )?(?:(?:ה?(?:תשובה|תשובות|מידע|פרטים)|זה) )(?:כבר |ממש )?(?:עכשיו|כאן|פה|במקום|מיד|ישר)(?![א-ת])")


_YOU_SEND = rx(r"(?<![א-ת])(?:שולחת?|שולחים|תשלחי?|תשלחו|לשלוח)(?![א-ת])")
_A_QUESTION = rx(r"^(?:שאלה|עדיף לשאול|טוב ששאלת)(?![א-ת])")
DO_YOU = rx(r"(?<![א-ת])(?:אתם|אתן) [א-ת]+ים(?: [א-ת]+){0,2}\s*\?")


_SAW_PROMO = rx(r"(?:ראיתי|ראינו|שמעתי|שמענו|קראתי|קיבלתי|כתוב|כתבתם|פרסמתם|שלחתם|אמרו|אמרתם|נאמר|סיפרו|הבטחתם|מפורסם|מופיע|לפי הפרסום)(?![א-ת])")


_ONLY_ASKING = rx(r"(?:רק|סתם|פשוט|בינתיים) (?:שואלת?|שואלים|שאלתי|שאלנו|בודקת?|בודקים|מתעניינת?|מתעניינים|מבררת?|מבררים|התעניינתי|רציתי (?:לדעת|לשאול|לברר))(?![א-ת])")


class Sales:
    def _sales(self, text: str, sig: set[str]) -> Plan:
        s = self.s
        if "firm_no" in sig and (s.refusals or s.objections or s.pitched):
            return self._refused()
        if s.stage != "wrap" and (confirmed := self._confirm(text)):          # "אין התחייבות, נכון?" הוא וידוא, ולא התנגדות
            return self._answered(confirmed, text)
        if s.turn > 1 and _ONLY_ASKING.search(text) and "question" not in sig and len(text.split()) <= 8 and not {x for x in sig if x.startswith("obj:")} - {"obj:think"}:
            return Plan(scripted=self.line("only_asking"))   # "לא, אני רק שואלת"
        if plan := self._after_objection(text, sig):
            return plan
        if s.stage == "discover" and _NOTHING.match(text) and not s.tries.get("ask_again") and _OPEN_Q.search(asked := re.split(r"(?<=[.!?])\s+", self.last_reply.strip())[-1]):
            s.tries["ask_again"] = 1                        # "כמה אנשים אתם בבית?" "כן"
            return Plan(scripted=f"{self.line('ask_again')} {asked}", again=True)
        if s.stage == "discover" and _NOTHING.match(text) and not self.last_reply.rstrip().endswith("?") and (q := self._discovery(text)):      # "אוקיי" אחרי תשובה: ממשיכים
            return Plan(scripted=self.fill(q))
        kind = next((k for k in _ORDER if f"obj:{k}" in sig), None)
        if kind == "no_need" and "obj:later" in sig:          # "עכשיו זה לא מתאים לי"
            kind, sig = "later", sig - {"obj:no_need"}
        if kind == "not_for_me" and self.b.goal != "book" and not self._argument(kind):      # "לא בטוח שזה מתאים לי", על אינטרנט: זו התלבטות, ולא פחד
            kind, sig = "think", sig - {"obj:not_for_me"}
        if s.tries.get("send_offer") == s.turn - 1 and "no" in sig and kind in (None, "send_info", "no_need") and not s.objections.get("send_info"):      # "לא, תגידו לי את זה עכשיו"
            return Plan(scripted=self.line("inside_which"))
        if kind in (None, "later", "time") and _ANSWER_NOW.search(text) and not self._known_answer(text, sig):      # "לא, אני רוצה את התשובה עכשיו"
            return Plan(scripted=self.line("answer_now" if s.owed else "inside_which"), open=True)
        if s.tries.get("send_offer") == s.turn - 1 and ("yes" in sig or _YOU_SEND.search(text)) and kind in (None, "send_info", "pressure"):      # "שאשלח לך את זה כתוב?" "כן", "את באמת שולחת?"
            s.objections["send_info"] = 1
            return self._objection("send_info", text, sig)
        if not kind and self.last_reply.endswith("?") and len(text.split()) <= 4 and (s.stage in ("match", "close") or s.refusals or s.objections):
            kind = next((k for k, word in _BARE.items() if word.search(text)), None)      # "מה מפריע לך בזה?" "המחיר"
        if s.tries.get("refused") == s.turn - 1 and (plan := self._after_refusal(kind, text, sig)):
            return plan
        if not kind and "unsure" in sig and s.stage in ("match", "close"):      # "לא יודעת" על המלצה היא התלבטות. על שאלת בירור היא סתם תשובה
            kind = "think"
        if s.tries.get("consult") == s.turn - 1 and (plan := self._consulted(kind, text, sig)):
            return plan
        if kind in (None, "competitor", "price") and not s.pitched and (theirs := self._pays_now(text)):
            q = self._discovery(text) if s.stage == "discover" else ""
            return Plan(scripted=theirs, ask=self.fill(q) or self._next_question(text))
        if kind == "competitor" and s.stage == "discover" and not (s.pitched or s.asked or s.priced) and "question" not in sig:
            return Plan(scripted=self.line("with_other"), ask=self._next_question(text))      # "אני היום אצל חברה אחרת": מספר איפה הוא, ועוד לא מתנגד
        if kind:
            return self._objection(kind, text, sig)
        if "promo" in sig and not s.tries.get("promo") and not s.objections.get("discount") and not _GROUP.search(text) and not self.know.search(text, must="מבצע"):
            s.tries["promo"] = 1
            if _SAW_PROMO.search(text) or s.tries.get("message") == s.turn - 1:      # הוא ראה מבצע. לא אומרים לו שאין, רק כי לא כתבו לנו
                prices = "" if s.priced else self._price(text)
                return Plan(scripted=f"{self._unknown(text, self.line('promo_claim'))} {self.line('promo_without', prices=prices) if prices else ''}".strip(), open=True)
            self.store.add_gap(self.b.id, text, self.call_id, self.now())
            return self._answered(f"{self.line('no_promo')} {'' if s.priced else self._price(text)}".strip(), text)
        if "discount" in sig and not self.know.search(text, must="הנח"):
            if (m := _GROUP.search(text)) and not s.objections.get("discount"):
                said = self._unknown(text, self.line("discount_group", group=_GROUPS.get(m[1], m[1])))
                q = self._next_question(text, lead="meanwhile")
                return Plan(scripted=said, ask=q, open=not q)
            return self._discount()
        if "what_now" in sig and s.stage in ("match", "close"):      # המלצנו, והוא שואל איך ממשיכים
            return self._close(text, sig)
        if sig & {"advice", "what_now"} and (product := self._fit(asked=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if s.did("send_info") and not s.phone and not s.tries.get("phone") and "question" not in sig:
            return self._ask("phone", self.line("send_ok"))          # אמר מה חשוב לו לקבל, ועכשיו צריך לדעת לאן לשלוח
        if s.stage == "wrap":
            return self._chat(text, sig)
        if self._about_time(text, sig):
            return self._close(text, sig)
        if "what_offer" in sig and (known := self._on_topic(text)):
            return self._answered(known, text)
        if "what_offer" in sig and not s.pitched and "price_question" not in sig and any(n not in s.used_needs for n in self._needs(text)) and (product := self._fit(asked=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id      # "מה יש לכם למתחילים?": אמר מה הוא צריך. לא עונים בנאום הכללי
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if "what_offer" in sig and s.tries.get("pitch") and not s.pitched and (product := self._fit(asked=True) if _FOR_ME.search(text) else self._fit(sure=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if "what_offer" in sig and s.tries.get("pitch") and not sig & {"whats_in", "price_question"} and (more := self._tell_more()):
            return self._answered(more, text)
        if "price_question" in sig and not (s.pitched or s.priced or self._named(text)) and (product := self._fit(sure=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id      # כבר סיפר מי הוא. מי ששואל עכשיו "כמה זה?" רוצה את המחיר שלו, ולא מחירון
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if "what_offer" in sig and self.b.pitch and not s.tries.get("pitch") and "price_question" not in sig and not ("whats_in" in sig and (s.priced or self._named(text, sure=True) or any(k.startswith("inside_") for k in s.tries))):
            s.tries["pitch"] = 1
            lead = self.line("outbound_about") if self.direction == "outbound" and s.turn <= 2 else ""
            return Plan(lead=lead, scripted=self.fill(self.b.pitch), ask=self._next_question(text))
        if "what_offer" in sig and not self.b.pitch and not s.tries.get("pitch") and not sig & {"price_question", "whats_in"} and (short := self._in_short()):
            s.tries["pitch"] = 1
            return Plan(scripted=short, ask=self._next_question(text))
        if self.b.goal == "lead" and "question" not in sig and s.waiting is None and (noted := self._time_by_phone(text, sig)):      # "אני צריכה תור למחר", אצל מי שחוזר ללקוח
            return self._close(text, sig | {"leave_details"}, noted)
        if "item" in sig and "buy" not in sig and (plan := self._present(text, sig)):
            return plan
        if self.b.goal == "order" and not (s.pitched or s.recommended or s.basket) and "question" not in sig and len(text.split()) >= 4 and self._meant(text) \
                and not ("buy" in sig and mentions(self.b.products, text)) and (product := self._fit(sure=True)):
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id      # "אני צריך משהו לטיסות": אמר בדיוק מה הוא צריך, ולא חוקרים אותו
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if "buy" in sig and "question" in sig and DO_YOU.search(text) and self._meant(text) and (answer := self._known_answer(text, sig)):
            return self._answered(answer, text)               # "אני רוצה לקנות רכב יד שנייה, אתם בודקים?": קונה רכב, ולא מאיתנו
        if "buy" in sig:
            return self._close(text, sig)
        if s.stage in ("match", "close") and "question" not in sig:
            if sig & {"yes", "sounds_ok"} or "mood:happy" in sig and len(text.split()) <= 6 and not _WAS.search(text):
                return self._close(text, sig)
            if "no" in sig:
                s.refusals += 1
                s.tries["refused"] = s.turn
                return self._refused() if s.refusals > 1 else Plan(scripted=self.line("soft_no"))
        if self.b.goal != "book" and s.pitched and s.stage in ("match", "close") and "question" in sig and ARRIVAL.search(text) \
                and ((when := find_when(text, self.now())) or self._when_is_it(text, sig) or _ASKS_WHEN.search(text)):
            return self._close(text, sig, " ".join(f"{self._how_soon(text, when)} {self.line('close_when')}".split()))      # מי ששואל מתי מתקינים כבר בפנים
        if plan := self._opening_hours(text, sig):
            return plan
        if answer := self._known_answer(text, sig):
            return self._answered(answer, text)
        if s.pitched and s.stage in ("match", "close") and "question" not in sig and (need := next((x for x in self._needs(text) if x not in s.used_needs), "")):
            s.used_needs.append(need)                        # "אני קמה עם כאבי גב", אחרי ההמלצה: העסק כתב בדיוק מה לומר על זה
            return self._answered(self.fill(need), text)
        if s.stage == "close":
            return self._toward(text, sig)
        if s.stage == "discover" and _LIKES.search(text) and "question" not in sig and not self._needs(text) and len(text.split()) <= 10 and (q := self._discovery(text)):
            return Plan(scripted=f"{self.line('glad')} {self.fill(q)}")      # "נשמע ממש מעניין"
        if "sounds_ok" in sig and s.priced and "question" not in sig:      # שמע מחיר, ו"נשמע סביר"
            return self._close(text, sig)
        if s.stage == "discover" and (plan := self._discover(text, sig)):
            return plan
        return self._recommend(text, sig)

    def _pays_now(self, text: str) -> str:
        """"אני משלם היום 140": משווים ביושר למה שעולה אצלנו, כשמדובר באותו דבר, מחיר לחודש."""
        ours = min((p.price for p in self.b.products if p.price and not p.addon and "חודש" in p.per), default=0)
        theirs = next((n for n in number_words(text) if 20 <= n <= 5000), 0)
        if theirs in {p.price for p in self.b.products} or _FOR_WHAT.search(text):      # "על מה אני משלם 99?": זה המחיר שלנו
            return ""
        if not (ours and theirs and _PAYS.search(text)) or _PER_VISIT.search(text) or "לי" in text.split() and "כמה" in text:
            return ""
        return self.line("pays_more" if theirs > ours * 1.05 else "pays_less", theirs=_num(theirs), ours=_num(ours))

    def _discover(self, text: str, sig: set[str]) -> Plan | None:
        """בירור: קודם שאלה אחת על מה שהלקוח עצמו סיפר, ואז שאלה של העסק. None כשכבר יודעים מספיק כדי להמליץ."""
        s = self.s
        if s.tries.get("which"):                            # כבר אמר שהוא רוצה להתחיל. לא חוקרים אותו
            return None
        need = self._needs(text)
        if need and self.b.goal == "book" and "life:pain" in sig and "question" not in sig and self.clinic and need[0] not in s.used_needs:      # שן כואבת אצל רופא שיניים: לא חוקרים, מקדימים תור
            s.used_needs.append(need[0])
            plan = self._close(text, sig | {"buy"})
            plan.scripted = f"{self.fill(need[0])} {plan.scripted}"
            return plan
        told = "question" not in sig and (need or self._moment(sig) or len(text.split()) >= 6)
        if s.asks_in_row >= 2 and (s.learned or need or s.tries.get("follow")):
            return None                                     # שאלנו פעמיים ברצף ויש עם מה לעבוד. עכשיו תורנו לתת משהו
        q = self._discovery(text)
        if not q and s.other and not s.tries.get("follow"):   # "אני מחפשת משהו לבת שלי": שאלה אחת עליה, ואז ההמלצה
            s.tries["follow"] = 1
            say, more = self._story(text, sig)
            return Plan(scripted=say, ask=more) if more else None
        if not q:
            return None
        first = told and not s.tries.get("follow") and s.asks_in_row < 2
        say, more = self._story(text, sig)
        if first and (more or not say):
            s.tries["follow"] = 1
            s.asked.remove(q)                               # השאלה של העסק נשמרת לתור הבא
        if say or more:
            nxt = more if first and more else f"{self.line('discovery_lead')} {self.fill(q)}" if len(s.asked) == 1 and not s.learned else self.fill(q)
            return Plan(scripted=say, ask=nxt) if say else Plan(scripted=nxt)
        if not need and not self._moment(sig) and "question" not in sig and self._names_us(manners.matter(text)):      # "היי, אני מחפשת מזרן": אין מה להגיב, רק לשאול
            return Plan(scripted=self.line("gladly"), ask=f"{self.line('discovery_lead')} {self.fill(q)}")
        if first:
            n = self._stage_note("follow")
            n.asks = True
            if need:
                n.facts.append(need[0])
            return self._llm(n, text, sig, ask=self.fill(q))
        n = self._stage_note("discover")
        if "question" in sig:
            n.do.insert(0, "לענות על השאלה של הלקוח מתוך המידע, במשפט אחד.")
        if need:
            n.do.append(f"הלקוח חשף צורך. להזכיר בקצרה, במילים פשוטות: \"{need[0]}\"")
            s.used_needs.append(need[0])
        return self._llm(n, text, sig, ask=self.fill(q))

    def _story(self, text: str, sig: set[str]) -> tuple[str, str]:
        """תגובה כתובה לסיפור מוכר, ושאלה שממשיכה אותו (stories.yaml). ריק כשהוא לא מוכר, ואז המודל מגיב."""
        s = self.s
        if "question" in sig:
            return "", ""
        if key := self._moment(sig):                         # התגובה עצמה נאמרת ב-_react
            return "", self._story_line(key, "ask")
        answering = bool(_YES_NO.match(text)) and any(self.fill(q) in self.last_reply for q in self.b.discovery)
        if s.other and "other" not in s.themes and "gift" not in s.themes:      # "אני מחפשת משהו לבת שלי"
            s.themes.append("other")
            return self._story_line("other", "say"), self._story_line("other", "ask")
        key = stories.theme(text, strict=answering) or ("fact" if answering and len(text.split()) <= 9 else "")
        if key in s.themes:                                  # הוא ממשיך באותו עניין. "נשמע מתיש" פעמיים כבר נשמע כמו הקלטה
            key = "fact"
        if not key and (len(text.split()) <= 4 or len(text.split()) <= 9 and _PEOPLE.search(text) and _HOW_MANY.search(self.last_reply)) and any(self.fill(q) in self.last_reply for q in self.b.discovery):
            key = "fact"                                     # תשובה קצרה לשאלה שלנו ("אנחנו שניים"). אין בה סיפור להגיב אליו
        if not key:
            return "", ""
        s.themes.append(key)
        return self._story_line(key, "say"), self._story_line(key, "ask")

    def _story_line(self, key: str, part: str) -> str:
        options = STORIES.get(key, {}).get(part)
        return self.fill(self._pick(f"story_{key}_{part}", options)) if options else ""

    def _consulted(self, kind: str | None, text: str, sig: set[str]) -> Plan | None:
        """אמר מה יהיה חשוב לאשתו. נותנים לו בדיוק את זה, שיהיה לו מה לספר לה, ומציעים לחזור אחרי שידברו."""
        s = self.s
        if sig & {"buy", "no", "when"} or kind in ("consult", "not_interested", "no_need", "time", "pressure", "send_info"):
            return None
        fact = (self._price(text, recap=True) if COST.search(text) or "price_question" in sig or kind == "price" else "") \
            or self.fill(self._argument(kind) if kind else "") or self._known_answer(text, sig | {"question"}) or ("what_offer" in sig and self._tell_more())
        s.waiting = "callback"
        take = self.line("consult_take")
        if fact:
            return Plan(scripted=f"{fact} {take}")
        n = self._stage_note("reflect")
        n.words = 14
        return self._llm(n, text, sig, suffix=take)

    def _about_time(self, text: str, sig: set[str]) -> bool:
        """הלקוח מדבר על מועד. בשיחה שמטרתה פגישה זה כבר צעד קדימה, ולא נושא לשיחה."""
        s = self.s
        if self.b.goal != "book" or s.booked or self._about_hours(text) != text:      # "וביום שישי עד מתי?", אחרי ששאל על שעות הפתיחה
            return False
        when = find_when(text, self.now())
        if when and _ONLY_WHEN.match(text):                  # "אוקיי, מחר בבוקר?"
            return True
        return "when" in sig or s.stage in ("match", "close") and len(text.split()) <= 12 and bool(when) \
            or len(text.split()) <= 8 and bool(when and when.day and when.hour is not None)      # "אז שלוש אחר הצהריים היום, נכון?"

    def _answered(self, answer: str, text: str) -> Plan:
        """תשובה, ואחריה השאלה שמקדמת. אם אין מה לשאול כרגע, פשוט משאירים ללקוח מקום."""
        if self.s.tries.get("unknown") == self.s.turn:       # מי שלא קיבל תשובה לא רוצה לענות על שאלה
            return Plan(scripted=answer, open=True)
        q = self._next_question(text)
        if answer.endswith("?"):                             # התשובה כבר נגמרת בשאלה משלה
            return Plan(scripted=answer)
        return Plan(scripted=answer, ask=q, open=not q)

    def _tell_more(self) -> str:
        """"ספרי לי עוד": משהו שעוד לא נאמר. קודם מה כלול, ואז מה שהעסק כתב על עצמו."""
        focus = next((p for p in self.b.products if p.id == (self.s.focus or self.b.first_step)), None)
        known = [focus.details if focus else "", *(self.b.arguments.get(k, "") for k in ("competitor", "not_for_me", "price", "trust", "commitment"))]
        new = next((x for enough in (0.5, 0.75) for x in known if x and not self._told(x, enough)), "")
        return f"{self.line('gladly')} {self.fill(new)}" if new else ""

    def _here_and_now(self, text: str, sig: set[str]) -> Plan | None:
        """"לא צריך צוות, תגידו לי עכשיו": מסבירים כאן, ולא מציעים לו שוב שיחזרו אליו."""
        s = self.s
        if s.owed and s.mode in ("", "service") and _ANSWER_NOW.search(text) and not self._known_answer(text, sig):      # "לא, אני רוצה את התשובה עכשיו"
            return Plan(scripted=self.line("answer_now"), open=True)
        if not sig & {"tell_now", "no_team"} or s.mode not in ("", "sales") or s.leaving or s.client or s.booked or sig & {"opt_out", "bye", "firm_no"}:
            return None
        s.tries["no_team"] = 1
        if s.waiting in ("name", "phone", "callback"):
            s.waiting = None
        if "tell_now" not in sig:
            rest = sig - {"no_team", "no", "question"}
            return Plan(scripted=self.line("no_team"), open=True) if not rest and "question" not in sig else None
        if answer := self._known_answer(text, sig | {"question"}):
            return Plan(scripted=f"{self.line('explain_lead')} {answer}", open=True)
        heard = s.pitched or s.priced or s.tries.get("pitch") or any(k.startswith("inside_") for k in s.tries)
        return self._explain() if heard else None

    def _explain(self) -> Plan:
        return Plan(scripted=self._what_it_is(), ask=self.line("explain_more"))

    def _what_it_is(self) -> str:
        """כל מה שעוד לא נאמר על מה שהוא שואל, שני דברים בכל פעם, במילים של העסק."""
        s = self.s
        main = [p for p in self.b.products if not p.addon]
        p = next((p for p in main if p.id == (s.focus or (s.priced or [self.b.first_step])[0])), None) or (main[0] if main else None)
        facts = [p.details if p else "", *self.b.policies, *(self.b.arguments.get(k, "") for k in ("price", "commitment", "competitor", "trust"))]
        new = [self.fill(x) for x in facts if x and not self._told(self.fill(x), 0.6)][:2]
        price = f"{p.spoken}." if p and p.price is not None and p.spoken not in self.last_reply else ""
        rest = new or [self.fill(p.details) if p else "", self.line("explain_all")]
        return " ".join(x for x in (self.line("explain_lead"), price, *rest) if x)

    def _toward(self, text: str, sig: set[str]) -> Plan:
        """שיחה חופשית אחרי ההמלצה: עונים, ומציעים את הצעד הבא רק כשלא הצענו אותו ממש עכשיו."""
        rest = self.s.asks_in_row >= 2 or self._offered_now()
        plan = self._llm(self._stage_note("answer"), text, sig, ask="" if rest else self._advance())
        plan.open = plan.open or rest
        return plan

    # ---- שאלות בירור

    def _discovery(self, text: str) -> str:
        """שאלת הבירור הבאה, או ריק כשיודעים מספיק. שאלה שהלקוח כבר ענה עליה מעצמו לא נשאלת."""
        s = self.s
        if "gift" in s.themes or s.other:                   # קונה למישהו אחר. "מה מביא אותך?" ו"יצא לך להתאמן?" הן לא שאלות אליו
            return ""
        needed = min(2, len(self.b.discovery))
        if len(s.learned) >= needed or len(s.asked) > needed:
            return ""
        said = set(tokens(" ".join(self.said)))
        dated = any(find_when(x, self.now()) for x in self.said)
        for q in self.b.discovery:
            if q in s.asked:
                continue
            s.asked.append(q)
            if dated and _WHAT_DATE.search(q):               # "אני צריכה עוגה לשישי": לא שואלים "לאיזה תאריך זה?"
                rest = [x for x in re.split(r",? ו(?=[א-ת])", q.rstrip("?")) if not _WHAT_DATE.search(x)]
                if not rest:
                    s.learned.append((q, text.strip()))
                    if len(s.learned) >= needed:
                        return ""
                    continue
                return f"{' ו'.join(rest).strip(' ,')}?"
            # מי שכבר סיפר מה כואב לו לא צריך לשמוע "מה מביא אותך?"
            told_why = _WHY.search(q) and (self._needs(" . ".join(self.said)) or s.moments or s.service or _TOLD_WHY.search(" . ".join(self.said))) or _WHAT_FOR.search(q) and (s.service or s.about)
            counted = _HOW_MANY.search(q) and _PEOPLE.search(" . ".join(self.said))
            if (m := _CHOICES.search(q)) and said & set(tokens(q if q.startswith("זה ל") else m[0])):      # "מה חשוב לך, מצלמה, סוללה או מחיר?", למי שכבר אמר "אני מצלמת הרבה"
                told_why = True
            if told_why or counted or len(set(tokens(q)) & said) >= 2 and (len(s.asked) < len(self.b.discovery) or s.learned):
                s.learned.append((q, text.strip()))
                if len(s.learned) >= needed:
                    return ""
                continue
            return q
        return ""

    def _next_question(self, text: str, lead: str = "") -> str:
        """השאלה שמקדמת את השיחה אחרי תשובה. ריק כשהצענו להתקדם ממש עכשיו: פעמיים ברצף זה נשמע דוחק."""
        s = self.s
        if s.tries.get("once") == s.turn:                    # "אפשר לבוא רק לשיעור אחד?": מי ששואל את זה כבר בדרך
            s.stage, s.pitched = "match", s.pitched + 1
            return self._advance()
        if s.stage == "discover" and self.b.goal == "book" and (s.about and s.about_at == s.turn or any(p.minutes for p in self._named(text, sure=True))):
            s.stage, s.pitched = "match", s.pitched + 1      # "תספורת גברים, כמה זה עולה?": כבר יודע מה הוא רוצה, ולא חוקרים אותו
        if s.stage == "discover" and not s.hurry and (q := self._discovery(text)):
            first = len(s.asked) == 1 and not s.learned      # מי שיודע למה שואלים אותו עונה ברצון
            lead = lead or ("discovery_lead" if first else "")
            return f"{self.line(lead)} {self.fill(q)}" if lead else self.fill(q)
        if s.stage == "discover":
            s.stage = "match"
        if self.b.goal == "order" and not s.recommended and not s.basket and s.tries.get("compared", -9) < s.turn - 1 and len(two := [p.id for p in self.b.products if p.id in s.priced and not p.addon]) == 2:
            s.choices, s.tries["compared"] = two, s.turn     # שאל כמה עולה אחד, ואז כמה עולה השני. הוא מתלבט, ועוד לא קונה
            return self.line("compare_ask")
        return "" if self._offered_now() else self._advance()

    def _offered_now(self) -> bool:
        return self.s.tries.get("advance_turn", -9) >= self.s.turn - 1

    def _advance(self) -> str:
        self.s.tries["advance_turn"] = self.s.turn
        self.s.stage = "close"
        if self.b.goal == "book" and self._one_for_all():        # "לשמור לך שולחן?", ולא "שנמצא זמן?"
            return self.line("advance_seat", what=self.calendar().what)
        return self.line("advance_self" if self.s.tries.get("no_team") and self.b.goal != "book" else f"advance_{self.b.goal}")

    # ---- המלצה

    def _fit(self, asked: bool = False, sure: bool = False, unrestricted: bool = False) -> Product | None:
        """המוצר להמליץ עליו: הצעד הראשון שהעסק הגדיר, ואם אין אז מה שהכי מתאים למה שהלקוח סיפר.

        ``asked``: הלקוח ביקש המלצה בעצמו, אז מה שהוא סיפר חשוב יותר מהצעד הראשון. ``sure``: רק מוצר שהלקוח ממש תיאר את עצמו כמי שצריך אותו.
        """
        main = [p for p in self.b.products if not p.addon]
        if self.s.budget is not None and not unrestricted:
            main = [p for p in main if p.price is not None and (not self.s.monthly_budget or p.monthly) and not self._gap({p.id: 1})]
        all_said = " . ".join(self.said)
        # מילה שמופיעה בשאלות של העסק עצמו ("כמה אנשים אתם בבית?") לא מעידה על הלקוח
        said = set(tokens(all_said)) - set(tokens(" ".join([self.b.category, *self.b.discovery])))
        score = {p.id: len(said & set(tokens(f"{p.fits} {p.name}"))) + 2 * sum(self._means(all_said, m) for m in p.match) for p in main}
        if sure:
            best = sorted(score.values(), reverse=True)
            return next(p for p in main if score[p.id] == best[0]) if best and best[0] >= 2 and best[:2] != best[:1] * 2 else None
        first = next((p for p in main if p.id == self.b.first_step), None)
        if first and not (asked and max(score.values()) >= 2):
            return first
        return max(main, key=lambda p: score[p.id]) if main else None

    def _recommendation(self, product: Product) -> str:
        """דבר אחד, במילים של העסק: מה חשוב ללקוח הזה, ומה ממליצים."""
        self.s.recommended = product.id
        price = f"{_num(product.price)} ₪ {product.per}".strip() if product.price else "בלי תשלום" if product.free else "לפי הצעת מחיר"
        need = [x for x in self._needs(" . ".join(self.said)) if x not in self.s.used_needs][:1]
        self.s.used_needs += need
        told = need or self._told(product.details)            # שאל קודם "מה זה כולל?", ושמע. ומי ששמע איך זה עוזר לו לא צריך באותה נשימה גם את הפרטים
        extra = self._addon()
        parts = [*need, self.line("recommend_first" if product.id == self.b.first_step else "recommend", product=product.name, price=price), extra or ("" if told else product.benefit or product.details)]
        return self.fill(" ".join(x if x.rstrip()[-1] in ".!?" else f"{x.rstrip()}." for x in parts if x))

    def _addon(self) -> str:
        """תוספת שהלקוח ממש תיאר למה הוא צריך אותה: "יש חדר שהקליטה בו חלשה". מי שלא תיאר לא שומע עליה."""
        said = [*self.said, *(q for q, a in self.s.learned if signals.yes_no(a.split(",")[0]))]      # "ויש חדר שבו הקליטה חלשה?" "כן, אחד"
        words = {t for x in said for t in tokens(x)}
        p = next((p for p in self.b.products if p.addon and p.price and p.id not in self.s.priced and (len(words & set(tokens(p.fits))) >= 2 or any(self._means(" . ".join(self.said), m) for m in p.match))), None)
        if not p:
            return ""
        base = next((item for item in self.b.products if item.id == self.s.focus), None)
        if base and base.price is not None and self._gap({base.id: 1, p.id: 1}):
            return ""
        self.s.addon_id = p.id
        return f"{self.line('recommend_addon', name=p.name, price=f'{_num(p.price)} ₪ {p.per}'.strip())} {p.details}".strip()

    def _recommend(self, text: str, sig: set[str]) -> Plan:
        """המודל מגיב במשפט אחד למה שהלקוח סיפר, וההמלצה עצמה נאמרת בדיוק כמו שהעסק הגדיר."""
        s = self.s
        s.stage = "match"
        s.pitched += 1
        product = self._fit()
        if s.pitched > 1 or not product:
            return self._toward(text, sig)
        s.focus = product.id
        if "question" in sig and s.tries.get("which") and _IS_IT_ENOUGH.search(text):      # "שני אנשים, מה מספיק לנו?": ההמלצה היא התשובה
            return Plan(scripted=self._recommendation(product), ask=self.line("how_sounds"))
        if "question" in sig and not self.know.search(text):         # אין לנו תשובה. מי ששמע "לא יודעת" לא רוצה לשמוע באותה נשימה המלצה
            s.pitched -= 1
            return self._llm(self._stage_note("answer"), text, sig)
        if "question" in sig:
            n = Note(goal="לענות על השאלה של הלקוח.", do=["לענות ישר ובקצרה, מתוך המידע. ההמלצה תיאמר מיד אחריך."], words=18)
        else:
            say, more = self._story(text, sig)
            if say or more:
                return Plan(scripted=f"{say} {self._recommendation(product)}".strip(), ask=self.line("how_sounds"))
            n = self._stage_note("reflect")
            n.words = 12
        return self._llm(n, text, sig, suffix=self._recommendation(product), ask=self.line("how_sounds"))

    # ---- סגירה

    def _picks(self, text: str, sig: set[str]) -> Product | None:
        """"אני רוצה סיב 1000", "תרשמי אותי לכרטיסייה": בחר מוצר בשמו, אצל עסק שלא מזמינים אצלו בטלפון."""
        s = self.s
        if self.b.goal == "order" or s.mode not in ("", "sales", "service") or s.client or s.booked or s.leaving or "?" in text \
                or sig & (_ELSEWHERE | {"question", "existing", "no", "unsure", "visit_have"}) or any(k.startswith("obj:") for k in sig) or re.search("מחשבה|מתלבט|להתלבט", text):
            return None
        found = [m.one for m in mentions(self.b.products, text) if m.one and m.sure and m.op != "remove" and not m.one.addon and _TAKES.search(re.split(r"[.!?]", text[:m.start])[-1])]
        return found[0] if len(found) == 1 and found[0].price is not None else None

    def _close(self, text: str, sig: set[str], say: str = "") -> Plan:
        """הלקוח רוצה להתקדם. ``say``: מה אומרים לפני שמבקשים פרטים, אם זה לא המשפט הרגיל."""
        p = self._picks(text, sig)
        fresh = p and p.id not in self.s.priced
        if p:
            self.s.focus, self.s.stage = p.id, "close"
            extra = next((m.one for m in mentions(self.b.products, text) if m.one and m.one.addon and m.op != "remove"), None) or self._described_addon(text)
            self.s.topic = " + ".join(x.name for x in (p, extra) if x)
        plan = self._go_ahead(text, sig, say)
        if fresh and plan.scripted and p.spoken not in plan.scripted:      # שישמע מיד כמה זה, ושהבנו אותו נכון
            both = f" {self.line('total_with', extra=extra.name, total=quote(self.b.products, {p.id: 1, extra.id: 1}))}" if extra and extra.price else ""
            plan.lead = plan.lead or f"{self.line('ack')} {p.spoken}.{both}"
            plan.scripted = re.sub(r"^(?:מעולה|יופי|מצוין|סגור|בכיף|בשמחה)[,.] ", "", plan.scripted)
        return plan

    def _go_ahead(self, text: str, sig: set[str], say: str = "") -> Plan:
        s = self.s
        s.stage = "close"
        s.closes += 1
        if s.booked:
            return self._after_details()
        gift = "gift" in s.themes
        if self.b.goal == "book" and not gift:
            return self._offer_slots(text, sig)
        if self.b.goal == "order" and "leave_details" not in sig:
            return self._start_order(text, sig)
        main = [p for p in self.b.products if not p.addon]
        if not gift and "leave_details" not in sig and not s.focus and not s.pitched and len(main) > 1 and not s.tries.get("which") and (q := self._discovery(text)):
            s.tries["which"], s.stage = 1, "discover"           # רוצה להתחיל, ועוד לא ברור עם מה. שאלה אחת, והמלצה
            return Plan(scripted=f"{self.line('close_which')} {self.fill(q)}")
        if focus := next((p for p in self.b.products if p.id == s.focus), None):
            s.topic = f"{focus.name}. {s.topic}" if focus.name not in s.topic else s.topic
        s.outcome = s.outcome or "lead"
        if s.phone and s.name and s.phone_confirmed and self.b.goal != "order" and "buy" in sig:      # הפרטים כבר אצלנו, ועכשיו הוא גם החליט
            self._lead("רוצה לסגור")
            s.outcome, s.stage, s.tries["more"] = "lead", "wrap", 1
            return Plan(scripted=f"{self.line('close_done')} {self.line('anything_else')}")
        if s.phone and s.name:
            return self._after_details()
        say = say or self.line("close_gift" if gift else "close_now" if _RIGHT_NOW.search(text) else "close_lead")
        return self._ask("phone" if s.name else "name", say)

    def _said(self, kind: str, nth: int) -> str:
        """השורה הבאה של ההתנגדות הזאת, במדרגה הזאת."""
        steps, arg = OBJECTIONS[kind]["steps"], self._argument(kind)
        step = steps[min(nth, len(steps) - 1)]
        says = step["say"] if arg or not step.get("bare") else step["bare"]      # בלי מה לענות, "איך זה אצלם?" נשאר תלוי באוויר
        if not signals.is_question(self.said[-1]) and not isinstance(says, str):      # "אני לא קונה בלי לשכב עליו" הוא לא "שאלה במקום"
            says = [x for x in says if not _A_QUESTION.match(x)] or says
        return self.fill(self._pick(f"obj_{kind}_{nth}", [says] if isinstance(says, str) else says), argument=arg)

    def _argument(self, kind: str) -> str:
        return next((a for k in (kind, *_BORROW.get(kind, ())) if (a := self.b.arguments.get(k))), "")

    def _refused(self, kind: str = "not_interested") -> Plan:
        """סירוב שני. מכבדים ונפרדים."""
        self.s.outcome = self.s.outcome or "not_interested"
        return Plan(scripted=self._said(kind if kind in _LETS_GO else "not_interested", 1), end=True)

    def _after_refusal(self, kind: str | None, text: str, sig: set[str]) -> Plan | None:
        """שאלנו פעם אחת למה לא. מי שסיפר מה באמת מפריע מקבל תשובה, ומכל השאר נפרדים יפה."""
        s = self.s
        was = next((k for k in reversed(s.objections) if k in _LETS_GO), "not_interested")
        if s.tries.get("settled") == s.turn - 1 and (sig & {"no", "unsure"} or _LACKING.search(text)):      # "וטוב לך שם?" "לא ממש"
            s.refusals, s.stage = 0, "discover"
            return Plan(scripted=self.line("settled_tell"))
        if kind in _LETS_GO:
            return self._refused(kind)
        if was == "settled" and not sig & {"yes", "mood:happy"}:      # אמר רק "בזק". אין על מה לומר "שמח לשמוע"
            was = "gone"
        if kind or sig & {"question", "buy", "price_question", "when", "what_offer", "advice", "discount", "best_value"} or len(text.split()) > 5 and "no" not in sig:
            return None
        return self._refused(was)

    def _discount(self) -> Plan:
        """אין הנחות שלא כתובות במידע. אומרים את זה ישר, ורושמים את הבקשה לעסק."""
        s = self.s
        nth = s.objections.get("discount", 0)
        s.objections["discount"] = nth + 1
        s.stage = "close"
        if not nth:
            self.store.add_gap(self.b.id, self.said[-1], self.call_id, self.now())
        elif nth >= 2:
            s.waiting = "callback"
        return Plan(scripted=self._said("discount", nth), beat=0.5)

    # ---- התנגדויות

    def _after_objection(self, text: str, sig: set[str]) -> Plan | None:
        """שאלנו מה מפריע לו, והוא ענה. גם "לא" ו"כן" הם תשובה לשאלה הזאת, ולא סיבה לומר "מעולה, קלטתי" ולעבור הלאה."""
        s, was = self.s, next(reversed(self.s.objections), "")
        short = len(text.split()) <= 4
        if "unsure" in sig and short:                        # "לא יודעת", כתשובה: לא מתחילים לברר משהו אחר
            sig = sig - {"obj:think"}
        if s.tries.get("objected") != s.turn - 1 or was not in _DEEPER or s.waiting or {x for x in sig if x not in _JUST_ANSWERS and not x.startswith("mood:")} \
                or short and any(word.search(text) for k, word in _BARE.items() if k != was):      # "המחיר", כתשובה ל"מה יושב לך בראש?"
            return None
        asked = re.split(r"(?<=[.!?])\s+", self.last_reply.strip())[-1]
        word = bool(_NOTHING.match(text) or _NOTHING_MORE.match(text)) or short and bool(sig & {"yes", "no", "unsure"})
        again = sig | {f"obj:{was}"}
        if s.objections[was] > 1:                            # הצענו להתחיל בקטן, והוא לא רוצה. לא שואלים בפעם השלישית מה מפריע
            if not word or not sig & {"no", "unsure"}:
                return None
            if len(OBJECTIONS[was]["steps"]) > 2:
                return self._objection(was, text, again)
            s.objections["think"] = max(1, s.objections.pop("think", 0))
            return self._objection("think", text, again)
        if _ASIDE_Q.search(asked) and "no" in sig:
            return Plan(scripted=self.line("not_that"))
        if "yes" in sig and word and _UNCLEAR_Q.search(asked) or "yes" in sig and word and was == "commitment" and _ELSE_Q.search(asked):
            s.tries["objected"] = s.turn                     # "יש משהו שלא הסברתי טוב?" "כן"
            return Plan(scripted=self.line("go_on"))
        if was == "commitment":
            if not word:
                return None
            if "yes" in sig or _ELSE_Q.search(asked):        # "זה עונה לך?" "כן", "יש עוד משהו שחשוב לך?" "לא"
                return Plan(scripted=self.line("ack"), ask=self._next_question(text) or self._advance())
            s.tries["objected"] = s.turn
            return Plan(scripted=self.line("not_clear_yet"))
        if was == "no_money" and _SMALLEST_Q.search(asked) and ("yes" in sig or _SMALLEST.search(text)):
            return Plan(scripted=self.line("smallest"), ask=self._advance())
        if was == "think" and not word:                      # סיפר מה פתוח אצלו. על זה עונים, ולא "מתי נדבר?"
            return None
        if need := next((x for x in self._needs(text) if x not in s.used_needs), ""):
            s.used_needs.append(need)
            s.objections[was], s.stage, s.pitched = 2, "match", s.pitched + 1
            return Plan(scripted=f"{self.fill(need)} {self.line('start_small')}")
        when = find_when(text, self.now())
        plan = self._objection(was, text, again)
        if plan.note or plan.lead:
            return plan
        if was == "busy_life" and when and (when.part or when.hour is not None or when.day or when.days):      # "אולי בערב": זוכרים את זה כשמגיעים לשעות
            self._prefer(when)
            plan.lead = self.line("noted_when", when=when_phrase(when, self.now()))
        elif not word and (arg := self.fill(self._argument(was))) and plan.scripted.startswith(arg):
            plan.lead = self.line("heard")
        return plan

    def _objection(self, kind: str, text: str, sig: set[str]) -> Plan:
        s = self.s
        if kind in ("not_interested", "no_need") and self.direction == "outbound" and not s.pitched:
            kind = "gone"                                    # עוד לא הצענו כלום, אז אין טעם לשאול "מה פחות דיבר אליך?"
        o, nth = OBJECTIONS[kind], s.objections.pop(kind, 0)
        if kind in ("consult", "think", "later") and WILL_RETURN.search(text):      # "אדבר איתו ואחזור אליכם, תודה": הוא כבר בדרך החוצה, ולא חוקרים אותו
            if nth or any(k in s.objections for k in ("consult", "think", "later")) or s.callback:
                s.outcome = s.outcome or "undecided"
                return Plan(scripted=self._see_you_then(text), end=True)
            nth = 1
        s.objections[kind] = nth + 1                         # האחרונה תמיד בסוף
        if kind in _LETS_GO:
            s.refusals += 1
            s.tries |= {"refused": s.turn, **({"settled": s.turn} if kind == "settled" else {})}
        if s.refusals >= 2 or kind in ("not_interested", "gone", "settled") and nth >= 1 or kind == "settled" and sig & {"no", "obj:gone", "obj:no_need", "obj:not_interested"}:
            return self._refused(kind)
        if kind == "human" and nth:
            return self._handoff()
        if kind == "time" and find_when(text, self.now()):
            s.waiting = "callback"
            return self._collect_callback(text, sig)
        if kind == "time" and self.direction != "outbound" and not nth:      # הוא התקשר אלינו. אין על מה להתנצל
            s.waiting = "callback"
            return Plan(scripted=self.line("must_run"), beat=0.3)
        if kind == "send_info":
            if not s.did("send_info"):
                self.act("send_info", topic=s.topic)
                self.store.open_ticket(self.b.id, "send_info", "לשלוח פרטים ללקוח", s.topic, self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "info_sent"
            if s.phone:
                self._lead("נשלחו פרטים")
            elif nth or s.learned:
                return self._ask("phone", self.line("send_ok"))
        if kind == "bad_experience" and nth and not s.did("ticket"):
            self.act("ticket", topic="לקוח לשעבר שנפגע")
            self.store.open_ticket(self.b.id, "callback", "לחזור ללקוח שהייתה לו חוויה רעה", text, self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "callback"

        step = o["steps"][min(nth, len(o["steps"]) - 1)]
        then, arg = step.get("then"), self._argument(kind)
        if (then == "callback" and nth or kind == "later") and (when := find_when(text, self.now())) and (when.day or when.days or when.week_offset or when.said):      # "אחרי החגים": כבר אמר מתי
            s.waiting = "callback"
            return self._collect_callback(text, sig | {"yes"})
        if not then:
            s.tries["objected"] = s.turn
            if nth and s.stage in ("open", "answer", "discover"):      # עכשיו הצענו משהו. "כן" הוא כן לזה
                s.stage, s.pitched = "match", s.pitched + 1
        if then == "phone" and s.phone:
            s.stage = "wrap"
            s.promised = True
            return Plan(scripted=self.line("callback_known"), beat=0.5)
        partner = self._partner(text) if kind == "consult" and not nth else ""
        if kind == "consult" and not nth:
            s.tries["consult"] = s.turn
        many = len([k for k in sig if k.startswith("obj:") and (k != "obj:think" or kind == "think")]) > 1      # "אני לא בטוח שזה בשבילי" הוא דבר אחד
        asks = "question" in sig and not (kind in ("commitment", "trust") and arg)
        if asks and arg and not nth and not many and o.get("asked") and len(text.split()) <= 14:
            # "אני מרמת גן, זה רחוק?" היא שאלה, והתשובה של העסק באה ראשונה
            return Plan(scripted=self.fill(self._pick(f"asked_{kind}", o["asked"]), argument=arg), beat=0.4)
        if asks and not arg and (told := self._usual(self._about_it(text), sig)):      # "יש לכם המלצות?", ולעסק אין תשובה כתובה לאמון
            return self._answered(told, text)
        if asks and not arg and step.get("bare") and not nth and not many:      # "ואיך אני יודעת שאתם טובים?", כשבעל העסק עוד לא כתב מה לומר על זה
            self.store.add_gap(self.b.id, text, self.call_id, self.now())
            return Plan(scripted=self._said(kind, nth), beat=0.4)
        if kind in ("not_for_me", "trust") and not nth and "question" not in sig and (need := next((x for x in self._needs(text) if x not in s.used_needs), "")):
            s.used_needs.append(need)                         # "אני מפחדת מרופאי שיניים": העסק כתב בדיוק מה לומר למי שמפחד
            return Plan(scripted=f"{self.line('fear_heard')} {self.fill(need)}", ask=self._next_question(text), beat=0.5)
        ready = step.get("say") and (arg or step.get("bare") or not step.get("needs_argument"))
        short = len(text.split()) <= (14 if kind in ("consult", "think", "time", "send_info", "later") else 10) or kind == "commitment" and signals.IF_I_LEAVE.search(text)      # "מה קורה אם אני מבטלת באמצע החודש?" היא שאלה אחת, גם כשהיא ארוכה
        if ready and not many and not asks and short and not sig & {"mood:angry", "mood:sad"}:
            # התנגדות נקייה: התשובה כבר כתובה היטב, ונאמרת בלי להמתין למודל. רגע של שתיקה לפניה, כמו מי ששקל את הדברים
            if then:
                s.waiting = then
                s.tries[then] = s.tries.get(then, 0) + 1
            said = self.line("consult_partner", partner=partner) if partner else self._said(kind, nth)
            return Plan(scripted=said, beat=0.6, end=kind == "pressure" and bool(nth))

        n = Note(goal=f"הלקוח מעלה התנגדות: {o['label']}.", do=[step["do"]], avoid=o.get("avoid", ""), words=28, asks=True,
                 say=self._said(kind, nth) if ready else "")
        if many and (also := [OBJECTIONS[k]["label"] for k in _ORDER if f"obj:{k}" in sig and k != kind]):
            n.do.append(f"הלקוח הזכיר גם: {', '.join(also)}. לענות קודם על ההתנגדות הראשונה, ועל השאר במילה.")
        if arg and (nth or kind in ("trust", "commitment", "competitor", "cheaper", "shopping_around", "bad_reviews")):
            n.facts.append(arg)
        if s.learned and nth:
            n.do.append("מה שחשוב ללקוח לפי דבריו: " + "; ".join(f"\"{a}\"" for _, a in s.learned[-2:]))
        plan = self._llm(n, text, sig)
        plan.beat = 0.5
        return plan

    @staticmethod
    def _partner(text: str) -> str:
        """עם מי הלקוח רוצה להתייעץ, בלשון פנייה אליו: "אשתי" ← "אשתך"."""
        m = _PARTNER.search(text)
        if not m:
            return ""
        who = m[1].removeprefix("ה") if m[1].removeprefix("ה") in _YOURS else m[1]
        return _YOURS.get(who) or who.replace("שלי", "שלך")

    def _wants(self, text: str) -> bool:
        """"אני מתעניינת", או "אני צריכה אינטרנט" אצל מי שמוכר אינטרנט."""
        if _INTEREST.search(text):
            return True
        m = _NEEDS_IT.search(text)
        ours = set(tokens(" ".join([self.b.category, *(p.name for p in self.b.products)])))
        return bool(m and not _HELP.search(text) and ours & set(tokens(text[m.end():])))
