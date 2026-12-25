"""הבמאי: מחליט מה הסוכן עושה עכשיו.

כל תור עובר כאן לפני מודל השפה. הבמאי מזהה מה קרה, מבצע פעולות אמיתיות (קביעת פגישה, הסרה מרשימה,
פתיחת פנייה), ומחזיר תוכנית: משפט מוכן כשהמהלך צפוי או כשאסור לטעות, והנחיה קצרה למודל כשהשיחה חופשית.
"""

from __future__ import annotations

import copy
import random
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ..hebrew import gender as gender_mod
from ..hebrew.holidays import eve, holiday
from ..hebrew.mend import common
from ..hebrew.names import ALSO_WORDS, KNOWN, name_gender
from ..hebrew.numbers import FEM, MASC
from ..hebrew.parse import asks_for, find_email, find_name, find_phone, find_when, number_words
from ..hebrew.patterns import rx
from ..hebrew.places import PLACE
from ..hebrew.register import one_opener
from . import examples, manners, sense, signals, stories
from .business import Business, Product, _num, fill
from .catalog import mentions
from .calendar import Calendar, Slot, hours_answer, is_open, next_open, phrase, when_phrase
from .discovery import COMMON, WRONG, led
from ..kinds import kinds, trade
from .guard import unwritten, written
from .knowledge import _DIGIT, Knowledge, roots, stem, tokens
from .plan import Note, Plan
from .playbook import LINES, STAGES
from .said import ordinary
from .skills.aftersale import AfterSale
from .skills.advice import Advice
from .skills.company import Company, how_many
from .skills.details import AND_SO, ANY_LATER, ANY_SOONER, ENDS, OTHER_TIMES, THANKS_ONLY, Details
from .skills.facts import Facts, fact
from .skills.fixing import Fixing, fixes
from .skills.heart import Heart
from .skills.hello import Hello
from .skills.line import Line, about_line
from .skills.notes import Notes
from .skills.money import Money
from .skills.outbound import Outbound
from .skills.pricelist import COST, PriceList, priced_thing
from .skills.range import Range
from .skills.retention import Retention
from .skills.safety import Safety
from .skills.service import Service
from .skills.orders import Orders, fulfilment, instead
from .skills.sales import Sales
from .skills.support import Support
from .skills.usual import Usual, topic_of
from .skills.visits import Visits
from .state import State

_AND_ALSO = rx(r"^ו(?:גם )?(?!(?:איפה|מה|כמה|איך|מתי|למה|אם|זה|לי|לנו|אחרי|לפני|עד|בלי|עם|רק|אז|גם|עכשיו)(?![א-ת]))[א-ת]{2,}(?: [א-ת]+)?[\s?.!]*$")      # "וכתר?", אחרי "כמה עולה סתימה?"
_LONG = 5                        # משפט קצר יותר ("עוד משהו?") אפשר לומר שוב בלי שזה יישמע כמו תקליט
_AND_ONE = rx(r"^(?:אוקיי|אז|רגע|טוב)?[ ,]*ו?(?:כמה (?:עולה |זה )?|מה עם )?(?:רק )?(?:שיעור|אימון|מפגש|טיפול|פעם) (?:אחד|אחת|בודד|בודדת)\s*[?.]*$")      # "ושיעור אחד?", אחרי שהוא שמע כמה עולה מנוי
_JUST_ONCE = rx(r"^(?:אוקיי|אז|רגע|טוב)?[ ,]*ו?(?:כמה (?:עולה |זה )?|מה עם )?(?:רק )?(?:שיעור|אימון|מפגש|טיפול|פעם) (?:אחד|אחת|בודד|בודדת)\s*[?.]*$|(?:אפשר|יש|ניתן|לבוא|להגיע|לנסות|לקחת)(?: [א-ת]+){0,2} (?:רק )?(?:ל|ב)?(?:שיעור|אימון|מפגש|טיפול|פעם|יום) (?:אחד|אחת|בודד|בודדת|ניסיון)(?! ב)|חד.?פעמי(?:ת)?[\s?.!]*$|"
                r"בלי (?:מנוי|להתחייב)[\s?.!]*$|רק לנסות")
_IN_NAME_OF = rx(r"(?:על שם|השם(?: הוא| שלי)?|קוראים לי|שמי) [א-ת'\"]{2,}(?:[ -][א-ת'\"]{2,})?")      # "תרשום לי אייפון 15, על שם נטע ברק, 052..."
_TIME_WORDS = rx(r"(?<![א-ת])(?:היום|מחרתיים|מחר|הערב|הלילה|השבוע|בשבוע הבא|יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)|בבוקר|בצהריים|בערב|אחר הצהריים|(?:בשעה )?ב?(?:אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר)(?: וחצי| ורבע)?|\d{1,2}(?::\d\d)?|אפשר|יש)(?![א-ת])")
_ALREADY = rx(r"(?<![א-ת])(?:שלי|שלנו|יש לי|יש לנו|היה לי|היה לנו|הזמנתי|הזמנו|קבעתי|קבענו|הייתי|היינו|אתמול|שלשום|רשום|רשומה|רשומים)(?![א-ת])")
_WONT = rx(r"(?:לא|בחיים לא|בלי|אין מצב ש?(?:אני)?) ?(?:אני )?(?:נותנת?|נותנים|מוסרת?|מוסרים|אתן|אמסור|נמסור|רוצה|מוכנה?|מוכן|נוח לי|לתת|למסור|להגיד)")
_JUST_THAT = rx(r"^כן[\s,.!]+(?:זה|בדיוק) (?:בדיוק )?(?:כל )?מה ש(?:רציתי|חיפשתי|הייתי צריכה?)")
_HOW_IT_WORKS = rx(r"(?<![א-ת])איך (?:זה|הכו?ל|כל זה|ה?שירות|ה?תהליך|ה?דבר הזה) (?:בעצם |בדיוק |בכלל )?(?:עובד|פועל|מתנהל)(?: אצלכם| אצלך)?(?=\s*(?:[.,!?]|$))")
_WHERE_WHO = rx(r"(?<![א-ת])(?:איפה|היכן) (?:(?:ה?טכנאי|ה?שליח|ה?נציגה?|ה?מתקין|ה?בחור|ה?משלוח|ה?חבילה)(?: שלי| שלכם)?|הוא|היא|הם)(?: (?:בדיוק|עכשיו|בכלל|כבר))*[\s?.!]*$")
_CAN_I = rx(r"^(?:(?:אז|ו|אוקיי|טוב|סבבה|רגע)[, ]*)*(?:אפשר|יש|פנוי)(?: אולי| גם| משהו| לכם| מקום| כבר)*(?: ל| ב| את)?(?: ?[א-ת\d:]+){1,4}[\s?.!]*$")
# מחיר ששמע במקום אחר, גם בלי המילים "יותר זול"
_QUOTED = rx(r"(?:ה?[א-ת]+ (?:השני|השנייה|האחר|האחרת|אחר|אחרת)|ה?חבר(?:ה)? שלי|ה?שכנ?ה?(?: שלי)?|ה?שכן(?: שלי)?|אחותי|אחי|אח שלי|גיסי|מישהו|אחרים|אצלם|שם)(?: [א-ת]+){0,2}? (?:אמרו?|אמרה|נתנו?|נתנה|הציעו?|הציעה|שילמה?|שילמו|לקחו?|לוקח(?:ת|ים)?|גובים|מבקש(?:ים|ת)?|רוצים|עולה)(?![א-ת])|"
            r"(?:ראיתי|מצאתי|יש)(?: [א-ת\d-]+){0,5}? (?:באינטרנט|ברשת|בזאפ|בפייסבוק|במקום אחר|אצל אחרים)|(?:באינטרנט|ברשת|בזאפ|בפייסבוק) (?:ראיתי|מצאתי|כתוב|זה|יש|אמרו)")
# "אפשר להמשיך לנסוע?", "זה יכול לחכות?": מה שאסור לענות עליו בניחוש
_RISK = rx(r"(?:אפשר|מותר|בטוח|כדאי|מסוכן|בסדר) (?:לי )?(?:עדיין |בכלל |ככה )?(?:להמשיך (?:לנסוע|לנהוג|להשתמש|ללכת|לעבוד|לאכול|לשתות|ככה|איתו|איתה|עם זה)|"
           r"(?:לנסוע|לנהוג|להשתמש|ללכת|לעבוד) (?:ב[והם]|ברכב|באוטו|איתו|איתה|עם זה|ככה|במצב הזה|בינתיים)(?![א-ת]))|(?:אפשר|מותר|כדאי|מסוכן) לחכות (?:עם זה|עד|ל)|"
           r"(?:זה|הוא|היא) (?:יכולה?|עלולה?) (?:לחכות|להתפוצץ|להידלק|להחמיר|להתקלקל|להישבר)|(?:זה|הוא|היא) מסוכנ?ת?(?![א-ת])")
# "זה רשום אצלכם 160 ואני צריכה 180"
_NOT_LISTED = rx(r"(?:רשום|כתוב|מופיע|מצוין)(?: [א-ת]+){0,4} \d+[א-ת ,]{0,12}?(?: ו| אבל |, )(?:אני |אנחנו )?(?:צריכה?|רוצה|צריכים|רוצים|מחפשת?)(?: [א-ת]+){0,2} \d+")
_FROM_US = rx(r"קניתי|קנינו|הזמנתי|הזמנו|קיבלתי|קיבלנו|אצלכם|מכם|ממכם|שלכם")
_GAVE_UP = rx(r"(?<![א-ת])(?:לא מצליחה?|לא מצליחים|לא מוכנה?|מסרבת?|בקושי|קשה לי|קשה לנו|שכחתי|שכחנו|איבדתי|נעלמה?|נעלמו|נחסם|נחסמתי|נחסמה)(?![א-ת])")
_CLINIC = rx(r"מרפא[הת]|רופא[הת]?|שיניים|שיננית|פיזיותרפיה|פיזיותרפיסטי?ת?|וטרינרי?ת?|קליניקה|רפואי?ת?|כירופרקטי?ק?ה?|אוסטאופתי?ה?")
_WALK_IN = rx(r"(?:לבוא|להגיע|להיכנס|לקפוץ|מקבלים|אבוא|נבוא|נגיע|נקפוץ|אפשר|חייבים|צריך|חובה)(?: [א-ת]+){0,3}? (?:בלי|ללא) (?:להזמין|הזמנה|לקבוע|תור|לתאם|תיאום|קביעה)(?! (?:ו|א))|(?:חייבים|צריך|חובה|מוכרחים) (?:להזמין|לקבוע|לתאם)(?: מקום| תור| שולחן)?(?: מראש)?\s*\?")
_IF_NOT_GOOD = rx(r"(?:ומה|מה|ו) ?(?:קורה )?אם (?:[א-ת]+ ){0,2}?לא (?:[א-ת]+ ){0,2}?(?:יתאים|מתאים|תתאים|מתאימה|אוהב|אוהבת|אהבתי|אוהבים|נוח|נוחה|טוב|טובה|מרוצה|מרוצים|אסתדר|נסתדר|ימצא חן|ירגיש)(?![א-ת])|"
                  r"אם (?:זה |הוא |היא )?לא (?:יתאים|מתאים|תתאים)(?: לי| לנו| לו| לה)?(?:,| אפשר| מה| אני)|אם (?:אני )?(?:מתחרטת?|אתחרט)(?![א-ת])")
_RETURNS = rx(r"להחזיר|מחזירים|החזרה|החזר|להחליף|מחליפים|החלפה|בחזרה|ניסיון|לבטל|לעצור|להפסיק|בלי התחייבות|אין התחייבות")
_BEFORE_IT = rx(r"(?:שעות|שעה|שעתיים|דקות|ימים|יום) (?:אחד |אחת )?(?:לפני|מראש)(?! (?:החיוב|סוף))[^.]*בלי חיוב|לפני (?:ה?מועד|ה?תור|ה?שיעור|ה?טיפול)")      # ביטול של תור אחד הוא לא "ומה אם לא אוהב את זה?"
_DO_YOU = rx(r"(?<![א-ת])(?:אתם|אתן|את|אתה) (?:גם |בכלל )?(?:עוש(?:ים|ה)|מוכר(?:ים|ת)?|מציע(?:ים|ה)?|בודק(?:ים|ת)?|מטפל(?:ים|ת)?|מתקנ(?:ים|ת)|מתקן|מתקינ(?:ים|ה)|מנק(?:ים|ה)|מלמד(?:ים|ת)?|מארגנ(?:ים|ת)|מבצע(?:ים|ת)?|מספק(?:ים|ת)?|משכיר(?:ים|ה)?|מחליפ(?:ים|ה)|מכינ(?:ים|ה)|צובע(?:ים|ת)?|מעביר(?:ים|ה)?)(?![א-ת])")
_START = {"sales": "discover", "retention": "reason", "support": "identify"}
_OPENER = rx(r"^(?:אז |ו(?!ואו))?([א-ת']+)")
_WHEN_IS_IT = rx(r"(?<![א-ת])מתי (?:זה|נקבע|תבואו|תגיעו|יגיעו|מגיעים|הוא|הם|ה[א-ת]+|יחזרו|תחזרו|תתקשרו|יתקשרו)|(?:לקבוע|נקבע|לבחור|לסגור) (?:כבר |עכשיו |איתך |לי )*(?:מתי|שעה|יום|מועד|תאריך|עכשיו)")
_ABOUT = rx(r"(?<![א-ת])(?:מה (?:יש|עושים|קורה|הולך|זה)|איך (?:נראה|נראית|עובדת?|מתנהלת?|זה (?:עובד|נראה|הולך|מתנהל))|זה מה|על מה)(?![א-ת])")      # ואחריו שם של מוצר
_RIGHT = rx(r"[\s,]*(?<![א-ת])(?<!למה )(?<!או )(?:נכון|כן|לא|לא ככה|אה|הא)\s*\?+\s*$|^(?:אז |ו|רגע,? |אוקיי,? )*(?:זה אומר ש|זאת אומרת ש?|כלומר,? )")
# שאלה שאפשר לענות עליה רק ממה שהעסק כתב: "יש לכם מקלחות?". לא "למה כדאי לי?" ולא "אתה מבין?"
_ASKS_US = rx(r"^(?:(?:ו|אז|אוקיי|אוקי|טוב|רגע|סליחה|היי|שלום|תגיד[יו]?|תגידי לי|תגיד לי|רציתי לשאול|רציתי לדעת|עוד שאלה|עוד משהו|בעצם)[, ]+)*"
               r"ו?(?:יש|האם|אתם|אפשר|מתי|ממתי|איפה|מאיפה|כמה|תוך כמה|עד|לכמה|איזה|איזו|אילו|באיזה|באיזו|מאיזה|מאיזו|מה (?:יש|ה|עם|קורה אם|אם)|אם|זה|זאת)(?![א-ת])")
_EXPLAIN = rx(r"(?<![א-ת])(?:למה|איך|ההבדל|הבדל|מה זה|מה זאת|כדאי|עדיף|מומלץ|מתאימה?|מתאימים|לדעתך|דעתך|נראה לך|מספיק|חשוב|אומרת?|באמת|מבינה?|הלו|שומעת?|שומעים|נכון|אתה|יותר|חיכיתי|נשבר)(?![א-ת])")
_TILL_WHEN = rx(r"^(?:אז |ו|אוקיי |רגע )*(?:(?:עד|מ|ב|מאיזו|ממתי)? ?(?:איזו|איזה|אילו) (?:שעה|שעות)|(?:עד |מ)מתי)(?: זה| יש(?: את)? זה| בערך)?[\s?.!]*$")
_AN_HOUR = rx(r"(?:עד|מ|בין|משעה|לפני)(?: השעה)? ?(?:\d{1,2}(?!\d)|אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|אחת עשרה|שתים עשרה|הצהריים|הערב)(?! (?:מנות|אנשים|משתתפים|שעות|דקות|ימים))")
_ON_DAYS = rx(r"(?<![א-ת])בימי?ם? (?:ראשון|שני|שלישי|רביעי|חמישי|שישי|חול)|(?:ראשון|שני) עד (?:חמישי|שישי)")
_WHICH = rx(r"(?<![א-ת])ו?(?:כמה|איזה|איזו|אילו|מה|מתי|איך|למה|איפה|מי)(?![א-ת])")
_LENGTHS = set("שנה שנים שנתיים חודש חודשים חודשיים יום ימים יומיים שבוע שבועות שבועיים אחת שתי שני שלוש ארבע חמש שש שבע שמונה תשע עשר שלושה ארבעה חמישה לשנה לשנתיים לחודש לשבוע".split())
_NEGATED = rx(r"(?<![א-ת])(?:ו|ש)?(?:אין|לא|בלי|ללא)(?![א-ת])")
_PADDING = set("בטוח בחודש שח זה זאת זו אז רק גם יש לי לנו לכם לך את של כולה כולו בדיוק ממש בעצם שלמה שלם המחיר תמיד באמת לגמרי אומרת מסכמים הבנתי כולל כוללת כלול כלולה מקבל מקבלת מקבלים אני אנחנו אתם עולה שקל שקלים".split())
_MONEY = rx(r"(?<![א-ת])(?:ל?שקל(?:ים)?|לחודש|עולה|המחיר)(?![א-ת])|₪|ש\"ח")
_FINALS = str.maketrans("ךםןףץ", "כמנפצ")


# "מחר בשמונה, יש אצלכם חניה?", "אני רוצה לקבוע ורציתי לשאול כמה זה עולה"
_HALVES = re.compile(r"(?<=[.,?!])\s+|\s+(?=ו(?:כמה|איפה|מתי|איך|יש|אפשר|מה|האם|תוך כמה|רציתי לשאול|לשאול)(?![א-ת]))")
_GOT_IT = re.compile(r"^(?:מעולה|יופי|מצוין|סגור|בכיף|בשמחה|איזה כיף|איזה יופי)[,.] ")
_SUITS_YOU = rx(r"(?<![א-ת])(?:זה |זה גם |זה יהיה |יהיה |אולי )*(?:נוח|מתאים|מסתדר|יסתדר|יתאים|טוב|בסדר|אפשרי|מקובל|סבבה)(?: יותר| לך| לכם| לנו| בשביל (?:כולם|כולנו))*\s*\?*\s*$")      # "מחר בערב, זה יהיה נוח?": מוודא את מה שאמר עכשיו
_ANY_ROOM = rx(r"פנויה?|פנויים|יש (?:לכם |אצלכם |עוד )?(?:מקום|משהו|שולחן|תור)|אולי|בסדר|אחר(?:ת)?\s*\??$")      # "יש משהו בערב?" שואלת על המועד עצמו


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", text.strip())


def _forms(word: str) -> set[str]:
    """המילה בלי אותיות שימוש ובלי סיומת, בזהירות: "לשנה" היא "שנה", אבל לא "שנתיים"."""
    w = word.translate(_FINALS)
    out = {w} | ({w[1:]} if len(w) > 3 and w[0] in "והבלכמש" else set()) | ({w[2:]} if len(w) > 4 and w[0] in "וש" and w[1] in "הבלכמ" else set())
    return out | {x[:-1] for x in out if len(x) > 4 and x[-1] in "הת"} | {x[:-2] for x in out if len(x) > 5 and x.endswith("ות")}


_IT_COMES = rx(r"(?:מתי|תוך כמה(?: זמן)?|כמה זמן)(?: [א-ת]+){0,2}? (?:זה |הוא |היא )?(?:כבר )?(?:מגיע|מגיעה|יגיע|תגיע|אצלי|מותקן|פעיל|עובד|יתחיל|מתחיל)(?![א-ת])")      # "תוך כמה זמן זה מגיע?"
_ARRIVAL = rx(r"טכנאי|התקנה|מתקינ|להתקין|(?<![א-ת])(?:ה)?שליח|משלוח|(?<![א-ת])(?:להגיע|יגיעו?|תגיעו|מגיעים|יבואו?|תבואו|לתאם|שזה יהיה)(?![א-ת])")
_EACH = rx(r"(?<![א-ת])(?:יוצא|עולה|יעלה|המחיר|מחיר)(?: לי| לה| לו)? (?:ל|כל |של כל )[א-ת]+|(?<![א-ת])כמה זה (?:ל|כל |של כל )[א-ת]+")
_HAVE = rx(r"(?<![א-ת])(?:יש (?:לכם|אצלכם|גם|אפשרות)|אפשר (?:גם )?(?:לקנות|לקבל|להזמין|לקחת)|אתם (?:גם )?(?:עושים|מוכרים|מציעים))(?: (?:לקנות|לקבל|להזמין|לקחת|לעשות))?(?: לה| לו| לי| לנו)?(?![א-ת])")
_HELLO = rx(r"^(?:כן[, ]+)?(?:הלו[\s,?.!]*)+$")
_WHEN_TO_CALL = rx(r"(?:מתי|באיזו שעה|לאיזה יום|לאיזו שעה|לאיזה חודש)[^.!?]*(?:נחזור|נתקשר|נדבר|אחזור|אתקשר|יחזרו|יתקשרו|לחזור|להתקשר)[^.!?]*\?$")
_NO_FIRST = rx(r"^(?:לא|אין)[,.] ")
# "ואחרי שנה כמה זה יעלה?": לא חוזרים על המחיר של היום
_LATER_ON = rx(r"(?<![א-ת])(?:ו?אחרי (?:ה)?(?:שנה|תקופה|זה|חצי שנה|חודש)|בשנה ה(?:באה|שנייה)|לכמה זמן|עד מתי|קופץ|קופצת|יקפוץ|קפיצות|מתייקר|יתייקר|מתעדכן|משתנה|ישתנה)(?![א-ת])")
_ECHO = rx(r"(?<![א-ת])(?:באמת|בטוח|רק|נכון|סופי)(?![א-ת])|^[^א-ת]*(?:ו?זה )?\d+ (?:שקל(?:ים)?|₪|ש\"ח)?[^א-ת]*(?:לחודש|בחודש)?\s*\?")
_ALL_OF_IT = rx(r"זה מה ש|סופי")
_FIXED_FOR = rx(r"(?<![א-ת])(?:קבוע|קבועה|מובטח|נשאר|לא משתנה)(?![א-ת])")
_SOON = rx(r"(?<![א-ת])תוך (?:כ|עד )?(?:יום|יומיים|שבוע|שבועיים|שעה|שעתיים|\d+|[א-ת]+ (?:ימים|ימי|שעות|שבועות))(?![א-ת])|באותו (?:ה)?יום|למחרת")
_WHICH_HOURS = rx(r"(?<![א-ת])(?:ה|ב)?(?:שעות|ימים)(?![א-ת])|מתי|תוך כמה|כמה זמן|כמה מהר")
_THANKS = rx(r"(?<![א-ת])תודה(?: רבה| לך| לכם| מותק| נשמה)*[\s.!]*$")
_WHAT_WAS_IT = rx(r"^(?:(?:אז|רגע|אה|סליחה|אוקיי)[, ]+)*ו?(?:איפה|מה|כמה|איך|מתי)(?: [א-ת]+){0,3}[\s?.!]*$")
# מי שאומר את זה מספר משהו, ולא אומר איך קוראים לו
_NOT_A_NAME = {"billing", "problem", "no_show", "no_call", "complaint", "loyal", "upgrade", "cancel", "buy", "mood:angry", "want_human", "when_back", "existing"}
_AND_THAT = rx(r"^ו?(?:גם )?[בל][א-ת]{2,}(?: [א-ת]+)?[\s?.!]*$")          # "ובביט?"
_IS_THAT_OK = rx(r"(?:[,.] ?|(?<=[א-ת]) )(?:אז |האם )?(?:(?:זה|זו) (?:בסדר|מתאים(?: לי| לה| לו)?|אפשרי|מסתדר|טוב|מסוכן|בעיה|בעייתי|מפריע|בטוח)|(?:זה )?(?:אפשר|מותר)(?: לי| לה| לו)?)\s*\?")
_BRANCHES = rx(r"(?:עוד|איזשהו|כמה|איזה) סני(?:ף|פים)(?![א-ת])|(?<![א-ת])סני(?:ף|פים) (?:אחר(?:ים)?|נוס(?:ף|פים)|(?:יותר )?קרוב(?:ים)?|לידי|ליד|ב[א-ת]{3,})|(?:יש|אין) (?:לכם )?(?:גם )?סני(?:ף|פים)(?![א-ת])")
_ROBOT = rx(r"(?<![א-ת])(?:רובוט|בוט|מכונה|מחשב|הקלטה|מוקלטת?|בינה מלאכותית|דיגיטלית?|אוטומטית?)(?![א-ת])")
_PERSON = rx(r"(?<![א-ת])(?:בן אדם|בת אדם|בנאדם|אדם|אנושית?|אמיתית?|מישהו|מישהי|נציגה?)(?![א-ת])")
_TILL = rx(r"^(?:ו|אז |אוקיי,? )*(?:עד מתי|עד איזו שעה|עד איזה שעה|ממתי|מאיזו שעה|מאיזה שעה|מתי (?:פותחים|סוגרים|נפתח|נסגר))[\s?.!]*$")
_WHICH_DAY = rx(r"(?<![א-ת])(?:ו?[בל]|ו)?(?:יום )?(ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת|מחר|מחרתיים|היום|חג|חגים|מוצאי שבת|בוקר|ערב|צהריים|לילה)(?![א-ת])")
_BEFORE_NUMBER = re.compile(r"\d|(?<![א-ת])אפס(?![א-ת])")
_WILL_WAIT = rx(r"(?<![א-ת])(?:מחכה|אחכה|ממתינה?|אמתין)(?![א-ת])|(?<![א-ת])(?:תברר[יו]?|תבדוק|תבדק[יו]|תעדכנ[יו]|תעדכן|תחזור|תחזר[יו])(?![א-ת])|(?:תגיד[יו]?|תודיע[יו]?) לי (?:כש|מתי|ברגע|אחרי)|"
               r"מתי (?:תחזרו|תחזור|תחזרי|תדע[וי]?|אדע|נדע|אקבל|זה יהיה|תהיה)")
_GO_ON = rx(r"^(?:כן|בטח|ברור|יש|האמת שכן|כן האמת)[\s.,!]*$")
_YEARLY = rx(r"(?:ל|ב)(?:כל ה?)?שנה(?: שלמה| שלימה)?(?![א-ת])|(?:כל|לאורך|במשך) (?:כל )?ה?(?:שנה|תקופה|תקופת)(?![א-ת])|12 חודשים")      # "כמה זה יעלה לי לשנה?"
# "מתי אפשר להביא אותו?": ההצעה של השעות היא התשובה
_WHEN_TO_COME = rx(r"(?<![א-ת])(?:מתי|לאיזה יום|באיזה יום|באיזו שעה|באיזה שעה)(?: [א-ת]+){0,2} (?:אפשר|יכולה?|יכולים|נוכל|אוכל|כדאי|תוכלו|מקבלים|פנוי|פנויים|יש)(?![א-ת])")
_HOW_BOUND = rx(r"(?:כמה זמן|עד מתי|עדיין|עוד)(?: [א-ת]+){0,2} (?:מחויב|מתחייב|נעול|קשור)")
_ASKED_WHEN = rx(r"(?<![א-ת])ו?(?:מתי|לאיזה תאריך)(?! (?:כדאי|נדבר|נוח|לחזור|שנחזור))[^?.!]*\?\s*$")
_EVERY_PRICE = rx(r"כל ה?(?:מחירים|מסלולים|חבילות|אפשרויות)(?![א-ת])|מחירון|(?:מחיר|מחירים|עולה|עולים)(?! כולל)(?: (?!כולל)[א-ת]+){0,3} (?:ל|את )?כל (?:דבר|אחד|אחת|מה)(?![א-ת])")
_SIZE = rx(r"(?<![א-ת])(?:[הבל]|של ה)?(חבילה|מסלול|מנוי|תוכנית|תכנית|אופציה|אפשרות)(?: של[א-ת]+)? (?:הכי |היותר )?(?:ה?((?:בסיסי|רגיל|קטנ|קטן|פשוט|זול)(?:ה|ת|ית)?)|ה?(?:גדול|מתקדמ|מתקדם|יקר|מהיר|חזק|מלא|פרימיום)(?:ה|ת)?)(?![א-ת])")
_DAY_PART = re.compile(r"(?:לפנות בוקר|לפנות ערב|אחרי? ה?צהריי?ם|אחה\"צ|ב?ה?(?:בוקר|צהריי?ם|ערב|לילה))")
_WHAT_ABOUT = rx(r"(?<![א-ת])מה (?:לגבי|עם|בנוגע ל)")
_MOVE = rx(r"צריכה? (?:קצת |כבר )?(?:לזוז|לרוץ|ללכת)[\s.!]*$")
_WHICH_PLAN = rx(r"איז(?:ה|ו) (?:תוכנית|מסלול|חבילה|מנוי|מוצר|שירות)(?: [א-ת]+){0,3} (?:מדברים|מדובר|מדברת?|הכוונה|התכוונת)(?![א-ת])")
_TOPIC = rx(r"(?<![א-ת])(?:על|לגבי|בקשר ל|בנוגע ל|בעניין) ?(?P<what>[א-ת].*)$")
_FOCUSED = rx(r"(?:משהו|דברים|פרטים|תשוב(?:ה|ות)|מידע|הסבר) (?:קצת |עוד |הרבה |טיפה )*יותר (?:ממוקד|ספציפי|מפורט|מדויק|ברור)(?:ים|ת|ות|ה)?(?![א-ת])")
_TOLD_PRICE = rx(r"כמה (?:זה )?(?:אמרת|אמרתם|היה)")
_AND_IF = rx(r"^(?:(?:אוקיי|אוקי|טוב|סבבה|הבנתי|אה+)[,. ]+)?(?:ו?אם |ו?מה (?:עם|לגבי|אם|בנוגע) |ו(?=[א-ת]))")
_WORN = rx(r"מתאי(?:ם|מה|מים)|[תנ]תאים|להתאים|נתאם")          # מילה שחוקה: פעם אחת בשיחה היא בסדר, בפעם השלישית שומעים אותה
_BOOKING = rx(r"פנוי(?:ה|ים|ות)?|תור(?:ים)?|מקום|מועד(?:ים)?|מתי|באיזו שעה|להגיע|לבוא|לקפוץ|לקבוע|להיפגש|נפגש|משהו|ו?מה (?:עם|לגבי|בנוגע)")      # שאלה על זמן פנוי, ולא סתם שאלה שיש בה שעה
_AVAILABLE = rx(r"(?:יכולה?|פנויה?|מגיעה?|נוח לי|מסתדר לי|מתאים לי|אפשרי לי) (?:[א-ת]+ )?(?:רק |לי )?(?:ב|אחרי|אחה)|רק (?:ב|אחרי )(?:בקרים|בוקר|ערב|ערבים|צהריים|יום|ימי|סוף|אמצע|ה?עבודה)")


_DO_YOU = rx(r"(?<![א-ת])(?:אתם|יש לכם|יש אצלכם)(?![א-ת])")      # "אתם עושים טסט?": גם זה משהו שבאים בשבילו
# "עורך דין" ו"תביעה" הם איום אצל כל עסק, חוץ ממי שזו העבודה שלו: משרד עורכי דין, סוכנות ביטוח
_LEGAL = rx(r"(?<![א-ת])(?:עורכי? דין|עורך דין|עורכת דין|עו[\"״]ד|תביעה|תביעות)(?![א-ת])")

_FIRM_PRICE = rx(r"(?:מתחייב(?:ים|ת)?|מחויבים|עומדים|בטוחים) (?:ל|ב|על )?(?:ה)?מחיר|(?:ה)?מחיר (?:הזה )?(?:הוא )?(?:סופי|מובטח|לא (?:ישתנה|משתנה|יעלה))|(?:זה|הוא) (?:ה)?מחיר (?:ה)?סופי")
_DIET = rx(r"(?:בלי|ללא) (?:גלוטן|חלב|לקטוז|ביצים|אגוזים|בוטנים|סוכר|קמח)|טבעוני(?:ת|ים|ות)?(?![א-ת])|פרווה(?![א-ת])")
_BUDGET_IS = rx(r"ה?תקציב(?: שלי| שלנו)?(?: הוא| זה)? (?:עד |בערך |סביב |בסביבות )?(?:\d|שני|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|מאה|מיליון|אלף|אלפיים|מאתיים|חצי)")
_NOWADAYS = rx(r"(?:מתנהל|עובד(?:ים|ת)?|משתמש(?:ים|ת)?|משלמ(?:ים|ת)?|משלם|מה יש|איך|אצל מי)[^.?!]* היום\?")
_IN_BETWEEN = rx(r"(?P<who>אתם|אתן|אצלכם|אפשר) (?:בכלל|בעצם|אולי|במקרה)(?= [א-ת])")
_HOW_MUCH = rx(r"^(?:[א-ת]+, )?כמה (?!זמן|אנשים|ימים|שעות|פעמים|מקומות|שיעורים|יש|אתם|אפשר)")
_JUST_CHECKING = rx(r"(?:רק|סתם) (?:בדקתי|שאלתי|ביררתי|רציתי לדעת|התעניינתי)")
_AS_QUESTION = {"go", "human", "price_question", "discount", "send", "cancel", "trust"}      # מה שאפשר לומר גם כשאלה: "אז מה עושים עכשיו?"
_REACTS = {"refuse", "think", "human", "trust", "cancel", "busy_now", "price", "consult", "later", "fixed", "not_fixed", "stuck"}      # גם במקום לענות על שאלה
_NEAR = 4.5             # כמה עובדה צריכה להיות קרובה לשאלה כדי לומר אותה כשאין תשובה מדויקת


class Director(AfterSale, Fixing, Facts, Hello, Heart, Advice, Orders, PriceList, Range, Usual, Safety, Line, Details, Visits, Company, Notes, Outbound, Sales, Retention, Money, Support, Service):
    def __init__(self, business: Business, store: Any, call_id: str, direction: str = "inbound", mode: str = "auto",
                 now=datetime.now, seed: int | None = None):
        self.b, self.store, self.call_id, self.direction, self.now = business, store, call_id, direction, now
        self.guard_text = written(business)
        self.offered = " ".join([*business.facts(), business.about, business.pitch, business.cancel_policy, *business.arguments.values()])      # מה שהעסק מבטיח, בלי צעדי התקלות
        self.know = Knowledge(business.facts(), [(q, a) for q, a in business.faq], business.policies)
        self.vocabulary = set(tokens(" ".join(business.facts())))
        words = [(set(tokens(f"{p.name} {' '.join(p.match)}")), set(tokens(f"{p.name} {' '.join(p.match)} {p.fits} {p.details}"))) for p in business.products]
        names = [set(tokens(p.name)) - COMMON for p in business.products]
        self._named_by = {w for own in names for w in own if 2 * sum(w in x for x in names) <= max(2, len(names))}      # "לק", "צבע": מי שאמר את זה כבר אמר למה הוא בא
        self._told_apart = {w for i, (own, _) in enumerate(words) for w in own if not any(w in every for j, (_, every) in enumerate(words) if j != i)}      # המילים שמבדילות בין השירותים
        self._things = set(tokens(" ".join([*(f"{p.name} {p.fits} {' '.join(p.match)}" for p in business.products), *(" ".join(match) for match, _ in business.needs),
                                            *(f"{p.name} {' '.join(p.match)}" for p in business.problems), *(q for q, _ in business.faq if _DO_YOU.search(q))])))      # מה שבאים בשבילו
        self._legal = bool(_LEGAL.search(" ".join((business.category, *business.facts()))))
        self.field = set(tokens(trade(business.kind)))      # מה שמבקשים אצל עסק מהסוג הזה, גם אם בעל העסק עוד לא כתב את זה
        self.trade = set(tokens(" ".join([business.category, *business.discovery, *(q for q, _ in business.faq), *(f"{p.name} {p.fits} {p.details} {' '.join(p.match)}" for p in business.products),
                                          *(f"{p.name} {' '.join(p.match)} {' '.join(x.ask or x.action for x in p.steps)}" for p in business.problems)])))      # המילים של התחום
        noun = (re.findall(r"[א-ת]+", str(business.calendar.get("what", ""))) or [""])[0] if business.goal in ("book", "lead") else ""
        self._ours = rx(rf"{noun[:-1]}(?:{noun[-1]}|{noun[-1].translate(_FINALS)}(?:ות|ים))|הזמנה") if noun and not signals.BOOKED.search(f"יש לי {noun}") else None
        self.clinic = bool(_CLINIC.search(f"{business.name} {business.category}"))      # מי שכואב לו מתקשר לשם בשביל תור, ולא בשביל שיחה
        self.fixes = fixes(business, self.clinic)
        own = kinds().get(business.kind)
        self._does = rx(own.does) if own and own.does else None
        self.books = business.goal == "book" or business.goal == "lead" and bool(business.calendar.get("what"))      # קובעים אצלם מועד, גם כשעוד לא כתבו שעות
        self._answers_us = False                             # המשפט האחרון שלנו היה שאלת בירור
        self.rng = random.Random(seed if seed is not None else call_id)
        self.s = State(mode="" if mode == "auto" else mode)
        if direction == "outbound" and not self.s.mode:
            self.s.mode = "sales"
        self.last_reply = ""
        self.reason = ""                                    # למה מתקשרים ללקוח הזה, אם זה לא הסיבה הקבועה של העסק
        self.callee = ""                                    # למי התקשרנו, גם אם ענה מישהו אחר
        self._echo, self._given = "", set()
        self.caller: str | None = None                      # המספר שבקו, להבדיל ממספר שנמסר בעל פה
        self.said: list[str] = []
        self.openers: list[str] = []                        # במה נפתחו התשובות האחרונות, כדי שהבאה תיפתח אחרת
        self._shown: set[str] = set()                       # דוגמאות סגנון שהמודל כבר ראה בשיחה הזאת
        self._worn = False                                  # כבר נאמר "מתאים"
        self.partial = False                                # חלק מדברי הלקוח לא נשמע
        self._agreed = 0                                    # באיזה תור אמר את שמו במקום "כן"
        self._replied = 0                                   # באיזה תור ענינו לאחרונה על שאלה
        self._used: dict[str, int] = {}
        self._last: dict[str, str] = {}                     # הניסוח האחרון שנבחר, כדי שלא יחזור מיד
        self._given: set[str] = set()                       # פרטים שהלקוח מסר בתור הזה
        self.ready: Callable[[str], bool] | None = None      # האם משפט כבר מוקלט. נקבע רק כשההקראה איטית
        self.alone = False                                  # אין מודל שפה: מה שלא הובן צריך לברר עם הלקוח
        self.heard = sense.Reading()                        # מה המאגר אומר על התור הזה, כשהכללים לא בטוחים
        self._turn: tuple[str, set[str], tuple] | None = None      # נקודת החזרה, אם המודל הבין אחרת

    # ------------------------------------------------------------ עזרים

    def _pick(self, key: str, options: list[str]) -> str:
        """כשיש כמה ניסוחים הם מתחלפים, כדי שהסוכן לא יחזור על עצמו. אחרי שתי שאלות ברצף מבקשים בלי סימן שאלה, אם נכתב ניסוח כזה."""
        if self.s.asks_in_row >= 2:
            options = [x for x in options if not x.rstrip().endswith("?")] or options
        i = self._used.get(key, self.rng.randrange(len(options)) if len(options) > 1 else 0)
        if len(options) > 1 and self._last.get(key) == options[i % len(options)]:      # הרשימה התקצרה, ויצא אותו ניסוח פעמיים ברצף
            i += 1
        self._used[key], self._last[key] = i + 1, options[i % len(options)]
        return options[i % len(options)]

    def line(self, key: str, **kw: Any) -> str:
        """משפט מוכן, מתוך השורות של העסק או מתוך ספר השיחה הכללי."""
        if key == "ack" and self._heavy():
            key = "ack_plain"                                # "מעולה!" למי שהאינטרנט שלו נפל נשמע כמו מישהו שלא הקשיב
        options = self._wordings(key)
        if self.ready and len(options) > 1:                  # מחשב חלש: בין ניסוחים שווים, עדיף אחד שכבר מוקלט ונשמע מיד
            options = [x for x in options if x != self._last.get(key) and self.ready(self.fill(x, **kw))] or options
        return self.fill(self._pick(key, options), **kw)

    def _wordings(self, key: str) -> list[str]:
        options = self.b.lines.get(key) or LINES[key]
        return [options] if isinstance(options, str) else options

    def _asked(self, *keys: str) -> bool:
        """האם אחת השאלות האלה נשאלה ממש עכשיו. "כן" הוא תשובה למה ששאלנו, ולא להצעה שנאמרה לפני שתי שאלות."""
        return any(" ".join(fill(v, self.b.agent.gender, g).split()) in self.last_reply for k in keys for v in self._wordings(k) for g in (None, MASC, FEM))

    def _heavy(self) -> bool:
        """שיחה שבה שמחה לא במקום: תקלה, תלונה, ביטול."""
        return self.s.mode in ("support", "retention") or bool(self.s.tries.get("upset") or self.s.tries.get("calm"))

    def fill(self, text: str, **kw: Any) -> str:
        cheap = self.b.cheapest
        base = {"business": self.b.name, "agent": self.b.agent.name, "name": self.s.name or "",
                "cheapest": f"{cheap.name} ב-{_num(cheap.price)} ₪" if cheap and cheap.price else (cheap.at if cheap else "האפשרות הבסיסית")}
        return " ".join(fill(text, self.b.agent.gender, self.s.address, **{**base, **kw}).split())

    def act(self, kind: str, **data: Any) -> None:
        self.s.actions.append({"kind": kind, **data})

    def calendar(self) -> Calendar:
        table, config = self._one_for_all(), self.b.calendar
        if own := self._own():                               # לניקוי יש משך משלו, והוא מתחיל באותן שעות
            config = {**config, "every": config.get("every") or config.get("minutes", 60), "minutes": own.minutes, "what": own.name}
        return Calendar(config, self.store.taken(self.b.id, heads=not table), need=1 if table else self.s.people)

    @staticmethod
    def _means(text: str, word: str, verdict: bool | None = None) -> bool:
        """האם הלקוח אמר את זה: "כן" ו"לא" לפי המשמעות, וכל ביטוי אחר לפי שורשי המילים, בלי שלילה לפניו."""
        if word in ("כן", "לא"):
            return verdict is (word == "כן")
        have = [stem(_DIGIT.get(w, w)) for w in re.findall(r"[א-ת]+|\d+|\.", text)]
        want = [stem(w) for w in re.findall(r"[א-ת]+", word)]
        for i in range(len(have) - len(want) + 1):
            if have[i:i + len(want)] == want:
                return not (i and have[i - 1] == "לא" and want[0] != "לא")
        return False

    def focus(self, text: str) -> None:
        """על איזה מוצר מדברים. רק כשהוזכר אחד מהם, לא כשהוצגה רשימה."""
        words = set(tokens(text))
        named = [p for p in self.b.products if (t := set(tokens(p.name))) and t <= words]
        named = [p for p in named if not any(set(tokens(p.name)) < set(tokens(o.name)) for o in named)]
        if not named:                                        # "מה מקבלים ב-99?": גם מחיר הוא שם
            told = set(number_words(text))
            named = [p for p in self.b.products if p.price and p.price in told]
        if len(named) == 1:
            self.s.focus = named[0].id

    def _needs(self, text: str) -> list[str]:
        """מה שהעסק רוצה שלקוח כזה ישמע: "הגב שלי הרוס" ← איך השירות עוזר לגב."""
        return [say for match, say in self.b.needs if any(self._means(text, m) for m in match)][:2]

    def _why(self) -> str:
        """למה מתקשרים: הסיבה של השיחה הזאת, ואם לא נכתבה אז הסיבה הקבועה של העסק."""
        reason = (self.reason or self.b.outbound_reason).strip()
        return reason if not reason or reason[-1] in ".!?" else f"{reason}."

    def _lead(self, status: str, notes: str = "") -> None:
        s = self.s
        interest = "; ".join(dict.fromkeys(x for x in (s.topic, *(a for _, a in s.learned if a not in (s.topic or ""))) if x))
        self.store.save_lead(self.b.id, self.call_id, self.now(), phone=s.phone, name=s.name, email=s.email,
                             status=status, interest=interest[:300], notes=notes)

    # ------------------------------------------------------------ פתיחה

    def _notice(self) -> str:
        """הגילוי הנאות על ההקלטה, מוכן להצטרף למשפט. ריק אם העסק לא מקליט."""
        if not self.b.compliance.get("recording", True):
            return ""
        return " " + self.line("notice_outbound" if self.direction == "outbound" else "notice_inbound")

    def opening(self, previous: dict | None = None) -> str:
        s = self.s
        if self.direction == "outbound":
            if s.name:                                      # "היי, דנה?" ורק אחרי שהיא עונה אומרים מי מתקשר ולמה
                self.callee, s.waiting = s.name, "who"
                return self.line("greeting_check", name=s.name.split()[0])
            return self.line("greeting_outbound", notice=self._notice(), reason=self._why())
        if previous and previous.get("name"):
            s.name = s.name or previous["name"]
            s.gender = s.gender or previous.get("gender") or name_gender(previous["name"])
            return self.line("greeting_returning", notice=self._notice(), name=previous["name"].split()[0])
        return self.line("greeting_inbound", notice=self._notice())

    def spoke(self, text: str) -> None:
        """מה שהסוכן אמר בתור הזה, בין אם זה משפט מוכן ובין אם ניסח אותו המודל."""
        s = self.s
        self.last_reply = text
        if not s.waiting and not s.callback and s.mode in ("", "sales", "service") and _WHEN_TO_CALL.search(re.split(r"(?<=[.!?])\s+", text.strip())[-1]):
            s.waiting = "callback"                           # המודל שאל בעצמו מתי לחזור. התשובה צריכה להירשם, ולא להישאר בשיחה
        s.asks_in_row = s.asks_in_row + 1 if text.rstrip().endswith("?") else 0
        self.openers = [*self.openers, *(m[1] for x in re.split(r"(?<=[.!?])\s+", text) if (m := _OPENER.match(x)))][-5:]
        self._worn = self._worn or bool(_WORN.search(text))
        s.told |= set(tokens(text))
        s.spoken += [x for x in _sentences(text) if len(x.split()) >= _LONG]
        s.asked += [q for q in self.b.discovery if q not in s.asked and self.fill(q) in text]      # נשמעה, גם אם רק כי המודל לא שאל בעצמו
        told = set(number_words(text))
        s.priced += [p.id for p in self.b.products if p.id not in s.priced and (p.price in told if p.price else p.free and (p.spoken in text or p.at in text))]

    def _we_asked(self) -> bool:
        """האם המשפט האחרון שלנו היה שאלת בירור של העסק."""
        return self._answers_us

    def _told(self, text: str, share: float = 0.8) -> bool:
        """האם את רוב זה כבר אמרנו בשיחה."""
        words = set(tokens(text))
        return len(words & self.s.told) > share * len(words)

    def mark(self) -> tuple:
        """נקודת חזרה, למקרה שהתור הבא יתבטל."""
        return copy.deepcopy(self.s), self.last_reply, len(self.said), dict(self._used), list(self.openers), set(self._shown), self._worn

    def back(self, mark: tuple) -> None:
        """חוזרים לנקודה ההיא. מה שלמדנו בינתיים על מין הלקוח נשאר."""
        gender, voice = self.s.gender, self.s.voice_gender
        s, self.last_reply, said, used, openers, shown, self._worn = mark
        self.s, self._used, self.openers, self._shown = copy.deepcopy(s), dict(used), list(openers), set(shown)
        self.s.gender, self.s.voice_gender = gender, voice
        del self.said[said:]

    # ------------------------------------------------------------ תור

    def plan(self, text: str) -> Plan:
        s = self.s
        s.turn += 1
        self.partial = "…" in text
        self.said.append(text)
        text = _IN_BETWEEN.sub(r"\g<who>", text)                     # "בשישי אתם בכלל עובדים?"
        if _NOWADAYS.search(self.last_reply):                # "איך זה מתנהל אצלכם היום?" "היום באקסל": זה לא מועד
            text = re.sub(r"^היום (?=ב?[א-ת]{4,})", "", text)
        if s.meant and (plan := self._now_clear(text)):
            return plan
        self.focus(self.last_reply)
        self.focus(text)
        self._answers_us = any(q and self.fill(led(q)) in self.last_reply for q in (s.asking, *self.b.discovery))
        text = signals.without_denied(text)
        if self._names_it(text) and not s.waiting and s.mode in ("", "sales") and not s.pitched and not s.asking:
            text = f"אני רוצה {text}"
        sig = self._detect(text)
        # חירום קודם לאיסוף פרטים, למודל, למילות גישור ולתגובות כמו "מזל טוב".
        if danger := self._danger(text, sig):
            self.heard, self._turn = sense.Reading(), None
            return danger
        if s.turn == 1:
            sig.discard("repair")                            # "כבר ביקשתי לבטל לפני שבועיים": זה לא משהו שפספסנו בשיחה הזאת
        if s.mode in ("", "sales", "service") and "repair" not in sig:
            sig = signals.wish(text) or sig
        s.other = s.other or "another" in sig and "obj:consult" not in sig
        if "suits" in sig and not s.waiting and s.stage not in ("match", "close"):
            sig.add("question")                              # "אמא שלי בת שבעים זה מתאים לה". אחרי המלצה, "זה מתאים לי" הוא הסכמה
        if self._about_hours(text) != text:
            sig.add("question")                              # "ובערב חג", אחרי ששאל אם פתוח מחר
        if sig & {"bye", "leaving"} and _MOVE.search(text) and self._we_asked():
            sig -= {"bye", "leaving"}                        # "מה מביא אותך לפילאטיס?" "אני צריך לזוז"
        if "bye" in sig and _JUST_THAT.match(text) and self.last_reply.rstrip().endswith("?") and "עוד משהו" not in self.last_reply[-40:]:
            sig -= {"bye"}                                   # "להפעיל לך את זה?" "כן, זה מה שרציתי לדעת"
        self.heard = self._read(text, sig)
        sig = sense.apply(self.heard.sure, sig)
        self._turn = text, sig, self.mark()
        self._learn(text, sig)
        return self._make_sure(text, sig) or self._next_move(text, sig)

    def _make_sure(self, text: str, sig: set[str]) -> Plan | None:
        """לא ברור מה הוא אמר, ואין מודל שיכריע. במקום להמשיך כאילו כלום, שואלים אותו: זה דורש עוד מחשבה, או שהמחיר קצת גבוה?"""
        s, ways = self.s, LINES["meant"]
        if not (self.heard.near or self.heard.lost) or s.waiting or sense.clear(sig) or s.turn - s.tries.get("meant_at", -9) < 3 or s.tries.get("meant", 0) >= 3:
            return None
        if "question" in sig and self.know.answer(text):      # יש מה לענות לו
            return None
        if s.turn == 1 or s.stage == "wrap" or self._given or self._does and self._does.search(text):      # הוא אומר מה הוא צריך, או מוסר פרט שביקשנו
            return None
        near = [m.key for m in self.heard.near if m.key in ways]
        if self.heard.near and self.heard.near[0].key not in ways or "question" in sig and not set(near[:1]) & _AS_QUESTION:
            near = []
        answers = self._we_asked() or s.mode in ("retention", "service", "support") and self.last_reply.rstrip().endswith("?")
        if answers and not (near and near[0] in _REACTS and len(text.split()) > 2):      # אולי זו פשוט התשובה שלו לשאלה שלנו
            return None
        if not near and ("question" in sig or len(text.split()) < 3 or not self.heard.lost or s.tries.get("poor") or set(s.moments) & {"hard", "pain", "loss", "split"}):      # "הוא מקיא קצת": ממשיך לתאר, וזה ברור
            return None
        s.meant = (text, *near) if near else ()
        s.tries["meant"], s.tries["meant_at"] = s.tries.get("meant", 0) + 1, s.turn
        return Plan(scripted=self.line(("meant_open", "meant_one", "meant_two")[len(near)], **dict(zip(("one", "two"), (self.fill(ways[k]) for k in near), strict=False))))

    def _now_clear(self, text: str) -> Plan | None:
        """הוא ענה למה התכוון. חוזרים למשפט המקורי שלו, והפעם יודעים מה הוא אומר."""
        s = self.s
        before, *keys = s.meant
        s.meant = ()
        words = re.findall(r"[א-ת]+", text)
        sig = signals.detect(text)
        if len(words) > 8 or sense.clear(sig):               # אמר את זה עכשיו ברור יותר, וזה מה שקובע
            return None
        match = [k for k in keys if set(tokens(self.fill(LINES["meant"][k]))) & set(tokens(text))]
        if len(match) == 1:
            key = match[0]
        elif re.search(r"(?<![א-ת])(?:השני|השנייה|האחרון|הדבר השני)(?![א-ת])", text) and len(keys) > 1:
            key = keys[1]
        elif "yes" in sig or re.search(r"(?<![א-ת])(?:הראשון|הראשונה|בדיוק|נכון)(?![א-ת])", text):
            key = keys[0]
        elif "no" in sig and len(keys) > 1 and len(words) <= 2:
            key = keys[1]
        elif "no" in sig and len(words) <= 2:
            return Plan(scripted=self.line("repair_ask"))
        else:
            return None
        self.heard = sense.Reading(sure=sense.MOVES[key])
        sig = sense.apply(self.heard.sure, self._detect(before))
        self._turn = before, sig, self.mark()
        self._learn(before, sig)
        return self._next_move(before, sig)

    def _detect(self, text: str) -> set[str]:
        """"להזמין שולחן" במסעדה ו"לתאם סיור" אצל קבלן הם "לקבוע תור": הכללים מכירים תור, והעסק קורא לזה בשם אחר."""
        plain = self._ours.sub(lambda m: re.sub(r"[א-ת]+$", lambda w: re.match(r"[ובלהמש]*?(?=[א-ת]{4})", w[0])[0] + "תור", m[0]), text) if self._ours else text
        sig = signals.detect(_LEGAL.sub("ייעוץ", plain) if self._legal else plain)
        # בתמלול מהיר "כמה עולה שיעור" נשמע לפעמים "כמה על השיעור".
        if re.search(r"(?:^|\s)כמה על ", text) and self._named(text, sure=True):
            sig = sig | {"question", "price_question"}
        if _HOW_MUCH.match(text) and "price_question" not in sig and self._named(text):      # "כמה תספורת?"
            sig = sig | {"question", "price_question"}
        if self.s.owed and not self.s.pitched and _JUST_CHECKING.search(text):      # "לא תודה, רק בדקתי", כשהבטחנו לו תשובה
            sig = sig - {"obj:not_interested", "no"} | {"leaving"}
        if "my_thing" in sig:                                # "המזגן שלי מטפטף": אצל טכנאי הוא לא לקוח קיים, אלא מי שמחפש תיקון
            sig = sig - {"my_thing", *(["existing"] if self.fixes else [])}
        if self.b.problems and "support" in self.b.modes and not sig & {"price_question", "discount", "buy", "promo", "what_offer", "obj:competitor", "cancel"} and not signals.IF.search(text) \
                and (any(len(m.split()) > 1 and self._means(text, m) for p in self.b.problems for m in p.match)
                     or "question" not in sig and not self.s.waiting and not self._needs(text) and not find_when(text, self.now()) and self._find_problem(text) and (WRONG.search(text) or _GAVE_UP.search(text))):
            sig.add("problem")                               # "האוטו לא מניע": העסק כתב את זה אצל התקלות שלו
        if _QUOTED.search(text) and any(n >= 20 for n in number_words(text)) and not sig & {"existing", "billing", "cancel"} and not find_phone(text):
            sig = sig - {"price_question", "existing", "obj:price", "obj:competitor"} | {"obj:cheaper"}      # "אתם יקרים, המוסך השני אמר לי 400": זה דבר אחד, ולא שתי התנגדויות
        if (self.clinic or self.s.tries.get("poor")) and "nervous" not in sig and signals.anxious(text):
            sig = sig - {"obj:time", "obj:later"} | {"nervous"}      # "אני בלחץ, זה בקדמת הפה"
        if "obj:later" in sig and not self.s.waiting and _ASKED_WHEN.search(self.last_reply) and not signals.PUT_OFF.search(text):
            sig = sig - {"obj:later"}                        # "ומתי נכנסים?" "בחודש הבא": ענה לנו, ולא דחה אותנו
        if self.fixes and "return_item" in sig and not _FROM_US.search(text):
            sig = sig - {"return_item"}                      # "צריך להחליף שקע": זה תיקון, ולא החלפה של מה שקנה
        if _HOW_IT_WORKS.search(text):
            sig = sig - {"obj:not_interested", "obj:no_need", "no", "firm_no"} | {"question"}
        if self.books and _CAN_I.match(re.split(r"[,.] ", plain)[-1]) and "visit_have" not in sig and find_when(text, self.now()) and self.s.tries.get("hours") != self.s.turn - 1:      # "אפשר מחר?"
            sig |= {"buy", "when"}
        if self.books and self._only_the_booking(text, plain, sig):
            sig = sig | {"buy", "when"}
        if self.b.goal == "order" and self.s.mode in ("", "sales", "service") and (heard := self._hears_item(text, sig)):
            sig.add(heard)                                   # "תביא לי שני גלקסי" הוא הזמנה, ו"אני מחפש אייפון" הוא עניין במוצר
        elif self._picks(text, sig):
            sig = sig | {"buy"}                              # "אני רוצה סיב 1000": כבר בחר. לא חוקרים אותו
        return sig

    def _only_the_booking(self, text: str, plain: str, sig: set[str]) -> bool:
        """"שולחן בשביל חמישה, מחר בשמונה", "טיפול קטן ביום ראשון": בלי "אני רוצה", וברור מה הוא רוצה."""
        if sig - {"question", "when", "yes", "mood:happy", "greeting_only"} or self.s.booked or self.s.waiting or _ALREADY.search(text) or not find_when(text, self.now()):
            return False
        if (hit := topic_of(text)) and hit[0].key == "hours":      # "אתם עובדים בשבת?"
            return False
        about = _TIME_WORDS.sub(" ", text)
        if tokens(about) and self.know.answer(about).startswith("כן"):      # "טסט מחר", כשכתוב "אתם עושים טסט?" "כן"
            self.s.topic = self.s.topic or " ".join(about.split()).strip(" ,.?!")
            return True
        return len(text.split()) <= 12 and bool(re.search(r"(?<![א-ת])[בהול]?תור(?![א-ת])", plain) or how_many(text) or set(tokens(text)) & set(tokens(self.b.category))
                                              or any(m.one and not m.one.addon for m in mentions(self.b.products, text)))

    def _read(self, text: str, sig: set[str]) -> sense.Reading:
        """כשהכללים לא בטוחים, משווים למאגר המשפטים. "כן" ו"לא" ושם או מספר שביקשנו מובנים מההקשר, ולא משם."""
        words = len(re.findall(r"[א-ת]+", text))
        if sense.clear(sig) or not words or words <= 2 and sig & {"yes", "no", "greeting_only"} or self.s.waiting in ("who", "phone_ok", "info") \
                or self.s.waiting in ("name", "phone") and (words <= 3 or find_phone(text)):
            return sense.Reading()
        if "question" in sig and (hours_answer(self.b.calendar, text, self.now()) or self.know.answer(text) or self._is_usual(text)):
            return sense.Reading()                          # שאלה שיש עליה תשובה מוכנה
        if self._names_it(text) or words <= 4 and not self.s.waiting and _ASKED_WHEN.search(self.last_reply) and find_when(text, self.now()) and not signals.PUT_OFF.search(text):
            return sense.Reading()                          # "תספורת גברים": אמר בדיוק מה הוא רוצה
        if self.s.stage == "steps" and self._on_step(text):
            return sense.Reading()                          # "יש שם נורה אדומה": ענה על מה ששאלנו בצעד
        r = sense.read(text, self.s.mode, sig, alone=self.alone)
        if r.sure and r.sure.key in ("busy", "busy_now", "far", "later", "tried", "competitor") and "question" not in sig and self._meant(text):
            return sense.Reading()                          # "אני עובד מהבית כל היום בזום": זה מה שהוא צריך, ולא חוסר זמן
        if r.sure and (r.sure.key == "problem" and self.fixes or r.sure.key in ("no_money", "tried", "problem", "burned") and self._does and self._does.search(text)):
            return sense.Reading()                          # "יש לי נזילה" אצל אינסטלטור ו"פיטרו אותי" אצל עורך דין: בשביל זה הוא התקשר
        if r.sure and r.sure.key in ("price", "no_money") and _BUDGET_IS.search(text):
            return sense.Reading()                          # "התקציב שלי שני מיליון": נתון, ולא תלונה על המחיר
        if r.sure and r.sure.key == "when" and "question" in sig and not _BOOKING.search(text):
            return sense.Reading(options=(r.sure, *(sense.MOVES[k] for k in ("question", "story"))))     # "יש ריקוד לילדים אחר הצהריים?" שואלת על ריקוד
        return r

    def _names_it(self, text: str) -> bool:
        """כל מה שאמר הוא שם של משהו שאנחנו מציעים: "לק ג'ל", "הובלת דירה". ככה הרבה אנשים מתחילים שיחה."""
        said = set(re.findall(r"[א-ת]+", text))
        return 0 < len(said) <= 6 and "?" not in text and any(said <= (name := set(re.findall(r"[א-ת]+", p.name))) and 2 * len(said) >= len(name) for p in self.b.products)

    def _unclear(self, sig: set[str]) -> bool:
        """האם כדאי לשאול את המודל מה הלקוח עשה."""
        return bool(self.heard.options) and not sense.clear(sig)

    def _next_move(self, text: str, sig: set[str]) -> Plan:
        if self._agreed == self.s.turn:                      # "שנקבע?" "מוטי."
            sig = sig | {"buy"}
        plan = self._not_again(self._decide_move(text, sig), text, sig)
        plan.scripted = one_opener(plan.scripted)
        if plan.ask and self.s.asks_in_row >= 2 and plan.scripted and not plan.ask.rstrip().endswith("?") and not sig & {"question", "price_question"}:
            plan.scripted, plan.ask = f"{plan.scripted} {plan.ask}", ""      # זו כבר לא שאלה. "הבנתי בדיוק מה צריך." לבד משאיר אותו תלוי באוויר
        bare = plan.scripted and len(plan.scripted.split()) <= 3 and not plan.lead and not plan.note      # "אוקיי, הבנתי." ושתיקה: הוא לא יודע מה עכשיו
        if plan.ask and self.s.asks_in_row >= 2 and not (bare and self.s.asks_in_row < 5):             # שתי שאלות ברצף, ואז נקודה. מי ששואל בסוף כל משפט נשמע כמו טופס
            plan.later, plan.ask, plan.open = plan.ask, "", True
        plan.filler = plan.filler or self._filler(sig)
        self._react(plan, sig)
        return plan

    def _and_also(self, plan: Plan, parts: list[str], booked: Slot | None) -> None:
        """"מחר בשמונה, יש אצלכם חניה?": הוא גם התקדם וגם שאל. שאלה שנשארת בלי תשובה נשמעת כמו מי שלא מקשיב."""
        if self._replied == self.s.turn or plan.note or plan.end or plan.transfer or not plan.scripted:
            return
        text = " ".join(parts)
        for part in (x.strip(" ,.") for x in parts):
            sig = self._detect(part)
            if len(part.split()) < 2 or not signals.is_question(part) or signals.is_echo_question(part) or sig & {"buy", "when", "vacancy", "leave_details", "what_now"} \
                    or _ANY_ROOM.search(part) or OTHER_TIMES.search(part) or any(x.search(part) for x in (_WHEN_TO_COME, ANY_SOONER, ANY_LATER)) and (self.s.slots or self.s.booked) or _SUITS_YOU.search(part) or find_when(part, self.now()):
                continue
            if "price_question" in sig and "₪" in f"{plan.lead} {plan.scripted}":
                return
            about = text if "price_question" in sig and not find_when(text, self.now()) and self._named(text) else part      # "רוצה שיעור ניסיון, כמה זה עולה?"
            answer = self._known_answer(about, sig | {"question"})
            if not answer and len(tokens(part)) >= 2:
                answer = self._unknown(part, self.line("fallback_unknown"))
            new = set(tokens(answer))
            if len(new & set(tokens(f"{plan.lead} {plan.scripted}"))) * 2 >= len(new):      # כבר נאמר, במילים אחרות
                return
            said = _sentences(plan.scripted)                 # "רשמתי לך מחר בשמונה", "נעים מאוד, דנה": קודם מה שהוא מסר, ואז התשובה
            after = len(said) - 1 if booked else 1 if self._given and len(said) > 1 else 0
            plan.scripted = " ".join([*said[:after], answer, *said[after:]]) if after else f"{answer} {_GOT_IT.sub('', plan.scripted)}"
            return

    def _not_again(self, plan: Plan, text: str, sig: set[str]) -> Plan:
        """אין דבר רובוטי יותר מאותו משפט שוב ושוב. מי ששואל על זה ישר מקבל אותה תשובה עוד פעם אחת, ומי ששמע אותה פעמיים לא קיבל תשובה, ולכן שואלים מה חסר לו."""
        s, twice = self.s, 2 if sig & {"question", "repair"} else 1
        if plan.again or plan.end or plan.transfer or not s.spoken or "repeat" in sig or s.mode == "support" and s.stage == "steps" or _TOLD_PRICE.search(text):
            return plan
        if s.spoken.count(plan.ask) >= twice:
            plan.ask, plan.open = "", plan.open or bool(plan.scripted or plan.note)
        parts = _sentences(plan.scripted) if plan.scripted else []
        fresh = [x for x in parts if s.spoken.count(x) < twice or re.search(r"\d", x) and "price_question" in sig]
        if s.waiting and parts and parts[-1] not in fresh and not plan.ask:
            fresh.append(parts[-1])                          # מה שביקשנו ממנו ועוד חסר נאמר תמיד. בלי זה הוא לא יודע למה מחכים
        if len(fresh) == len(parts):
            return plan
        if any(len(x.split()) >= 3 for x in fresh) or (plan.ask or plan.lead) and not (parts and not fresh and "question" in sig):      # "אתם רק מוכרים, נכון?" לא נענית ב"נסגור את זה?" לבד
            plan.scripted = " ".join(fresh)
            return plan
        s.tries["same"] = s.tries.get("same", 0) + 1
        if s.did("ticket") and self._heavy():                 # הכול כבר נרשם, והוא עדיין כועס. לא שואלים אותו "מה חסר לך?"
            return Plan(scripted=self.line("nothing_more"), open=True, again=True)
        if s.tries["same"] == 1:
            return Plan(scripted=self.line("same_again"))
        return Plan(scripted=self._unknown(text, self.line("fallback_unknown")), open=True)

    def _decide_move(self, text: str, sig: set[str]) -> Plan:
        plan = self._as_written(text, sig) or self._hello(text, sig) or self._must(text, sig) or self._hurry(text, sig) or self._courtesy(text, sig) or self._repair(text, sig) or self._table_total(text, sig) or self._other_price(text, sig) or self._coming(text, sig) or self._ordering(text, sig) or self._advice(text, sig) or self._visit(text, sig) or self._apologise(text, sig) or self._owing(text, sig) or self._when_back(text, sig) or self._call_me(text, sig)
        if not plan and self.s.mode == "support" and self.s.stage == "escalate" and signals.fixed(text) and self._problem():
            plan = self._came_back()
        plan = plan or self._walk_in(text, sig) or self._company(text, sig) or self._wish(text, sig) or self._here_and_now(text, sig) or self._not_ours_to_say(text, sig) or self._other_subject(text, sig) or self._nervous(text, sig)
        booked = self.s.booked
        if not plan and (waited := self.s.waiting) and (plan := self._collect(text, sig)) and waited in ("slot", "people", "service", "name", "phone", "phone_ok", "callback"):
            self._and_also(plan, _HALVES.split(text), self.s.booked if self.s.booked is not booked else None)
        plan = plan or self._client_call(text, sig) or self._parting(text, sig) or self._feelings(text, sig) or self._volunteered(text, sig) or self._outbound(text, sig)
        if not plan:
            self._route(sig, text)
            handler = {"sales": self._sales, "retention": self._retention, "support": self._support}.get(self.s.mode, self._chat)
            plan = handler(text, sig)
            if "buy" in sig and len(parts := _HALVES.split(text)) > 1:
                self._and_also(plan, parts, self.s.booked if self.s.booked is not booked else None)
        return plan

    def _as_written(self, text: str, sig: set[str]) -> Plan | None:
        """שאלה שבעל העסק כתב, באותן מילים. התשובה שלו קודמת לכל מה שהיינו מבינים מזה לבד: "צריך טכנאי?" היא לא תמיד תקלה."""
        s = self.s
        if s.waiting or s.leaving or s.mode in ("support", "retention") or self._drafting() or not signals.is_question(text) \
                or sig & {"mood:angry", "want_human", "opt_out", "no_record"} or not (known := self.know.exact(text)):
            return None
        about = sig & {"question", "existing", "account"}
        self._route(about, text)
        return self._answered(self._once(self.fill(known), text), text) if s.mode == "sales" else self._chat(text, about | {"question"})

    def _not_ours_to_say(self, text: str, sig: set[str]) -> Plan | None:
        """"אפשר להמשיך לנסוע ככה?", "רשום אצלכם 160 ואני צריכה 180": ניחוש כאן עולה ביוקר. אומרים שלא יודעים, ומה כן עושים."""
        s = self.s
        if _NOT_LISTED.search(text):
            return Plan(scripted=self._unknown(text, self.line("fallback_unknown")), open=True)
        if "question" not in sig or not _RISK.search(text) or s.mode == "support" and s.stage == "steps" or self.know.answer(text):
            return None
        if self.b.goal != "book" or "sales" not in self.b.modes or s.booked or s.waiting:
            return Plan(scripted=self._unknown(text, self.line("risk_ask")), open=True)
        s.mode, s.tries["risk"] = "sales", 1
        plan = self._close(text, sig | {"buy"})
        plan.lead = self.line("risk_check")
        return plan

    def _owing(self, text: str, sig: set[str]) -> Plan | None:
        """הבטחנו לברר, והלקוח מסכים לחכות: "אוקיי, תבדוק". עכשיו צריך לדעת לאן לחזור אליו."""
        s = self.s
        if not s.owed or s.phone or s.waiting or s.mode == "retention" or s.tries.get("phone") or len(text.split()) > 8 or sig & {"no", "buy", "cancel", "problem", "when"}:
            return None
        if "obj:think" in sig and not s.priced and not s.pitched:       # שמע רק "אברר". עוד אין לו על מה לחשוב
            s.waiting, s.tries["phone"] = "phone", 1
            return Plan(scripted=self.line("think_owed"))
        fresh = len(self.said) > 1 and self.said[-2] == s.owed             # הבטחנו ממש עכשיו
        if not (_WILL_WAIT.search(text) or fresh and "question" not in sig and sig & {"yes", "mood:happy"}):
            return None
        s.waiting, s.tries["phone"] = "phone", 1
        return Plan(scripted=self.line("ask_phone_answer"))

    def _moment(self, sig: set[str]) -> str:
        """משהו מהחיים שהלקוח סיפר עכשיו, ועוד לא הגבנו אליו."""
        return next((m for m in signals.MOMENTS if f"life:{m}" in sig and m not in self.s.moments), "")

    def _react(self, plan: Plan, sig: set[str]) -> None:
        """"ילדתי לפני חודש" ← קודם כול "מזל טוב!", ורק אז התשובה. נאמר מיד, בלי להמתין למודל, ופעם אחת בלבד."""
        told = self._moment(sig)
        self.s.moments += [m for m in signals.MOMENTS if f"life:{m}" in sig and m not in self.s.moments]
        if not told or plan.end or plan.lead or told == "wait" and "סליחה" in plan.scripted:      # "סליחה שחיכית ככה. אוי, סליחה"
            return
        plan.lead = self.line(f"lead_{told}")
        if plan.note and plan.brief and not plan.free and (rest := plan.suffix or plan.ask or plan.later):
            # המודל היה רק מגיב, וכבר הגבנו. "אוי, לא נעים. מבינה, זה מתיש" נשמע כמו שתי נציגות באותו קו
            plan.scripted, plan.note, plan.suffix, plan.sense = rest, "", "", False
            plan.ask = plan.ask if plan.scripted != plan.ask else ""
            plan.open, plan.later = plan.open and plan.scripted != plan.later, plan.later if plan.scripted != plan.later else ""
        if plan.note:
            plan.note += f"\nכבר אמרת ללקוח עכשיו: \"{plan.lead}\" להמשיך משם. לא לברך, לא לנחם ולא להתנצל שוב."

    def _repair(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח אומר שלא הבנו אותו. מתנצלים במילה, ועונים למה שהוא באמת אמר."""
        s = self.s
        if "repair" not in sig:
            return None
        if s.waiting == "phone_ok":                          # "לא, אמרתי חמש שש": המספר לא נכון, גם אם לא נאמר כולו מחדש
            return self._collect(text, {"no"})
        meant = signals.correction(text)
        if meant:
            self._details(meant)                             # "לא, אמרתי דנה"
            again = self._detect(meant) - {"repair"}
            plan = self._decide_move(meant, again | ({"question"} if "שאלתי" in text else set()))
        elif s.waiting:
            return None
        elif len(self.said) > 1 and signals.is_question(asked := self.said[-2]):
            n = Note(goal="לענות סוף סוף על מה שהלקוח שאל.", do=[f"הלקוח אומר שלא ענית לו. הוא שאל: \"{asked}\". לענות רק על זה, ישר."])
            plan = self._llm(n, asked, signals.detect(asked) - {"repair"})
        else:
            plan = Plan(scripted=self.line("repair_ask"))
        plan.lead = plan.lead or self.line("repair")
        if plan.note:
            plan.note += f"\nכבר אמרת: \"{plan.lead}\" לא להתנצל שוב."
        return plan

    def understood(self, move: sense.Move | None) -> Plan | None:
        """המודל אמר מה הלקוח עשה. אם הכללים פספסו את זה, חוזרים לנקודה שלפני ההחלטה ומחליטים מחדש.

        None כשאין הבדל, ואז ממשיכים בתשובה שהמודל כבר התחיל לנסח.
        """
        if not self._turn or not move:
            return None
        text, sig, before = self._turn
        new = sense.apply(move, sig)
        if new == sig or len(self.s.actions) != len(before[0].actions):
            return None
        now = self.mark()
        self.back(before)
        self._learn(text, new)
        plan = self._next_move(text, new)
        if not (plan.scripted or plan.end) and new - sig <= {"question"} and not plan.facts and not plan.price:
            self.back(now)                                   # שאלה שאין עליה מידע: אין מה להחליף
            return None
        plan.sense = False
        return plan

    def _learn(self, text: str, sig: set[str]) -> None:
        s = self.s
        asked = re.split(r"(?<=[.!?])\s+", self.last_reply.strip())[-1]
        self._given = set()
        self._agreed = 0
        self._details(text, sig)
        s.wish = self._hear_wishes(text)
        if self.b.goal == "order" and (m := _DIET.search(text)) and not any(m[0] in n for n in s.order_notes):      # "בלי גלוטן, זה אפשרי?": עובר לצוות עם ההזמנה, גם אם הוא המשיך לדבר על משהו אחר
            s.order_notes.append(f"חשוב: הלקוח ביקש {m[0]}. לוודא שזה מתאים לפני שמכינים")
            s.diet = m[0]
        if not s.booked and not s.moving and (own := self._service(text)):
            s.service = own.id
        # כל שאלה שנשאלה בבירור ונענתה היא משהו שיודעים על הלקוח, גם אם המודל הוא ששאל אותה
        if s.stage == "discover" and asked.endswith("?") and len(text.split()) >= 2 and "question" not in sig \
                and not any(k.startswith("obj:") for k in sig) and not about_line(text) and len(s.learned) < 4:
            s.learned.append((asked, text.strip()))
        if not s.topic and self._does and self._does.search(text) and "question" not in sig:
            s.topic = manners.matter(text)[:160]
        if not s.topic and not (sig & {"greeting_only", "who_is_this", "where_number", "ask_bot", "recorded"}) and len((about := manners.matter(text)).split()) >= 4:
            s.topic = about[:160]
        if self.b.goal == "book" and _AVAILABLE.search(text) and (when := find_when(text, self.now())):
            self._prefer(when)                               # "אני יכולה רק בערבים" נאמר מוקדם, ויעזור כשנציע מועד

    def _details(self, text: str, sig: set[str] = frozenset()) -> None:
        """שם, טלפון, מייל ולשון פנייה, בכל מקום שבו הם נאמרו."""
        s = self.s
        if (g := gender_mod.detect(text)):
            s.gender = g
        ph = find_phone(text)
        if ph and s.waiting != "phone_ok":
            if ph != s.phone:
                self._given.add("phone")
            s.phone, s.phone_confirmed = ph, False
        if (em := find_email(text)):
            s.email = em
        # "דנה כהן, אפס חמש ארבע...": שם וטלפון ביחד, גם אם לא שאלנו עליהם. וגם "דנה כהן" לבד, כשחיכינו דווקא לשעה
        if not ph and about_line(text):                      # "הקו מקוטע", כשחיכינו לשם
            return
        first = (re.findall(r"[א-ת']+", text) or [""])[0]
        if (s.waiting == "name" or s.waiting == "phone" and not ph) and first not in KNOWN and find_when(text, self.now(), bare=True):
            return                                           # "בשש", אחרי שכבר נקבע: זו שעה, ולא שם
        named = re.split(r"\d|(?<![א-ת])אפס(?![א-ת])", text)[0] if ph else text
        alone = first in KNOWN and first not in ALSO_WORDS and s.mode == "sales" and not s.name and not s.waiting and len(text.split()) == 2 and not sig or first in KNOWN and (s.waiting in ("slot", "people") and len(text.split()) <= 3 or s.mode == "sales" and s.did("send_info") and len(text.split()) == 2)
        agreed = self._just_a_name(text, sig)
        alone = alone or agreed
        if s.waiting == "slot" and not s.name and not alone:     # "הבוקר מתאים לי. רועי שגב."
            parts = [p.strip() for p in re.split(r"[.,!?]", text) if p.strip()]
            full = next((p for p in parts if len(p.split()) == 2 and p.split()[0] in KNOWN and not find_when(p, self.now(), bare=True)), "") if len(parts) > 1 else ""
            named, alone = full or named, bool(full)
        if s.waiting == "name" and not s.name and not ph and len(parts := re.split(r"(?<=[.,!?])\s+", text.strip())) > 1 and len(parts[0].split()) <= 3 \
                and not signals.detect(parts[0]) and (signals.is_question(rest := " ".join(parts[1:])) or AND_SO.match(rest)):      # "דודי חזן. מתי הוא יתקשר?"
            named, sig = parts[0], set()
        busy = sig & _NOT_A_NAME and not ph and not any(re.match(r"[א-ת']*", x.strip())[0] in KNOWN for x in re.split(r"[,.!?]", text))      # "חייבתם אותי פעמיים", כשחיכינו לשם
        ordering = self._drafting() or s.waiting == "pick"
        if ordering and ("question" in sig or any(k.startswith("obj:") for k in sig) or first not in KNOWN and s.waiting != "address" and (fulfilment(text) or mentions(self.b.products, text))):
            return                                           # "משלוח", כשחיכינו לשם
        alone = alone or ordering and first in KNOWN and len(text.split()) <= 3
        if s.name and s.name.split()[0] not in KNOWN and first in KNOWN and s.waiting in ("name", "phone") and len(text.split()) <= 2 and not ph:      # "עידו", אחרי שמילה אחרת נרשמה כשם
            s.name = None
        if "?" in text and first not in KNOWN and not ph:    # "זה מתחבר לוואטסאפ?" הוא לא שם
            busy = True
        nm = find_name(m[0]) if (m := _IN_NAME_OF.search(text)) and not s.name else find_name(named, asked=bool(s.waiting in ("name", "phone") or ph or alone) and not s.name and not busy)
        if nm and not self._not_a_name(nm, text):
            if nm != s.name:
                self._given.add("name")
            s.name = nm
            if agreed:
                self._agreed = s.turn
            s.gender = s.gender or (None if s.other else name_gender(nm))      # השם יכול להיות של מי שבשבילו מתקשרים

    def _just_a_name(self, text: str, sig: set[str]) -> bool:
        """"שנקבע?" "מוטי.": מי שאומר את שמו אחרי שהצענו להתקדם אמר בזה כן."""
        s, words = self.s, re.findall(r"[א-ת']+", text)
        return bool(words) and len(words) <= 2 and words[0] in KNOWN and words[0] not in ALSO_WORDS and not s.name and not s.waiting and not sig and s.mode == "sales" and s.pitched > 0 and s.stage in ("match", "close")

    def _not_a_name(self, said: str, text: str) -> bool:
        """ביקשנו שם, ואמרו לנו "ברמת גן" או "המחיר ומה כלול". בפעם השנייה מאמינים גם לשם שהוא מילה רגילה."""
        first, *rest = said.split()
        if find_phone(text) and len(_BEFORE_NUMBER.split(text)[0].split()) <= 2 and not PLACE.search(said) and not find_when(said, self.now()):      # "אור 0541112233"
            return False
        if first in ALSO_WORDS:                              # "שני לילות", "בן חודשיים". "שני כהן" הוא שם
            return bool(rest) and ordinary(rest[0])
        if first in KNOWN or first == "אבו" and rest:        # "אבו חמד"
            return False
        if (told := fact(text)) and told.sure and (not told.echo or first[1:] in told.echo or first in told.echo):      # "מאתמול", "בראשון לציון". גם בפעם השלישית זה לא שם
            return True
        return bool(PLACE.search(said)) or stem(first) in self.vocabulary or ordinary(first) and (self.s.tries.get("name", 0) < 2 or common(first) > -4.2)      # "וואו זה המון"

    def _must(self, text: str, sig: set[str]) -> Plan | None:
        """מצבים שבהם אין מקום לשיקול דעת של מודל."""
        s = self.s
        if "voicemail" in sig and s.turn <= 2:
            s.outcome = "voicemail"
            return Plan(scripted=self.line("voicemail", reason=self._why()) if self.direction == "outbound" else self.line("goodbye"), end=True)
        if "opt_out" in sig:
            return self._opt_out()
        if refusal := self._declines_cancel(text, sig):
            return refusal
        if "wrong_number" in sig and s.turn <= 3:
            s.outcome = "wrong_number"
            return Plan(scripted=self.line("wrong_number" if self.direction == "outbound" else "your_mistake"), end=True)
        if "minor" in sig and s.mode in ("", "sales"):
            s.outcome = "minor"
            return Plan(scripted=self.line("minor"), end=True)
        if "card_details" in sig and _WONT.search(text) and not re.search(r"\d{4}", text):      # "אני לא נותן מספר אשראי בטלפון"
            said = self.line("card_never")
            if self._drafting():
                if self.s.tries.get(self.s.waiting or ""):   # מה שביקשנו ממנו עוד לא נחשב סירוב
                    self.s.tries[self.s.waiting] -= 1
                return self._order_next(said)
            return Plan(scripted=f"{said} {self._resume()}") if self.last_reply.endswith("?") else Plan(scripted=said, open=True)
        if "card_details" in sig:
            return Plan(scripted=self.line("card_details"))
        if "hold" in sig:
            return Plan(scripted=self.line("hold"), wait=45.0)
        if "want_human" in sig:
            return self._handoff()
        hello = self.direction == "outbound" and s.turn == 1 and _HELLO.match(text)      # "הלו?" על הפתיחה שלנו: עוד לא שמע מי זה
        if ("who_is_this" in sig or hello) and self.direction == "outbound" and s.turn <= 3 and s.waiting != "who":
            return Plan(scripted=" ".join(f"{self.line('introduce')} {self._why()} {self.line('good_time')}".split()), again=True)
        if "where_number" in sig and s.turn <= 6:
            s.waiting = "keep_number"
            source = (self._why() or f"המספר הגיע אליי מ{self.b.name}.") if self.direction == "outbound" else "המספר מופיע אצלי כי השיחה הגיעה ממנו."
            return Plan(scripted=self.line("where_number", source=source))
        if "repair" in sig and self._asked("probe_competitor", "big_gap"):      # "זה מחיר קבוע?" "לא שאלתי"
            sig.discard("repair")
        if plan := self._phone_line(text, sig):
            return plan
        if "repeat" in sig and self.last_reply and not (sig & {"cancel", "problem", "buy"}):
            return Plan(scripted=f"{self.line('say_again')} {self._again()}", again=True)
        if "ask_bot" in sig:
            return self._disclose(text)
        if "no_record" in sig:
            s.off_record = True
            return Plan(scripted=f"{self.line('record_off')} אז {self._resume()}")
        if "recorded" in sig:
            return Plan(scripted=f"{self.line('record_yes' if self.b.compliance.get('recording', True) else 'record_no')} אז {self._resume()}")
        return None

    def _courtesy(self, text: str, sig: set[str]) -> Plan | None:
        """"מה נשמע?", "אפשר לשאול משהו?": עונים מיד וכמו בן אדם, ואם נאמר גם משהו ענייני ממשיכים ישר אליו."""
        s = self.s
        if s.waiting == "who":
            return None
        rest = manners.how_are_you(text, early=s.turn <= 2)
        if rest is not None:
            said = self.line("how_are_you")
            if len(re.findall(r"[א-ת]+", rest)) < 2 or manners.fine(rest):
                s.tries["manners"] = s.turn
                return Plan(scripted=f"{said} אז {self._resume()}")
            about = self._detect(rest)
            self.heard = self._read(rest, about)
            plan = self._decide_move(rest, sense.apply(self.heard.sure, about))
            plan.lead = f"{said} {plan.lead}".strip()
            if plan.note:
                plan.note += f"\nכבר ענית ללקוח על השאלה לשלומך: \"{said}\" להמשיך משם."
            return plan
        if s.tries.get("manners") == s.turn - 1 and manners.fine(text):      # "הכול טוב, תודה", ולא פרידה
            return Plan(scripted=f"{self.line('fine_back')} אז {self._resume()}")
        if s.tries.get("robot") == s.turn - 1 and sig & {"no", "obj:no_need"} and len(text.split()) <= 4 and "question" not in sig:
            return Plan(scripted=f"{self.line('okay')} אז {self._resume()}")        # "לא צריך": את הנציג האנושי, ולא אותנו
        if manners.may_i_ask(text) or manners.asks_about(text) and not sig - {"question", "billing", "existing", "account", "greeting_only", "membership"} and not s.waiting:
            return Plan(scripted=self.line("ask_away"))
        if _FOCUSED.search(text) and "question" not in sig and not s.waiting and not s.tries.get("focused"):      # "רציתי לשמוע דברים קצת יותר ממוקדים"
            s.tries["focused"] = 1
            return Plan(scripted=self.line("be_specific"))
        if s.turn <= 3 and manners.right_place(text, self.b.name, self.b.category, desks=self.direction != "outbound"):
            return Plan(scripted=f"{self.line('right_place')} {self._resume()}")
        if s.turn <= 3 and self.direction != "outbound" and manners.other_place(text, self.b.name, self.b.category):
            return Plan(scripted=f"{self.line('not_that_place', what=self._what_we_are())} {self.line('how_help')}")
        return None

    def carry_on(self, text: str) -> str:
        """משפט שאין לנו מה לומר עליו, ואין מודל שיגיב אליו: "יומיים", "הוא מקיא קצת". מאשרים ששמענו, וממשיכים בשאלה שמקדמת."""
        s = self.s
        if s.mode == "sales" and s.stage in ("discover", "match", "close") and not s.waiting and not s.booked and s.tries.get("carried", 0) < 3:
            s.tries["carried"] = s.tries.get("carried", 0) + 1
            if ask := self._next_question(text) or self._advance():
                return f"{self.line('heard')} {ask}"
        if s.mode == "support" and s.stage == "steps" and self.last_reply.rstrip().endswith("?") and s.tries.get("carried", 0) < 3:
            s.tries["carried"] = s.tries.get("carried", 0) + 1
            return f"{self.line('heard')} {self._resume()}"
        return self.line("fallback_statement")

    def _resume(self) -> str:
        """השאלה שעמדה באוויר, אחרי שהלקוח שאל משהו אחר. את שאלת הפתיחה אומרים הפעם במילים אחרות."""
        s = self.s
        last = re.split(r"(?<=[.!?])\s+", self.last_reply.strip())[-1] if self.last_reply else ""
        if s.waiting == "who":
            return self.line("who_again")
        if not last.endswith("?") and not s.waiting or s.turn <= 1 and self.direction != "outbound":
            return next((x for _ in range(5) if (x := self.line("how_help")) not in self.last_reply), last)
        return re.sub(r"^(?:אז|מעולה|הבנתי|רק כדי לוודא|ו(?=מה|על))[, ]*", "", last)

    def _parting(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        if sig & {"cancel", "problem", "buy"}:
            return None
        if "bye" in sig and "question" not in sig or "leaving" in sig:
            return self._goodbye(sig)
        if _THANKS.search(text) and not sig & {"question", "no"} and not s.waiting and len(text.split()) <= 5 and (s.client or s.mode in ("", "service")) and not any(k.startswith("obj:") for k in sig):
            if s.tries.get("more") or s.turn <= 1:
                return self._goodbye(sig)
            s.stage, s.tries["more"] = "wrap", 1             # "אה מצאתי, תודה"
            return Plan(scripted=self.line("welcome"), ask=self.line("anything_else"))
        if s.mode == "sales" and not s.waiting and s.stage != "wrap" and (plan := self._thanked(text, sig)):
            return plan
        if s.stage in ("wrap", "solved") and len(text.split()) <= 6 and signals.fixed(text) is not False and "question" not in sig:
            if _GO_ON.match(text) and (self.last_reply.endswith("?") or "עוד משהו" in self.last_reply[-40:]):       # "עוד משהו?" "כן"
                return Plan(scripted=self.line("go_on"))
            if sig & {"no", "yes", "mood:happy", "obj:think", "obj:later"} or "תודה" in text:
                return self._goodbye()
        return None

    def _thanked(self, text: str, sig: set[str]) -> Plan | None:
        """"טוב, תודה" אחרי תשובה: הוא קיבל את מה שרצה, וזו עוד לא הסכמה לקנות. מציעים פעם אחת, ואז נפרדים יפה."""
        s = self.s
        after = s.tries.get("thanked") == s.turn - 1
        if after and "question" not in sig and (sig & {"no", "obj:think", "obj:later", "obj:no_need", "obj:not_interested"} or "תודה" in text and "yes" not in sig):
            s.outcome = s.outcome or "undecided"
            return Plan(scripted=self._farewell(), end=True)
        if not THANKS_ONLY.match(text):
            return None
        offered = self.last_reply.rstrip().endswith("?") and self._offered_now()
        if offered and "mood:happy" in sig:                  # "שנקבע?" "מעולה, תודה"
            return None
        if s.tries.get("thanked") or s.refusals or s.objections or s.did("send_info"):
            s.outcome = s.outcome or "undecided"
            return self._goodbye(sig)
        s.tries["thanked"] = s.turn
        offer = self.line(f"thanked_{self.b.goal}") if offered else self._advance()
        s.stage, s.tries["advance_turn"] = "close", s.turn
        return Plan(scripted=self.line("welcome"), ask=offer)

    def _volunteered(self, text: str, sig: set[str]) -> Plan | None:
        """הלקוח מסר שם וטלפון בלי שביקשו. זה רצון להתקדם, ולא דבר שמתעלמים ממנו."""
        s = self.s
        if s.actions and not s.booked and self._given & {"name", "phone"} and not (s.name and s.phone and s.phone_confirmed) and "question" not in sig and len(text.split()) <= 8:
            return self._after_details()                     # הבטחנו לשלוח או לחזור, ועכשיו הוא מוסר לאן
        if self._agreed == s.turn:                           # "שנקבע?" "מוטי."
            return self._close(text, sig | {"buy"}, "" if self.b.goal == "book" else self._noted())
        if self._given == {"name"} and s.mode == "sales" and s.stage in ("discover", "match", "close") and not s.booked and "question" not in sig and len(text.split()) <= 4:
            return Plan(lead=self._noted(), scripted=self.fill(led(s.asking)) if self._we_asked() else self._advance(), again=True)      # שם באמצע הבירור. עדיין צריך את התשובה
        if "phone" in self._given and s.mode == "support" and s.stage == "steps" and not s.did("ticket") and self._problem():      # באמצע הצעדים הוא מוסר מספר: רוצה שיחזרו אליו
            return self._escalate(self._problem())
        if "phone" not in self._given or "sales" not in self.b.modes or s.mode not in ("", "sales", "service") \
                or sense.clear(sig) or "question" in sig or s.booked or s.actions:
            return None
        if s.client and s.mode == "service" and not s.did("ticket"):      # לקוח קיים מוסר לאן לחזור אליו. לא מציעים לו שיעור ניסיון
            return self._escalate(None, "request")
        if self.b.goal == "book" and not s.mode and not s.name:      # רק מספר, ועוד לא אמר מה הוא צריך. לא מתחילים להציע שעות
            s.mode = "service"
            return Plan(lead=self._noted(), scripted=self._resume())
        s.mode = "sales"
        plan = self._close(text, sig)
        if not (s.name and s.name.split()[0] in plan.scripted):      # "נעים להכיר, רונית" פעם אחת
            plan.lead = self._noted()
        return plan

    def _noted(self) -> str:
        return self.line("got_details_named", name=self.s.name.split()[0]) if self.s.name else self.line("got_details")

    def _route(self, sig: set[str], text: str) -> None:
        """סוג השיחה נקבע ממה שהלקוח אומר, ויכול להשתנות באמצע."""
        s, m = self.s, self.b.modes
        broken = bool(self._describes(text, sig)) and not ("support" in m and self._find_problem(text))      # מה שמתקנים אצלנו, ואין לו צעדים בטלפון
        interested = broken or bool(sig & {"buy", "item", "price_question", "what_offer", "discount", "best_value", "advice"} or any(k.startswith("obj:") for k in sig)
                          or "when" in sig and self.books
                          or self._wants(text) or self._needs(text) or self.b.goal != "book" and self._meant(text) or not s.client and self._pays_now(text))
        s.client = s.client or bool(sig & {"existing", "billing"}) and "obj:competitor" not in sig
        trouble = "support" in m and not broken and "obj:competitor" not in sig and (sig & {"problem", "billing"} and (self.b.problems or sig & {"billing", "existing"}))
        # מתעניין שמתאר תקלה אצל הספק הנוכחי שלו הוא עדיין מתעניין
        # "ואם אני רוצה החזר באמצע?" שואל מי ששוקל לקנות, ולא מי שחויב בטעות
        what_if = "billing" in sig and (signals.IF.search(text) or s.mode == "sales" and "question" in sig and re.search("אפשר|יש לכם|נותנים", text))
        charged = "billing" in sig and not what_if
        if "cancel" in sig and s.mode == "sales" and not s.client and "question" in sig and (s.learned or s.pitched or s.priced or s.objections):
            sig -= {"cancel"}                                 # באמצע מכירה, "אפשר לבטל את המנוי?" שואל על התנאים
            sig |= {"obj:commitment"}
        committed = s.mode == "sales" and (s.closes or s.pitched or s.objections or s.learned or what_if) and "existing" not in sig and not charged
        new = None
        if "cancel" in sig:
            new = "retention"
        elif trouble and s.mode != "retention" and not committed:
            new = "support"
        elif "sales" in m and "buy" in sig and s.stage in ("solved", "wrap", "kept"):
            s.mode, s.stage = "sales", "close"                    # התקלה נפתרה, ואגב כך הלקוח קונה
        elif "sales" in m and interested and "existing" not in sig and not (s.tries.get("upset") and not (self._named(text, sure=True) and "price_question" in sig)) and (not s.client or sig & {"buy", "price_question", "what_offer", "best_value", "advice"}) and (s.mode in ("", "service") or s.mode == "support" and not s.problem):
            new = "sales"
        if new and new != s.mode:
            s.mode, s.waiting, s.stage = new, None, _START[new]
            if new == "retention" and "retention" not in m:       # העסק לא מציע שימור: פשוט רושמים את הבקשה
                s.stage = "process"
        elif not s.mode:
            s.mode = "service"
        if s.stage == "open":
            s.stage = _START.get(s.mode, "answer")

    # ------------------------------------------------------------ נציג אנושי, גילוי, פרידה

    def _guess(self) -> Plan | None:
        """חסרות מילים באמצע, ומה שביקשו אי אפשר להחזיר. "אני לא רוצה … לבטל" הוא לא ביטול."""
        return Plan(scripted=self.line("not_heard_part"), again=True) if self.partial else None

    def _opt_out(self) -> Plan:
        s = self.s
        if unsure := self._guess():
            return unsure
        if s.phone:
            self.store.block(s.phone, "בקשת הלקוח", self.now())
        self.act("do_not_call", phone=s.phone)
        s.outcome = "opt_out"
        return Plan(scripted=self.line("opt_out"), end=True)

    def _handoff(self) -> Plan:
        s, h = self.s, self.b.handoff
        if self.said and (found := asks_for(self.said[-1])):
            s.wanted = found[0]
        who = s.wanted
        open_now = bool(h.get("hours")) and self._handoff_open()      # הצוות עובד עכשיו, אבל אין לאן להעביר: אומרים שיחזרו, ולא "אין נציג זמין"
        back = next_open(h["hours"], self.now()) if h.get("hours") else ""
        hours = f"הצוות חוזר {back}" if back else str(h.get("hours_text", ""))
        if h.get("phone") and self._handoff_open() and not s.tries.get("transfer"):
            self.act("transfer", to=str(h["phone"]))
            s.outcome = "transferred"
            self._lead("הועבר לנציג")
            return Plan(scripted=self.line("transfer_now"), end=True, transfer=True)
        if not s.did("ticket"):
            self.act("ticket", topic=f"ביקש לדבר עם {who}" if who else "בקשה לנציג אנושי")
            self.store.open_ticket(self.b.id, "callback", f"לקוח ביקש לדבר עם {who}" if who else "לקוח ביקש נציג אנושי", s.topic, self.call_id, self.now(), s.name, s.phone)
        s.outcome, s.promised = s.outcome or "callback", True
        kind, open_now = "person" if who else "transfer", open_now or not hours and not s.tries.get("transfer")      # בלי שעות אין מה לומר על "עכשיו", חוץ ממי שכבר ניסינו להעביר
        if s.phone:
            s.stage = "wrap"
            self._lead("ממתין לחזרה")
            said = self.line(f'{kind}_callback_known' if open_now else f'{kind}_later_known', hours=hours, name=who)
            return Plan(scripted=f"{said} {self.line('anything_else') if s.name or s.tries.get('name') else self._ask('name').scripted}")
        s.waiting = "phone"
        s.tries["phone"] = s.tries.get("phone", 0) + 1
        return Plan(scripted=self.line(f"{kind}_callback" if open_now else f"{kind}_later", hours=hours, name=who))

    def transfer_failed(self) -> Plan:
        """הנציג לא ענה. הלקוח לא נשאר תלוי באוויר: נפתחת פנייה, והשיחה ממשיכה."""
        s = self.s
        s.tries["transfer"] = 1
        s.actions = [a for a in s.actions if a["kind"] != "transfer"]
        s.outcome, s.promised = "callback", True
        self.act("ticket", topic="בקשה לנציג אנושי")
        self.store.open_ticket(self.b.id, "callback", "נציג לא ענה להעברה. לחזור ללקוח", s.topic, self.call_id, self.now(), s.name, s.phone)
        self._lead("ממתין לחזרה")
        if s.phone:
            s.stage, s.waiting = "wrap", None
            return Plan(scripted=self.line("transfer_failed"))
        s.waiting = "phone"
        s.tries["phone"] = s.tries.get("phone", 0) + 1
        return Plan(scripted=self.line("transfer_failed_ask"))

    def _handoff_open(self) -> bool:
        hours = self.b.handoff.get("hours")
        return not hours or is_open(hours, self.now())

    def _disclose(self, text: str) -> Plan:
        """לשאלה "את רובוט?" עונים אמת, מיד, ובמשפט קבוע. ואז חוזרים לשאלה שעמדה באוויר.

        "כן" בתשובה ל"אני מדבר עם בן אדם?" היה אומר בדיוק את ההפך, אז המילה הראשונה תלויה במה ששאלו."""
        s = self.s
        s.disclosed_bot += 1
        robot, person = _ROBOT.search(text), _PERSON.search(text)
        key = "bot_yes" if robot and not person else "bot_no" if person and not robot and "לא" not in text.split() else "bot_is"
        s.tries["robot"] = s.turn
        return Plan(scripted=f"{self.line(f'{key}_again' if s.disclosed_bot > 1 else key)} אז {self._resume()}")

    def settle(self) -> bool:
        """עזב באמצע שינוי של מועד, בלי לבחור אחר: המועד הקודם נשאר."""
        s = self.s
        if not s.moving:
            return False
        s.booked, s.moving, s.waiting, s.outcome = s.moving, None, None, "booked"
        return True

    def _goodbye(self, sig: set[str] = frozenset()) -> Plan:
        s = self.s
        if self.settle():
            return Plan(scripted=f"{self.line('visit_stays', slot=phrase(s.booked, self.now()))} {self.line('goodbye')}", end=True)
        if not s.phone and s.tries.get("phone", 0) < 1 and (s.booked or s.owed):
            s.waiting, s.tries["phone"] = "phone", 1
            return Plan(scripted=self.line("ask_phone_owed" if not s.booked else "ask_phone_reminder" if self.b.calendar.get("reminder") else "ask_phone_contact"))
        if not s.phone and s.waiting == "phone" and (s.callback or s.owed or s.outcome) and not s.tries.get("before_bye") and not sig & {"no", "mood:angry", "obj:not_interested"}:
            s.tries["before_bye"] = 1                        # "תודה רבה על העזרה!", ועוד אין לאן לחזור
            return Plan(scripted=self.line("ask_phone_before_bye"))
        if slot := self._unbooked(sig):
            return Plan(scripted=self.line("slot_before_bye", a=phrase(slot, self.now())))
        return Plan(scripted=self._farewell(), end=True)

    def _unbooked(self, sig: set[str]) -> Slot | None:
        """הלקוח רצה לקבוע, ונפרד בלי שעה, אולי בטוח שקבע. מזכירים פעם אחת, עם שעה אחת."""
        s = self.s
        wanted = s.closes and (s.name or sig & {"yes", "mood:happy"}) and not s.booked and not s.callback and not s.refusals
        if self.b.goal != "book" or s.mode != "sales" or not wanted or s.outcome == "lead" or s.tries.get("before_bye") or any(k.startswith("obj:") for k in sig):
            return None
        s.tries["before_bye"] = 1
        s.slots = (s.slots or self.calendar().suggest(self.now(), s.pref, s.declined_slots))[:1]
        s.waiting = "slot" if s.slots else None
        return s.slots[0] if s.slots else None

    def _farewell(self) -> str:
        """פרידה שזוכרת עם מי דיברנו: "ובהצלחה עם המעבר!", ואם לא סיפרו כלום אז "שבת שלום" לפני שבת."""
        s = self.s
        extra = next((f"bye_{m}" for m in s.moments if f"bye_{m}" in LINES), "") or self._occasion()
        key = ("goodbye_booked" if s.booked else "goodbye") + ("_with" if extra else "")
        said = self.line(key, slot=phrase(s.booked, self.now()) if s.booked else "")
        return f"{said} {self.line(extra)}" if extra else said

    def _occasion(self) -> str:
        now = self.now()
        feast = holiday(now.date()) or eve(now.date())
        if feast and not (feast == "יום העצמאות" and not holiday(now.date())):       # ערב יום העצמאות הוא יום הזיכרון
            return {"ראש השנה": "bye_new_year", "יום כיפור": "bye_kippur"}.get(feast, "bye_holiday")
        return "bye_shabbat" if now.weekday() == 4 or now.weekday() == 5 and now.hour < 17 else ""

    def nudge(self, later: str = "") -> str:
        """השארנו ללקוח מקום לדבר, והוא מחכה לנו. ממשיכים בשאלה אחת שמקדמת."""
        s = self.s
        if later:
            return later
        if s.mode == "sales" and not s.booked and s.stage in ("discover", "match", "close"):
            return self._next_question("") or self.line("advance_wait")
        if not (s.topic or s.actions or s.asked or s.priced):          # עוד לא דיברנו על כלום, אז אין "עוד משהו"
            return self.line("how_help")
        return self.line("nudge_more" if s.tries.get("more") else "anything_else")

    def _more(self, said: str) -> Plan:
        """אחרי תשובה שואלים "עוד משהו?" פעם אחת בשיחה. בפעמים הבאות, ואחרי "אברר", פשוט משאירים מקום."""
        s = self.s
        if s.tries.get("more") or s.tries.get("unknown") == s.turn:
            return Plan(scripted=said, open=True)
        s.tries["more"] = 1
        return Plan(scripted=said, ask=self.line("anything_else"))

    # ------------------------------------------------------------ שיחה חופשית

    def _chat(self, text: str, sig: set[str]) -> Plan:
        """שאלות ושיחה רגילה. שאלה של מי שעוד לא לקוח, על משהו שהעסק מציע, היא תחילתה של מכירה."""
        s = self.s
        if plan := self._opening_hours(text, sig):
            return plan
        if s.turn <= 2 and ("greeting_only" in sig or "who_is_this" in sig):
            return Plan(scripted=f"{self.line('introduce' if 'who_is_this' in sig else 'hello')} {self.line('how_help')}")
        fresh = s.mode == "service" and s.stage == "answer" and not s.asked and not s.client and not s.actions
        answer = self._known_answer(text, sig)
        if s.client and "request" in sig and not self.know.answer(text) and "support" in self.b.modes and not s.did("ticket"):
            return self._escalate(None, "request")
        if fresh and "question" in sig and "sales" in self.b.modes and self.b.discovery and (answer or self.know.search(text)):
            s.mode, s.stage = "sales", s.stage if s.stage == "match" else "discover"
            return self._answered(answer, text) if answer else self._llm(self._stage_note("answer", "service"), text, sig, ask=self._discovery(text))
        if answer:
            return self._more(answer)
        if by := "question" in sig and self._deadline(text):
            return self._more(by)
        if s.stage == "wrap" and (s.booked or s.outcome in ("lead", "ordered", "booked")) and (noted := self._fact(text, sig)):
            return Plan(scripted=noted, open=True)           # "אה, והיא לברדורית", אחרי שהכול סוכם
        if s.stage == "wrap" and (plan := self._what_next(text, sig)):
            return plan
        if self.alone and s.stage == "wrap" and (s.booked or s.outcome in ("lead", "ordered", "booked")) and "question" not in sig and len(text.split()) >= 3 and not sig - {"yes", "sounds_ok"}:      # "אה, ויש לי שיער ממש ארוך"
            s.wishes.append(text.strip(" .!"))
            self._lead("הוסיף פרט אחרי הסיכום", text.strip())
            return Plan(scripted=self.line("noted_too"), open=True)
        if s.did("ticket") and (s.client or s.mode == "retention") and s.stage != "escalate" and "question" not in sig and len(text.split()) >= 3 and s.tries.get("added", 0) < 3 \
                and not sig & {"yes", "no", "mood:happy", "buy", "request", "account", "lost_item", "praise"}:
            return self._told_more(text)
        if s.mode == "service" and not s.asked and "question" not in sig and not s.client and "sales" in self.b.modes and self.b.pitch and not s.tries.get("pitch") and self._names_us(text):
            if self.b.problems and "support" in self.b.modes and not s.tries.get("which_side"):      # "אינטרנט" יכול להיות גם תקלה
                s.tries["which_side"] = s.turn
                return Plan(scripted=self._which_side())
            s.mode, s.stage = "sales", "discover"
            return self._sales(text, sig | {"what_offer"})
        if fresh and "question" not in sig and self.b.goal == "book" and "sales" in self.b.modes and self.b.discovery and len(text.split()) >= 3 and set(tokens(text)) & self.trade:
            s.mode, s.stage = "sales", "discover"            # "יש לי נורה אדומה בלוח המחוונים": זה בדיוק מה שמטפלים בו כאן, אז לא שואלים "איך אפשר לעזור?"
            return self._sales(text, sig)
        if s.mode == "service" and not s.asked and "question" not in sig and not s.client:      # עוד לא אמר למה התקשר, ובינתיים מספר על עצמו
            if s.tries.get("which_side") == s.turn - 1 and "sales" in self.b.modes:      # "לקוח שלנו, או מתעניין?"
                if signals.is_new(text) is False:
                    return Plan(scripted=f"{self.line('ack')} {self.line('how_help')}")
                s.mode, s.stage = "sales", "discover"
                return self._sales(text, sig)
            if s.tries.get("how_help") and "sales" in self.b.modes and self.b.discovery and "support" not in self.b.modes:      # אין כאן לקוחות עם תקלות, אז אין מה לשאול
                s.mode, s.stage = "sales", "discover"
                return self._sales(text, sig)
            if s.tries.get("how_help") and "sales" in self.b.modes and self.b.discovery and not s.tries.get("which_side"):      # כבר שאלנו במה לעזור. לא שואלים שוב אותו דבר
                s.tries["which_side"] = s.turn
                return Plan(lead=self._story(text, sig)[0], scripted=self._which_side())
            s.tries["how_help"] = 1
            say, _ = self._story(text, sig)
            if say or self._moment(sig) and "mood:sad" not in sig:
                return Plan(scripted=say, ask=self._resume()) if say else Plan(scripted=self._resume())
            if s.stage == "answer" and not s.actions and self._unclear(sig):
                n = self._stage_note("answer", "service")
                n.story = n.asks = True
                return self._llm(n, text, sig, ask=self._resume())
        return self._llm(self._stage_note("answer", "service"), text, sig)

    def _which_side(self) -> str:
        """לקוח שלנו, או מישהו חדש? למרפאה, למספרה ולמוסך לא "מצטרפים"."""
        return self.line("which_side" if self._plans() or self.b.goal != "book" else "which_side_visit")

    @staticmethod
    def _when_is_it(text: str, sig: set[str]) -> bool:
        return "when" in sig or bool(_WHEN_IS_IT.search(text))

    def _what_next(self, text: str, sig: set[str]) -> Plan | None:
        """הכול סוכם, והלקוח שואל מה קורה עכשיו או מתי. את היום והשעה סוגר הצוות, אז שואלים מתי נוח שיתקשרו."""
        s = self.s
        if s.outcome not in ("lead", "ordered", "ticket", "callback") or s.callback:
            return None
        if self._when_is_it(text, sig):
            s.waiting, s.callback_ok = "callback", True
            return Plan(scripted=f"{self.line('when_by_phone')} {self.line('when_call')}")
        return Plan(scripted=self.line("next_ordered" if s.did("payment_link") else "next_team_heavy" if self._heavy() else "next_team")) if "what_now" in sig else None

    def _known_answer(self, text: str, sig: set[str]) -> str:
        """שאלה שהעסק כתב לה תשובה: נאמרת כמו שהיא, מיד ובלי המודל. רק כשההתאמה ברורה והשאלה פשוטה."""
        s = self.s
        if again := self._that_too(text):
            return again
        if answer := "price_question" in sig and self._price_of_it(text) or self._look_up(self._about_it(text), sig):
            self._replied = s.turn
            if s.tries.get("unknown") != s.turn and (thing := self._thing(text, answer)):
                s.about, s.about_at = thing, s.turn
        return answer

    def _look_up(self, text: str, sig: set[str]) -> str:
        if "question" not in sig or sig & {"mood:angry", "mood:sad"}:
            return ""
        if len(text.split()) > 12:                           # שאלה ארוכה ומורכבת עונים בניסוח חופשי, חוץ ממתי מגיעים: את זה המודל נוטה להמציא
            asked = [x for x in re.split(r"(?<=[,.?!])\s+", text) if len(x.split()) <= 12 and signals.is_question(x)]
            return self._arrival(text) or (self._known_answer(asked[0], signals.detect(asked[0]) | {"question"}) if len(asked) == 1 and len(asked[0].split()) >= 3 else "")
        if known := self.know.exact(text):
            return self._once(self.fill(known), text)
        if confirmed := self._confirm(text) or self._is_it_free(text) or self._with_it(text):
            return confirmed
        if "discount" in sig and self.s.waiting in ("slot", "people", "name", "phone", "phone_ok") and not self.know.search(text, must="הנח"):
            self.s.objections["discount"] = self.s.objections.get("discount", 0) + 1      # באמצע קביעת תור לא מתחילים לשכנע מחדש
            self.store.add_gap(self.b.id, text, self.call_id, self.now())
            return self.line("no_discount")
        if "best_value" in sig and (best := self._best_value()):
            return best
        if "obj:commitment" in sig and _HOW_BOUND.search(text) and (rule := self.b.arguments.get("commitment") or self.b.cancel_policy):
            return self._once(self.fill(rule), text)         # "כמה זמן אני מחויב?"
        if signals.IF_I_LEAVE.search(text) and "visit_terms" not in sig and (rule := self.b.arguments.get("commitment") or self.b.cancel_policy):
            return self.fill(rule)                           # "מה קורה אם אני מבטלת באמצע החודש?"
        if _IF_NOT_GOOD.search(text) and (rule := next((x for x in (*self.b.policies, *(self.b.arguments.get(k, "") for k in ("trust", "think", "commitment"))) if _RETURNS.search(x) and not _BEFORE_IT.search(x)), "")):
            return self._once(self.fill(rule), text)         # "ומה אם הוא לא יתאים?"
        if _WHERE_WHO.search(text) and (self.s.did("ticket") or self.s.client):      # "איפה הטכנאי?" לא שואל איפה העסק
            return self.line("where_are_they")
        if _HOW_IT_WORKS.search(text) and self.s.mode in ("", "sales", "service") and not self.know.answer(text) and not self.s.tries.get("how_it_works"):
            self.s.tries["how_it_works"] = 1
            return self._how_it_works()
        if "visit_terms" in sig and (hours := self.b.calendar.get("cancel_hours")):
            return self.line("visit_terms", hours=f"{float(hours):g}")
        if "fees" in sig:                                    # "ובלי דמי חיבור או משהו?"
            if not (known := next((a for q, a in self.b.faq if "fees" in signals.detect(q)), "")):
                self.store.add_gap(self.b.id, text, self.call_id, self.now(), self.line("fees_none"))
                price = self.b.arguments.get("price", "")
                known = f"{self.line('fees_none')} {'' if self._told(price) else price}"
            return self.fill(_NO_FIRST.sub("כן, ", known) if _ALL_OF_IT.search(text) else known)      # "זה המחיר הסופי?" "כן"
        if self.s.tries.get("branches") and (_BRANCHES.search(text) or self.s.tries["branches"] == self.s.turn - 1 and _AND_THAT.search(text)):      # "ובתל אביב?"
            return self._unknown(text, self.line("one_place_again"))
        if _BRANCHES.search(text):                           # "יש לכם עוד סניף?"
            self.s.tries["branches"] = self.s.turn
            return self.fill(self.know.answer(text)) or self._unknown(text, self.line("one_place" if self.b.area else "fallback_unknown", area=self.b.area))
        if "where" in sig and (place := self.know.answer("איפה אתם נמצאים")):
            return self._once(self.fill(place), text)
        if usual := self._usual(text, sig):                  # חניה, תשלום, שעות, נגישות
            return usual
        if "suits" in sig and (fits := self._suits(text)):
            return fits
        if "cheapest" in sig and self.b.cheapest:
            now = next((p for p in self.b.products if p.id == self.s.focus and p.price and not p.addon), None)
            fit = [p for p in self.b.products if p.price and not p.addon and (not now or instead(now, p))]      # לזוג לא עונים "מזרן יחיד"
            low = min(fit, key=lambda p: p.price) if len(fit) < len([p for p in self.b.products if p.price and not p.addon]) else self.b.cheapest
            if low.id not in self.s.priced:
                return self.line("cheapest_is", cheapest=low.at)
            each = "" if self.s.tries.get("cheapest") else self._best_value() or self._once(self.fill(self.b.arguments.get("price", "")), text) if self.b.goal == "order" else self._best_value()
            self.s.tries["cheapest"] = 1                     # כבר שמע את המחיר הכי נמוך. אומרים שאין מתחתיו, ומה הכי משתלם
            return f"{self.line('cheapest_told' if low is self.b.cheapest else 'cheapest_yours')} {each}".strip()
        if "whats_in" in sig and not any(p.details for p in self.b.products) and not self.know.answer(text):
            return self._unknown(text, self.line("fallback_unknown"))
        if ("whats_in" in sig or (_ABOUT.search(text) or not self.s.priced and _WHAT_ABOUT.search(text)) and self._named(text, sure=True)) and (inside := self._whats_in(text)):
            return inside
        if _DO_YOU.search(text) and (does := self._meant(text)):      # "אני רוצה לקנות רכב יד שנייה, אתם בודקים?"
            return self._another_job(text, does) or f"{self._yes_we_do(does)} {does.details}".strip()
        if paced := self._how_often(text):                   # "אפשר לבוא פעם אחת בשבוע?"
            return self._once(paced, text)
        if _JUST_ONCE.search(text) and (one := next((p for p in self.b.products if p.price is not None and not p.addon and (p.id == self.b.first_step or p.units == 1) and not p.monthly), None)):
            self.s.focus, self.s.tries["once"] = one.id, self.s.turn      # "אפשר לבוא רק לשיעור אחד?"
            return self._once(f"{'' if _AND_ONE.search(text) else 'כן, '}{one.spoken}. {one.details}".strip(), text)
        if _HAVE.search(text) and (offered := self._named(text, sure=True) or self._named(_HAVE.sub(" ", text), sure=True)) and not self._for_others(text, offered[0]):
            return self._yes_we_do(offered[0])               # "יש אפשרות לקנות כרטיסייה?"
        if plan := self._which_plan(text):
            return self._once(plan, text)
        if "compare" in sig and (two := self._compare(text)):
            return two
        if "what_else" in sig and (more := self._what_else()):
            return more
        if "why_us" in sig and (why := next((self.fill(a) for k in ("competitor", "trust", "price", "commitment")
                                             if (a := self.b.arguments.get(k)) and not self.s.tries.get(f"why_{k}") and not self.s.tries.update({f"why_{k}": 1})), "")):
            return why
        if _LATER_ON.search(text) and (self.s.priced or "price_question" in sig):
            return self._once(self.fill(self.know.answer(text)) or self._how_long(text), text) or self._unknown(text, self.line("fallback_unknown"))
        if _FIRM_PRICE.search(text) and (firm := self.fill(self.b.arguments.get("price", ""))) and not self._told(firm):      # "אתם מתחייבים למחיר?"
            return firm
        if depends := self._price_depends(text):             # "המחיר תלוי באורך השיער?"
            return depends
        if "price_question" in sig and not self._named(text, sure=True) and (told := self._price_told(text)) \
                and (told != self._price_told("כמה זה עולה?") or set(tokens(COST.sub(" ", text))) & set(tokens(told))):
            return self._once(told, text)                    # "כמה עולה סתימה?": על זה העסק כתב תשובה, ולא מחיר
        if "price_question" in sig or self.s.priced and _AND_IF.search(text) and self._named(text, sure=True):
            return self._unpriced(text) or self._price(text) or self._no_price(text)
        if (about := self._about_hours(text)) != text and (hours := hours_answer(self.b.calendar, about, self.now())):
            return hours                                     # "ועד מתי?"
        known = self._its_hours(text) or hours_answer(self.b.calendar, text, self.now()) or self.know.answer(text) or self._in_details(text) or self._pointed(text)
        return self._once(self.fill(known), text) or self._arrival(text) or self._delicate(text) or self._do_you_do(text, sig)

    def _how_it_works(self) -> str:
        """"אני רוצה לדעת איך זה עובד": מה קורה מרגע שאומרים כן, לפי מה שהעסק הזה עושה. לא מחיר ולא נאום."""
        b = self.b
        if b.goal == "order":
            return self.line("how_order_ship" if b.delivery_fee is not None else "how_order")
        first = next((p for p in b.products if p.id == b.first_step), None)
        inside = f"{first.details.rstrip('.')}." if first and first.details and not self._told(first.details) else ""
        return f"{self.line(f'how_{b.goal}', what=self._what_we_book())} {inside}".strip()

    def _what_we_book(self) -> str:
        return str(self.b.calendar.get("what") or "")

    def _no_price(self, text: str) -> str:
        """אין מחירון. עסק שחוזר ללקוח נותן לו מחיר אז, וכל השאר מבררים. מה שהעסק כתב על המחיר נאמר בכל מקרה."""
        why = self.fill(self.b.arguments.get("price", ""))
        why = "" if self._told(why) else why
        if self.b.goal != "lead":
            return self._unknown(text, self.line("price_unknown"), why)
        if self.s.tries.get("no_price"):                     # "אבל בערך כמה?"
            return self._unknown(text, self.line("beyond_that"))
        self.s.tries["no_price"] = 1
        self.store.add_gap(self.b.id, text, self.call_id, self.now())
        return f"{why} {self.line('price_by_team')}".strip()

    def _unpriced(self, text: str) -> str:
        """"כמה עולה עיקור?", כשהמחיר שלו משתנה מלקוח ללקוח: לא עונים במחיר של משהו אחר."""
        about = next((p for p in self.b.products if p.id == self.s.recommended and p.price is None), None) if self.b.goal == "lead" and not self._named(text) else None
        if about and not self._by_quote_named(priced_thing(text)[1] or text):      # "וכמה זה יוצא?", על הובלת הדירה שהמלצנו עליה. לא המחיר של ספה
            return self._no_price(text)
        if not (p := self._by_quote_named(priced_thing(text)[1] or text)):
            return ""
        self.s.focus = p.id
        return self._once(self.fill(f"{p.spoken}. {p.details}".strip()), text)

    def _its_hours(self, text: str) -> str:
        """"כמה עולה העסקית?" "89 ₪." "עד איזו שעה?": השעות של מה שדיברנו עליו עכשיו, ולא של כל המקום."""
        s = self.s
        p = next((p for p in self.b.products if p.id == s.focus or len(s.priced) == 1 and p.id == s.priced[0]), None)
        if not p or not _TILL_WHEN.match(text) or p.name not in self.last_reply:
            return ""
        parts = [c.strip(" .") for c in re.split(r"[.;] ?|, ", p.details) if c.strip(" .")]
        if told := next((c for c in parts if _AN_HOUR.search(c)), ""):
            return f"{told}."
        days = next((c for c in parts if _ON_DAYS.search(c)), "")
        return self._unknown(text, self.line("topic_unknown", about=f"השעות של {p.name}"), f"זה {days}." if days else "")

    def _in_details(self, text: str) -> str:
        """"יש אחריות?", "כמה גיגה?": התשובה כבר כתובה בפרטים של המוצר שמדברים עליו."""
        s = self.s
        about = [p for p in self.b.products if p.id in s.basket or p.id in (s.focus, s.recommended)]
        names = {t for p in about for t in tokens(p.name)}
        asked = [w for w in re.findall(r"[א-ת]{2,}|\d+", text) if tokens(w) and tokens(w)[0] not in names]
        for clause in (c for p in about for c in re.split(r"[.;] ?|, ", f"{p.details}. {p.benefit}") if c.strip()):
            have = set(tokens(clause))
            rest = [w for w in asked if tokens(w)[0] not in have]
            if not asked or len(rest) == len(asked) or any(not w.isdigit() and w not in _LENGTHS for w in rest):
                continue
            clause = re.sub(r"^ו?עם ", "", self.fill(clause.strip()))
            yes = not rest and not _WHICH.search(text) and not _NEGATED.search(clause) and not _NEGATED.search(text)
            return f"{'כן, ' if yes else ''}{clause}."
        return ""

    def _pointed(self, text: str) -> str:
        """"אני בהיריון, חודש חמישי, זה בסדר?": השאלה היא על מה שנאמר לפניה."""
        if m := _IS_THAT_OK.search(text):
            return next((a for x in re.split(r"[,.]\s*", text[:m.start()]) if (a := self.know.answer(x))), "")
        *before, last = re.split(r"[,.]\s*", text.strip())    # "הבן שלי בן חמש, אתם מקבלים ילדים?"
        return self.know.answer(last) if before and len(last.split()) >= 2 else ""

    def _meant(self, text: str) -> Product | None:
        """המוצר היחיד שהעסק כתב עליו "מתאים למי שאומר...", והלקוח אמר בדיוק את זה."""
        hits = [p for p in self.b.products if any(self._means(text, m) for m in p.match)]
        return hits[0] if len(hits) == 1 else None

    def _on_topic(self, text: str) -> str:
        """"רוצה לדעת על ההחזר במקרה של פציעה" היא שאלה על דבר אחד, ולא "מה אתם מציעים?"."""
        if plan := self._which_plan(text):
            return plan
        m = _TOPIC.search(text)
        return self.fill(self.know.answer(m["what"])) or self._delicate(m["what"]) if m else ""

    def _which_plan(self, text: str) -> str:
        """"על איזו תוכנית מדברים?": המוצר שעל הפרק, המחיר שלו ומה יש בו."""
        s = self.s
        p = next((p for p in self.b.products if p.price is not None and p.id == (s.focus or (s.priced or [self.b.first_step])[0])), None) if _WHICH_PLAN.search(text) else None
        s.focus = p.id if p else s.focus
        return f"{p.spoken}. {p.details}".strip() if p else ""

    def _names_us(self, text: str) -> bool:
        """"אז בואי נגיד על פילאטיס מכשירים": אמר על מה הוא מתקשר, ועוד לא מה הוא רוצה לדעת."""
        said, ours = set(tokens(text)), set(tokens(f"{self.b.category} {self.b.name} {' '.join(p.name for p in self.b.products)}"))
        return len(text.split()) <= 8 and bool(said & ours) and len(said - ours) <= 2

    def _opening_hours(self, text: str, sig: set[str]) -> Plan | None:
        """"אתם עובדים מחר?" ואחרי זה "ובערב חג?". אחר כך מציעים לקבוע, ולא חוקרים אותו."""
        s = self.s
        books = self.b.goal == "book" and "sales" in self.b.modes and not s.booked
        if s.tries.get("hours") == s.turn - 1 and "yes" in sig and books:      # "לקבוע לך משהו?" "כן"
            s.mode = "sales"
            return self._close(text, sig | {"buy"})
        asked = "question" in sig or self._about_hours(text) != text
        if not asked or not hours_answer(self.b.calendar, self._about_hours(text), self.now()) or not (answer := self._known_answer(text, sig | {"question"})):
            return None
        first = not s.tries.get("hours")
        s.tries["hours"] = s.turn
        return Plan(scripted=answer, ask=self.line("book_after_hours") if books and first else "", open=not (books and first))

    def _walk_in(self, text: str, sig: set[str]) -> Plan | None:
        """"אפשר לבוא בלי להזמין?": אומרים את האמת, ומציעים לשמור מקום. "כן" אחרי זה הוא כן להזמנה."""
        s = self.s
        if s.tries.get("walk_in") == s.turn - 1 and sig & {"no", "obj:no_need"} and "question" not in sig:      # "לא תודה, ננסה את מזלנו"
            return Plan(scripted=self.line("walk_in_ok"), end=True)
        if self.b.goal != "book" or s.booked or s.waiting or not _WALK_IN.search(text) or not signals.is_question(text) or self.know.answer(text):
            return None
        s.mode, s.tries["hours"], s.tries["walk_in"] = s.mode or "service", s.turn, s.turn
        return Plan(scripted=self.line("walk_in"))

    def _about_hours(self, text: str) -> str:
        """"ובערב חג?" אחרי "אתם עובדים מחר?" היא אותה שאלה, על יום אחר."""
        s = self.s
        if s.tries.get("hours") != s.turn - 1 or len(text.split()) > 5:
            return text
        if _TILL.search(text) and (day := _WHICH_DAY.search(self.last_reply)):
            return f"{text} אתם פתוחים ביום {day[1]}"
        if not (day := _WHICH_DAY.search(text)):
            return text
        return f"עד מתי אתם פתוחים ביום {day[1]}" if "עד " in text else f"אתם פתוחים {text.lstrip('ו ')}"

    def _once(self, answer: str, text: str) -> str:
        """מי ששמע את התשובה ועדיין שואל רוצה פרט שאין בה. לא אומרים אותה שוב, אלא מודים בזה ומבררים."""
        if not answer or answer.rstrip(".") not in self.last_reply:
            return answer
        if _AND_THAT.search(text) and (also := set(tokens(text))) and also <= set(tokens(answer)):      # "התשלום באשראי או בביט." "ובביט?"
            return f"כן, גם {re.sub(r'^(?:ו(?=[בל])|ו?גם |ו)', '', text.strip(' ?.!'))}."
        if _AND_ALSO.match(text) and not set(tokens(text)) & set(tokens(self.said[-2] if len(self.said) > 1 else "")):
            return self.line("same_there")
        if _WHAT_WAS_IT.search(text) and not self.s.tries.get("again"):      # "איפה זה כתוב?", והרגע אמרנו: לא שמע, ולא רוצה פרט אחר
            self.s.tries["again"] = 1
            return f"{self.line('say_again')} {answer}"
        parts, asked = re.split(r"(?<=[.!?])\s+", answer), set(tokens(text))
        heard = [w.removeprefix("ו") for w in re.findall(r"[א-ת]{4,}", text)]
        score = {p: len(asked & set(tokens(p))) + sum(w in p for w in heard) for p in reversed(parts)}
        best = max(score, key=score.__getitem__)
        amount = "כמה" in text and not re.search(r"\d", best)      # "ואחרי שנה כמה זה יעלה": רוצה מספר, ואין לנו
        if len(parts) > 1 and score[best] and not amount and not self.s.tries.get("part"):      # "ואחרי השנה?": רק החלק הזה, ולא הכול מההתחלה
            self.s.tries["part"] = 1
            return best
        return self._unknown(text, self.line("beyond_that"))

    def _arrival(self, text: str) -> str:
        """"אפשר שיבואו אחר הצהריים?" אצל עסק שסוגר את המועד בטלפון: רושמים מה נוח ללקוח, ואומרים איך זה נקבע."""
        if self.b.goal == "book" or self.books and not self.s.waiting or not (_ARRIVAL.search(text) or _IT_COMES.search(text)):
            return ""
        when = find_when(text, self.now())
        if not when and not _WHICH_HOURS.search(text):
            return ""
        return f"{self._how_soon(text, when)} {self.line('when_by_phone')}".strip()

    def _how_soon(self, text: str, when: Any = None, asked: bool = False) -> str:
        """מה שכבר ידוע על המועד: מה הלקוח ביקש, או תוך כמה זמן העסק מתחייב ("מתקינים תוך חמישה ימי עסקים")."""
        if when:
            told = self._time_said(text, when)
            self.s.learned.append(("מתי נוח", told))
            return self.line("noted_when" if asked or ENDS.search(text) else "when_noted", when=told)
        soon = [p.rstrip(".") + "." for p in self.b.policies if _SOON.search(p)]
        near = next((p for p in soon if roots(p) & roots(text)), "")      # "להתקין" ו"התקנה" הן אותו שורש
        return self.fill(near or (soon[0] if len(soon) == 1 and _IT_COMES.search(text) else ""))

    def _time_said(self, text: str, when: Any) -> str:
        """המועד כמו שנחזור עליו. "ב-8" אחרי "להערב" הוא שמונה בערב, ובלי זה פשוט "בשמונה": לא מנחשים בשבילו בוקר."""
        s = self.s
        if when.part:
            s.tries["part_said"] = int(when.part[0])
        if when.hour is None or when.said or _DAY_PART.search(text) or when.hour > 12:
            return when_phrase(when, self.now())
        if s.tries.get("part_said", 0) >= 12:
            when.hour += 12 if when.hour < 12 else 0
            return when_phrase(when, self.now())
        return re.sub(rf" {_DAY_PART.pattern}$", "", when_phrase(when, self.now()))

    def _how_long(self, text: str) -> str:
        """"לכמה זמן המחיר הזה?", "וזה קבוע?": מה שהעסק כתב על זה. ריק כשהוא לא כתב, או כשנשאל מה קורה אחר כך."""
        if re.search("אחרי|הבאה|השנייה", text):
            return ""
        return self.fill(next((p.rstrip(".") + "." for p in self.b.policies if _FIXED_FOR.search(p)), ""))

    def _delicate(self, text: str) -> str:
        """כסף חזרה, אחריות, ביטוח: טעות כאן עולה לעסק ביוקר. מה שלא כתוב לא נמסר למודל לניסוח, אלא נאמר ישר שמבררים."""
        topic = unwritten(text, self.guard_text)
        if not topic:
            return ""
        near = self.fill(self.b.arguments.get("commitment", "")) if topic in ("החזר כספי", "קנס") else ""
        return self._unknown(text, self.line("fallback_unknown"), near)

    def _unknown(self, text: str, said: str, near: str = "") -> str:
        """אין תשובה, ואומרים את זה. השאלה נרשמת לבעל העסק, והלקוח יקבל אליה תשובה. ``near``: הדבר הקרוב שכן ידוע."""
        self.s.owed, self.s.tries["unknown"], self._replied = text, self.s.turn, self.s.turn
        self.store.add_gap(self.b.id, text, self.call_id, self.now())
        return f"{said} {self.line('known_near')} {near}" if near else said

    # ------------------------------------------------------------ בניית ההנחיה למודל

    def _stage_note(self, stage: str, mode: str = "sales", facts: list[str] | None = None, extra: str = "") -> Note:
        st = STAGES[mode][stage]
        return Note(goal=st["goal"], do=[st["do"], *([extra] if extra else [])], facts=facts or [], story=stage in ("follow", "discover", "reflect"))

    def _llm(self, n: Note, text: str, sig: set[str], ask: str = "", suffix: str = "") -> Plan:
        """המודל מנסח. ``suffix`` ו-``ask`` נאמרים אחריו מילה במילה, והוא מתבקש לא לשאול בעצמו."""
        if "mood:angry" in sig:
            n.do.insert(0, "הלקוח כועס. להכיר בזה במילים ספורות, ואז לטפל. לא לומר לו להירגע.")
        if "mood:sad" in sig:
            n.do.insert(0, "הלקוח סיפר משהו קשה. קודם כול אנושיות, בכמה מילים. לא למכור עכשיו.")
        asks = "question" in sig or "price_question" in sig
        found = self.know.search(text) if asks else []
        n.facts += [f for f in found if f not in n.facts]
        price = ""
        if "price_question" in sig and self.b.products:
            price = self._price(text)
            n.do.insert(0, f"הלקוח שאל מחיר. לומר לו אותו ישר, בלי \"זה תלוי\": {price}")
        unknown = "question" in sig and not n.facts and not price
        if unknown and self.s.mode != "support" and "mood:angry" not in sig and self._no_clue(text):
            self.s.tries["no_clue"] = self.s.tries.get("no_clue", 0) + 1
            said = self._unknown(text, self.line("fallback_unknown" if self.s.tries["no_clue"] == 1 else "unknown_more"))
            return Plan(scripted=f"{said} {suffix}".strip(), open=not suffix)
        if unknown:                                          # בלי שאלה בסוף: מי שלא קיבל תשובה לא רוצה לענות על שאלה
            n.do.append("אם התשובה לא כתובה במידע, לומר את זה כבר במשפט הראשון, בפשטות, ושנברר ונחזור עם תשובה. אפשר להוסיף את הדבר הכי קרוב שכן כתוב. לא לנחש.")
        if self.alone and asks and not price and "mood:angry" not in sig:      # אין מי שינסח מהעובדות. אומרים ביושר שמבררים, ומה שקרוב לזה נאמר כמו שהעסק כתב אותו
            near = next((f for f in self.know.search(text, k=1, min_score=_NEAR) if not self._told(f)), "")
            said = self._unknown(text, self.line("fallback_unknown"), self.fill(near.split("? ")[-1]))
            return Plan(scripted=f"{said} {suffix}".strip(), open=not suffix)
        example = [] if asks and n.facts else examples.pick(text, self.s.mode, sig, self._examples_for(), self._shown)
        self._shown |= {e.customer for e in example}
        shown = examples.show(example, self.b.agent.gender, self.s.address)
        if n.story and not asks:                             # איך מגיבים לסיפורים קרובים. מודל קטן מחקה אורך וטון טוב יותר ממה שהוא מבין הוראות
            shown = "\n".join(x for x in (shown, *(self._story_example(heard, st, n.asks) for heard, st in stories.like(text))) if x)
        return Plan(note=self._render(n, shown), facts=" ".join(n.facts), price=price,
                    suffix=suffix, ask="" if unknown and not suffix else ask, later=ask if unknown else "", open=unknown and not suffix and not n.asks,
                    free=n.asks, brief=not asks, sense=self._unclear(sig))

    def _no_clue(self, text: str) -> bool:
        """שאלה פשוטה על העסק, ואף מילה ממנה לא מופיעה במה שהוא כתב. גם המודל לא יידע, אז לא ממתינים לו, ואומרים את זה מיד."""
        if len(text.split()) > 9 or "!" in text or not _ASKS_US.match(text) or _EXPLAIN.search(text):
            return False
        asked = [w for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}", text) if (t := tokens(w)) and t[0] not in COMMON and stem(w) not in COMMON]
        return bool(asked) and not any(t in self.vocabulary for w in asked for t in tokens(w))

    def _story_example(self, heard: str, st: dict, asks: bool) -> str:
        return f"לקוח: {heard}\nתשובה: " + self.fill(" ".join([st["say"][0], *(st.get("ask", [])[:1] if asks else [])]))

    def _examples_for(self) -> str:
        """רגעים שנקבעים מהשיחה ולא מהמשפט: למה הלקוח עוזב."""
        return f"cancel_{self.s.cancel_reason}" if self.s.mode == "retention" and self.s.cancel_reason else ""

    def _price(self, text: str, recap: bool = False) -> str:
        """משפט מחיר מדויק: המוצרים שהלקוח שאל עליהם, ואם לא ציין אז הזול ביותר ועוד אחד. ``recap``: לחזור על מה שכבר נאמר."""
        priced = [p for p in self.b.products if p.price is not None]
        told = [p for p in priced if p.id in self.s.priced]
        if _EACH.search(text) and (each := [p for p in priced if p.unit_price() and p.unit and stem(p.unit) in tokens(text)]):      # "וכמה זה יוצא לשיעור?"
            p = next((p for p in each if p.id == self.s.focus), None) or next((p for p in each if p in told), each[0])
            return f"{p.spoken}. {self.line('each_unit', price=_num(p.unit_price()), unit=p.unit)}"
        us = self.s.people if how_many(text) and not self._one_for_all() and self.calendar().capacity > 1 else 1
        if us > 1 and (p := next((p for p in priced if p.id == (self.s.focus or self.b.first_step)), None)):      # "וכמה זה לשתינו?"
            return f"{p.spoken}. {self.line('price_each', total=_num(p.price * us))}" if p.price else f"{p.spoken}."
        if _YEARLY.search(text) and (p := next((p for p in priced if p.id == (self.s.focus or (self.s.priced or [""])[0])), None) or next((p for p in priced if p.price and not p.addon), None)) and "חודש" in p.per:
            return self.line("price_year", price=p.spoken, total=_num(p.price * 12))
        if _EVERY_PRICE.search(text) and len(main := sorted((p for p in priced if not p.addon), key=lambda p: p.price)) > 2:      # "המחיר לכל מה שאתם מציעים"
            rest = " ו".join(p.name for p in main[3:5])
            return f"{', '.join(p.spoken for p in main[:2])}, ו{main[2].spoken}." + (f" {self.line('also_have', what=rest)}" if rest else "")
        if told and (recap or _TOLD_PRICE.search(text)):     # "כמה אמרת?"
            hits = told[:2]
        else:
            now = self._being_booked()                       # "כמה זה עולה?", כשכבר קובעים תור ללק ג'ל
            about = [p for p in priced if p.id == (now or self.s.focus)]
            if self.b.goal == "order" and (exact := [m.one for m in mentions(priced, text) if m.one and m.sure]):      # "כמה עולה אייפון 15?", כשיש גם "אייפון 15 פרו"
                return self._price_again(exact[:1]) if len(exact) == 1 and exact[0] in told else ", ו".join(p.spoken for p in exact[:3]) + "."
            called = priced_thing(text)[1]                   # "כמה עולה המגבר?": כך קוראים לזה הלקוחות, והעסק כתב את זה ליד המוצר
            hits = [one] if called and (one := self._thing_now(called) or self._meant(called)) and one.price is not None else \
                sorted(self._named(text) or about or self._spoke_of(priced) or [p for p in priced if not p.addon] or priced, key=lambda p: p.price)[:2]
            if hits and all(p in told for p in hits):
                return self._price_again(hits)
        return ", ו".join(p.spoken for p in hits) + "." if hits else ""

    def _spoke_of(self, priced: list[Product]) -> list[Product]:
        """"אני צריך טיפול לרכב", ואחרי שאלה או שתיים "כמה זה עולה?": המחיר של הטיפולים, ולא של שני הדברים הכי זולים במחירון."""
        said = set(tokens(" ".join(self.said[:-1])))
        hits = [p for p in priced if not p.addon and said & set(tokens(p.name))]
        return hits if len(hits) < 3 else []

    def _being_booked(self) -> str:
        """מה קובעים עכשיו. מי שבא עם כאב, ולא נקב בשם של טיפול, מתחיל במה שהעסק מתחיל בו."""
        s = self.s
        if not (s.waiting or s.booked):
            return ""
        if s.service or s.focus or not (s.booked or s.slots) or any(p.monthly for p in self.b.products):
            return s.service
        return self.b.first_step

    def _named(self, text: str, sure: bool = False) -> list[Product]:
        """המוצרים שהלקוח מדבר עליהם, גם אם אמר "פעמיים בשבוע" ולא את השם. מילה שמופיעה בכל המוצרים כמעט לא נחשבת.

        ``sure``: רק מוצר אחד ברור, במשפט שלא מדבר על שום דבר אחר.
        """
        priced = [p for p in self.b.products if p.price is not None]
        if signals.FIRST_TIME.search(text) and (first := next((p for p in priced if p.id == self.b.first_step), None)):      # "כמה עולה השיעור הראשון?"
            return [first]
        words = {p.id: set(tokens(f"{p.name} {p.per} {p.say}")) for p in priced}
        asked = set(tokens(COST.sub("", text)))
        score = {i: sum(1 / sum(t in o for o in words.values()) for t in asked & w) for i, w in words.items()}
        best = max(score.values(), default=0)
        hits = [p for p in priced if best >= 0.5 and score[p.id] == best]
        if len(hits) != 1 and (one := self._by_size(text)):
            return [one]
        if sure and (len(hits) != 1 or best < 1 or len(asked & words[hits[0].id]) < 0.6 * len(asked)):
            return []
        return hits

    def _by_name(self, text: str) -> Product | None:
        """"מה בדיוק נכלל בתפריט של העסקית?": מילה מהשם של מוצר אחד, שאין בשם של אף מוצר אחר."""
        names, asked = {p.id: set(tokens(p.name)) for p in self.b.products}, set(tokens(text))
        hits = [p for p in self.b.products if asked & names[p.id] - set().union(*(n for i, n in names.items() if i != p.id))]
        return hits[0] if len(hits) == 1 else None

    def _by_size(self, text: str) -> Product | None:
        """"החבילה הבסיסית", "המנוי הגדול": המוצר הזול או היקר מבין אלה שמשלמים עליהם באותה צורה."""
        if not (m := _SIZE.search(text)):
            return None
        priced = [p for p in self.b.products if p.price and not p.addon]
        same = [p for p in priced if stem(m[1]) in tokens(p.name)] or [p for p in priced if p.per and "חודש" in p.per] or priced
        return (min if m[2] else max)(same, key=lambda p: p.price) if len(same) > 1 else None

    def _price_again(self, told: list[Product]) -> str:
        """שאלו שוב על מחיר שכבר נאמר, אז מה שחסר ללקוח הוא התמונה: מה זה כולל, או מה בא אחריו."""
        if (extra := next((p for p in self.b.products if p.id == self.s.addon_id), None)) and told[0].price and extra.per == told[0].per:
            return self.line("price_total", main=told[0].spoken, extra=f"{extra.name} ב-{_num(extra.price)}", total=_num(told[0].price + extra.price), per=extra.per)
        after = [p for p in self.b.products if p.price and not p.addon and p.price > told[-1].price and p.id not in self.s.priced and not told[0].addon and self._next_tier(told[0], p)]
        more = self.line("price_next" if told[0].id == self.b.first_step else "price_up", next=min(after, key=lambda p: p.price).spoken) if after else f"{told[0].details.rstrip('.')}." if told[0].details and not self._told(told[0].details) else ""
        return f"{self.line('price_again', price=told[0].spoken)} {more}".strip()

    def _next_tier(self, a: Product, b: Product) -> bool:
        """"סיב 600" ו"סיב 1000" הם אותו דבר בגודל אחר. "צבע שורשים" ו"החלקה" לא, ואף אחד לא "ממשיך" מאחד לשני."""
        alike = bool(set(tokens(a.name)) & set(tokens(b.name)))
        return alike or b.monthly if a.id == self.b.first_step else alike and a.per == b.per and self.b.goal != "order"

    def _suits(self, text: str) -> str:
        """"זה מתאים לה?": מה שהעסק כתב על מצב כזה, ואם לא כתב אז מה שהוא אומר למי שחושש שזה לא בשבילו."""
        s = self.s
        if known := self._once(self.fill(self.know.answer(text)), text):
            return known
        if need := next((x for x in (*self._needs(text), *self._needs(" . ".join(self.said))) if x not in s.used_needs), ""):
            s.used_needs.append(need)
            return self.fill(need)
        product = self._fit(sure=True)
        if product and not s.pitched:
            s.stage, s.pitched, s.focus = "match", s.pitched + 1, product.id
            return self._recommendation(product)
        anyone = self.fill(self.b.arguments.get("not_for_me", ""))
        return "" if self._told(anyone) else anyone

    def _whats_in(self, text: str) -> str:
        """"מה אני מקבל ב-420 האלה?": מה כלול במוצר שמדברים עליו, וכמה יוצאת כל יחידה. רק מה שהעסק כתב, ופעם אחת לכל מוצר."""
        s, told = self.s, set(number_words(text))
        priced = [p for p in self.b.products if p.price is not None]
        p = next((p for p in priced if p.price and p.price in told), None) or next(iter(self._named(text, sure=True)), None) or self._by_name(text) \
            or next((p for p in priced if p.id == (s.focus or (s.priced or [self.b.first_step])[0])), None) \
            or next((p for p in priced if not p.addon), None)      # נאמרו שני מחירים: מתחילים מהראשון
        inside = p and (p.details or self.fill(self.b.arguments.get("price", "")))
        times = s.tries.get(f"inside_{p.id}", 0) if p else 0
        if inside and times == 2 and "sales" in self.b.modes and not s.tries.get("send_offer") and not s.did("send_info"):      # שואל בפעם השלישית
            s.tries |= {f"inside_{p.id}": 3, "send_offer": s.turn}
            return self.line("inside_in_writing")
        if not inside or times > 1 or self._told(inside) and set(tokens(text)) & set(tokens(inside)) - set(tokens(f"{p.name} כולל כלול כלולה נכלל מקבלים")):
            return ""                                        # כבר שמע מה כלול, ועכשיו שואל על דבר אחד מתוכו: "ומה כולל הטכנאי?"
        times = times or self._told(inside)
        s.tries[f"inside_{p.id}"], s.focus = times + 1, p.id
        if times:                                            # שואל שוב: אולי הוא מחפש אותיות קטנות. אומרים שזה הכול, ומוסיפים מה שכתוב על תשלומים
            more = _NO_FIRST.sub("", next((a for q, a in self.b.faq if "fees" in signals.detect(q)), ""))
            return f"{self.line('inside_again')} {inside.rstrip('.')}. {'' if self._told(more) else self.fill(more)}".strip()
        each = self.line("each_unit", price=_num(p.unit_price()), unit=p.unit) if p.details and p.unit_price() and p.unit else ""
        name = f"{p.spoken}." if not (s.priced or s.pitched) and p.spoken not in self.last_reply else ""      # "מה כלול בחבילה?", ועוד לא אמרנו באיזו
        return " ".join(f"{name} {inside.rstrip('.')}. {each}".split())

    def _is_so(self, text: str, known: str) -> bool:
        """"זה קבוע לשנה, נכון?": האם כל מה שהלקוח אמר כתוב במשפט אחד, ובאותו כיוון. שנה היא לא שנתיים, ו"יש" הוא לא "אין"."""
        claim = _RIGHT.sub(" ", text)
        words = [w for w in re.findall(r"[א-ת]{2,}|\d+", claim) if not {w, w.lstrip("וש")} & _PADDING and not _NEGATED.fullmatch(w)]
        for line in re.split(r"(?<=[.!?])\s+", known):
            have = {f for w in re.findall(r"[א-ת]{2,}|\d+", line) for f in _forms(w)}
            if words and not line.endswith("?") and all(_forms(w) & have for w in words) and bool(_NEGATED.search(claim)) == bool(_NEGATED.search(line)):
                return True
        return False

    def _confirm(self, text: str) -> str:
        """הלקוח מוודא: "זה 99 לחודש, נכון?", "זה באמת 99?", "אין התחייבות, נכון?". אומרים "כן" רק על מה שכתוב, ועל מחיר אומרים גם של מה הוא."""
        if len(parts := re.split(r"(?<=\?)\s+", text.strip())) > 1 and _RIGHT.search(parts[0]):      # "רק קבוצות קטנות, לא? זה מה שמעניין אותי"
            text = parts[0]
        said = set(number_words(text))
        if not _RIGHT.search(text) and not (said and _ECHO.search(text) and len(text.split()) <= 8 and not re.search("כמה|אחרי", text)):
            return ""
        product = next((p for p in self.b.products if p.price and p.price in said), None)
        if product:
            return f"כן, {product.spoken}." if self._is_so(text, " ".join(x.rstrip(".") for x in (product.line(), product.spoken))) else ""
        if said and _MONEY.search(text) and (price := self._price(text, recap=True)):
            return f"{self.line('not_quite')} {price}"
        return self.line("right") if _RIGHT.search(text) and self._is_so(text, self.offered) else ""

    def _compare(self, text: str) -> str:
        """"מה ההבדל ביניהם?": לשני המוצרים שדיברנו עליהם אומרים בשביל מי כל אחד. המספרים כבר נאמרו."""
        main = sorted((p for p in self.b.products if p.price is not None and not p.addon and p.fits), key=lambda p: p.price)
        named = self._named(text)
        two = [p for p in main if p in named] if len(named) == 2 else [p for p in main if p.id in self.s.priced][:2]
        return self._compare_two(*two) if len(two) == 2 else ""

    def _what_else(self) -> str:
        """"מה עוד יש לכם?": מה שעוד לא נאמר, עד שתי אפשרויות. בפעם הראשונה, "איזה מסלולים יש?", פותחים את הרשימה."""
        rest = sorted((p for p in self.b.products if p.price is not None and p.id not in self.s.priced), key=lambda p: (p.addon, p.price))
        some = [p for p in rest if p.addon == rest[0].addon][:2]
        if not some:
            return self.line("options_done")
        return self.line("options" if not self.s.priced else "also_two" if len(some) == 2 else "also", what=", ו".join(p.spoken for p in some))

    def _best_value(self) -> str:
        """"מה הכי משתלם?" היא שאלה עם תשובה, ולא הזמנה להקריא מחירון: מה שיוצא הכי זול ליחידה, ובשביל מי זה."""
        each = sorted((p for p in self.b.products if p.unit_price() and p.unit), key=lambda p: p.unit_price())
        if not each:
            return ""
        best = each[0]
        self.s.focus = best.id
        told = set(tokens(best.spoken))                      # "פעמיים בשבוע... משתלם למי שרוצה פעמיים בשבוע" לא אומר כלום
        fits = f" זה משתלם ל{best.fits.rstrip('.')}." if best.fits and len(set(tokens(best.fits)) - told) >= 2 else ""
        return f"{self.line('best_value')} {best.spoken}, יוצא {_num(best.unit_price())} ₪ ל{best.unit}.{fits}"

    def _render(self, n: Note, example: str = "") -> str:
        s = self.s
        out = [f"מטרה: {n.goal}", "מה לעשות: " + " ".join(n.do)]
        if n.facts:
            out.append("עובדות רלוונטיות: " + " | ".join(n.facts))
        if n.say:
            out.append(f"ניסוח לדוגמה, להתאים ולא להעתיק: \"{n.say}\"")
        if n.avoid:
            out.append(f"אסור: {n.avoid.rstrip('.')}.")
        if s.address == FEM:
            out.append("הלקוחה היא אישה: לפנות אליה בלשון נקבה (את, תוכלי, מעוניינת).")
        elif s.address == MASC:
            out.append("הלקוח הוא גבר: לפנות אליו בלשון זכר (אתה, תוכל, מעוניין).")
        else:
            out.append("מין הלקוח לא ידוע: לנסח בלי אתה או את, למשל \"אפשר\", \"נוח לך\".")
        if s.name:
            out.append(f"שם הלקוח: {s.name}. לא להשתמש בשם בכל תשובה.")
        if self._worn:
            out.append("המילה \"מתאים\" כבר נאמרה בשיחה. לבחור מילה אחרת.")
        if example:
            out.append(f"ככה נשמעת תשובה טובה ברגע דומה, אצל עסק אחר. ללמוד את הסגנון, לא את התוכן:\n{example}")
        if s.hurry:
            out.append("הלקוח ממהר: משפט אחד קצר, ישר לעניין.")
        out.append(f"עד {min(n.words, 14) if s.hurry else n.words} מילים" + (", ושאלה אחת קצרה בסוף." if n.asks else ". בלי לשאול שאלה."))
        if self.openers:
            out.append("לא לפתוח ב: " + ", ".join(dict.fromkeys(self.openers)) + ".")
        return "\n".join(out)

    def _filler(self, sig: set[str]) -> str:
        if sig & {"mood:angry", "mood:sad", "problem", "cancel"}:
            return self.line("filler_trouble")
        return self.line("filler_question" if sig & {"question", "price_question"} else "filler_statement")
