"""הזמנה בטלפון: מה, כמה, איך זה מגיע, על שם מי, ואישור אחד בסוף.

כל משפט של הלקוח נקרא עד סופו: "תוסיפי גם כיסוי, ותשלחו לי הביתה" הוא שתי תשובות. כל שינוי נאמר לו בחזרה,
ושום דבר לא עובר לעסק לפני שהוא שמע את הסיכום ואמר כן. גם אז אין חיוב: הצוות שולח קישור לתשלום.
"""

from __future__ import annotations

import re
from decimal import Decimal

from ...hebrew.numbers import spell_digits
from ...hebrew.parse import find_phone, find_when
from ...hebrew.patterns import rx
from ...hebrew.places import address_lacks, city_of, find_address
from .. import signals
from ..business import Product, _num
from ..calendar import when_phrase
from ..catalog import Mention, amount, corrects, mentions, only
from ..discovery import kinds
from ..knowledge import tokens
from ..plan import Plan
from .details import _CALL_ME

_AH = r"^(?:(?:אה+|רגע|לא|טוב|אז|בעצם|סליחה|אוקיי|האמת|יודעת? מה)[, ]+)*"
_DROP = rx(_AH + r"(?:(?:תבטל[יו]?|תעצר[יו]|תעצור|עזוב|עזבי|עזבו|תעזבי?|לא משנה|לא חשוב|התחרטתי|ירד לי|תשכח[יו]?|בטל[יו]?)"
           r"(?: (?:לי|את זה|הכול|הכל|את הכול|את הכל|את ההזמנה|ההזמנה|בבקשה|תודה|מזה))*[\s.,!]*)+$|"
           r"(?:לבטל|תבטל[יו]?|לעצור|תעצר[יו]|תעצור|למחוק|תמחק[יו]?) (?:לי )?(?:את )?(?:כל )?ה?הזמנה|"
           r"לא (?:רוצה|רוצים|מעוניינת?|מתכוונת?|מתכוון) (?:כבר |יותר |עכשיו )?(?:להזמין|לקנות|לרכוש|את ההזמנה|לסגור|כלום)|"
           r"אל (?:תזמינ[יו]|תזמין|תשלח[יו]?|תסגר[יו]|תסגור)|התחרטתי|ירד לי מזה|לא להזמין|לא מאשר(?:ת|ים)?(?![א-ת])")
_KEEP = rx(r"(?:אל |לא (?:רוצה |צריכה? |התכוונתי |ביקשתי )?)(?:תבטל[יו]?|לבטל|לעצור|תעצר[יו]|תעצור)|(?:תשאיר[יו]?|להשאיר) (?:את )?(?:ה?הזמנה|הכול|הכל|ככה|כמו שזה)")
_NO_DETAILS = rx(r"(?:לא|אין לי כוונה) (?:(?:מוכנה?|מוכן|מוכנים|רוצה|רוצים|נוח לי|בא לי|אוהבת?|מתכוונת?|מתכוון) )?(?:לתת|להשאיר|למסור|להגיד|לומר) (?:לך |לכם )?(?:את )?(?:ה|מספר )?(?:פרטים|טלפון|נייד|שם|מספר)|"
                 r"בלי (?:פרטים|טלפון|מספר|לתת)")
_ONLY_IF = rx(r"(?:אבל )?(?:רק|אך ורק) (?:אם|במידה)|בתנאי(?: אחד)?(?![א-ת])|אם ורק אם|מותנה ב|רק כש")
_PICKUP = rx(r"איסוף|לאסוף|אאסוף|נאסוף|אוסף|אוספת|(?:אבוא|נבוא|לבוא|באה?|באים|אגיע|נגיע|יבוא|תבוא) (?:כבר )?לקחת|(?:אקח|ניקח|לקחת)(?: (?:את זה|אותו|אותה))? (?:מהחנות|מכם|משם|אצלכם|בעצמי|לבד|בדרך)|"
             r"(?:אבוא|אגיע|נגיע|נבוא|מגיעה?|אקפוץ) (?:אליכם|לחנות)|מהחנות|לא צריכה? משלוח|בלי משלוח")
_SHIP = rx(r"משלוח|שליח|עד הבית|הביתה|(?:תשלח[יו]?|לשלוח|שישלחו|שתשלחו|תביאו) (?:לי |לנו |אליי |אלינו )?(?:את זה |אותו |אותה )?(?:אליי|אלינו|לבית|לעבודה|למשרד|לכתובת|לרחוב)|שיגיע (?:אליי|אלינו)")
_NOT_WAY = rx(r"(?:לא|בלי|במקום|ולא|לא צריכה?|לא רוצה) (?:ה|את ה)?(?P<way>משלוח|שליח|איסוף(?: עצמי)?|לאסוף|לשלוח)(?![א-ת])")
_LINK = rx(r"קישור|לינק|הודעה|ווטסאפ|וואטסאפ|מייל|סמס")
_TOTAL = rx(r"(?:כמה|מה) (?:זה |יוצא |יצא |עולה |עולים |לי |לנו |הסכום |הסך |המחיר )*(?:ביחד|יחד|בסך הכול|בסך הכל|סך הכול|סך הכל|הכול|הכל|הסופי|הכולל|עם הכול|כולל|לתשלום)|"
            r"כמה (?:זה )?(?:יוצא|יצא)(?: לי| לנו)?[\s?.!]*$|מה הסכום|כמה (?:אני |אנחנו )?(?:צריכה?|צריכים|אצטרך) לשלם")
_SHIPPING_COST = rx(r"כמה (?:זה )?(?:עולה|יעלה|עולים) (?:לי )?ה?משלוח|כמה ה?משלוח|(?:מה|מהו) (?:ה)?(?:מחיר|עלות)(?: של)? ה?משלוח|(?:ה)?משלוח (?:עולה|בתשלום|בחינם|חינם|כלול|עולה כסף)|יש דמי משלוח|דמי משלוח")
_OK = rx(r"מאשר(?:ת|ים)?|מאושר|לאשר|תשלח[יו]?|שלחי|שלח|לך על זה|לכי על זה|סוגרים|סגרנו|תזמינ[יו]|תזמין|תסגר[יו]|תסגור|(?:הכול|הכל|זה) (?:נכון|בסדר|טוב|מעולה)|מדויק|אין בעיה|למה לא")
_WANTS_LINK = rx(r"(?:תשלח[יו]?|שלח[יו]?|לשלוח|רוצה|תנ[יו]|תן|תביא[יו]?|לקבל)(?: [א-ת]+){0,3} ה?(?:קישור|לינק)(?: לתשלום)?(?![א-ת])")
_EXPLAIN = rx(r"(?:תסביר[יו]?|להסביר|הסבר|להבין|ספר[יו]? לי|תספר[יו]?)(?: [א-ת]+){0,4}? (?:מה (?:זה|הוא|היא)|על (?:זה|המוצר|המכשיר)|עליו|עליה|מה אני (?:קונה|מקבלת?|מזמינה?))(?![א-ת])")
_NOT_ENOUGH = rx(r"לא (?:ממש |באמת |כל כך )*(?:מספיק|מספקת?|מספקים|משכנעת?)(?: לי| לנו| אותי)?(?=\s*(?:[.,!?]|$))")
_TO_KNOW = rx(r"מה (?:עוד |כדאי |צריך |חשוב |אני |צריכה? |אנחנו |צריכים )+(?:לי |לנו )?לדעת(?![א-ת])")
_BUT = rx(r"אבל|רגע|שנייה|שניה|אולי|עוד לא|לא(?! בעיה)|אחשוב|לחשוב|אם|חוץ|במקום|תלוי|כמעט")
_THE_PHONE = rx(r"(?<![א-ת])ה?(?:מספר|טלפון|נייד|ספר(?:ה|ות))(?![א-ת])")
_THE_NAME = rx(r"(?<![א-ת])ה?שם(?: שלי)?(?![א-ת])")
_THE_COUNT = rx(r"(?<![א-ת])ה?כמות(?![א-ת])")
_LOOK = rx(r"(?:ב?צבע )?(?P<c>כחול|שחור|לבן|אדום|ירוק|אפור|ורוד|כסוף|זהב|סגול|צהוב|כתום|חום|בז'|טורקיז|תכלת|בורדו|שמנת|קרם)(?:ה|ים|ות)?(?: (?:כהה|בהירה?|מט))?|"
           r"ב?(?:מידה|גודל) (?:\d+|[A-Za-z]+|קטנה?|גדולה?|בינונית?|[א-ת]+ ו[א-ת]+)")
_REMARK = rx(r"עטיפת מתנה|עטיפה|לארוז|ארוז(?:ה)? (?:כ|ל)?מתנה|כרטיס ברכה|לצרף (?:ברכה|פתק)|להתקשר לפני|תתקשרו לפני|להשאיר (?:ליד|אצל)|תשאיר(?:ו|י)? (?:ליד|אצל|את זה)|ליד הדלת|אצל השכ")
_ARRIVES = rx(r"יגיע|מגיע|להגיע|לקבל|אקבל|נקבל|צריכה? את זה|שיהיה (?:אצלי|פה|כאן)|יוצא|תשלחו|לשלוח|לאסוף|אאסוף|עד")
_PUT = rx(r"תוסיפ[יו]?|תוסיף|להוסיף|תוסיפו|אפשר (?:גם|עוד)|תביא[יו]?|לקחת|תורידי?ו?|להוריד|להחליף|תחליפ[יו]|תחליף|לשנות|תשנ[יו]|תשנה|במקום|עוד אחד|עוד אחת")
_ASKS_INFO = {"price_question", "whats_in", "compare", "suits", "best_value", "cheapest", "what_else", "discount", "promo", "where", "why_us", "visit_terms", "fees"}
_OLD_DEAL = rx(r"מנוי|חוזה|שירות|חבילה|חשבון")
_ELSEWHERE = {"problem", "billing", "complaint", "no_show", "return_item", "lost_item", "account", "cancel"}
_TAKES = rx(r"(?:(?:רוצה|רוצים|רציתי|צריכה?|צריכים|אשמח ל|נשמח ל|בא לי|בא לנו|לוקחת?|לוקחים|אקח|ניקח|קחי? לי|תביא[יו]?|תבוא|תן|תני|תנו|תשלח[יו]?|תזמינ[יו]|תזמין|מזמינה?|מזמינים|להזמין|לקנות|לרכוש|קונה|קונים|אפשר|"
             r"תרשמ[יו]|תרשום|תשריינ[יו]|תשריין|לשריין|הולכת? על|הולכים על|נלך על|אלך על|סוגרת? על|סוגרים על|נסגור על)(?! (?:לדעת|לשאול|להבין|לשמוע|לברר|לבדוק|לראות|להתייעץ|לנסות|לתקן|להחזיר|להחליף|לבטל|למכור|פרטים|מידע|מחיר|הצעה|הצעת|עזרה))"
             r"(?: (?:לי|לנו|לך|אותי|אותנו|פשוט|כבר|גם|להזמין|לקנות|לקחת|לרכוש|לעשות|לפתוח|לעלות על|אצלכם|מכם|בבקשה|רק|עכשיו|היום|את|זה))*(?: ה)?[\s-]*$)")
_TAKING = rx(r"(?<![א-ת])(?:רוצה|רוצים|מחפשת?|מחפשים|תביא[יו]?|אקח|ניקח|לוקחת?|להזמין|לקנות|תזמינ[יו]|תזמין|יש לכם)(?![א-ת])")
_SOME = rx(r"אקח|ניקח|לוקחת?|לוקחים|קחי?|תביא[יו]?|תרשמ[יו]|תרשום|רוצה|רוצים|צריכה?|צריכים")
_STRONG = rx(r"לוקחת?|לוקחים|אקח|ניקח|תביא[יו]?|תזמינ[יו]|תזמין|להזמין|מזמינה?|מזמינים|לקנות|לרכוש|קונה|תרשמ[יו]|תרשום|הולכת? על|הולכים על|נלך על|אלך על|סוגר|תשלח[יו]?")
TAKING_IT = rx(r"(?<!אם )(?<!אם אני )(?:אקח|ניקח|לוקחת?|לוקחים|בוחרת?|בחרתי|הולכת? על|הולכים על|נלך על|אלך על|סוגרת? על|נסגור על|תזמינ[יו]|תזמין|להזמין|תשלח[יו]?|תביא[יו]?|תרשמ[יו]|תרשום|מזמינה?|קונה|רוצה|רוצים|מעדיפה?|נראה לי|יאללה|אז)(?: [א-ת]+){0,2} (?:את |על )?ה[א-ת]{2,}")
_CHANGE = rx(r"לשנות|לתקן|להחליף|לעדכן|לערוך|טעיתי|תשנ[יו]|תשנה|תתקנ[יו]|תתקן|תעדכנ[יו]|תעדכן|להוסיף משהו")
_WRONG = rx(r"לא (?:נכו(?:ן|נה|נים)|מדויקת?|ככה)|טעות|טעית|שגויה?|התבלבלתם?")
_THEY_AGREE = rx(r"(?:היא|הוא|הם|אשתי|בעלי|אמא|אבא|השותף|השותפה|אצלנו|כולם) (?:[א-ת]+ )?(?:אומרת?|אומרים|אמרה?|אמרו|אישרה?|אישרו|מסכימה?|מסכימים|הסכימה?|הסכימו|זורמ(?:ת|ים)|זורם|בעד|אהבה?|אהבו)|"
                 r"דיברתי (?:איתו|איתה|איתם)|(?:אז )?(?:בוא|בואי|בואו) (?:נמשיך|נתקדם|נסיים|נסגור)|(?:אז )?(?:נמשיך|אפשר להמשיך|להמשיך|ממשיכים|איפה היינו)(?![א-ת])")
_FOR_HIM = rx(r"(?:אתה |את )?בטוחה? ש|(?:זה|הוא|היא|זאת) (?:[א-ת]+ )?(?:יתאים|תתאים|מתאימה?|טובה?|נוחה?|יספיק|מספיק|שווה)(?: (?:לי|לה|לו|להם|לנו|ל[א-ת]+))?[\s?.!]*$|(?:יתאים|מתאים|טוב) ל(?:ה|ו|י|הם|נו)(?![א-ת])")
_WHEN_READY = rx(r"(?:מתי|תוך כמה|כמה זמן|עד מתי)(?![א-ת])")
_ARRIVAL = rx(r"יגיע|מגיע|תגיע|יהיה|תהיה|מוכנה?|אקבל|נקבל|מקבלת?|מקבלים|משלוח|שליח|אספקה|לוקח|ייקח|יוצא|לאסוף|לבוא|אצלי|תשלחו|שולחים|ההזמנה")
_YES_AND = re.compile(r"^\W*(?:(?:כן|בטח|ברור|מאשרת?|סגור|יאללה|מעולה)[\s,.!]+)+ו?(?:אז )?(?=(?:מתי|תוך כמה|עד מתי|כמה זמן|איפה|מאיפה|איך)(?![א-ת]))(?!.*(?<![א-ת])(?:אם|אבל|רק|לפני|להחזיר|לבטל)(?![א-ת]))")
_SEND_TO = rx(r"(?:תשלח[יו]?|שלחי|שלח|תעביר[יו]?|לשלוח)(?: [א-ת]+){0,3} (?:ב|ל)?(?P<where>ווטסאפ|וואטסאפ|וואצאפ|סמס|הודעה|מייל)")
_READS_FIRST = rx(r"פרטים|מידע|הצעה|לקרוא|לעיין|להסתכל|אסתכל|אקרא|בכתב|כתוב|קודם|לראות")
_ASKS_ALSO = re.compile(r"(?<![א-ת])ו?(?:ש[ית]|ת)[א-ת]{2,}[וי]?(?![א-ת])")      # "כן, ותארזו יפה"
_LINK_WHY = rx(r"(?:למה|בשביל מה|מה ז(?:ה|את)|איזה|מה הכוונה|לא הבנתי|לא מבינה?|בטוח|מאובטח|לסמוך)(?: [א-ת]+){0,4} (?:קישור|לינק)|(?:קישור|לינק) (?:הזה )?(?:בטוח|מאובטח|אמין|למה|בשביל מה)")
_LINK_LATE = rx(r"מתי|תוך כמה|לא (?:קיבלתי|קיבלנו|הגיע|ראיתי)|עוד לא|איפה")
_ABOUT_ORDER = rx(r"לשלם|תשלום|תשלומים|משלמים|אשראי|ביט|פייבוקס|מזומן|העברה|חשבונית|קבלה|משלוח|שליח|הזמנה|קישור|להחזיר|להחליף|החזר|אחריות|לאסוף|איסוף")
_FOR_WHOM = re.compile(r"זוג|יחיד|משפח|ילד|נוער|תינוק|גבר|נשים|אישה|מבוגר|כלב|חתול")
_AFTERWARDS = rx(r"אחר כך|אחרי ש|אחרי זה|בהמשך|אם (?:אני )?(?:אתחרט|מתחרטת?|לא)")
_NO_THANKS = rx(r"לא[, ]+תודה|לא (?:רוצה|רוצים|צריכה?|מעוניינת?)(?![א-ת])")
_TIER = rx(r"ה?(?:רגילה?|פשוטה?|בסיסית?)|ה?(?:יותר )?זולה?(?: יותר)?|ה?(?:זולה?|פחות) מ(?:הם|ביניהם)")
_NOT_ADDRESS = rx(r"(?<![א-ת])(?:צריכה?|רוצה|רוצים|שכחתי|אולי|תוסיפ[יו]?|תוסיף|תורידי?ו?|רגע|לא יודעת?|אין לי|עזוב|עזבי)(?![א-ת])")
_THE_ADDRESS = rx(r"(?<![א-ת])ה?(?:כתובת|רחוב|עיר|דירה)(?![א-ת])")


def approval(text: str) -> bool:
    """הסכמה ברורה. "כן, אבל", "כן?" ו"כן, רק רגע" לא מאשרים כלום."""
    if "?" in text or _BUT.search(text.replace("למה לא", "")):
        return False
    if re.fullmatch(r"(?:כן,? )?(?:אפשר|יש)(?: בבקשה)?[\s.!]*", text.strip()):
        return True
    return signals.yes_no(text) is True or len(text.split()) <= 7 and bool(_OK.search(text))


def instead(a: Product, b: Product) -> bool:
    """האם אפשר להציע את ``b`` למי שרצה את ``a``. מזרן יחיד הוא לא תחליף זול למזרן זוגי."""
    for_a, for_b = (set(_FOR_WHOM.findall(f"{p.name} {p.fits}")) for p in (a, b))
    return not for_a or not for_b or bool(for_a & for_b)


def fulfilment(text: str) -> str:
    """איך הלקוח רוצה לקבל: pickup, delivery, או ריק כשלא נאמר, או כשנאמרו שניהם."""
    text = "" if _LINK.search(text) else text
    refused = {"pickup" if m["way"][:1] in "אל" and m["way"] != "לשלוח" else "delivery" for m in _NOT_WAY.finditer(text)}
    rest = _NOT_WAY.sub(" ", text)
    ways = {k for k, pattern in (("pickup", _PICKUP), ("delivery", _SHIP)) if pattern.search(rest)}
    if len(ways) == 1:
        return ways.pop()
    return ({"pickup", "delivery"} - refused).pop() if len(refused) == 1 and not ways else ""


def look_of(text: str, *products: Product) -> str:
    """הצבע או המידה שהלקוח ביקש. ריק כשזה חלק משם המוצר ("יין לבן")."""
    m = _LOOK.search(text)
    if not m or m["c"] and any(m["c"] in p.name for p in products):
        return ""
    return re.sub(r"^ב(?=מידה|גודל|צבע|[א-ת]{4,})", "", m[0].strip())


def quote(products: list[Product], basket: dict[str, int], fee: float = 0) -> str:
    """כמה זה ביחד. תשלום חודשי ותשלום חד פעמי נאמרים בנפרד, ולא מחוברים."""
    totals: dict[str, Decimal] = {}
    for p in products:
        if p.id in basket:
            totals[p.per] = totals.get(p.per, Decimal(0)) + Decimal(str(p.price)) * basket[p.id]
    if fee:
        totals[""] = totals.get("", Decimal(0)) + Decimal(str(fee))
    return " ועוד ".join(f"{_num(amount)} ₪ {per}".strip() for per, amount in totals.items())


def join(names: list[str]) -> str:
    """"אייפון 15, מטען וכיסוי"."""
    if len(names) < 2:
        return "".join(names)
    last = names[-1]
    return f"{', '.join(names[:-1])} ו{'' if re.match('[א-ת]', last) else '-'}{last}"


class Orders:
    def _drafting(self) -> bool:
        """באמצע הזמנה: יש מה להזמין, ועוד לא אושר."""
        return self.b.goal == "order" and bool(self.s.basket) and not self.s.did("payment_link")

    # ---- מה בהזמנה

    def _item(self, key: str) -> Product:
        return next(p for p in self.b.products if p.id == key)

    def _items(self, basket: dict[str, int]) -> str:
        """"פעמיים מזרן יחיד וכרית"."""
        return join([self._item(k).name if n == 1 else f"פעמיים {self._item(k).name}" if n == 2 else f"{n} יחידות של {self._item(k).name}" for k, n in basket.items()])

    def _fee(self) -> float:
        return (self.b.delivery_fee or 0) if self.s.delivery == "delivery" else 0

    def _total(self, basket: dict[str, int] | None = None, fee: float | None = None) -> str:
        return quote(self.b.products, self.s.basket if basket is None else basket, self._fee() if fee is None else fee)

    def _what_order(self) -> str:
        """הכול במשפט אחד: "אייפון 15 וכיסוי, כחול, באיסוף מהחנות"."""
        s = self.s
        way = {"pickup": "באיסוף עצמי", "delivery": f"עם משלוח ל{s.ship_to}" if s.ship_to else "עם משלוח עד הבית"}.get(s.delivery, "")
        return ", ".join(x for x in (self._items(s.basket), s.look, way) if x)

    # ---- תור באמצע הזמנה

    def _ordering(self, text: str, sig: set[str]) -> Plan | None:
        """יש הזמנה פתוחה. קודם כול מה שהלקוח שינה או ביטל, אחר כך מה ששאל, ורק אז הפרט הבא."""
        s = self.s
        if self.b.goal != "order" or s.mode not in ("", "sales", "service") or not (s.basket or s.waiting == "pick"):
            return None
        call = _CALL_ME.search(text)
        if sig & (_ELSEWHERE - {"account", "cancel"}) or "cancel" in sig and _OLD_DEAL.search(text) or call and call["me"]:      # "אפשר לקבל חשבונית?" היא שאלה על ההזמנה הזאת
            return None
        picking = s.waiting == "pick"
        pool = [self._item(k) for k in s.choices] if picking and s.choices else self.b.products
        found = mentions(pool, text, picking) or mentions(self.b.products, text, picking)
        same = any(m.one and m.one.id in s.basket for m in found)      # "הזוגי", כשהוא כבר בהזמנה
        found = [m for m in found if m.sure or picking or m.op == "remove" or corrects(text)]
        if not found and (p := self._other_tier(text)):
            found = [Mention([p], 0, 0, "set")]
        asks = ("question" in sig or "?" in text) and len(text.split()) > 1
        if _KEEP.search(text):
            return Plan(scripted=self.line("order_kept"), open=True) if s.did("payment_link") else self._order_next(self.line("order_kept"))
        if (_DROP.search(text) or "cancel" in sig) and (not found or "הזמנה" in text) or "firm_no" in sig:
            if s.did("payment_link"):
                return self._withdraw(text, sig)
            if not (asks and _AFTERWARDS.search(text)):
                return self._drop_order()
        if s.did("payment_link"):
            return self._after_order(text, sig, found)
        if _NO_DETAILS.search(text):
            if s.phone or s.waiting == "name" and "שם" in text:      # בלי שם אפשר להסתדר
                s.tries["name"] = 9
                return self._order_next(self.line("no_name"))
            s.waiting, s.tries["no_details"] = None, s.tries.get("no_details", 0) + 1
            return Plan(scripted=self.line("order_no_details"), open=True) if s.tries["no_details"] == 1 else self._goodbye({"no"})
        if sig & {"obj:not_interested", "obj:no_need"} and not found or s.waiting == "order_ok" and "no" in sig and _NO_THANKS.search(text) and not found:
            return self._drop_order()
        if self._read_budget(text) and self._gap(s.basket):      # "אבל יש לי רק 2,000"
            return self._trim() or self._too_much()
        if s.tries.get("trim") == s.turn - 1 and (sig & {"yes", "no", "buy"} or approval(text)):
            return self._trimmed("no" not in sig)
        if s.tries.get("stay") == s.turn - 1 and not found and (approval(text) or "no" in sig):
            return self._order_next(self.line("ack")) if approval(text) else self._drop_order()
        if s.tries.get("offer_add") == s.turn - 1 and approval(text):
            found = [Mention([self._item(s.addon_id)], 0, 0, "add")]
        if not s.waiting and s.basket and (s.tries.get("before_bye") == s.turn - 1 and approval(text) or not asks and _THEY_AGREE.search(text)):
            return self._order_next(self.line("ack"))        # "דיברתי עם אשתי, היא מסכימה"
        if sig & {"bye", "leaving"} and "question" not in sig and not approval(text):
            return self._goodbye(sig)
        # "יש אחריות?" בין שתי אפשרויות אינה בחירת דגם או בקשה להשוואה.
        known_question = picking and asks and not found and self.know.answer(text)
        if asks and (sig & _ASKS_INFO or known_question or not _PUT.search(text) and not picking) and not (found and _TAKES.search(text[:found[0].start])):
            return self._asked_midway(text, sig, found)
        if s.basket and not found and (plan := self._aside(text, sig)):
            return plan
        if "obj:price" in sig and not found and (plan := self._trim() or self._cheaper()):
            return plan
        if s.waiting == "order_ok" and s.order_turn == s.turn - 1 and (m := _SEND_TO.search(text)) and not asks and not _BUT.search(text) and not _READS_FIRST.search(text):
            s.order_notes.append(f"לשלוח את הקישור ב{m['where']}")      # "לשלוח לך קישור?" "תשלחי לי בוואטסאפ"
            s.phone_confirmed = True
            return self._submit()
        if "unsure" in sig and s.waiting == "order_ok":
            s.waiting = None
            return self._objection("think", text, sig | {"obj:think"})
        if any(k.startswith("obj:") for k in sig) and not found and not fulfilment(text) and not _ONLY_IF.search(text):
            s.waiting = None                                 # "אני צריך לחשוב": מקשיבים לו. מה שנרשם נשאר, ואפשר לחזור לזה
            return None
        done = self._put_in(text, found)
        if done is None and s.basket and not found and not asks and s.waiting not in ("address", "delivery", "phone_ok") and (noted := self._fact(text, sig, dates=True)) is not None:
            s.order_notes.append(s.learned[-1][1])           # "לשישי הקרוב", "ל-15 אנשים"
            return self._order_next(noted)
        if done is None:
            return self._order_next(self.line("ack")) if not s.waiting and s.basket and (approval(text) or same and not asks) else None
        return done if isinstance(done, Plan) else self._order_next(done)

    def _aside(self, text: str, sig: set[str]) -> Plan | None:
        """"תסביר לי קודם מה זה", "שלח לי את הקישור", "זה לא מספיק לי": לא עוברים מעל זה עם השאלה הבאה."""
        s = self.s
        if _WANTS_LINK.search(text):
            if s.waiting == "order_ok" and s.order_turn == s.turn - 1 and "no" not in sig and not _BUT.search(text):
                s.phone_confirmed = True
                return self._submit()                        # "כן, שלח לי את הקישור"
            said = self.line("link_after")
        elif _EXPLAIN.search(text):
            said = self._what_it_is()
        elif _NOT_ENOUGH.search(text) and "obj:price" not in sig:
            s.waiting = None
            return Plan(scripted=self.line("order_doubt"))
        else:
            return None
        if s.tries.get(s.waiting or ""):                     # את מה שביקשנו הוא לא סירב לתת
            s.tries[s.waiting] -= 1
        return self._order_next(said)

    # ---- לקרוא מה הוא רוצה

    def _picked(self, text: str, sig: set[str]) -> Plan | None:
        """"אני אקח את הפשוטות", "אז את הזול יותר": אמר במילים שלו איזה מאלה ששמע עליהם. ממשיכים עם זה, ולא ממליצים עליו שוב."""
        s = self.s
        told = [p for p in self.b.products if p.id in s.priced and not p.addon]
        if len(told) < 2 or "question" in sig or "no" in sig or any(k.startswith("obj:") for k in sig) or not TAKING_IT.search(text) or mentions(self.b.products, text):
            return None
        words = set(tokens(text)) - set(tokens(self.b.category))
        score = [len(words & set(tokens(f"{p.name} {p.fits} {p.details}"))) + 2 * any(self._means(text, m) for m in p.match) for p in told]
        p = self._nth(text, told) or (told[score.index(max(score))] if max(score) and score.count(max(score)) == 1 else None)
        if not p:
            return None
        s.focus = s.recommended = p.id
        s.choices, s.service = [], p.id if p.minutes else s.service
        return self._close(text, sig | {"buy"})

    def _start_order(self, text: str, sig: set[str]) -> Plan:
        """הלקוח רוצה להזמין. מה שנאמר, ואם לא נאמר אז מה שדיברנו עליו."""
        s = self.s
        s.mode, s.stage = "sales", "close"
        if s.did("payment_link"):
            return self._after_order(text, sig, mentions(self.b.products, text)) or Plan(scripted=self.line("next_ordered"), open=True)
        if s.basket:                                         # חזר להזמנה אחרי ששאל או התלבט
            return self._order_next()
        found = mentions(self.b.products, text)
        if len(two := [m.one for m in found if m.one and m.op != "remove"]) == 2 and re.search(r"(?<![א-ת])או(?![א-ת])", text) and (plan := self._comparison(*two)):
            return plan                                      # "אייפון או גלקסי?"
        if not [m for m in found if m.op != "remove"]:
            talked = next((p for key in (s.focus, s.recommended) for p in self.b.products if p.id == key and (not p.addon or amount(text) or p.name in self.last_reply)), None)
            main = [p for p in self.b.products if not p.addon]
            heard = [p for p in main if p.id in s.priced]
            p = talked or (main[0] if len(main) == 1 else heard[0] if len(heard) == 1 else None)
            if not p:
                return self._what_to_order(text, main)
            n = amount(text)
            found = [Mention([p], 0, 0, "set", n[1] if n else None), *found]
            if s.addon_id and s.tries.get("with"):           # "כמה עולה גלקסי עם כיסוי?", ועכשיו "אני רוצה להזמין"
                found.append(Mention([self._item(s.addon_id)], 0, 0, "add"))
        done = self._put_in(text, found)
        return done if isinstance(done, Plan) else self._order_next(done or "")

    def _what_to_order(self, text: str, main: list[Product]) -> Plan:
        """"אני רוצה להזמין", ועוד לא אמר מה."""
        s = self.s
        priced = [p for p in main if p.price is not None]
        if 1 < len(priced) <= 3:
            return self._which(priced)
        if not s.tries.get("which") and (q := self._discovery(text)):
            s.tries["which"], s.stage = 1, "discover"
            return Plan(scripted=f"{self.line('close_which')} {self.fill(q)}")
        s.waiting, s.choices = "pick", []
        return Plan(scripted=self.line("order_what"))

    def _put_in(self, text: str, found: list[Mention]) -> Plan | str | None:
        """מעדכן את ההזמנה לפי המשפט. מחזיר מה לומר על זה, תוכנית כשצריך לברר משהו, או None כשלא היה בו כלום על ההזמנה."""
        s, before = self.s, dict(self.s.basket)
        known = [m for m in found if not m.model]
        if found and not known:
            return self._no_such(text, found[0])
        unclear = self._fill_basket(text, known)
        if unclear is None and not known:
            self._recount(text)
        if any(self._item(k).price is None for k in s.basket):
            return self._needs_quote()
        said, more = [self._changed(before)], []
        way = fulfilment(text) or ("delivery" if s.waiting == "delivery" and re.search(r"(?<![א-ת])(?:לשלוח|תשלח[וי]?|שלחי|שלח)(?![א-ת])", text) and not _LINK.search(text) else "")
        told = way != "pickup" and s.waiting != "address" and self._hear_address(text, s.waiting == "pick" and s.delivery == "delivery" and bool(re.search(r"\d", text)) and not found)
        way = way or ("delivery" if told and not s.delivery else "")      # "תשלחו לי אוזניות להרצל 5 חולון"
        if self.b.delivery_fee is not None and way and way != s.delivery:
            s.delivery = way
            said.append(self.line("order_ship_to", where=s.ship_to) if told else self.line("order_pickup" if way == "pickup" else "order_shipping"))
            if not before and s.basket and not unclear:      # אמר הכול בבת אחת, ושומע את זה בחזרה במשפט אחד
                s.said_total = self._total()
                said = [self.line("order_at_once", what=self._what_order(), total=s.said_total)]
        elif told:
            said.append(self.line("order_ship_to", where=s.ship_to))
        more = self._remarks(text)
        if before and not s.basket:
            s.waiting, s.choices = "pick", []
            return Plan(scripted=f"{' '.join(filter(None, [*said, *more]))} {self.line('order_what')}")
        if not any(said) and not more and not unclear:
            return None
        if s.basket and (total := self._total()) != s.said_total:
            s.said_total = total
            said.append(self.line("order_total", total=total))
        self._echo = " ".join(filter(None, said))            # מה שהסיכום יגיד ממילא
        lead = " ".join(filter(None, [self._echo, *more]))
        return self._which(unclear.items, lead, unclear.count or 0) if unclear else self._over() or lead

    def _fill_basket(self, text: str, known: list[Mention]) -> Mention | None:
        """מוסיף, מוריד ומחליף. מחזיר את המוצר שלא ברור מי הוא ("האייפון", כשיש שניים)."""
        s, unclear, touched = self.s, None, []
        main = [k for k in s.basket if not self._item(k).addon]
        for m in known:
            p = m.one or self._likely(m)
            if not p:
                unclear = unclear or m
                continue
            touched.append(p.id)
            n = m.count or s.pending or 0
            s.pending = 0
            if m.op == "remove":
                had = s.basket.pop(p.id, 0)
                if 0 < n < had:                              # "תוריד אחד מהם"
                    s.basket[p.id] = had - n
            elif p.id in s.basket:
                if m.op == "add" and (n or re.search(r"(?<![א-ת])ו?עוד(?![א-ת])", text)):
                    s.basket[p.id] += n or 1
                elif n:
                    s.basket[p.id] = n
            else:
                if m.op != "add" and not p.addon:            # אמר מוצר אחר: הוא בא במקום הקודם
                    for k in main:
                        s.basket.pop(k, None)
                    main = []
                s.basket[p.id] = n or 1
        if touched and only(text[:known[0].start]) and not unclear and all(m.op != "remove" for m in known):      # "רק את האייפון"
            s.basket = {k: n for k, n in s.basket.items() if k in touched}
        s.focus = next((k for k in s.basket if not self._item(k).addon), s.focus)
        return unclear

    def _likely(self, m: Mention) -> Product | None:
        """"האייפון", כשיש שניים: זה שכבר בהזמנה, זה שהמלצנו עליו, או היחיד שנכנס בתקציב."""
        s = self.s
        here = [p for p in m.items if p.id in s.basket]
        if len(here) == 1:
            return here[0]
        if m.op == "remove":
            return None
        if told := next((p for p in m.items if p.id == s.recommended), None):
            return told
        fits = [p for p in m.items if s.budget is not None and p.price is not None and p.price <= s.budget]
        return fits[0] if len(fits) == 1 else None

    def _recount(self, text: str) -> None:
        """"רק אחד", "עוד אחד", "שניים": כמות בלי שם. זה על מה שדיברנו עליו."""
        s = self.s
        if not s.basket or find_phone(text) or s.waiting in ("phone", "address") and not re.search("רק|עוד|בעצם|תעש|צריכ|רוצ", text):
            return
        if (n := amount(text)) and not (re.fullmatch(r"\W*\d+\W*", text) and n[1] > 10 and not self._asked("order_how_many")):      # "24" לבד הוא דגם, ולא כמות
            key = s.focus if s.focus in s.basket else next(iter(s.basket))
            s.basket[key] = s.basket[key] + n[1] if n[0] == "add" else n[1]

    def _changed(self, before: dict[str, int]) -> str:
        """מה השתנה, במילים. ככה הלקוח שומע מיד אם לא הבנו אותו."""
        s = self.s
        new = {k: n for k, n in s.basket.items() if k not in before}
        gone = {k: 1 for k in before if k not in s.basket}
        if not before and new:
            (key, n), one = next(iter(new.items())), len(new) == 1
            p = self._item(key)
            if one and n == 1:
                s.said_total = quote(self.b.products, new)
                told = p.id in s.priced or p.spoken in self.last_reply
                return self.line("order_item", what=p.name) if told else f"{self.line('ack')} {p.spoken}."
            s.said_total = quote(self.b.products, new)
            return self.line("order_items", what=self._items(new), total=s.said_total)
        if new and gone:
            return self.line("order_swapped", what=self._items(new))
        if new:
            return self.line("order_added", what=self._items(new))
        if gone:
            return self.line("order_removed", what=self._items(gone))
        more = {k: n for k, n in s.basket.items() if before.get(k) != n}
        return self.line("order_count", what=self._items(more)) if more else ""

    def _remarks(self, text: str) -> list[str]:
        """צבע, מידה, "ארוז כמתנה", "רק אם זה מגיע עד שישי": נרשם על ההזמנה. לא מבטיחים, והצוות בודק לפני התשלום."""
        s, said = self.s, []
        if s.basket and (look := look_of(text, *self.b.products)) and look != s.look:
            s.look = look
            said.append(self.line("order_look", look=look))
        if m := _ONLY_IF.search(text):
            s.order_notes.append(f"התנאי של הלקוח: {text[m.start():].strip(' .,!')}")
            said.append(self.line("order_condition"))
        elif s.basket and _REMARK.search(text):
            s.order_notes.append(f"הלקוח ביקש: {text.strip(' .,!')}")
            said.append(self.line("order_remark"))
        elif s.basket and s.waiting != "address" and _ARRIVES.search(text) and (when := find_when(text, self.now())):
            s.order_notes.append(f"חשוב ללקוח לקבל {when_phrase(when, self.now())}: {text.strip(' .,!')}")
            said.append(self.line("order_when", when=when_phrase(when, self.now())))
        return said

    # ---- הפרט הבא

    def _order_next(self, lead: str = "", skip_name: bool = False, skip_phone: bool = False) -> Plan:
        """מה שעדיין חסר כדי לסגור, שאלה אחת בכל פעם. כשהכול ידוע, הסיכום."""
        s = self.s
        s.mode, s.stage, s.waiting, s.topic = "sales", "close", None, self._what_order()
        if not s.basket:
            s.waiting = "pick"
            return Plan(scripted=f"{lead} {self.line('order_what')}".strip())
        if q := self._must_know():
            s.asked.append(q)
            s.asking, s.waiting = self._open(q), "order_info"
            return Plan(scripted=f"{lead} {self.fill(s.asking)}".strip())
        if self.b.delivery_fee is not None and not s.delivery:
            return self._ask_way(lead)
        if s.delivery == "delivery" and s.tries.get("address", 0) < 3 and not s.tries.get("address_ok"):
            return self._ask_address(lead)
        if not s.name and not skip_name and s.tries.get("name", 0) < 2:
            return self._ask("name", lead)
        if s.phone:
            if s.diet and not any(s.diet in f"{p.name} {p.details}" for p in self.b.products if p.id in s.basket) and not s.tries.get("diet"):      # ביקש בלי גלוטן, ובסל עוגה רגילה
                s.tries["diet"] = 1
                lead = f"{lead} {self.line('order_diet', diet=s.diet)}".strip()
            return self._check(lead)
        if skip_phone or s.tries.get("phone", 0) >= 3:
            s.tries["no_details"] = 1
            return Plan(scripted=f"{lead} {self.line('order_no_details')}".strip(), open=True)
        return self._ask("phone", lead)

    def _must_know(self) -> str:
        """עוגה ליום הולדת בלי תאריך היא לא הזמנה: השאלות של העסק שבלי התשובה עליהן אי אפשר להכין אותה, ועוד לא נענו."""
        return next((q for q in self.b.discovery if q not in self.s.asked and kinds(q) & {"date", "people"} and self._open(q)), "")

    def _collect_order_info(self, text: str, sig: set[str]) -> Plan | None:
        """"לאיזה תאריך זה?" "לשישי": נרשם על ההזמנה, ונאמר בחזרה."""
        s = self.s
        if self._given & {"name", "phone"}:
            return self._order_next(self._met() if "name" in self._given else self.line("got_details"))
        noted = self._fact(text, sig, dates=True)
        if noted is None and "no" not in sig and "unsure" not in sig:
            s.order_notes.append(f"{s.asking} {text.strip(' .,!')}")
        return self._order_next(noted or self.line("ack"))

    def _ask_way(self, lead: str = "") -> Plan:
        """לאסוף או לשלוח? מי שענה "כן" או "סבבה" נשאל בפעם השנייה שאלה של כן ולא."""
        s = self.s
        s.waiting, s.tries["way"] = "delivery", s.tries.get("way", 0) + 1
        if s.tries["way"] == 2:
            s.tries["way_yes"] = s.turn
        key = "ask_way_yes" if s.tries["way"] == 2 else "ask_way" if self.b.delivery_fee else "ask_way_free"
        return Plan(scripted=f"{lead} {self.line(key, fee=f'{_num(self.b.delivery_fee)} ₪')}".strip())

    def _ask_address(self, lead: str = "") -> Plan:
        """לאן לשלוח. מי שאמר רק רחוב נשאל על העיר, ומי שאמר רק עיר נשאל על הרחוב."""
        s = self.s
        s.waiting, s.tries["address"] = "address", s.tries.get("address", 0) + 1
        lacks = address_lacks(s.ship_to) if s.ship_to else ""
        key = f"ask_{lacks}" if lacks else "ask_address" if s.tries["address"] == 1 else "ask_address_again"
        return Plan(scripted=f"{lead} {self.line(key, city=s.ship_to)}".strip())

    def _hear_address(self, text: str, asked: bool) -> bool:
        """רושם כתובת שנאמרה, גם כשהיא מגיעה בחלקים: "תל אביב", ואז "הרצל 5"."""
        s = self.s
        for m in reversed(mentions(self.b.products, text)):  # "תביא לי גלקסי 24" אינו רחוב
            text = f"{text[:m.start]} {text[m.end:]}"
        where = find_address(text, asked)
        if not where or "?" in text or _NOT_ADDRESS.search(where) or len(where.split()) < 2 and signals.yes_no(text) is not None:
            return False
        lacks = address_lacks(s.ship_to) if s.ship_to else ""
        if s.ship_to and not lacks and address_lacks(where) == "city":      # "לא, הרצל 7": העיר נשארת
            where = f"{where}, {city_of(s.ship_to)}"
        s.ship_to = f"{where}, {s.ship_to}" if lacks == "street" and s.ship_to not in where else f"{s.ship_to}, {where}" if lacks == "city" and not re.search(r"\d", where) else where
        s.tries["address_ok"] = int(not address_lacks(s.ship_to))
        return True

    def _which(self, items: list[Product], lead: str = "", count: int = 0) -> Plan:
        """"איזה מהם?", עם המחירים אם הוא עוד לא שמע אותם."""
        s = self.s
        s.waiting, s.choices, s.pending = "pick", [p.id for p in items], count
        priced = [p for p in items if p.price is not None]
        if len(items) > 3 and (q := self._discovery("")):
            s.waiting = None if not s.basket else "pick"
            return Plan(scripted=f"{lead} {self.line('close_which')} {self.fill(q)}".strip())
        if len(items) > 1 and all(p.id in s.priced or p.at in self.last_reply for p in items):
            return Plan(scripted=f"{lead} {self.line('order_which', a=', '.join(p.name for p in items[:-1]), b=items[-1].name)}".strip())
        return Plan(scripted=f"{lead} {self.line('order_which_priced', list=self._listed(priced[:3]))}".strip())

    @staticmethod
    def _listed(items: list[Product]) -> str:
        """"אייפון 15 ב-2,990 ₪, ואייפון 15 פרו ב-3,990 ₪"."""
        return ", ".join([*(p.at for p in items[:-1]), *(f"{'ו' if len(items) > 1 else ''}{p.at}" for p in items[-1:])])

    def _no_such(self, text: str, m: Mention) -> Plan:
        """"יש לכם אייפון 14?": אומרים שאין, ומה כן יש. לא ממציאים שאולי יש."""
        s = self.s
        said = re.sub(r"^[והבלש](?=[א-ת]{4,})", "", text[m.start:m.end].strip())
        self.store.add_gap(self.b.id, text, self.call_id, self.now())
        s.waiting, s.choices = "pick", [p.id for p in m.items]
        s.priced += [p.id for p in m.items if p.price is not None and p.id not in s.priced]
        return Plan(scripted=f"{self.line('no_model', said=said, what=self._listed(m.items[:3]))} {self.line('no_model_ask')}")

    def _needs_quote(self) -> Plan:
        """אין מחיר במחירון. לא מזמינים בלי מחיר, אלא מבקשים מהצוות הצעה."""
        s = self.s
        p = next(self._item(k) for k in s.basket if self._item(k).price is None)
        s.topic = f"הצעת מחיר: {self._items(s.basket)}"
        s.basket.clear()
        s.outcome, s.tries["quote"] = s.outcome or "lead", 1
        say = self.line("order_quote", what=p.name)
        return self._ask("name" if not s.name else "phone", say) if not (s.name and s.phone) else Plan(scripted=f"{say} {self._after_details().scripted}")

    def _too_much(self) -> Plan:
        """מה שבהזמנה יותר מהסכום שהוא אומר עכשיו. מציעים את מה שנכנס, אם יש."""
        s = self.s
        s.waiting = None
        now = next((self._item(k) for k in s.basket if not self._item(k).addon), self._item(next(iter(s.basket))))
        inside = [p for p in self.b.products if p.price and not p.addon and p.per == now.per and not self._gap({p.id: 1}) and instead(now, p)]
        above = self.line("budget_above", name=self._items(s.basket), price=self._total(), gap=f"{_num(self._gap(s.basket, self._fee()))} ₪")
        if not inside:
            s.tries["flex"] = s.turn
            return Plan(scripted=above, ask=self.line("budget_flex"))
        other = max(inside, key=lambda p: p.price)
        s.waiting, s.choices = "pick", [other.id]
        return Plan(scripted=f"{above} {self.line('budget_instead', product=other.at)}", ask=self.line("order_sure", what=other.name))

    def _over(self) -> Plan | None:
        """המשלוח הוא מה שמעלה את זה מעל הסכום שהלקוח אמר. אומרים לו, ומזכירים שלאסוף זה בחינם."""
        s = self.s
        if s.budget is None or s.tries.get("over") or not self._fee() or not self._gap(s.basket, self._fee()) or self._gap(s.basket):
            return None
        s.tries["over"], s.waiting = s.turn, "delivery"
        s.said_total = self._total()
        return Plan(scripted=self.line("order_over", total=s.said_total, budget=f"{_num(s.budget)} ₪", less=self._total(fee=0)))

    # ---- תשובות

    def _collect_pick(self, text: str, sig: set[str]) -> Plan | None:
        """שאלנו "איזה מהם?". "הזול", "השני", ו"כן" שלא אומר איזה."""
        s = self.s
        items = [self._item(k) for k in s.choices]
        p = (self._nth(text, items) or self._other_tier(text) if len(items) > 1 else items[0] if items and approval(text) else None)
        if p:
            return self._take(p)
        if self._given & {"name", "phone"}:                  # מסר שם או טלפון לפני שאמר מה להזמין
            lead = self._met() if "name" in self._given else self.line("got_details")
            return self._which(items, lead) if items else Plan(scripted=f"{lead} {self.line('order_what')}")
        s.tries["pick"] = s.tries.get("pick", 0) + 1
        if s.tries["pick"] > 2:
            s.waiting = None
            return self._ask("callback", self.line("order_help"))
        if items and approval(text):                         # "כן" ל"זה או זה?": מציעים אחד
            s.choices = [min(items, key=lambda p: p.price or 0).id]
            return Plan(scripted=self.line("order_sure", what=self._item(s.choices[0]).name))
        if "no" in sig:
            s.waiting, s.choices = None, []
            if not s.basket:
                return Plan(scripted=self.line("soft_no"))
            s.tries["stay"], s.said_total = s.turn, self._total()      # לא רצה את הזול יותר. זה עוד לא אומר שהיקר בסדר
            return Plan(scripted=self.line("order_stay", what=self._what_order(), total=s.said_total))
        s.waiting = None
        return self._comparison(*items) if len(items) == 2 else None

    def _take(self, p: Product) -> Plan:
        """בחר אחד מאלה שהצענו. מי שרק התעניין שומע קודם מה טוב בו, ומי שכבר מזמין ממשיך."""
        s = self.s
        s.choices, s.waiting = [], None
        s.focus = s.recommended = p.id
        if s.tries.pop("browsing", 0) and not s.basket:
            s.stage, s.pitched = "match", s.pitched + 1
            told = p.id in s.priced or p.at in self.last_reply
            return Plan(scripted=f"{self.line('order_item', what=p.name) if told else p.spoken + '.'} {self._good(p)}".strip(), ask=self._advance())
        done = self._put_in("", [Mention([p], 0, 0, "add" if s.basket and p.addon else "set", s.pending or None)])
        return done if isinstance(done, Plan) else self._order_next(done or "")

    def _collect_delivery(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        verdict = True if approval(text) else signals.yes_no(text)
        if s.tries.get("over") == s.turn - 1 and verdict is not None or s.tries.get("way_yes") == s.turn - 1 and verdict is not None:
            s.delivery = "delivery" if verdict else "pickup"
            lead = self.line("order_shipping" if verdict else "order_pickup")
            s.said_total = self._total()
            return self._order_next(lead)
        if s.tries.get("way", 0) >= 2:                       # לא נתקעים על זה. הצוות יסגור איתו
            s.delivery = "pickup"
            s.order_notes.append("לא נסגר אם איסוף או משלוח. לוודא עם הלקוח")
            return self._order_next()
        return self._ask_way()

    def _collect_address(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if self._given & {"name", "phone"} and not (re.search(r"רחוב|כתובת", text) or address_lacks(find_address(text, True)) == ""):      # "אבי לוי, 0541112233", כשחיכינו לכתובת
            s.tries["address"] -= 1
            return self._order_next(self._met() if "name" in self._given else self.line("got_details"))
        got = self._hear_address(text, asked=True)
        if got and s.tries.get("recapped") and s.tries.get("address_ok"):
            return self._order_next(self.line("order_ship_to", where=s.ship_to))
        if not s.tries.get("address_ok") and s.tries.get("address", 0) >= (3 if got else 2):
            s.tries["address_ok"] = 1
            s.order_notes.append("הכתובת למשלוח לא מלאה. לוודא עם הלקוח")
        return self._order_next(self.line("ack") if got and s.tries.get("address_ok") else "")

    def _check(self, lead: str = "") -> Plan:
        """הסיכום, ושאלה אחת. מי שכבר שמע אותו ורק שאל משהו באמצע לא שומע את כולו שוב."""
        s = self.s
        what, total, heard = self._what_order(), self._total(), s.tries.get("recapped")
        now = f"{what} {total} {s.phone}"
        if heard and s.tries.pop("phone_fix", 0):            # רק המספר היה לא נכון
            key = "order_check_phone"
        elif s.recap == now:
            key = "order_check_again"
        elif heard and lead:                                 # שינה משהו אחרי ששמע הכול. מה שהשתנה כבר נאמר
            key = "order_check_rest"
        else:
            key = "order_check" if not s.phone_confirmed else "order_check_caller" if s.phone == self.caller else "order_check_known"
            if self._echo and self._echo in lead:
                lead = lead.replace(self._echo, "").strip() or (self._met() if "name" in self._given else self.line("ack"))
        s.waiting, s.order_turn, s.recap, s.said_total, s.tries["recapped"] = "order_ok", s.turn, now, total, 1
        return Plan(scripted=f"{lead} {self.line(key, what=what, total=total, digits=self._digits())}".strip(), again=True)

    def _collect_order_ok(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if (new := find_phone(text)) and new != s.phone or "phone" in self._given:
            s.phone, s.phone_confirmed, s.tries["phone_fix"] = new or s.phone, False, 1
            return self._check(self.line("fix_phone") if "no" in sig else "")
        if approval(text):
            if s.order_turn != s.turn - 1:                   # ה"כן" הזה היה על משהו אחר, או שהוא לא שמע עד הסוף
                return self._check()
            if not s.phone_confirmed and s.tries.pop("digits_cut", 0):
                return self._read_back()
            s.phone_confirmed = True
            if len(text.split()) >= 3 and not _OK.search(text) and _ASKS_ALSO.search(text) and not _LINK.search(text):
                s.order_notes.append(f"הלקוח ביקש: {text.strip(' .,!')}")
                plan = self._submit()
                plan.lead = self.line("order_remark")
                return plan
            return self._submit()
        no = "no" in sig or bool(_WRONG.search(text))
        if no or s.tries.get("fix") == s.turn - 1:
            if plan := self._fix_detail(text, self.line("fix_phone")):
                return plan
            if _THE_COUNT.search(text):
                return Plan(scripted=self.line("order_how_many"))
        if no:
            if s.tries.get("fix"):                           # לא תיקן, ולא מאשר
                return self._drop_order()
            s.tries["fix"], s.recap = s.turn, ""
            return Plan(scripted=self.line("order_fix"))
        s.tries["unsure"] = s.tries.get("unsure", 0) + 1
        if s.tries["unsure"] > 2:
            s.waiting = None
            return self._ask("callback", self.line("order_help"))
        return self._check()

    def _fix_detail(self, text: str, lead: str) -> Plan | None:
        """"הכתובת לא נכונה", "השם הוא דוד": מתקנים רק את זה."""
        s, sent = self.s, self.s.did("payment_link")
        if _THE_ADDRESS.search(text) and s.delivery == "delivery":
            told = re.split(r"(?<![א-ת])ה?כתובת(?: שלי)?(?: ה?נכונה)?(?: היא| זה)?", text)[-1].strip(" .,")
            if re.search(r"\d", told) and self._hear_address(told, asked=True):
                return self._order_next(self.line("order_ship_to", where=s.ship_to)) if not sent else None
            s.ship_to, s.tries["address"], s.tries["address_ok"] = "", 0, 0
            return self._ask_address(lead)
        if _THE_PHONE.search(text):
            s.phone, s.tries["phone_fix"] = None, 1
            return self._ask("phone", lead)
        if _THE_NAME.search(text) and "name" not in self._given:
            s.name, s.tries["name"] = None, 0
            return self._ask("name", lead)
        return self._order_next(self._met()) if "name" in self._given and not sent else None

    def _digits(self) -> str:
        d = self.s.phone or ""
        return ", ".join(spell_digits(g) for g in ((d[:3], d[3:6], d[6:]) if len(d) == 10 else (d[:2], d[2:5], d[5:])) if g)

    def _read_back(self) -> Plan:
        """רק המספר, בלי הסיכום כולו."""
        s = self.s
        s.waiting, s.order_turn, s.recap = "order_ok", s.turn, f"{self._what_order()} {self._total()} {s.phone}"
        return Plan(scripted=self.line("confirm_phone", digits=self._digits()), again=True)

    def cut(self, heard: str) -> None:
        """הלקוח קטע את הסיכום. "כן" הוא אישור רק אם הוא כבר שמע כמה זה עולה."""
        s = self.s
        if s.waiting != "order_ok":
            return
        if self._total() not in heard and s.order_turn == s.turn:
            s.order_turn, s.recap = 0, ""
        elif not s.phone_confirmed and self._digits() not in heard:
            s.tries["digits_cut"] = 1

    # ---- שאלות והתלבטות באמצע

    def _asked_midway(self, text: str, sig: set[str], found: list[Mention]) -> Plan | None:
        """שאלה באמצע הזמנה. עונים, וחוזרים לפרט שחסר. ההזמנה לא נעלמת כי לא ידענו משהו."""
        s = self.s
        if s.tries.get(s.waiting or ""):                     # הוא שאל, ולא סירב. מה שביקשנו ממנו עוד לא נחשב
            s.tries[s.waiting] -= 1
        doubts = {k for k in sig if k.startswith("obj:")}
        if s.basket and doubts and doubts <= {"obj:trust", "obj:commitment", "obj:not_for_me"} and "?" in text and (known := self._known_answer(text, sig - doubts | {"question"})):
            return self._order_next(known)                   # "ואם זה לא יתאים לי?": יש לזה תשובה כתובה, וההזמנה ממשיכה
        if sig & {"discount", "promo", "ask_bot"} or doubts and "price_question" not in sig:
            s.waiting = None
            return None
        named = [m.one for m in found if m.one]
        if _TOTAL.search(text) or named and "price_question" in sig and re.search(r"(?<![א-ת])(?:עם|ביחד|יחד|כולל|ו)", text) and any(p.id not in s.basket and p.addon for p in named):
            extra = [p for p in named if p.id not in s.basket and p.price is not None]
            if extra and s.basket:                           # "כמה זה עם הכיסוי?"
                s.addon_id, s.tries["offer_add"] = extra[0].id, s.turn
                both = self._total({**s.basket, extra[0].id: 1})
                return Plan(scripted=self.line("total_with", extra=extra[0].name, total=both), ask=self.line("order_add_ask"))
            if s.basket:
                s.said_total = self._total()
                return self._order_next(self.line("order_sum", what=self._what_order(), total=s.said_total))
        way = fulfilment(text) if self.b.delivery_fee is not None else ""
        if way and s.basket and re.search(r"(?<![א-ת])(?:אפשר|תוכלו|תשלחו)(?![א-ת])", text) and not re.search("כמה|מתי", text):      # "אפשר שתשלחו לי הביתה?"
            done = self._put_in(text, [])
            return done if isinstance(done, Plan) else self._order_next(done or "")
        if self.b.delivery_fee is not None and (_SHIPPING_COST.search(text) or way and not re.search("מתי|תוך|כמה זמן", text)):
            return self._order_next(self._shipping_cost())
        if len(named) == 1 and named[0].id not in s.basket and named[0].addon and not sig & {"whats_in", "compare"}:      # "ומה עם כיסוי?"
            s.addon_id, s.tries["offer_add"] = named[0].id, s.turn
            return Plan(scripted=f"{named[0].spoken}.", ask=self.line("order_add_ask"))
        if _LOOK.search(text) and s.basket and (said := self._remarks(text)):      # "יש בכחול?"
            return self._order_next(" ".join(said))
        main = self._main()
        if s.basket and "price_question" in sig and not [p for p in named if p.id not in s.basket] and not self.know.answer(text):      # "כמה זה?"
            s.said_total = self._total()
            return self._order_next(self.line("order_sum", what=self._what_order(), total=s.said_total))
        fits = main and _FOR_HIM.search(text) and not re.search(r"(?<![א-ת])לא(?![א-ת])", text) and not self.know.answer(text)
        answer = self._about_link(text) or self._to_know(text) or self._delivery_time(text) or fits and self._why_this(main) \
            or self._known_answer(text, sig | {"question"})
        if not answer:
            answer = self._unknown(text, self.line("order_question"))
        elif s.tries.get("unknown") == s.turn:               # באמצע הזמנה התשובה מגיעה יחד עם הקישור, ולא בשיחה נפרדת
            answer = self.line("order_question")
        if not s.basket:
            items = [self._item(k) for k in s.choices]
            s.waiting = "pick"
            return Plan(scripted=answer, ask=self.line("order_which", a=items[0].name, b=items[1].name) if len(items) == 2 else self.line("order_what"))
        if s.waiting == "order_ok" and _YES_AND.search(text) and s.order_turn == s.turn - 1 and not s.tries.get("digits_cut"):      # "כן, ומתי זה מגיע?"
            s.phone_confirmed = True
            plan = self._submit()
            plan.scripted = f"{plan.scripted} {answer}"
            return plan
        return self._order_next(answer)

    def _to_know(self, text: str) -> str:
        """"מה עוד צריך לדעת על ההזמנה?": מתי משלמים, מתי זה מגיע, ומה אם מתחרטים. רק מה שעוד לא נאמר."""
        if not _TO_KNOW.search(text) or self.know.answer(text):
            return ""
        back = next((x for x in self.b.policies if re.search("להחזיר|החזרה|להחליף", x)), "")
        facts = [f"{x.rstrip('.')}." for x in (self._delivery_time("מתי זה מגיע?"), self.fill(back)) if x and not self._told(x, 0.6)]
        return " ".join([self.line("order_know"), *facts])

    def _delivery_time(self, text: str) -> str:
        """"מתי זה יגיע?", "ומתי זה מוכן?": מה שהעסק כתב על זמני אספקה, בכל ניסוח."""
        if not _WHEN_READY.search(text):
            return ""
        known = self.know.answer(text)
        if not known and not _ARRIVAL.search(text) and tokens(re.sub(r"(?<![א-ת])זמן(?![א-ת])", " ", _WHEN_READY.sub(" ", text))):      # "כמה זמן אחריות?" לא שואלת על המשלוח
            return ""
        return self.fill(known or next((a for q, a in self.b.faq if _WHEN_READY.search(q) and re.search("מגיע|יגיע|משלוח|אספקה|מוכן|מקבל", q)), ""))

    def _about_link(self, text: str) -> str:
        """"למה צריך קישור?", "מתי הוא יגיע?"."""
        if not _LINK.search(text):
            return ""
        return self.line("link_why") if _LINK_WHY.search(text) else self.line("link_when") if _LINK_LATE.search(text) else ""

    def _shipping_cost(self) -> str:
        fee = self.b.delivery_fee
        return self.line("shipping_cost", fee=f"{_num(fee)} ₪") if fee else self.line("shipping_free")

    def _trim(self) -> Plan | None:
        """"יקר לי", ויש בהזמנה תוספות: אפשר בלעדיהן."""
        s = self.s
        extra = {k: n for k, n in s.basket.items() if self._item(k).addon}
        rest = {k: n for k, n in s.basket.items() if k not in extra}
        if not extra or not rest or s.tries.get("trim"):
            return None
        s.tries["trim"], s.waiting = s.turn, None
        return Plan(scripted=self.line("order_trim", what=self._items(extra), total=self._total(rest)))

    def _main(self) -> Product | None:
        return next((self._item(k) for k in self.s.basket if not self._item(k).addon), None)

    def _below(self, now: Product) -> list[Product]:
        """מה עולה פחות ממנו. קודם אותו מוצר בגרסה פשוטה יותר: "אייפון 15" לעומת "אייפון 15 פרו"."""
        less = [p for p in self.b.products if not p.addon and p.price and now.price and p.price < now.price and p.per == now.per]
        kin = [p for p in less if set(tokens(p.name)) < set(tokens(now.name))]
        return kin or sorted(less, key=lambda p: -p.price)

    def _other_tier(self, text: str) -> Product | None:
        """"אז אולי הרגיל", "תביאי לי את הזול יותר": ביחס למה שכבר בהזמנה."""
        now = self._main() if self.s.waiting != "pick" or not self.s.choices else max((self._item(k) for k in self.s.choices), key=lambda p: p.price or 0)
        if not now or not _TIER.search(text) or "?" in text:
            return None
        return next(iter(self._below(now)), None)

    def _cheaper(self) -> Plan | None:
        """"וואי, זה יקר", ויש דגם פשוט יותר: מראים מה ההבדל, והוא מחליט. פעם אחת."""
        s, now = self.s, self._main()
        other = next((p for p in self._below(now) if instead(now, p)), None) if now else None
        if not other or s.tries.get("cheaper") or not (told := self._compare_two(other, now)):
            return None
        s.tries["cheaper"], s.waiting, s.choices = s.turn, "pick", [other.id, now.id]
        return Plan(scripted=f"{self.line('price_less')} {told}", ask=self.line("compare_ask"), beat=0.4)

    def _trimmed(self, yes: bool) -> Plan:
        s = self.s
        if not yes:
            return self._order_next(self.line("order_kept"))
        extra = [self._item(k) for k in s.basket if self._item(k).addon]
        done = self._put_in("", [Mention([p], 0, 0, "remove") for p in extra])
        return done if isinstance(done, Plan) else self._order_next(done or "")

    # ---- סוף

    def _submit(self) -> Plan:
        """הלקוח אישר. עכשיו זה אצל העסק, ואין חיוב עד שישלם בקישור."""
        s = self.s
        if unsure := self._guess():
            return unsure
        what, total = self._what_order(), self._total()
        self.act("payment_link", items=dict(s.basket), total=total, topic=what, delivery=s.delivery, fee=self._fee())
        self.store.open_ticket(self.b.id, "order", self._order_title(), self._order_text(), self.call_id, self.now(), s.name, s.phone)
        s.topic, s.outcome, s.stage, s.waiting, s.tries["more"] = what, "ordered", "wrap", None, 1
        ifs = any(n.startswith("התנאי") for n in s.order_notes)
        s.owed = ""
        self._lead("הזמנה")
        return Plan(scripted=self.line("done_payment_if" if ifs else "done_payment"), ask=self.line("anything_else"), again=True)

    def _order_title(self) -> str:
        return "הזמנה עם תנאי. לבדוק אותו, ורק אז לשלוח קישור לתשלום" if any(n.startswith("התנאי") for n in self.s.order_notes) else "לבדוק את ההזמנה ולשלוח קישור לתשלום"

    def _order_text(self) -> str:
        s = self.s
        asked = [f"הלקוח שאל, ומחכה לתשובה: {s.owed}"] if s.owed else []
        told = [f"{q.rstrip(' ?:')}: {a}" for q, a in s.learned if not any(a in n for n in s.order_notes)]      # "לאיזה תאריך זה? לשישי הקרוב"
        return "\n".join([f"{self._what_order()}. סך הכול {self._total()}.", *s.order_notes, *told, *asked])

    def _after_order(self, text: str, sig: set[str], found: list[Mention]) -> Plan | None:
        """ההזמנה כבר אצל העסק, והלקוח נזכר במשהו: "אה, תוסיפי גם כיסוי"."""
        s = self.s
        if s.tries.get("withdraw") == s.turn - 1 and (approval(text) or "no" in sig):
            return self._withdraw(text, set()) if approval(text) else Plan(scripted=self.line("order_kept"), open=True)
        asks, waited = "question" in sig or "?" in text, s.waiting
        if (_CHANGE.search(text) or _WRONG.search(text)) and not found and (plan := self._fix_detail(text, self.line("okay"))):      # "אפשר לשנות את הכתובת?"
            return plan
        if link := self._about_link(text):
            return Plan(scripted=link, open=True)
        if asks and not sig & {"ask_bot"} and not _PUT.search(text) and (_WHEN_READY.search(text) or _ABOUT_ORDER.search(text)):
            answer = self._delivery_time(text) or self._known_answer(text, sig | {"question"})
            if not answer:                                   # נענה עליה יחד עם הקישור
                answer = self._unknown(text, self.line("order_question"))
                self._update_order()
            return Plan(scripted=answer, open=True)
        if asks and not _PUT.search(text):
            return None
        before = self._order_text(), s.name, s.phone
        s.waiting = None
        if waited == "address" and self._hear_address(text, asked=True) or self._given & {"name", "phone"}:
            done = ""
        else:
            done = self._put_in(text, found)
        if isinstance(done, Plan):
            return done
        if done is None or before == (self._order_text(), s.name, s.phone):
            if approval(text) and "yes" not in sig:          # "מאשר", אחרי שכבר אישר
                return Plan(scripted=self.line("order_all_set"), open=True)
            return Plan(scripted=self.line("order_fix")) if _CHANGE.search(text) and not waited else None
        self._update_order()
        if done and s.topic == self._what_order():           # תנאי או בקשה, ולא שינוי במה שהוזמן
            return Plan(scripted=done, open=True)
        s.topic = self._what_order()
        if "phone" in self._given:
            return Plan(scripted=self.line("order_updated_phone", digits=self._digits()), open=True)
        return Plan(scripted=f"{self._met()} {self.line('order_updated_ok')}" if "name" in self._given else self.line("order_updated", what=self._what_order(), total=self._total()), open=True)

    def _update_order(self) -> None:
        """מה ששונה אחרי האישור מגיע לצוות באותה פנייה. אם כבר התחילו לטפל בה, נפתחת חדשה."""
        s = self.s
        if not self.store.update_order(self.call_id, self._order_title(), self._order_text()):
            self.store.open_ticket(self.b.id, "order", "שינוי בהזמנה, לפני שליחת הקישור", self._order_text(), self.call_id, self.now(), s.name, s.phone)
        for a in s.actions:
            if a["kind"] == "payment_link":
                a |= {"items": dict(s.basket), "total": self._total(), "topic": self._what_order(), "delivery": s.delivery, "fee": self._fee()}

    def _withdraw(self, text: str, sig: set[str]) -> Plan:
        """לבטל הזמנה שכבר אושרה. "אפשר לבטל?" היא עוד לא "תבטלי"."""
        s = self.s
        if "question" in sig or "?" in text or re.search(r"(?<![א-ת])(?:אם|אפשר|ניתן|איך|אולי)(?![א-ת])", text):
            s.tries["withdraw"] = s.turn
            return Plan(scripted=self.line("order_withdraw_ask"), again=True)
        stopped = self.store.withdraw_order(self.call_id)
        if not stopped:                                      # הצוות כבר התחיל לטפל בה
            self.store.open_ticket(self.b.id, "order", "הלקוח מבטל את ההזמנה. לעצור אותה", self._order_text(), self.call_id, self.now(), s.name, s.phone)
        s.actions = [a for a in s.actions if a["kind"] != "payment_link"]
        self.act("order_withdrawn")
        s.outcome, s.basket, s.order_notes, s.delivery, s.look, s.recap = "not_interested", {}, [], "", "", ""
        self._lead("ביטל את ההזמנה")
        return Plan(scripted=self.line("order_withdrawn" if stopped else "order_withdraw_late"), open=True)

    def _drop_order(self) -> Plan:
        """חזר בו לפני האישור. לא נרשם כלום, ושואלים פעם אחת מה השתנה."""
        s = self.s
        s.basket, s.delivery, s.order_notes, s.look, s.waiting, s.recap = {}, "", [], "", None, ""
        s.stage, s.tries["dropped"] = "match", s.tries.get("dropped", 0) + 1
        if s.refusals or s.tries["dropped"] > 1:
            return self._refused("gone")
        s.refusals, s.objections["gone"], s.tries["refused"] = 1, 1, s.turn
        return Plan(scripted=self.line("order_dropped"))

    # ---- מוצר שהלקוח נקב בשמו, עוד לפני הזמנה

    def _hears_item(self, text: str, sig: set[str]) -> str:
        """"אני רוצה אייפון 15 פרו" הוא הזמנה (buy). "אני מחפש אייפון 15" או השם לבד הם עניין במוצר (item). ריק: לא על מוצר."""
        if self.b.goal != "order" or sig & _ELSEWHERE or self._we_asked() and not _TAKING.search(text):
            return ""                                        # "איזה טלפון יש לך היום?" "גלקסי": זה מה שיש לו, ולא מה שהוא רוצה
        found = [m for m in mentions(self.b.products, text) if m.sure and m.op != "remove"]
        asks = "question" in sig or "?" in text
        if not found:                                        # "אקח שניים", אחרי שדיברנו על המטען
            about = self.s.focus or self.s.recommended
            return "buy" if about and about in self.s.priced and not asks and amount(text) and _SOME.search(text) else ""
        for m in found:
            if not m.full and not self.s.basket and self._must_know():      # "אני צריכה עוגה ליום הולדת": עוד לא אמרה איזו. קודם לאיזה תאריך ולכמה אנשים
                return ""
            lead = re.split(r"[.!?]", text[:m.start])[-1]
            tail = text[m.end:]
            if m.model or re.search(r"(?<![א-ת])לא (?:רוצה|צריך|צריכה)", lead) or re.search(r"יש לי ", lead):
                continue
            wants = _TAKES.search(lead)
            if wants and (_STRONG.search(lead) or m.one and not m.one.addon) and not re.search(r"(?:מחשבה|להתלבט|מתלבט)", text):
                return "buy"
            if m.one and not asks and (re.match(r"[\s,]*(?:בבקשה|תודה)", tail) or fulfilment(text) or m.count and len(text.split()) <= 6):
                return "buy"
        return "item"

    def _present(self, text: str, sig: set[str]) -> Plan | None:
        """התעניין במוצר אחד בשמו: מה הוא, כמה, ומה טוב בו. לא חוקרים אותו לפני שעונים לו."""
        s = self.s
        found = [m for m in mentions(self.b.products, text) if m.sure and m.op != "remove"]
        if not found and self.b.goal == "lead" and not (s.pitched or s.priced) and not sig & (_ASKS_INFO | {"question"}) and (p := self._fit(sure=True)):
            if p.price is None:
                return self._put_forward(p, text)
            s.focus, s.stage, s.pitched, s.recommended = p.id, "match", s.pitched + 1, p.id      # "אני צריכה מנקה פעם בשבוע": ברור מה הוא צריך, ועוד לא יודעים איפה
            q = self._discovery(text)
            return Plan(scripted=f"{self.line('gladly')} {p.spoken}. {self.fill(p.details)}".strip(), ask=self.fill(q) if q else self.line("how_sounds"))
        if not found or sig & (_ASKS_INFO - {"what_else"}):
            return None
        two = list({m.one.id: m.one for m in found if m.one and not m.one.addon}.values())
        if len(two) == 2 and (plan := self._comparison(*two)):
            return plan
        if all(m.model for m in found):
            return self._no_such(text, found[0])
        m = next((m for m in found if not m.model), found[0])
        p = m.one or self._likely(m)
        if not p:
            if len(m.items) > 3 or s.stage == "discover" and self.b.discovery and len(s.asked) < 1 and len(m.items) == len([x for x in self.b.products if not x.addon]):
                return None                                  # "אני מחפש אוזניות", בחנות אוזניות: קודם שואלים בשביל מה
            s.tries["browsing"] = 1
            return self._which(m.items)
        if p.price is None:
            return None
        if p.id in s.priced:                                 # "אז גלקסי", אחרי שכבר שמע מה הוא ובכמה
            if "question" in sig or "?" in text or len(text.split()) > 6 or any(k.startswith("obj:") for k in sig):
                return None
            return self._start_order(text, sig)
        s.focus, s.stage, s.pitched, s.recommended = p.id, "match", s.pitched + 1, p.id
        have = f"{self.line('have_it')} " if re.search(r"יש (?:לכם|אצלכם|לך)|(?:אתם )?מוכרים", text) else ""
        more = self._good(p)
        if look := look_of(text, *self.b.products):          # "יש אייפון 15 בכחול?"
            s.look, more = look, self.line("look_check", look=look)
        return Plan(scripted=f"{have}{p.spoken}. {more}".strip(), ask=self.line("how_sounds") if not p.addon else self.line("order_add_ask") if s.basket else self._advance())
