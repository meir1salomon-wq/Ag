"""איסוף פרטים וקביעת מועד: שם, טלפון, מועד בפגישה, ומתי לחזור. הכול בכללים, כי כאן אסור לטעות."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from ...hebrew.numbers import spell_digits
from ...hebrew.parse import When, find_phone, find_when, number_words, partial_digits
from ...hebrew.patterns import rx
from ...hebrew.places import PLACE
from ...hebrew.turns import is_hello
from .. import signals
from ..catalog import mentions
from ..discovery import COMMON, SAID, TROUBLE, WRONG
from ..calendar import Slot, confirm_phrase, day_phrase, next_open, pair, phrase, when_due, when_phrase
from ..knowledge import stem, tokens
from ..plan import Note, Plan
from ..said import ordinary
from .company import for_people, how_many
from .facts import _FOR_KIN, fact

_RIGHT_NOW = rx(r"(?<!לא )(?<![א-ת])(?:עכשיו|מיד|מייד|מיידית?|דחוף|דחופה|בדחיפות|כמה שיותר מהר|הכי מהר ש[א-ת]+|בהקדם|ברגע זה)(?![א-ת])")
_LATER = rx(r"תתקשר|תחזר|תחזור|נדבר|להתקשר|לחזור אליי|דברו איתי")
# "תחזרו אליי אחרי החגים", "תתקשרי מחר". בלי "מתי תחזרו אליי?", שהיא תלונה ולא בקשה
_PLEASE_CALL = rx(r"(?<![א-ת])(?:אז |ו)?(?:ת?חזרו|תתקשרו|ת?חזרי|תתקשרי|תתקשר|תחזור)(?: שוב)? (?:אליי?|לי)(?![א-ת])")
_CALL_ME = rx(r"(?<!מתי )(?<!למה )(?:ת?חזרו|ת?חזרי|תחזור|תתקשרו|תתקשרי|תתקשר|התקשרו|תצלצלו|תצלצלי|צלצלו|ת?דברו|ת?דברי|תנסו|תנסי|תתפסו|תתפסי|להתקשר|לחזור)(?: שוב)?(?P<me> (?:אליי?|איתי|לי|אותי))?(?![א-ת])|(?<![א-ת])נדבר(?![א-ת])")
_CALL_BACK_ASKED = rx(r"(?:רוצה|רוצים|צריכה?|מבקשת?|בקש|תבקש[יו]?|אשמח|דורשת?|תדאג[יו]?) ש(?:מישהו |הם |הוא |היא )?(?:יחזרו|יתקשרו|יחזור|יתקשר|תחזרו|תתקשרו)(?! ל(?!י|נו))")
_EXACT_WHEN = rx(r"(?:תאריך|יום|שעה|מועד|זמן|תשובה)(?: ו?(?:תאריך|יום|שעה|מועד))? (?:מדויק|מדויקת|ברור|ברורה|סופי|סופית|קבוע|קבועה|ודאי)(?![א-ת])|מתי (?:בדיוק |כבר |סוף סוף )?(?:מישהו |הטכנאי |השליח |הוא |היא |זה |הם )?(?:יבוא|יבואו|יגיע|יגיעו|תבואו|תגיעו|תגיע|מגיע|מגיעים|יקרה|יטופל|יסתדר|יתוקן)")
# "אתם יודעים מי אני", אחרי שאמר את השם: לא שאלה
_KNOWS_ME = rx(r"(?:אתם|את|אתה|הרי) (?:כבר |בטח )?(?:יודעים|יודעת|יודע|מכירים|מכירה|מכיר) (?:מי אני|אותי|את הפרטים)|יש לכם (?:כבר )?(?:את )?(?:כל )?(?:הפרטים|המספר|הכול)(?: שלי)?")
_WHEN_CALL = rx(r"(?:מתי|באיזו שעה|איזה יום) (?:את|אתה|אתם|אפשר|נוח לך|נוח לכם|תוכל[ויי]?|אוכל)(?: תוכל[ויי]?| יכול(?:ה|ים|ות)?| פנוי(?:ה|ים|ות)?)? ?(?:להתקשר|לחזור אליי?|שנדבר|לדבר|לתפוס אותך)(?! עם)(?: אליי?| איתי| שוב| הפעם| בפעם הבאה)*")
BUSY = rx(r"לא (?:ממש |כל כך |בדיוק )*(?:עכשיו|כרגע)(?! (?:לא|רוצה|צריכ|מתאים לי ה))|(?<!לא )(?:אני |קצת |ממש |מאוד |די |נורא |כל כך )+(?:עמוסה?|לחוצה?|עסוקה?)(?![א-ת])")
_NO_IDEA = rx(r"^(?:אה+|אממ*|האמת)?[, ]*(?:ש?אני )?(?:לא יודעת?|אין לי מושג|לא בטוחה?|קשה לי להגיד|תלוי)[א-ת ]{0,12}[\s.!]*$")
_WILL_SEE = rx(r"(?:צריכה?|חייבת?|רוצה|אני) (?:[א-ת]+ )?(?:לבדוק|אבדוק|לראות|אראה|להסתכל|בודקת?)(?: [א-ת]+){0,3} (?:מתי|ביומן|פנויה?|זמן|הלו\"ז|לו\"ז)")
_WANTS_ELSE = rx(r"(?:רוצה|רציתי|צריכה?|מעניין אותי|תגיד[יו]?|תסביר[יו]?|קודם)(?![א-ת])|(?<![א-ת])(?:מה|כמה|איך|למה|איפה)(?![א-ת])")
_SEND_ONE = rx(r"(?:תשלח[יו]?|תביאו|שיבואו?|שיגיעו?|צריכה?|רוצה) (?:לי |כבר |כאן |פה |פשוט )*(?:מישהו|טכנאי)")
_PROMISED_WHEN = re.compile(r"(?<![א-ת])(?:היום|מחר|תוך (?:שעה|שעתיים|יום|יומיים|[א-ת\d]+ (?:שעות|ימים|ימי עסקים|דקות)))(?![א-ת])")
THANKS_ONLY = rx(r"^(?:(?:אוקיי|אוקי|טוב|בסדר(?: גמור)?|סבבה|יופי|מעולה|מצוין|נהדר|אחלה|וואו|אה|הבנתי(?: אותך)?|קיבלתי|ברור)[,. ]*)*תודה(?: רבה| לך| לכם| מותק| נשמה)*(?: על (?:ה?(?:מידע|עזרה|הסבר|הסברים|פרטים|זמן|סבלנות|תשובה|תשובות)|הכול|הכל))?[\s.!]*$")
_BEFORE = rx(r"(?<![א-ת])לפני ה?(?:מעבר|כניסה|אירוע|נסיעה|טיסה|חתונה|חג|חגים|מסיבה|יום הולדת|יום ההולדת|לידה|חופש)(?: שלי| שלנו)?(?![א-ת])")
_BY = rx(r"(?<![א-ת])עד (?:ל)?(?:יום |סוף |ה?שבוע|ה?חודש|מחר|מחרתיים|ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת|ה)|(?:יהיה|יגיע|תספיקו|להספיק|מוכן|מוכנה)(?![א-ת])")
# "דודי חזן. ותדאגו שזה באמת יקרה!": אחרי השם באה בקשה, והיא לא חלק מהשם
AND_SO = rx(r"^[\s,.!]*ו?(?:תדאג|תדאגי|תדאגו|תגיד|תגידי|תגידו|תבטיח|תבטיחי|תבטיחו|תוודא|תוודאי|תוודאו|תעשו|תמהרו|תזדרזו|תשתדלו|תנסו|שיבוא|שיבואו|שיתקשר|שיתקשרו|שזה|שמישהו|בבקשה|אני (?:מחכה|מצפה|סומכת?|מקווה)|מקווה|רק ש)(?![א-ת])")
_ANYONE = rx(r"(?:יש|אין|יהיה|נמצא|עונה)(?: [א-ת]+){0,2} (?:מישהו|אף אחד|נציג(?:ה|ים)?|בן אדם)(?![א-ת])|(?:מישהו|אף אחד|נציג(?:ה)?|בן אדם) (?:היום|עכשיו|כרגע|זמין|פנוי|עובד)|"
             r"מתי (?:כן )?(?:יש|יהיה|הם|אתם) (?:[א-ת]+ ){0,2}?(?:נציג[א-ת]*|זמינים|עובדים|חוזרים|פותחים|פתוחים|מישהו)(?![א-ת])")
_WASTED = rx(r"(?:לקחתי|הפסדתי|ביזבזתי|בזבזתי|חיכיתי|ישבתי|נשארתי|ביטלתי) (?:[א-ת]+ ){0,3}(?:יום|בוקר|שעות|שעה|שעתיים|עבודה|מהעבודה|צהריים|ערב|תור|פגישה|בבית)(?![א-ת])")
_ADDS = rx(r"^(?:זה|היא|הוא|על|של|עם|בגלל|כי) ")
_SOONER = rx(r"קרוב|מוקדם|לפני|השבוע|בימים")
_DIARY = rx(r"(?<![א-ת])(?:אבדוק|לבדוק|נבדוק|אסתכל|להסתכל|אראה|לראות)(?: [א-ת]+){0,2}? (?:ביומן|ב?לו\"ז|את ה?יומן|את ה?לו\"ז|את ה?(?:שעות|זמנים|ימים|תאריכים)|מה יש לי|אם אני (?:פנויה?|יכולה?)|אם זה מסתדר(?: לי)?|(?:את ה)?משמרות|(?:את )?סידור ה?עבודה|עם העבודה)(?![א-ת])")
_NOT_THEN = rx(r"(?:זה |השעה |היום הזה |המועד )?(?:לא|פחות) (?:מסתדר|נוח|יכולה?|אוכל|פנויה?)(?![א-ת])|לא (?:טוב|מתאים) לי (?:ה?שעה|ה?יום|הזמן|אז)|התבלבלתי|(?:יש לי|נזכרתי ש) (?:משהו|פגישה|עבודה|תור|אירוע)")
_TOO_WHEN = rx(r"(?:מוקדם|מאוחר) (?:לי )?(?:מדי|יותר)")
_CHANGE = rx(r"(?<![א-ת])(?:יש|אפשר|אולי|פנוי|מה עם)(?![א-ת])|במקום|להזיז|לשנות|לדחות|להקדים|בעצם|עדיף|לא יכולה?|לא (?:מסתדר|מתאים|נוח)|אחר(?:ת)?(?![א-ת])")
ENDS = rx(r"(?<![א-ת])(?:נגמרת?|מסתיימת?|פגה?|מתחדשת?|מתחתנים|נכנסים|יוצאים|עוברים|טסים|התחילה?|קרה)(?![א-ת])")      # "נגמר לי בסוף החודש" הוא לא מועד לפגישה
_SOONEST = rx(r"(?:הכי|כמה שיותר) (?:מוקדם|מהר|קרוב)(?: ש(?:יש|אפשר|תוכלו|יש לכם))?|בהקדם(?: האפשרי)?|דחוף|מתי ש(?:רק )?(?:אפשר|תוכלו|יש(?: לכם)?(?: מקום| פנוי)?)(?![א-ת])")
_ANY_TIME = rx(r"(?:לא משנה|לא אכפת)(?: לי| לנו)?(?: מתי)?|(?:אני |אנחנו )?(?:ממש |די |מאוד )?גמיש(?:ה|ים)?|מתי ש(?:נוח|בא|מתאים) לכם|כל (?:יום|שעה|זמן) (?:טוב|נוח|מתאים)|בכל שעה")
_WHEN_CAN_I = rx(r"מתי|מה (?:יש|פנוי|נשאר|האפשרויות)|(?:אילו|איזה|איזו) (?:שעות|ימים|יום|שעה|זמנים)|באיזה (?:יום|שעה)|באיזו שעה")
_IS_THERE = rx(r"יש (?:(?:לכם|אצלכם|לך|עוד|אולי|במקרה|בכלל) )*(?:מקום|מקומות|משהו|שולחן|שולחנות|תור|תורים|פנוי)|פנוי")
_SET_IT = rx(r"(?<![א-ת])(?:ת?קבעי?|ת?קבעו|תרשמ[יו]?|תרשום|תשימ[יו]?|תשים|תעביר[יו]?|נקבע|לקבוע)(?![א-ת])")      # "תקבע לי לשבוע הבא", אחרי שכבר נרשם מועד
_THIS_EVENING = rx(r"(?<![א-ת])ה(?:ערב|לילה)(?![א-ת])")
# "יש משהו מוקדם יותר?", "מה הכי מוקדם שיש?", אחרי שהצענו שעות
ANY_SOONER = rx(r"(?:יותר|הכי) (?:מוקדם|מהר|קרוב)|(?:מוקדם|קרוב) יותר|לפני כן|קודם(?: לכן)?\s*[?.!]*$")
ANY_LATER = rx(r"(?:יותר|הכי) מאוחר|מאוחר יותר|אחר כך\s*[?.!]*$")
_FIRST = rx(r"(?<![א-ת])ה(?:אפשרות ה|שעה ה|מועד ה)?(?:ראשונה?|מוקדמת?|קרובה?)(?![א-ת])|(?:כמה ש)?(?:יותר|הכי) מוקדם")
_SECOND = rx(r"(?<![א-ת])ה(?:אפשרות ה|שעה ה|מועד ה)?(?:שני(?:יה|ה|יי?ה)?|אחרונה?|מאוחרת?)(?![א-ת])|(?:כמה ש)?(?:יותר|הכי) מאוחר")
_NO_SLOT = rx(r"לא (?:מתאימה?|נוחה?|יכולה?|טובה?|מסתדרת?)|אף אחד|אף אחת")
# "לא מתאים לי" על שעות שהצענו הוא על השעות, ולא על השירות
_THESE_NO = rx(r"^(?:לא[\s,]+)*(?:זה |הם |שתיהן |שניהם |אף אחד מהם |אף אחת מהן )*לא (?:מתאימ(?:ים|ות)|מתאימה?|מסתדרת?|מסתדרים|נוחה?|נוחים|טובה?|טובים)(?: לי| לנו)?[\s.,!]*$")
OTHER_TIMES = rx(r"(?:מתי|מה|אילו שעות|איזה שעות) עוד (?:יש|אפשר|פנוי)|(?:יש|אין)(?: (?:לכם|לך))? (?:עוד )?(?:שעה|יום|מועד|שעות|זמנים|ימים|תאריכים|תורים|מועדים) (?:אחרת?|אחרות|אחרים|נוספ(?:ים|ות)|פנוי(?:ים|ות))|יש (?:לכם |לך )?עוד (?:שעות|זמנים|ימים|תאריכים|תורים|מועדים|אפשרויות)|(?:יש|אין)(?: (?:לכם|לך))? (?:משהו|זמן) אחר(?![א-ת])")
# מי שענה לטלפון הוא לא מי שחיפשנו, או שזה כן הוא
_NOT_ME = rx(r"^לא(?! מפריע| נורא)(?![א-ת])|(?<![א-ת])(?:הוא|היא) (?:כרגע |עכשיו )?(?:לא|ב|ישנ|עסוק|נמצא|תחזור|יחזור|יצא)|(?:זה|זאת|זו|אני) (?:ה?אמא|ה?אבא|אשתו|בעלה|אחותו|אחותה|אחיו|אחיה|הבן|הבת|הסבתא|הסבא|החבר|החברה)(?![א-ת])|"
              r"לא (?:נמצאת?|פה|כאן|בבית|זמינה?)|(?:מחפשת?|מחפשים|צריכים|רוצים) (?:אותו|אותה)")
_ME = rx(r"^(?:כן|מדברת?|בדיבור|בעצמו|בעצמה|אני(?! ל)|זה אני|זאת אני|זו אני|נכון)(?![א-ת])|(?:^|[ ,])(?:מדברת?|בדיבור)[\s.!]*$")
_WHO = rx(r"מי (?:זה|זאת|זו|מדברת?|אתה|את|אתם|רוצה|שואלת?|מבקשת?)(?![א-ת])|מאיפה|מטעם מי|במה מדובר|על מה מדובר|מה (?:הנושא|העניין)|באיזה (?:נושא|עניין)|מה (?:אתם )?רוצים")
_REMOVE = rx(r"להסיר|תסירי?ו?|להוריד|תורידי?ו?|תמחקי?ו?|למחוק")
_FORGET_IT = rx(r"(?<![א-ת])(?:עזוב|עזבי|תעזוב|תעזבי|תשכחי?(?: מזה)?|לא משנה|לא צריך(?: כבר)?|ירד לי|התחרטתי)(?![א-ת])")
_WILL_SEND = rx(r"(?<![א-ת])(?:אשלח|נשלח|אכתוב|אעביר|אסמס|אסמסס)(?: לכם| לך)?(?![א-ת])")      # "אני אשלח לכם את מספר הטלפון". הוא על הקו עכשיו
_TALK_OVER = rx(r"(?:אדבר|נדבר|אתייעץ|נתייעץ|להתייעץ|לדבר|אשאל|נשאל)(?![א-ת])")
WILL_RETURN = rx(r"(?:אחזור|נחזור|אתקשר|נתקשר) (?:אליכם|אלייך|אליך|לכם)(?![א-ת])|"
                 r"(?:^|[.,!]|לא צריך|לא צריכה|תודה|אז) ?(?:אני |אנחנו )?(?:כבר )?(?:אתקשר|נתקשר)(?: אני| בעצמי| לבד| כבר| אם (?:צריך|ארצה|נרצה|אחליט|נחליט)| כש(?:אחליט|נחליט|אדע|נדע|ארצה))?[\s.!]*$")
_THIS_PHONE = rx(r"(?:ה?מספר|ה?טלפון|ה?נייד|זה|למספר|לטלפון) (?:ה?זה (?:ש)?)?(?:ש(?:אני |אתה |את )?(?:מדברת?|מתקשרת?|התקשרתי|מחוברת?)(?: אליכם| אליך| איתך| עכשיו)* ?(?:ממנו|ממנה|איתו|עכשיו)?|שממנו (?:אני )?(?:מדברת?|מתקשרת?|התקשרתי))|"
                  r"(?:ה?מספר|ה?טלפון|ה?נייד) ה(?:זה|נוכחי)(?![א-ת])|^(?:זה|אותו|מאותו|לאותו|על אותו)(?: ה)? ?(?:מספר|טלפון)[\s.!]*$|זה שמופיע (?:אצלך|אצלכם|לך|על הצג)|(?:יש|מופיע|רואים?) (?:לך|לכם|אצלך|אצלכם) (?:על הצג|את המספר|כבר את המספר)")
_GIVING = rx(r"(?<![א-ת])(?:לתת|להשאיר|למסור|אשאיר|אתן|אמסור|נשאיר) (?:לך |לכם )?(?:את )?ה?(?:מספר|טלפון|נייד|פרטים)")
_CONTINUE = rx(r"להמשיך|תמשיכי?ו?")
# "יש לי נורה אדומה", "הכלב שלי לא אוכל מאתמול". לא "יש לי שאלה", ולא "יש לי רכב משנת 2015"
_WRITE_DOWN = rx(r"^(?:(?:אז|כן|אוקיי|טוב)[, ]+)*(?:אפשר |את יכולה |אתה יכול |תוכל[יו]? )?(?:לרשום|תרשמ[יו]|תרשום|רשמי|רשום|לכתוב)(?: את)?(?![א-ת])")
_SOMETHING_ELSE = rx(r"^(?:לא[, ]+)?(?:(?:זה|צריכה?|אני צריכה?|רוצה|אני רוצה) )?(?:ל?משהו|דבר) (?:אחר|שונה)[\s.!]*$")

_NOT_BOOKED = rx(r"לא (?:קבעתי|קבענו|הזמנתי|השארתי|נקבע לי)(?![א-ת])|אין לי (?:עוד |עדיין |בכלל |שום |אצלכם )*(?:תור|מועד|שיעור|פגישה|הזמנה|שולחן)(?![א-ת])|"
                 r"(?:רק|סתם) (?:רציתי |רוצה |באתי )?(?:לשאול|לברר|להתעניין)(?![א-ת])")


_NEEDS_ONE = rx(r"^(?:(?:היי|הי|שלום|אהלן|אז|טוב)[,\s]+)*(?:אני |אנחנו )?(?:צריכה?|צריכים|רוצה|רוצים) (?:לעשות )?(?!תור|ל[א-ת]{3}|משהו|עזרה|לדעת|מישהו|פגישה|שירות|טיפול|בדיקה)([א-ת]{3,})[\s.!]*$")

def _calm(line: str) -> str:
    """בלי "יופי," בהתחלה, כשכבר נאמר משהו לפני זה."""
    return re.sub(r"^(?:מעולה|יופי|מצוין|סגור|בכיף|בשמחה)[,.] ", "", line)


class Details:
    # ---- שאלות

    def _question(self, what: str) -> str:
        """השאלה שמבקשת פרט, לפי ההקשר: בביטול מנוי שואלים על שם החשבון, ולא "על איזה שם לרשום"."""
        key = f"ask_{what}"
        if what in ("name", "phone") and (self.s.tries.get("old_order") or any(signals.ORDERED.search(x) for x in self.said)):
            key += "_order"                                  # "על איזה שם ההזמנה?", ולא "על שם מי החשבון?"
        elif what in ("name", "phone") and self.s.did("cancel"):
            key += "_cancel"
        elif what == "name" and (self.s.other or "gift" in self.s.themes):
            key += "_other"
        return self.line(key)

    def _met(self) -> str:
        """קיבלנו שם. "נעים מאוד" אומרים למי שמדבר, ולא לאמא שלו."""
        s = self.s
        return self.line("got_name_cancel" if s.did("cancel") else "got_name_other" if s.other else "got_name", name=self._first_name())

    def _ask(self, what: str, lead: str = "") -> Plan:
        s = self.s
        s.waiting = what
        s.tries[what] = s.tries.get(what, 0) + 1
        return Plan(scripted=f"{lead} {self._question(what)}".strip())

    def _first_name(self) -> str:
        return self.s.name.split()[0] if self.s.name else ""

    def _confirm_phone(self, lead: str = "") -> Plan:
        self.s.waiting = "phone_ok"
        d = self.s.phone or ""
        groups = (d[:3], d[3:6], d[6:]) if len(d) == 10 else (d[:2], d[2:5], d[5:])
        return Plan(scripted=f"{lead} {self.line('confirm_phone', digits=', '.join(spell_digits(g) for g in groups))}".strip())

    # ---- תשובות

    def _collect(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח עונה על פרט שביקשנו. None אם הוא עבר לנושא אחר, ואז עונים לו קודם."""
        s = self.s
        if s.visit and s.waiting in ("phone", "visit_name") and _NOT_BOOKED.search(text) and not find_phone(text):      # "לא קבעתי עדיין, רק רציתי לשאול"
            s.visit, s.visit_said, s.waiting, s.client = "", "", None, False
            rest = {x for x in sig if x not in ("no", "existing", "cancel", "bye") and not x.startswith("visit_")}
            if not rest & {"question", "price_question", "buy", "what_offer", "when"}:
                return Plan(scripted=f"{self.line('my_mistake')} {self.line('how_help')}")
            return self._decide_move(text, rest)
        if s.waiting in ("name", "phone") and _LATER.search(text) and find_when(text, self.now()) and not s.booked:
            s.waiting = "callback"
        if s.booked and s.waiting in ("name", "phone", "phone_ok") and (when := find_when(text, self.now(), bare=True)) \
                and (_CHANGE.search(text) or _SET_IT.search(text) or s.waiting == "name" and not s.name and len(text.split()) <= 3):
            return self._rebook(when)
        if s.booked and s.waiting in ("name", "phone", "phone_ok") and not self._given and _NOT_THEN.search(text):      # "אה לא, זה לא מסתדר לי": המועד, ולא השם
            return self._rebook(None)
        if s.booked and s.waiting in ("name", "phone", "phone_ok") and not self._given and (m := _TOO_WHEN.search(text)):      # "מוקדם מדי לי", אחרי ששמרנו לו תשע בבוקר
            return self._other_hour(later="מוקדם מדי" in m[0] or "מאוחר יותר" in m[0])
        if "cancel" in sig and not s.leaving and "retention" in self.b.modes and s.waiting in ("name", "phone", "phone_ok") and not (s.did("ticket") or s.booked or s.visit or self._drafting()):      # "אני רוצה לבטל", כשביקשנו שם. עכשיו מדברים על זה
            s.waiting, s.outcome, s.mode, s.client = None, None, "retention", True
            s.stage = "open"
            return None
        if s.mode == "support" and s.did("ticket") and s.waiting in ("name", "phone") and not self._given and signals.wants_it(text) and not s.tries.get("urgent"):
            s.tries["urgent"] = 1                               # "אני לא צריך הבטחות, אני צריך אינטרנט עובד!"
            self.store.add_to_ticket(self.call_id, "support", f'דחוף ללקוח: "{text}"')
            return self._ask(s.waiting, self.line("urgent_noted"))
        if s.did("ticket") and _ANYONE.search(text) and "question" in sig and (back := self._nobody_now()):      # "אז אין אף אחד היום?"
            return self._ask(s.waiting, back) if s.waiting in ("name", "phone") else Plan(scripted=back, open=True)
        if s.leaving and not s.did("cancel") and s.waiting in ("name", "phone", "phone_ok") and self._out(text, sig):      # "לא, פשוט תבטל", באמצע מסירת הפרטים
            s.waiting = None
            return self._cancel()
        if sig & {"bye", "leaving"} and "question" not in sig and not sig & {"cancel", "problem"}:
            return self._leave(sig)
        if s.waiting in ("name", "phone") and not self._given and not s.did("ticket") and (noted := self._time_by_phone(text, sig)):
            return self._ask(s.waiting, noted)
        return getattr(self, f"_collect_{s.waiting}")(text, sig)

    def _time_by_phone(self, text: str, sig: set[str]) -> str:
        """"מחר בעשר", אצל עסק שסוגר את המועד בטלפון: רושמים מה נוח ללקוח, ואומרים מי יאשר. ריק כשלא דיברו על מועד."""
        when = find_when(text, self.now()) if self.b.goal == "lead" and self.s.mode in ("", "sales") and not self.s.client else None
        if not when or not (when.day or when.days or when.week_offset or when.hour is not None or when.part) or sig & {"no", "existing", "billing"} \
                or any(k.startswith("obj:") for k in sig) or not ("when" in sig or len(text.split()) <= 6):
            return ""
        said = f"{self._how_soon(text, when)} {self.line('when_by_phone') if self.s.tries.get('by_phone', self.s.turn) == self.s.turn and not ENDS.search(text) else ''}".strip()
        self.s.tries.setdefault("by_phone", self.s.turn)
        return said

    def _ask_when(self) -> Plan | None:
        """קובעים אצלם, ועוד לא כתבו מתי הם פתוחים. לפני השם שואלים מתי נוח (ובמסעדה גם כמה יהיו), כדי שלצוות יהיה מה לאשר."""
        s = self.s
        if self.b.goal != "lead" or not self.b.calendar.get("what") or s.tries.get("wish", 0) >= 2:
            return None
        for told in self.said:
            if (n := how_many(told)) > 1:
                s.people = n
            if not self._knows_when() and (when := find_when(told, self.now())):
                self._how_soon(told, when)
            elif not self._knows_when():
                self._any_time(told)
        many, timed = bool(self.b.calendar.get("people")) and s.people == 1, self._knows_when()
        if timed and not many:
            return None
        again = s.tries.get("wish", 0)
        s.tries["wish"], s.waiting = again + 1, "when"
        if again:
            return Plan(scripted=self.line("and_people" if timed else "wish_time"))
        return Plan(scripted=self.line("ask_people_first" if timed else "wish_both" if many else "wish_when"))

    def _knows_when(self) -> str:
        return next((a for q, a in self.s.learned if q == "מתי נוח"), "")

    def _any_time(self, text: str) -> str:
        """"הכי מוקדם שיש", "לא משנה לי מתי": גם זו תשובה."""
        for key, pattern in (("wish_soon", _SOONEST), ("wish_any", _ANY_TIME)):
            if m := pattern.search(text):
                self.s.learned.append(("מתי נוח", m[0]))
                return self.line(key)
        return ""

    def _wished(self, text: str) -> str:
        """"שולחן לארבעה, מחר בשמונה בערב, רשמתי.", ואיך זה נסגר."""
        what = self._what() if self.s.people > 1 and self._one_for_all() else ""
        told = ", ".join(x for x in (what, self._knows_when()) if x)
        return f"{self.line('noted_echo', it=told)} {self.line('free_unknown' if _IS_THERE.search(text) else 'when_by_phone')}" if told else ""

    def _collect_when(self, text: str, sig: set[str]) -> Plan | None:
        """"מתי נוח לך?" "מחר אחרי הצהריים"."""
        s, now = self.s, self.now()
        s.waiting = None
        if self._given:                                      # מסר שם או טלפון. גם זה צעד קדימה
            return self._go_ahead(text, sig | {"buy"})
        if any(k.startswith("obj:") for k in sig) or sig & {"cancel", "no", "firm_no"}:
            return None
        found, when, n = fact(text), find_when(text, now, bare=True), how_many(text)
        timed = bool(when) and not (found and found.sure and found.echo and not n)      # "מאזדה 3" היא לא שלוש
        if not n and self.b.calendar.get("people") and s.people == 1 and not (timed and when.hour is not None):
            n = next((int(x) for x in number_words(text) if 1 <= x <= 300), 0)
        if not (timed or n) and (soon := self._any_time(text)):
            return self._go_ahead(text, sig | {"buy"}, f"{soon} {self.line('when_by_phone')}")
        if not (timed or n):
            if "question" in sig and self._asks(text, sig) and not find_when(text, now) and "vacancy" not in sig and (answer := self._known_answer(text, sig)):
                again = self._ask_when()
                return Plan(scripted=f"{answer} {again.scripted if again else ''}".strip())
            told = None if "question" in sig else self._fact(text, sig - {"another"})
            if told is None and "question" not in sig and not sig & {"yes", "unsure", "buy"} and len(text.split()) > 1:
                told = self.line("noted_fact")
                s.learned.append(("עוד פרט", text.strip(" .,!")))
            if told is not None and (again := self._ask_when()):      # "כואב לי הצוואר", כשחיכינו לשעה
                again.scripted = f"{told} {again.scripted}".strip()
                return again
            if told is not None:
                return self._go_ahead(text, sig | {"buy"}, f"{told} {_calm(self.line('close_lead'))}")
            if "question" in sig and not _WHEN_CAN_I.search(text):      # שאל משהו אחר, ואין עליו תשובה. לא מתעלמים
                return self._answer_then(text, sig)
            return self._go_ahead(text, sig | {"buy"}, self.line("when_by_phone") if "question" in sig else "")
        s.people = n if n > 1 else s.people
        noted = [self._how_soon(text, when, asked=True)] if timed else []
        if n > 1:
            noted.insert(0, self.line("noted_echo", it=for_people(n)))
        if again := self._ask_when():
            again.scripted = f"{noted[-1]} {again.scripted}"
            return again
        return self._go_ahead(text, sig | {"buy"}, self._wished("") if s.people > 1 and self._one_for_all() else f"{noted[-1]} {self.line('when_by_phone')}")

    def _collect_for_whom(self, text: str, sig: set[str]) -> Plan | None:
        """"למי המתנה?" "לאמא שלי"."""
        s = self.s
        s.waiting = None
        if self._given or any(k.startswith("obj:") for k in sig) or sig & {"cancel", "no"} or self._asks(text, sig):
            return self._go_ahead(text, sig | {"buy"}) if self._given else None
        s.learned.append(("למי המתנה", text.strip(" .,!")))
        m = _FOR_KIN.search(text.strip())
        return self._go_ahead(text, sig | {"buy"}, f"{self.line('noted_echo', it=m[0]) if m else self.line('noted_fact')} {_calm(self.line('close_gift'))}")

    def _nobody_now(self) -> str:
        """מתי יש עם מי לדבר בצוות. ריק כשהעסק לא כתב שעות."""
        hours = self.b.handoff.get("hours")
        back = next_open(hours, self.now()) if hours else ""
        return self.line("nobody_now" if not self._handoff_open() else "nobody_free", back=back) if back else ""

    def _leave(self, sig: set[str]) -> Plan:
        """הלקוח נפרד באמצע מסירת הפרטים. מה שכבר נמסר נחשב, ולא מעכבים אותו."""
        s = self.s
        if s.waiting != "phone_ok":
            return self._goodbye(sig)
        s.phone_confirmed, s.waiting, s.stage = True, None, "wrap"
        return Plan(scripted=f"{self._done()} {self._farewell()}", end=True)

    def _collect_who(self, text: str, sig: set[str]) -> Plan:
        """שיחה יוצאת: הגענו לאדם הנכון? מי שענה במקומו לא שומע למה התקשרנו."""
        s, when = self.s, find_when(text, self.now())
        another, m = bool(_NOT_ME.search(re.sub(r"^לא(?![א-ת])", "", text.strip()))), _CALL_ME.search(text)
        if not another and (BUSY.search(text) or sig & {"obj:time", "obj:later"} or m and (m["me"] or when)):      # "כן, אבל אני בנהיגה", "תחזרי אליי בחמש"
            s.mode, s.stage, s.waiting, s.callback_ok = "sales", "discover", "callback", True
            if not when:
                return Plan(scripted=self.line("busy_who"))
            plan = self._collect_callback(text, {"yes"})
            plan.scripted = f"{self.line('sorry_busy')} {self.line('introduce')} {plan.scripted}"
            return plan
        if not another and sig & {"obj:not_interested", "obj:no_need"}:      # עוד לא יודע מי זה. אומרים, ושואלים פעם אחת
            s.mode, s.stage, s.waiting = "sales", "discover", None
            s.tries |= {"who": 1, "go": 1, "maybe": s.turn, "pitch": 1}
            return Plan(scripted=f"{self.line('who_calls')} {self.line('introduce')} {self._why() or self.fill(self.b.pitch or self.b.about)} {self.line('outbound_worth')}")
        if another or _NOT_ME.search(text):
            s.gender, s.waiting, s.tries["stranger"] = None, "callback", 1
            return self._collect_callback(text, {"yes"}) if when else Plan(scripted=self.line("not_here"))
        sure = bool(_ME.search(text))
        if not sure and not s.tries.get("who") and (_WHO.search(text) or not is_hello(text)):
            s.tries["who"] = 1
            return Plan(scripted=self.line("greeting_check_who", name=self.callee.split()[0]))
        s.waiting = None
        if s.tries.get("who"):                          # כבר הצגנו את עצמנו, נשאר לומר למה התקשרנו
            return Plan(scripted=" ".join(f"{self.line('ack') if sure else ''} {self._why()}{self._notice()} {self.line('good_time')}".split()))
        return Plan(scripted=self.line("greeting_outbound", notice=self._notice(), reason=self._why()))

    def _collect_name(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        asks = self._asks(text, sig) and not (s.name and (_KNOWS_ME.search(text) or "name" in self._given and _WRITE_DOWN.match(text)))
        if s.name:
            return self._answer_then(text, sig) if asks else self._after_details()
        if "what_now" in sig:
            return Plan(scripted=f"{self.line('ticket_next' if s.did('ticket') else 'steps_left')} {self._question('name')}")
        if asks:
            return self._answer_then(text, sig)
        if any(k.startswith("obj:") for k in sig) and "obj:no_need" not in sig and not (s.did("ticket") and "obj:later" in sig):
            s.waiting = None
            return None
        if _FORGET_IT.search(text) and s.mode == "sales":       # "לא, עזוב": התחרט. לא מבקשים שוב, אלא מקשיבים
            s.waiting, s.outcome = None, None if s.outcome == "lead" else s.outcome
            return self._objection("gone", text, sig)
        if "no" in sig and "phone" not in self._given and len(text.split()) <= 6 and not s.did("cancel"):      # לא רוצה לתת שם. גם בלי זה אפשר לעזור
            plan = self._after_details(skip_name=True)
            plan.scripted = f"{self.line('no_name')} {plan.scripted}"
            return plan
        if s.did("ticket") and not self._given and _SEND_ONE.search(text) and s.tries.get("name", 0) < 3:      # "תשלחו מישהו", כשהקריאה כבר פתוחה
            return self._ask("name", self.line("already_open"))
        if (told := self._also_told(text, sig)) is not None:
            return self._ask("name", told)
        when = s.did("ticket") and not self._given and ("obj:later" in sig or find_when(text, self.now()))
        adds = _ADDS.search(text) or any(stem(w) in self.vocabulary for w in re.findall(r"[א-ת]{3,}", text))      # "על המנוי של נובמבר"
        still = s.did("ticket") and (when or adds or len(text.split()) >= 5) and not sig & {"yes", "no"}      # עוד מספר מה קרה
        if still and not self._given:
            self._add(text)
        if still and not self._given and _WASTED.search(text) and self._heavy() and not s.tries.get("wasted"):      # "לקחתי יום חופש בגלל זה"
            s.tries["wasted"] = 1
            return self._ask("name", self.line("wasted_time"))
        if (when or adds) and still and "mood:angry" not in sig and (not s.tries.get("upset") or s.tries.get("calm", 0) > 1) and len(text.split()) >= 2 and s.tries.get("name", 0) < 3:      # "בחודש הבא", כשביקשנו שם
            return self._ask("name", self.line("noted_too"))
        if ("mood:angry" in sig or still) and not self._given and s.tries.get("calm", 0) < 2:      # "זה לא בסדר": קודם מסכימים איתו
            s.tries["calm"] = 2
            return self._ask("name", self.line("agree_angry"))
        if "phone" in self._given:                          # ביקשנו שם, וקיבלנו מספר. גם זה פרט
            return self._ask("name", self.line("got_phone"))
        if self._adds_detail(text, sig):
            return self._ask("name", self.line("got_details"))
        if THANKS_ONLY.match(text) and s.tries.get("name", 0) < 3:      # "תודה". לא "לא תפסתי את השם"
            return self._ask("name", self.line("welcome"))
        if sig & {"yes", "buy", "mood:happy"} and s.tries.get("name", 0) < 3:
            return self._ask("name", self.line("ack"))
        if s.tries.get("name", 0) >= 2:
            return self._after_details(skip_name=True)
        s.tries["name"] += 1
        return Plan(scripted=self._question("name") if s.did("cancel") else self.line("ask_name_again"), sense=self._unclear(sig))

    def _adds_detail(self, text: str, sig: set[str]) -> bool:
        """ביקשנו שם או טלפון, והוא אמר "ברמת גן" או "אנחנו זוג": עוד משהו שכדאי לרשום, ולא שם שלא שמענו טוב."""
        s, words = self.s, re.findall(r"[א-ת'\"]{2,}", text)
        if s.did("ticket") or self._drafting() or s.tries.get("detail", 0) >= 2 or sig - {"yes", "sounds_ok", "when"} or not (2 <= len(words) <= 9 or SAID["size"].search(text)) or partial_digits(text) > 2 \
                or not (PLACE.search(text) or tokens(text) and sum(ordinary(w) for w in words) * 2 >= len(words)):
            return False
        s.tries["detail"] = s.tries.get("detail", 0) + 1
        s.tries[s.waiting] = max(0, s.tries.get(s.waiting, 1) - 1)      # הוא לא סירב, ולכן זה לא נספר כעוד ניסיון
        s.learned.append(("עוד פרט", text.strip(" .,!")))
        return True

    def _collect_info(self, text: str, sig: set[str]) -> Plan | None:
        """מה חשוב לו לקבל בהודעה. נרשם בפנייה, ועכשיו צריך רק לדעת לאן לשלוח."""
        s = self.s
        s.waiting = None
        if _WILL_SEND.search(text) and not re.search(r"\d", text):      # "אני אשלח לך את המספר אחר כך"
            s.waiting = "phone"
            return self._collect_phone(text, sig)
        if "?" in text or sig & {"cancel", "problem", "buy", "what_offer"} or any(k.startswith("obj:") for k in sig):
            return None
        self.store.add_to_ticket(self.call_id, "send_info", f"חשוב לו לקבל: {text.strip()}")
        if s.phone:
            return self._after_details()
        return self._ask("phone", self._met() if "name" in self._given else self.line("send_ok"))

    def _collect_phone(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if s.phone and s.visit:
            return self._visit_go(text)
        if s.phone:
            return self._after_details() if self._drafting() else self._confirm_phone()
        if _THIS_PHONE.search(text) and "no" not in sig:        # "זה המספר שאני מדברת ממנו"
            if self.caller:
                s.phone, s.phone_confirmed = self.caller, True
                return self._visit_go(text) if s.visit else self._after_details()
            return Plan(scripted=self.line("phone_hidden"))
        if "name" in self._given and not re.search(r"\d", text) and s.tries.get("phone", 0) < 3:      # ביקשנו מספר, וקיבלנו שם. גם זה פרט
            return self._ask("phone", self._met())
        # "אפשר להשאיר לכם מספר?"
        if _GIVING.search(text) and "no" not in sig and not re.search(r"\d", text) and s.tries.get("phone", 0) < 3:
            s.tries["phone"] = s.tries.get("phone", 0) + 1
            return Plan(scripted=self.line("phone_go"))
        if _WILL_SEND.search(text) and not re.search(r"\d", text) and not s.tries.get("will_send"):
            s.tries["will_send"] = 1
            return Plan(scripted=self.line("phone_here"))
        if _WILL_SEND.search(text) and not re.search(r"\d", text):      # לא רוצה למסור עכשיו. לא מבקשים בפעם השלישית
            s.waiting, s.stage, s.tries["more"], s.owed = None, "wrap", 1, ""
            if s.outcome == "info_sent":                     # אין לאן לשלוח, אז שום דבר לא נשלח
                s.outcome = "undecided"
            return Plan(scripted=self.line("phone_later"), open=True)
        if WILL_RETURN.search(text) and not s.booked and not s.did("ticket") and not s.did("send_info") and "question" not in sig:      # "אדבר איתו ואחזור אליכם": הם יתקשרו, ולא אנחנו
            s.waiting, s.callback = None, None
            return Plan(scripted=self._see_you_then(text), end=True)
        if self._asks(text, sig):
            return self._answer_then(text, sig)
        if not s.visit and (told := self._also_told(text, sig)) is not None:
            return self._ask("phone", told)
        if s.visit and (signals.yes_no(text) is False or re.search(r"(?<![א-ת])אין(?![א-ת])", text) or s.tries.get("phone", 0) >= 3):
            return self._visit_lost(sure=True)                  # "אין לי מספר אחר"
        if "no" in sig or s.tries.get("phone", 0) >= 3:
            return self._after_details(skip_phone=True)
        if any(k.startswith("obj:") for k in sig):
            s.waiting = None
            return None
        if self._adds_detail(text, sig):
            return self._ask("phone", self.line("got_details"))
        s.tries["phone"] = s.tries.get("phone", 0) + 1
        missing = bool(re.search(r"\d", text))
        if not missing and not number_words(text):              # "תתקנו את זה!": הוא בכלל לא אמר מספר, אז אין מה "לא לתפוס"
            return Plan(scripted=self.line("visit_phone_again" if s.visit else "need_phone"), sense=self._unclear(sig))
        return Plan(scripted=self.line("ask_phone_missing" if missing else "ask_phone_again"), sense=not missing and self._unclear(sig))

    def _collect_phone_ok(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if (new := find_phone(text)) and new != s.phone:
            s.phone = new
            return self._confirm_phone()
        if "no" in sig:
            s.phone = None
            return self._ask("phone", self.line("fix_phone"))
        s.phone_confirmed = True
        if self._asks(text, sig):
            return self._answer_then(text, sig)
        if "yes" in sig or not sig - {"mood:happy"}:
            s.waiting = None
            return self._after_details()
        s.waiting = None
        return None

    def _call_me(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח מבקש שנתקשר בזמן אחר. לא מנסים להשאיר אותו על הקו: רושמים מתי."""
        s = self.s
        m, when = _CALL_ME.search(text), _WHEN_CALL.search(text)
        asked = not m and _CALL_BACK_ASKED.search(text)       # "אני רוצה שיחזרו לי היום"
        if asked and s.did("ticket"):
            return self._sooner(text)
        if not (m or when) or s.callback or s.waiting in ("callback", "who") or s.booked or "opt_out" in sig:
            return None
        if "no_call" in sig and not _PLEASE_CALL.search(text):     # "מישהו היה אמור לחזור אליי": תלונה, ולא בקשה שנתקשר
            return None
        if when and not find_when(text, self.now()):             # "מתי את יכולה להתקשר שוב?"
            s.waiting, s.callback_ok = "callback", True
            return Plan(scripted=self.line("callback_your_time"))
        if not m:
            return None
        if not m["me"] and not find_when(text, self.now()):       # "נדבר", "להתקשר" לבד הם לא בקשה
            return None
        if s.did("ticket") and s.phone and s.name and not find_when(text, self.now()):      # "תתקשרו אליי בקרוב, אני מחכה": כבר הבטחנו, ועכשיו זה גם דחוף
            self.store.add_to_ticket(self.call_id, "", f'דחוף ללקוח: "{text}"')
            return Plan(scripted=self.line("they_know"), open=True)
        soon = bool(_RIGHT_NOW.search(text)) and not find_when(text, self.now())
        if soon and s.did("ticket"):
            return self._sooner(text)                         # הכול כבר רשום, וחסר רק לאן להתקשר
        s.waiting = "callback"
        plan = self._collect_callback(text, set() if soon else {"yes"})
        if plan and "no_call" in sig:                        # "אף אחד לא חזר אליי, תתקשרו אליי היום בשש"
            plan.lead = f"{self.line('no_call_short')} {plan.lead}".strip()
        return plan

    def _sooner(self, text: str) -> Plan:
        """הפנייה כבר פתוחה, והוא רוצה שיתקשרו מהר יותר. זה נרשם באמת, ואז מבקשים את מה שעוד חסר."""
        s = self.s
        self.store.add_to_ticket(self.call_id, "", f'דחוף ללקוח: "{text}"')
        what = "name" if not s.name and s.tries.get("name", 0) < 3 else "phone" if not s.phone and s.tries.get("phone", 0) < 3 else ""
        return self._ask(what, self.line("they_know")) if what else Plan(scripted=self.line("they_know"), open=True)

    def _when_back(self, text: str, sig: set[str]) -> Plan | None:
        """"מתי יחזרו אליי?" אנחנו לא יודעים מתי, ולא ממציאים. אומרים מתי הצוות עובד, ורושמים מתי נוח לו."""
        s = self.s
        exact = s.did("ticket") and s.mode in ("service", "support") and _EXACT_WHEN.search(text)      # "אני צריכה תאריך ושעה ברורה!"
        if "when_back" not in sig and not exact or s.waiting in ("callback", "who") and not exact or not (s.promised or s.owed or s.callback or s.did("ticket") or s.outcome):
            return None
        if s.waiting == "phone_ok" and "no" not in sig:         # "כן, נכון. אז מתי תהיה לי תשובה?"
            s.phone_confirmed, s.waiting = True, None
        if s.callback:
            rest = self._question(s.waiting) if s.waiting in ("name", "phone") else ""
            return Plan(scripted=f"{self.line('callback_set', when=s.callback)} {rest}".strip())
        if s.promise and (known := _PROMISED_WHEN.search(s.promise)):      # "טכנאי יתקשר אליך היום". "מתי?"
            s.tries["back_from"], s.waiting, s.callback_ok = s.waiting or "", "callback", True
            return Plan(scripted=self.line("when_back_known", when=f"עוד {known[0]}" if known[0] == "היום" else known[0]))
        s.tries["when_back"] = s.tries.get("when_back", 0) + 1
        if s.tries["when_back"] > 1 and s.did("ticket"):       # כבר אמרנו מתי הצוות חוזר. לא חוזרים על זה, ולא ממציאים שעה
            self.store.add_to_ticket(self.call_id, "", f'דחוף ללקוח: "{text}"')
            s.waiting = None if s.waiting == "callback" else s.waiting
            said = self.line("when_back_honest" if s.tries["when_back"] == 2 else "they_know")
            return self._ask(s.waiting, said) if s.waiting in ("name", "phone") else Plan(scripted=said, open=True)
        back = next_open(self.b.handoff["hours"], self.now()) if self.b.handoff.get("hours") and not self._handoff_open() else ""
        hours = f"הצוות חוזר {back}" if back else str(self.b.handoff.get("hours_text", ""))
        s.tries["back_from"] = s.waiting or ""                # את מה שביקשנו לפני כן עוד צריך
        s.waiting, s.callback_ok = "callback", True
        return Plan(scripted=f"{hours + '.' if hours else ''} {self.line('when_call')}".strip())

    def _too_far(self) -> When | None:
        """מועד שהלקוח ביקש, והיומן עוד לא נפתח עד אליו."""
        p = self.s.pref
        return p if p and p.day and self.b.goal == "book" and not self.calendar().reaches(self.now(), p.day) else None

    def _collect_callback(self, text: str, sig: set[str]) -> Plan | None:
        s, now = self.s, self.now()
        when = find_when(text, now, bare=True)
        if not when and "yes" in sig and s.tries.get("tomorrow") == s.turn - 1:      # "אתקשר מחר, ונראה מה נוח?" "כן"
            when = find_when("מחר", now)
        elif not when and "yes" in sig and s.tries.get("guess") == s.turn - 1:      # "להתקשר אליך מחר?" "כן"
            when, s.pref = s.pref, None
        elif not when and BUSY.search(text):                      # "לא ממש עכשיו, אני ממש עמוס", גם אחרי ששאלנו מתי. לא לוחצים
            when = find_when("מחר", now)
        elif _WHEN_CALL.search(text) and not when:               # שאלנו מתי, והוא שואל אותנו מתי
            s.callback_ok = True
            return Plan(scripted=self.line("callback_your_time"))
        elif (_WILL_SEE.search(text) and "no" not in sig or _NO_IDEA.match(text)) and s.tries.get("callback", 0) < 2 and not s.tries.get("tomorrow"):      # "אני צריכה לבדוק מתי יהיה לי זמן"
            s.callback_ok, s.tries["tomorrow"] = True, s.turn
            return Plan(scripted=self.line("callback_tomorrow"))
        if not when and (far := self._too_far()):               # "שנחזור אליך אחרי החגים, או שעדיף משהו קרוב?"
            if "no" in sig or _SOONER.search(text):
                s.pref = s.waiting = None
                return self._offer_slots("", sig)
            when = far if "yes" in sig else when
        if not when and "yes" in sig and s.tries.get("callback", 0) < 2:
            s.callback_ok = True
            return self._ask("callback", self.line("ack"))
        if not when and "no" in sig:
            if len(text.split()) > 4 and _WANTS_ELSE.search(text):      # "לא, אני רוצה לדעת מה ההבדל": עוד לא סיימנו
                s.waiting = None
                return None
            return self._goodbye(sig)
        if when or not sig - {"yes", "mood:happy", "obj:later", "obj:time", "when", "buy"}:
            known = _PROMISED_WHEN.search(s.promise)
            said = when_phrase(when, now) if when else f"עוד {known[0]}" if known and known[0] == "היום" else "בהקדם"
            s.callback, s.waiting = said, None
            self.act("callback", when=said)
            self.store.open_ticket(self.b.id, "callback", f"לחזור ללקוח {said}", s.topic, self.call_id, now, s.name, s.phone,
                                   when_due(when, now) if when else None)
            self._lead("לחזור", f"לחזור {said}")
            s.outcome = s.outcome or "callback"
            if not s.phone:
                return self._ask("phone", self.line("callback_when", when=said) if when else self.line("ack"))
            return self._after_details()
        s.waiting = None
        return None

    def _collect_keep_number(self, text: str, sig: set[str]) -> Plan | None:
        """אחרי "מאיפה המספר שלי": להמשיך או להסיר."""
        self.s.waiting = None
        if _REMOVE.search(text) or "no" in sig and "yes" not in sig:
            return self._opt_out()
        if "yes" in sig or _CONTINUE.search(text):
            return self._sales(text, {"what_offer"})
        return None

    def _asks(self, text: str, sig: set[str]) -> bool:
        """שאלה אמיתית, ולא "דנה, בסדר?". גם "ארוחת בוקר כלולה?" היא שאלה, אף על פי שהיא קצרה."""
        return "question" in sig and (not signals.is_echo_question(text) or bool(self.know.match(text)[1] or self._is_usual(text) or self._with_it(text)))

    def _answer_then(self, text: str, sig: set[str]) -> Plan:
        """הלקוח שאל שאלה באמצע מסירת הפרטים. עונים, ואז ממשיכים לפרט הבא."""
        s = self.s
        self._replied = s.turn
        nxt = "name" if not s.name and s.tries.get("name", 0) < 3 else "phone" if not s.phone else None
        s.waiting = nxt
        if nxt and s.tries.get("midway") == s.turn - 1 and (answer := self._known_answer(text, sig)):
            return Plan(scripted=answer, open=True)             # הוא שואל כמה דברים ברצף. עונים, ולא מבקשים את השם אחרי כל תשובה
        if nxt:
            s.tries[nxt] = min(max(2, s.tries.get(nxt, 0)), s.tries.get(nxt, 0) + 1)      # הוא שאל, ולא סירב
            s.tries["midway"], tail = s.turn, self._question(nxt)
        else:
            tail = self._after_details().scripted
        if by := self._deadline(text):
            return Plan(scripted=f"{by} {tail}")
        if answer := self._known_answer(text, sig):
            return Plan(scripted=f"{answer} {tail}")
        if sig & {"what_now", "buy"}:                           # "כן נכון, מה עכשיו?", "איך קונים?". הסיכום עצמו הוא התשובה
            return Plan(scripted=f"{self.line('ticket_next')} {tail}" if nxt and s.did("ticket") else tail)
        if s.offers_used and (free := self._offer_free(text)):      # "אז כל זה בחינם?", כשכבר אוספים פרטים
            return Plan(scripted=f"{free} {tail}")
        if self.b.goal != "book" and self._when_is_it(text, sig):
            return Plan(scripted=self.line("phone_for_when") if nxt == "phone" else f"{self.line('when_by_phone')} {tail}")
        return self._llm(Note(goal="לענות על השאלה של הלקוח.", do=["לענות ישר ובקצרה, מתוך המידע."], words=20), text, sig, suffix=tail)

    def _add(self, text: str) -> None:
        """הלקוח מוסיף משהו על פנייה שכבר פתוחה, וגם זה מגיע לצוות."""
        for kind in ("complaint", "support", "retention", "callback"):
            self.store.add_to_ticket(self.call_id, kind, f'הלקוח הוסיף: "{text}"')

    def _deadline(self, text: str) -> str:
        """"וזה יהיה מוכן עד יום חמישי?" אנחנו לא יודעים, ולא מבטיחים. רושמים לצוות, והם יגידו."""
        before = _BEFORE.search(text)                         # "זה יהיה מוכן לפני המעבר?"
        if not (self.s.did("ticket") and _BY.search(text) and (before or (when := find_when(text, self.now())))):
            return ""
        self._add(text)
        return self.line("deadline_noted", when=before[0] if before else when_phrase(when, self.now()))

    def _told_more(self, text: str) -> Plan:
        """הפנייה כבר רשומה, והוא מספר עוד. מקשיבים ומוסיפים."""
        s = self.s
        self._add(text)
        s.tries["added"] = s.tries.get("added", 0) + 1
        if self._heavy() and _WASTED.search(text) and not s.tries.get("wasted"):
            s.tries["wasted"] = 1
            return Plan(scripted=self.line("wasted_time"), open=True)
        return Plan(scripted=self.line("heard_you" if self._heavy() else "noted_too"), open=True)

    # ---- מה עכשיו

    def _after_details(self, skip_phone: bool = False, skip_name: bool = False) -> Plan:
        """השלב הבא אחרי שקיבלנו פרט: מה שעדיין חסר, ואז סיכום."""
        s = self.s
        s.waiting = None
        if s.tries.pop("on_the_way", 0):                        # מאחר לשולחן שהזמין. השם הספיק, ולא מעכבים אותו בדרך
            return Plan(scripted=f"{self.line('got_name_other', name=self._first_name()) if s.name else ''} {self.line('running_late_told')}".strip(), end=True)
        if s.callback:                      # ביקש שנחזור אליו: מספיק טלפון, לא מעכבים
            if s.phone and not s.phone_confirmed:
                return self._confirm_phone()
            s.stage = "wrap"
            if not s.phone:                                     # אין לאן להתקשר, אז לא מבטיחים
                return Plan(scripted=self.line("no_number_callback"), end=True)
            done = "not_here_done" if s.tries.get("stranger") else "done_callback_plain" if self._heavy() else "done_callback"
            return Plan(scripted=self.line(done, when=s.callback), end=True)
        if self._drafting():
            return self._order_next(self._met() if "name" in self._given else "", skip_name, skip_phone)
        if not s.name and not skip_name and s.tries.get("name", 0) < 2:
            return self._ask("name", self.line("ack"))
        met = self._met() if "name" in self._given else ""
        if met and s.did("ticket") and any(AND_SO.match(x) for x in re.split(r"(?<=[.,!?])\s+", self.said[-1])):
            met = f"{met} {self.line('wont_slip')}"            # "ותדאגו שזה באמת יקרה!"
        if not s.phone and not skip_phone and s.tries.get("phone", 0) < 3:
            return self._ask("phone", met)
        if s.phone and not s.phone_confirmed:
            return self._confirm_phone(met)
        s.stage, s.tries["more"] = "wrap", 1
        return Plan(scripted=f"{met} {self._done()} {self.line('anything_else')}".strip())

    def _done(self) -> str:
        """מה סוכם, במשפט אחד. כל הבטחה כאן היא גם משימה פתוחה בלוח של העסק."""
        s = self.s
        if s.booked:
            self.store.update_booking(s.booking_id, name=s.name, phone=s.phone, note=self._note())
            self._lead("נקבעה פגישה")
            remind = self.line("reminder") if s.phone and self.b.calendar.get("reminder") else ""
            told = self.line("wish_done") if s.wishes else ""
            return f'{self.line("done_booking", what=self._what(), slot=confirm_phrase(s.booked, self.now()), reminder=remind)} {told}'.strip()
        for kind, key, status in (("cancel", "done_cancel", ""), ("payment_link", "done_payment", "הזמנה"),
                                  ("ticket", "done_ticket", ""), ("send_info", "done_info", "נשלחו פרטים")):
            if s.did(kind):
                if status:
                    self._lead(status)
                if kind in ("ticket", "send_info") and not s.phone:      # לא מבטיחים שיחזרו למי שלא השאיר לאן
                    return self.line("done_no_phone")
                return self.line("done_noted" if kind == "ticket" and s.promised else key)
        self._lead("ליד חדש")
        s.outcome = s.outcome or "lead"
        if not s.phone and not s.promised:                     # אין לאן לחזור, אז לא מבטיחים שיחזרו
            return self.line("done_no_phone")
        return self.line("done_noted" if s.promised else "done_lead")

    # ---- מועדים

    def _prefer(self, when: When | None) -> When:
        """מצרף מה שנאמר עכשיו למה שהלקוח כבר ביקש: "רק בערב" ואחר כך "ראשון" הם יום ראשון בערב."""
        p = self.s.pref = self.s.pref or When()
        if when:
            if when.day or when.week_offset or when.days:
                p.day, p.week_offset, p.days, p.said, p.name = when.day, when.week_offset, when.days, when.said, when.name
            p.never |= when.never
            if p.day and p.day.weekday() in when.never:         # "בעצם לא בראשון"
                p.day = None
            p.days -= when.never
            if when.hour is not None:
                p.hour, p.minute, p.part, p.window = when.hour, when.minute, when.part, ""
            elif when.part:
                p.part, p.window, p.hour, p.minute = when.part, when.window, None, 0
        return p

    def _offer_slots(self, text: str, sig: set[str]) -> Plan:
        s, now, cal = self.s, self.now(), self.calendar()
        if not s.tries.get("service") and not s.slots and not self._own() and not OTHER_TIMES.search(text) and (told := self._told_topic(text, sig)):      # "מקום לתספורת לילד": לא שואלים "גברים או נשים?"
            s.tries["service"], s.about, s.about_at = s.turn, self._topic_words(text), s.turn
            plan = self._offer_slots(text, sig)
            plan.scripted = f"{told} {plan.scripted}"
            return plan
        fresh = cal.likely(find_when(text, now, bare=s.waiting == "slot" or "when" in sig))
        if fresh and fresh.out_by and fresh.part:                # "אני חייבת לצאת בארבע": צבע של שעה וחצי מתחיל עד שתיים וחצי
            fresh.part = (fresh.part[0], fresh.part[1] - cal.minutes / 60 + 0.01)
        if "when" in sig and "vacancy" not in sig and not fresh and not s.slots and not signals.is_question(text):
            s.waiting = "slot"                                  # "אחרי שבעלי חוזר": לא מנחשים מתי זה, שואלים
            return Plan(scripted=self._when())
        when = self._prefer(fresh)
        closed, told = bool(fresh) and not self._too_far() and not cal.covers(now, when), s.tries.get("closed")
        if closed and told and when.day and not (fresh.day or fresh.days or fresh.week_offset):      # כבר שמע שבשישי בערב סגור. "בין שמונה לתשע" הוא ביום אחר
            when.day, when.name = None, ""
            closed = not cal.covers(now, when)
        if closed:
            s.tries["closed"] = 1
        if self.b.calendar.get("people") and s.people == 1 and not s.tries.get("people"):      # מסעדה, סדנה: בלי זה אי אפשר לדעת איפה יש מקום
            s.tries["people"], s.waiting = 1, "people"
            if closed:                                          # קודם אומרים שסגור, ולא אחרי שהוא סיפר כמה יהיו
                return Plan(scripted=self.line("slot_closed_ask", when=when_phrase(when, now)))
            return Plan(scripted=self.line("ask_people_room" if _IS_THERE.search(text) else "ask_people_first" if s.turn <= 1 else "ask_people"))
        if ask := self._which_service():                        # תספורת היא חצי שעה וצבע שעה וחצי: בלי זה אי אפשר לדעת איפה יש מקום
            s.tries["service"], s.waiting = s.turn, "service"
            return Plan(scripted=ask)
        if when.day and when.hour is not None and (exact := [x for x in cal.free(now) if when.matches(x.start)]):
            return self._book(exact[0])                         # הלקוח כבר נקב במועד מדויק
        if fresh and self._too_far():
            s.waiting, s.slots = "callback", []
            return Plan(scripted=self.line("slot_too_far", when=when_phrase(fresh, now)))
        s.slots = cal.suggest(now, when or None, s.declined_slots)
        if not s.slots:
            return self._ask("callback", self.line("slot_none"))
        s.waiting = "slot"
        s.tries["slot"] = s.tries.get("slot", 0) + 1
        missed = bool(fresh) and not when.matches(s.slots[0].start)
        said = when_phrase(fresh, now) if fresh and not missed and fresh.hour is None else ""
        if said:                                                # "רק בערב" ← "בערב, אין בעיה. יש לי מחר בשש..."
            return Plan(scripted=f"{self.line('slot_heard', when=said)} {self._options(heard=fresh)}")
        if missed and closed:
            lead = self.line("slot_open_calm") if told else self.line("slot_closed", when=when_phrase(when, now))
        elif missed and not cal.starts(now, fresh):
            return Plan(scripted=f"{self.line('slot_near', when=when_phrase(fresh, now))} {self._options(heard=When(day=fresh.day))}")
        else:
            calm = s.tries.get("risk") or s.tries.get("poor") or "pain" in s.moments or "life:pain" in sig      # "כואבת לי השן". "מעולה, יש לי פנוי..." זה לא הטון
            lead = self.line("slot_missed" if missed else ("slot_open_calm" if calm else "slot_open") if s.tries["slot"] == 1 else "slot_still" if "question" in sig and not s.declined_slots else "slot_again")
            if not missed and "life:pain" in sig and (need := next((x for x in self._needs(text) if x not in s.used_needs), "")):
                s.used_needs.append(need)                       # "אני רוצה להתחיל, אבל כואב לי הגב": קודם מה שהעסק כתב על זה, ואז שעות
                lead = self.fill(need)
        return Plan(scripted=f"{lead} {self._options()}")

    def _see_you_then(self, text: str) -> str:
        """הוא יחזור אלינו. "תדברו על זה בנחת" אומרים רק למי שהולך לדבר עם מישהו."""
        return self.line("will_return_talk" if "consult" in self.s.objections or _TALK_OVER.search(text) else "will_return")

    def _which_service(self) -> str:
        """"מה לקבוע לך, תספורת או צבע?", כשהטיפולים באורך שונה והלקוח עוד לא אמר. ריק כשאין מה לשאול."""
        own = [p for p in self.b.products if p.minutes and not p.addon]
        if not self.s.about and (m := next((m for x in self.said[:3] if (m := _NEEDS_ONE.match(x.strip()))), None)) and not mentions(self.b.products, m[1]) and not self._needs(m[1]) and stem(m[1]) not in COMMON:
            self.s.about, self.s.about_at, self.s.topic = m[1], self.s.turn, self.s.topic or m[1]      # "היי, צריך טסט": כבר אמר מה, גם אם זה לא במחירון
        if self.b.first_step or len({p.minutes for p in own}) < 2 or self._own() or self.s.tries.get("service") or self.s.moving or self._one_for_all() or self._said_why():
            return ""
        names = [p.name for p in sorted(own, key=lambda p: (p.id not in self.s.priced, own.index(p)))]      # קודם מה שכבר דיברו עליו
        return self.line("which_service", names=", ".join(names[:3])) if len(names) > 2 else self.line("which_of_two", a=names[0], b=names[1])

    def _said_why(self) -> bool:
        """כבר סיפר מה קרה: "יש לי נורה אדומה בלוח המחוונים". לא שואלים אותו איזה טיפול זה, זה בדיוק מה שהוא לא יודע."""
        s = self.s
        return bool(s.tries.get("risk") or s.about or s.tries.get("told_why") and any(WRONG.search(x) for x in self.said) or s.topic and (signals.detect(s.topic) & {"problem", "life:pain"} or TROUBLE.search(s.topic)))

    def _collect_service(self, text: str, sig: set[str]) -> Plan | None:
        """לאיזה טיפול לקבוע. מה שלא מוכר נרשם במילים של הלקוח, ולא מעכב את הקביעה."""
        s, now = self.s, self.now()
        s.waiting = None
        if any(k.startswith("obj:") for k in sig) or sig & {"cancel", "problem", "existing"}:
            return None
        if "question" in sig and not self._own():
            if answer := self._known_answer(text, sig):
                s.waiting = "service"
                return Plan(scripted=f"{answer} {self.line('which_again')}")
            return None
        if not self._own() and _SOMETHING_ELSE.match(text) and not s.tries.get("service_free"):      # "משהו אחר"
            s.waiting, s.tries["service_free"] = "service", 1
            return Plan(scripted=self.line("which_free"))
        if not self._own() and (when := find_when(text, now)) and not s.tries.get("service_when"):      # "בעשר", כששאלנו מה לקבוע. רושמים את השעה, ושואלים שוב
            s.waiting, s.tries["service_when"] = "service", 1
            self._prefer(when)                              # "מחר אחרי הצהריים", ובתור הבא רק "בחמש": מחר בחמש
            return Plan(scripted=self.line("which_when", when=when_phrase(when, now)))
        if not self._own() and self._given & {"name", "phone"}:      # מסר שם וטלפון במקום. זו לא "בקשה מיוחדת"
            if s.tries.get("service_given"):
                return self._offer_slots(next((x for x in reversed(self.said) if find_when(x, now)), ""), set())
            s.waiting, s.tries["service_given"] = "service", 1
            return Plan(scripted=f"{self._noted()} {self.line('which_again')}")
        if not self._own() and "no" not in sig and len(tokens(text)) and not find_when(text, now):
            s.topic = s.topic or text.strip(" .!")
            s.wishes.append(text.strip(" .!"))
        return self._offer_slots(next((x for x in reversed(self.said) if find_when(x, now)), ""), set())

    def _when(self) -> str:
        """השאלה מתי נוח ללקוח. מי שכבר אמר "רק בערב" נשאל רק על היום."""
        p = self.s.pref
        return self.line("slot_free_day" if p and not p.day and (p.hour is not None or p.part) else "slot_free")

    def _as_called(self, said: str, slot: Slot) -> str:
        """מי שאמר "שישי" ישמע "ביום שישי", גם כשזה מחרתיים."""
        p, day = self.s.pref, slot.start.date()
        return said.replace(day_phrase(day, self.now().date()), p.name, 1) if p and p.name and p.day == day else said

    def _slot_said(self, slot: Slot, heard: When | None = None) -> str:
        return self._as_called(phrase(slot, self.now(), heard), slot)

    def _options(self, key: str = "slot_two", heard: When | None = None) -> str:
        s, now = self.s, self.now()
        if len(s.slots) < 2:
            return self.line("slot_one", a=self._slot_said(s.slots[0], heard))
        a, b = (self._as_called(x, slot) for x, slot in zip(pair(s.slots[0], s.slots[1], now, heard), s.slots, strict=False))
        return self.line(key, a=a, b=b)

    def _collect_slot(self, text: str, sig: set[str]) -> Plan | None:
        s, now = self.s, self.now()
        if self._given and s.slots and not find_when(text, now) and not (len(s.slots) == 1 and s.name and s.phone):      # מסר פרטים לפני שבחר שעה. שומרים, וחוזרים לשעות
            return Plan(scripted=f"{self._noted()} {self._options('slot_which')}")
        when = self.calendar().likely(find_when(text, now, bare=True))
        if s.slots and not (when and (when.day or when.hour is not None)) and signals.is_question(text) and (sooner := bool(ANY_SOONER.search(text))) != bool(ANY_LATER.search(text)):
            return self._sooner_or_later(sooner, now)
        chosen: Slot | None = None
        if when:
            if when.day == now.date() and s.slots and _THIS_EVENING.search(text) and not any(x.start.date() == when.day for x in s.slots):
                when.day = None                                 # "הערב עדיף לי", אחרי "מחר בבוקר, או מחר בערב": האפשרות של הערב, ולא היום
            hits = [x for x in s.slots if when.matches(x.start)]
            about = [x for x in s.slots if when.hour == x.start.hour and not when.minute and when.day in (None, x.start.date())]      # "בעשר", אחרי "בעשר וחצי"
            if len(hits) == 1:
                chosen = hits[0]
            elif len(hits) == 2 and when.hour is not None and hits[0].start.date() != hits[1].start.date():      # "שש זה טוב", כששתי האפשרויות בשש
                a, b = (day_phrase(x.start.date(), now.date()) for x in hits)
                return Plan(scripted=self.line("slot_which_day", a=a, b=b))
            elif when.hour is not None:
                day = when.day or s.pref and s.pref.day        # "הערב", ואחר כך "בשמונה"
                days = {day} if day else {x.start.date() for x in s.slots}
                free = [x for x in self.calendar().free(now) if when.matches(x.start) and x.start.date() in days and x.key not in s.declined_slots]
                if len(free) == 1 or not free and len(about) == 1:
                    chosen = (free or about)[0]
                elif free:                                      # השעה פנויה בשני הימים שהצענו
                    s.slots = free[:2]
                    a, b = (day_phrase(x.start.date(), now.date()) for x in s.slots)
                    return Plan(scripted=self.line("slot_which_day", a=a, b=b))
        elif s.slots and not sig & {"price_question", "whats_in"}:      # "כמה עולה הראשונה?" שואל על הפגישה, ולא בוחר שעה
            if _FIRST.search(signals.FIRST_TIME.sub(" ", text)):        # "זה השיעור הראשון שלי" לא בחר כלום
                chosen = s.slots[0]
            elif len(s.slots) > 1 and _SECOND.search(text):
                chosen = s.slots[1]
            elif len(s.slots) == 1 and (sig & {"yes", "buy"} or THANKS_ONLY.match(text) or self._given and s.name and s.phone and "no" not in sig and "question" not in sig):
                chosen = s.slots[0]                             # מי שכבר מסר שם וטלפון על השעה האחת שהצענו הסכים לה
        if chosen:
            return self._book(chosen)
        if when:
            return self._offer_slots(text, sig)
        if s.slots and "question" not in sig and not s.tries.get("hold") and _DIARY.search(text) and not s.moving:      # "אני אבדוק את השעות, תודה": שומרים בינתיים, בלי שום סיכון מצידו
            s.tries["hold"], s.slots, hours = s.turn, s.slots[-1:], self.b.calendar.get("cancel_hours")
            return Plan(scripted=self.line("slot_hold" if hours else "slot_hold_plain", a=self._slot_said(s.slots[0]), hours=f"{float(hours or 0):g}"))
        if s.tries.get("hold") == s.turn - 1 and not sig & {"yes", "buy"} and ("no" in sig or any(k.startswith("obj:") for k in sig) or _DIARY.search(text)):
            return self._ask("callback", self.line("slot_later"))
        if OTHER_TIMES.search(text):
            s.declined_slots |= {x.key for x in s.slots}
            return self._offer_slots(text, sig)
        if s.slots and _THESE_NO.match(text):
            sig = {x for x in sig if not x.startswith("obj:")} | {"no"}
        if any(k.startswith("obj:") for k in sig):
            if self.settle():                                   # "אני אבדוק ואחזור אליכם": בינתיים המועד הקודם נשאר
                s.stage, s.visit, s.slots = "wrap", "", []
                return Plan(scripted=f"{self.line('visit_stays', slot=phrase(s.booked, now))} {self.line('anything_else')}")
            s.waiting = None
            return None
        if "when" in sig:
            return Plan(scripted=self._when())
        if (sig & {"yes", "buy"} or THANKS_ONLY.match(text)) and len(s.slots) > 1:      # "כן" לשתי שעות: לא שואלים שוב "או או", מציעים אחת. עוד "כן" קובע
            s.slots = s.slots[:1]
            return Plan(scripted=self.line("slot_sure", a=self._slot_said(s.slots[0])))
        if "no" in sig or _NO_SLOT.search(text):
            if s.tries.get("before_bye"):                       # כבר נפרד פעם אחת, והזכרנו לו. די
                return self._goodbye(sig)
            s.declined_slots |= {x.key for x in s.slots}
            s.slots = []
            return Plan(scripted=f"{self.line('slot_again')} {self._when()}")
        if "question" in sig:
            back = self._options("slot_which") if s.slots else self._when()
            if answer := self._known_answer(text, sig):
                return Plan(scripted=f"{answer} {back}")
            return self._llm(Note(goal="לענות על השאלה של הלקוח.", do=["לענות ישר ובקצרה, מתוך המידע."], words=20), text, sig, suffix=back)
        if s.slots and (need := next((x for x in self._needs(text) if x not in s.used_needs), "")):      # "כואבת לי השן כבר שבוע", באמצע בחירת שעה
            s.used_needs.append(need)
            return Plan(scripted=f"{self.fill(need)} {self._options('slot_which')}")
        if s.slots and (noted := self._fact(text, sig)) is not None:      # "בן חודשיים וחצי", באמצע בחירת שעה
            return Plan(scripted=f"{noted} {self._options('slot_which')}".strip())
        s.tries["slot"] = s.tries.get("slot", 0) + 1
        if s.tries["slot"] > 4:
            return self._ask("callback", self.line("slot_later"))
        return Plan(scripted=self._options("slot_which") if s.slots else self._when(), sense=self._unclear(sig))

    def _sooner_or_later(self, sooner: bool, now: datetime) -> Plan:
        """"יש משהו מוקדם יותר?": מה שבאמת פנוי לפני מה שהצענו, ואם אין, אומרים שזה הכי מוקדם שיש."""
        s, first, last = self.s, self.s.slots[0].start, self.s.slots[-1].start
        free = [x for x in self.calendar().free(now) if x.key not in s.declined_slots]
        found = [x for x in free if x.start < first] if sooner else [x for x in free if x.start > last]
        if not sooner:                                          # "מאוחר יותר" הוא באותו יום, ורק אם אין אז ביום אחר
            found = [x for x in free if x.start.date() == first.date() and first + timedelta(hours=1) <= x.start != last] or found
        if not found:
            s.slots = s.slots[:1] if sooner else s.slots[-1:]
            return Plan(scripted=self.line("slot_soonest" if sooner else "slot_latest", a=self._slot_said(s.slots[0])))
        gap = [x for x in found if x.start - found[0].start >= timedelta(hours=1)]
        s.slots = [found[0], *gap[:1]]
        return Plan(scripted=f"{self.line('slot_open_calm')} {self._options()}")

    def _book(self, slot: Slot) -> Plan:
        s, cal = self.s, self.calendar()
        if s.moving:                                            # אותו תור, בזמן אחר
            self.store.update_booking(s.booking_id, slot=slot.key)
        else:
            s.booking_id = self.store.book(self.b.id, slot.key, cal.what, self.call_id, self.now(), s.name, s.phone, s.people, cal.minutes, self._note())
        s.booked, s.moving, s.waiting, s.outcome, s.slots, s.stage = slot, None, None, "booked", [], "close"
        if s.visit:
            self.act("visit_moved", slot=slot.key)
            s.visit, s.stage, s.tries["more"] = "", "wrap", 1
            return Plan(scripted=f"{self.line('visit_moved', slot=confirm_phrase(slot, self.now()))} {self.line('anything_else')}")
        self.act("book", slot=slot.key, what=cal.what)
        if s.name and s.phone:
            return self._after_details()
        what = f"{self._what()}, " if s.people > 1 else ""      # "שולחן לחמישה, היום בשמונה": אומרים את המספר, כדי שיוכלו לתקן
        return self._ask("phone" if s.name else "name", self.line("slot_saved_for" if what else "slot_saved", a=f"{what}{self._slot_said(slot)}"))

    def _other_hour(self, later: bool) -> Plan:
        """"מוקדם מדי": אותו יום, בשעה מאוחרת יותר. אם אין, מה שכן פנוי."""
        at = self.s.booked.start
        when = When(day=at.date(), part=(at.hour + 1.5, 23) if later else (0, at.hour + 0.01))
        free = any(when.matches(x.start) for x in self.calendar().free(self.now()))
        return self._rebook(when if free else None)

    def _rebook(self, when: When | None) -> Plan:
        """הלקוח רוצה מועד אחר. הקודם נשאר שמור עד שבוחרים."""
        s = self.s
        s.actions = [a for a in s.actions if a["kind"] != "book"]
        if when and when.hour is not None and not (when.day or when.days or when.week_offset or when.said):
            when.day = s.booked.start.date()                    # "בעצם בשש": באותו יום
        s.moving, s.booked, s.pref = s.booked, None, None
        s.declined_slots |= {s.moving.key}
        s.waiting, s.outcome = "slot", None
        s.tries["slot"] = 1
        self._prefer(when)
        return self._offer_slots("", set())
