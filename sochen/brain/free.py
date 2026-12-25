"""שיחה חופשית: המודל מדבר, והקוד רק שומר עליו.

כאן אין משפטים מוכנים. המודל שומע את האדם ועונה במילים שלו, על כל נושא. הקוד עושה רק מה שאסור לטעות בו:
רושם שם וטלפון וחוזר עליהם, חוסם מחיר שהומצא, מסתיר מספר כרטיס, ויודע מתי נפרדים.

המודל רץ בלי כרטיס מסך, ולכן ההנחיות והשיחה רק מתארכות ואף פעם לא משתנות: את מה שכבר קרא הוא לא קורא שוב.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import sqlite3
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path

from ..hebrew import gender as gender_mod
from ..hebrew.numbers import MASC, spell_digits
from ..hebrew.names import KNOWN, name_gender
from ..hebrew.gender import detect as detect_gender
from ..hebrew.parse import _ALSO_THINGS, find_phone, number_words, partial_digits, spoken_digits
from ..hebrew.patterns import rx
from ..hebrew.register import colloquial
from ..hebrew.sentences import SentenceStream, split_sentences
from ..hebrew.speech import clean, resolve_gender_slashes
from ..store import Store
from . import signals
from .business import Business, fill
from .conversation import _CARD, _LABEL, _SUMMARY, Conversation, Say, _asks
from .ideas import _THERE, Ideas
from .llm import LLMError
from .meaning import SURE, Replies, Reply
from .harm import CALMED, CASES, HARM_LINES, NOT_ME, harm
from .plan import Plan
from .mirror import MIRROR_LINES, STRONG, facts, mirror
from .stage import CURTAIN, CURTAIN_KNOWN, CURTAIN_UP, WHICH_SHOP, stand_in, wanted
from .stage import ALLERGY, BODY, CARRY_ON, LEARNED, PROVED, TEACH, WEEP
from .sums import _LOST_ASKED, _WORTH_ASKED, ASKS_TOTAL, CORRECTS, HEDGED, OFTEN, reckon
from .wiki import Wiki, everyday, question_words, stem, stems

log = logging.getLogger("sochen.free")

_ACT = rx(r"(?:נגיד |בוא נגיד |תחשוב )?(?:ש)?אני (?:ה)?לקוחה?(?![א-ת])(?: שלך| שמתקשרת?| עכשיו)?(?! (?:ה)?ראשו)(?! של(?:כם|ך) כבר| טובה? של| קבועה? של| של )|ת(?:היה|היי|הי) (?:עכשיו )?(?:ה)?(?:נציגה?|מזכירה?|פקידה?|מוכרת?)|"
          r"(?:בוא|בואי|אפשר|רוצה|יאללה|טוב|אוקיי|סבבה)?,? ?(?:נעשה |לעשות |עכשיו )*(?:ניסיון|סימולציה|הדגמה|(?:נ?נסה|לנסות|נבדוק|לבדוק) אותך)|תעשה כאילו|תדגים|משחק תפקידים|אני מתקשרת? (?:לעסק|להזמין)")
_OFFERED = re.compile(r"שלקוח שלך היה שואל|הכי מסובכת שלך|אתה הלקוח|(?:אתה|את|תהיה|תהיי) הלקוחה?|כמו לקוח|כאילו התקשרת|נגיד: שלום|שבאמת שאלו אותך")          # הצענו הדגמה, ו"יאללה" עכשיו אומר כן
_STOP = rx(r"(?:די|חלאס|נגמר(?:ה)?|מספיק)(?: כבר)?(?: עם)? (?:ה)?(?:דוגמה|הדגמה)|(?:ה)?(?:דוגמה|הדגמה|משחק) (?:נגמר(?:ה)?|הסתיימ(?:ה)?)|חלאס|לא (?:רוצה|ביקשתי|צריך) (?:ה)?(?:דוגמה|הדגמה)|(?:איתך|אליך),? דניאל|(?:טוב |אוקיי |סבבה )*(?:הבנתי|קיבלתי|ראיתי) (?:את )?(?:ה)?(?:רעיון|פואנטה|עיקרון)|(?:סוף|נגמר|מספיק|די|נעצור|עצור|תעצור|תעצרי|תפסיקי?|נפסיק)(?: עם| את)? (?:ה)?(?:משחק|סימולציה|ניסיון|הדגמה|תרגיל|הצגה)|(?:צא|צאי|תצא|תצאי|נצא) מזה|(?:לא נתתי|לא אמרתי) לך (?:שום |אף )?מחיר|ש(?:יתקשרו|יחזרו) אליי|תחזור לעצמך|"
           r"אתה (?:לא רע|טוב|מעולה|אדיר|מדהים)|זה (?:היה|עובד) (?:לא רע|טוב|מעולה|יפה|אדיר)|זרמת|כל הכבוד|ככה זה (?:יהיה|יישמע|יעבוד|נשמע|עובד) אצלי|(?:אוקיי |טוב |בסדר )*(?:מספיק|סטופ|עצור)(?=[ ,.!]*$)|מה (?:עושים )?(?:עכשיו|הלאה)|איך (?:מתקדמים|ממשיכים|מתחילים)|(?:כמה|מה) (?:אתה|השירות) (?:עולה|עושה)|(?:נחזור|חזרה) ל(?:עניין|נושא)|יצאתי מהתפקיד|(?:די|מספיק|עזוב)(?: כבר)? (?:עם )?(?:ה)?הצג(?:ה|ות)|תפסיקי? לשחק|(?:סיימנו|גמרנו|סיימתי|די) לשחק|(?:יצאנו|תצא|צא) מה(?:משחק|תפקיד|הדגמה)|ת?חזור ל(?:היות )?דניאל|(?:אני )?(?:עוצרת?|עצור|עצרי|סטופ)(?=[ ,.!?]*$|[,.!] | דניאל)|(?:ת?חזור|תחזרי) (?:אליי|אלי|להיות)(?: דניאל)?|דניאל,? (?:אני רוצה (?:לדבר|לשאול) אותך|אני רוצה לדבר|דבר איתי|עצור)|כבר לא לקוח|(?:דיברתי|שיחקתי|התקשרתי) כאילו|מהצוות(?: שלכם)?|לא אתה(?=[ ,.!]*$)")
_GREETS = re.compile(r"(?:^|[.!,] ?|(?:טוב|אוקיי|סבבה|יאללה) )(?:שלום|הלו|היי)[?!., ]+(?!דניאל)[א-ת]+[?!.,]? [א-ת]+")
_I_NEED = rx(r"אני (?:צריכה?|רוצה|מחפשת?|לקוחה?|אמא של|אבא של)|יש לי|התקלקל|תקוע|למה")
# הזמנו אותו לשחק לקוח, והוא פשוט התחיל: "שלום, יש לכם מקום לספטמבר?"
_AS_CUSTOMER = rx(r"(?:האוטו|הרכב|המזגן|הכלב|הכלבה|החתול|הדוד|המקרר|הילד|הבן|הבת) שלי|(?:יש|היה|נשאר) (?:לכם|אצלכם|מקום|תור)|אתם (?:פתוחים|עובדים|עושים|מגיעים|יכולים|מוכרים|סגורים|נמצאים)|אצלכם|לכם|(?:לקבוע|לקבל|רוצה|צריכה?|אפשר) (?:איזה )?תור|אפשר (?:לקבוע|להזמין|לבוא|להגיע|לרשום)|(?:רוצה|צריכה?|מחפשת?|מבקשת?) (?:לקבוע|להזמין|לרשום|שתבואו|שמישהו יבוא|תספורת|טיפול|משלוח)|(?:כמה|מה) (?:זה )?(?:עולה|יעלה|המחיר)(?! שלך)|(?:התקלקל|נשבר|נתקע|דולף|נוזל)(?:ה)?(?: לי)?|יש לי (?:נזילה|תקלה|פיצוץ|סתימה|קצר|אירוע)")
_NEEDS = re.compile(r"לקוחה?[^:.!?]*[:.,!?] *(?:(?:שלום|היי|הלו)[,. ]*)?([א-ת]+ [א-ת]+.*)")      # "אני לקוח: יש לי קצר בבית"
_WHO_NEEDS = rx(r"לקוחה?(?: שלך| עכשיו)? (?:ש|ו(?:אני )?)((?:רוצה|צריכה?|מחפשת?|מתעניינת?)(?![א-ת]).*)")      # "אני לקוח שרוצה לשפץ"
_CHOOSE = rx(r"עדיף|יותר (?:טוב|יפה|כיף|טעים)|מה דעתך|מה (?:אתה|את) (?:חושבת?|אומרת?|מעדיפה?|אוהבת?)|לדעתך|בעיניך")
_ASKS = re.compile(r"(?<![א-ת])ו?(?:[בש]?מה|מי|למה|מדוע|איך|מתי|איפה|היכן|[במ]?כמה|מאיפה|איזה|איזו|אילו|האם|תסבירי?|ת?ספרי? לי (?:משהו )?(?:מעניין )?על|שמעת על|מכירה? את)(?![א-ת])")
_TO_ME = re.compile(r"(?<![א-ת])(?:אתה|את(?= [א-ת]+ת(?![א-ת]))|אתם|אצלך|אצלכם|שלך|שלכם|דעתך|בעיניך|אותך|אותי|לדעתך|אני|שלי|שלנו|אצלי|(?:סגרת|מכרת|דיברת|עשית|אמרת|שמעת|טעית|הצלחת|נכשלת|למדת|ניסית|ענית|קבעת)|לי(?! (?:מה|מי|על|איך|למה)))(?![א-ת])")
_KNOW = re.compile(r"(?:אתה|את) (?:יודעת?|מכירה?)|שמעת על|(?:תגידי?|תסבירי?|ספרי?|תספרי?) לי")
_PRONOUN = re.compile(r"(?<![א-ת])ו?(?:הוא|היא|הם|הן|שם|זה|שלו|שלה|אותו|אותה)(?![א-ת])")
_MORE = rx(r"עוד (?:אחד|אחת|משהו|פעם)|תמשיך|יש לך עוד|(?:אחד|אחת) אחרת?")
_LEAVE_ME = rx(r"אל ת(?:תקשרו?|חזרו?|חייגו?)(?: אליי| אלי| יותר| שוב)?")
_PLACE = r"(?:עסק|חבר[הת]|משרד|חנות|מפעל|סטודיו|מכון|קליניק[הת]|רשת|מעבד[הת]|גן|סוכנות|שירות|סוכנת?|בית|מרכז|אתר|דוכן|משק|חווה|חוות|יקב|מאפיי[הת]|מסעד[הת])"
_BUSINESS = re.compile(rf"(?:(?:יש לי|יש לנו|אנחנו) (?={_PLACE}(?![א-ת]))|אני (?:מלמדת?|מאמן|מאמנת|תופרת?|אופה|מבשלת?|משווקת?|מתקין|מתקינה|מייבאת?|משכירה?|מפיץ|מפיצה|מתקן|מתקנת|מארגן|מארגנת|בונה|מנהלת?|הבעלים של|בעלים של|בעלת?|פותחת?|מפעילה?|עוסקת? ב|מתעסקת? ב|מגדלת?|מייצרת?|מוכרת?) ?|העסק שלי(?: הוא| זה)? )"
                       r"((?!כבר|לך|זמן|שאלה|בעיה|עוד|רק|לא|היום|אותך|אותו)[א-ת\"' ]{3,40}?)(?:[,.!?]|$| ש(?!ל )| ו| ב(?=[א-ת]{3}))")
_MINE = re.compile(r"(?<![א-ת])(?:יש לי|יש לנו|אני|אנחנו|שלי|שלנו|(?:ה|ב|ל)?עסק|עובדת?|מתעסקת?)(?![א-ת])")
_OTHERS = rx(r"(?:חבר|חברה|אח|אחות|דוד|דודה|שכן|שכנה|אבא|אמא|בן דוד|מכר|לקוח)(?: שלי| טוב)? (?:עם|שיש|שעובד|יש)|הייתי|הלכתי|אכלתי|הזמנתי|אני (?:צריכה?|מחפשת?) (?!ש)")
_OWNER = re.compile(r"(?<![א-ת])(?:פתחתי|פתחנו|בבעלותי|אני|יש לי|יש לנו|העסק שלי)(?![א-ת])")
# המשפט חוזר על הרגש של האדם במקום לענות לו. בלי הפתיחה הזאת התשובה עצמה מתחילה מיד
_HOLLOW = re.compile(r"^(?:אוקיי, |אז |כן, )?(?:(?:אני )?(?:מבינ?ה?|מבין)(?: (?:ש|את|לגמרי|אותך|למה)[^,.!?]*)?|הבנתי(?: אותך)?|בהחלט|מצוין|אני (?:שומעת?|רואה) ש[^,.!?]*|(?:אני )?מצטערת? לשמוע[^,.!?]*|תודה (?:על|ש)[^,.!?]*)[,.!]+\s*")
_NOTHING = re.compile(r"^(?:(?:אוקיי|הבנתי|(?:אני )?מבין|אני מבינה|בסדר|ברור)[,. ]*)+$")
_LINK_WORD = re.compile(r"^(?:אבל|אז|ו(?=אני|זה))\s*")
_ASIDE = re.compile(r"[\[(*][^\])*]*[\])*]?|[\])*_#]")
_PRICE = re.compile(r"₪|ש\"ח|שקל|אחוז|%|דולר|יורו")
_SERVICE = rx(r"לקוח(?:ות|ה|ים)?|עסק|שיחות|שיחה|טלפון|תור(?:ים)?|יומן|סניף|סניפים|משלוח|הזמנה|מחשב|מערכת|קו|תשלום|חשבונית|חוזה|הסכם|מחיר(?:ים)?|מלאי|אחריות|אחראי|לענות|תענה|תגיד|תדע|תוכל|יכולה? ל[א-ת]+")
_BYE = {"bye"}
_DEAL = rx(r"(?:אוקיי |בסדר |טוב |יאללה |סבבה )*(?:סגרנו|סגור|יש עסקה|אני בפנים|אני איתך|לך על זה|תרש(?:ום|מי) אותי|רשום אותי|אני שלך|קנית אותי|אני קונה|(?:בוא |יאללה )?נקבע שיחה(?: עם הצוות)?|תקבע לי שיחה(?: עם הצוות)?|שהצוות יתקשר(?: אליי)?|שיחזרו אליי|בוא נסגור|תסגור אותי|שכנעת אותי|השתכנעתי|(?:בוא |יאללה )?נתקדם|בוא ננסה את זה|נו בסדר ניסיון|אני רוצה את זה|אני לוקחת? את זה|בוא נעשה את זה|תרשום)(?=[ ,.!?]*(?:$|אחי|יאללה|תרשום|רשום|[א-ת]{2,}$|ד(?:וקטור|\"ר)|פרופסור))")
# "טוב, מה עושים, איך מתחילים איתך?", "תחזירו לי טלפון": אלה הרגעים שבהם הוא קונה. שומעים אותם לפני כל דבר אחר
_READY = rx(r"(?:אז |נו |ו)?איך (?:אני )?(?:מתחילים|מתחילה?|מתקדמים|מתקדם|ממשיכים|נרשמים|נרשמת?|קונים|קונה|מזמינים|מזמינה?|סוגרים|רוכשים|לוקחים אותך|משיגים אותך)(?: (?:איתך|עם זה|את זה|את העסקה|מפה|עכשיו|לעבוד(?: איתך)?|מכאן))?(?=[ ,.!?]*$|[,.!?])|מה (?:הצעד|השלב) הבא|(?:אז )?מה (?:עושים|הלאה|עכשיו)(?: עכשיו| הלאה| מפה)?(?=[ ,.!?]*$)|מה צריך (?:לעשות )?כדי להתחיל|איפה חותמים|(?:אני )?רוצה (?:להשאיר (?:טלפון|פרטים|מספר)|להתחיל|להזמין אותך|לקנות אותך|לקנות את זה|להירשם|כזה אצלי|אותך אצלי)")
_CALL_ME = rx(r"(?:תן|תני|תביא|אמרתי|רוצה|מבקשת?|אפשר)(?: לי)?(?: עכשיו)? (?:רק )?(?:בן אדם|אדם|נציגה?)(?: אמיתי| בבקשה)?|לדבר עם (?:אדם|בן אדם|מישהו מהצוות)|(?:ש)?(?:יתקשר|יחזור|ידבר)(?: אליי| איתי)? (?:בן אדם|נציג|מישהו)|^בן אדם|(?:ש)?תחזרו אליי(?! ב[א-ת]+ אם)|(?:רוצה|מבקשת?|מעדיפה?|אפשר|תביא לי|תעבירי? אותי)(?: רק)? (?:לדבר )?(?:עם |ל)(?:בן אדם|מישהו אמיתי|מישהו אנושי|נציגה?|אדם אמיתי)|תגידי? להם שי(?:תקשרו|חזרו)|(?:תגידי?|תרש(?:ום|מי))(?: [א-ת]+){0,3} שיחזרו אליי|(?:תן|תני) לי (?:לדבר עם )?(?:בן אדם|מישהו אמיתי|נציג)|(?:תחזירו?|תחזירי|ש?יחזירו?) לי (?:טלפון|צלצול)|(?:ש?מישה[וי]|ש?בן אדם|ש?נציגה?)(?: [א-ת]+){0,3} (?:ש?(?:יחזור|תחזור|יתקשר|תתקשר|ידבר|תדבר)|לחזור|להתקשר|לדבר)(?: [א-ת]+){0,2} (?:אליי|אלי|איתי)|(?:ש?(?:יחזרו|יתקשרו)|תגידו?(?: ל[א-ת]+){1,3} (?:לחזור|להתקשר)|תגידי(?: ל[א-ת]+){1,3} (?:לחזור|להתקשר)) (?:אליי|אלי)|ש(?:יחזרו|יתקשרו)(?= (?:רק )?(?:ב[א-ת]+|אחרי|מחר|לפני))")
_SIGN = rx(r"תרש(?:ום|מי) אותי|רשום אותי|אני (?:כבר |דווקא )?(?:בפנים|בעניין|קונה)|בוא(?:י|ו)? נסגור|שכנעת אותי|השתכנעתי|אני (?:כן )?רוצה (?:את זה|אותך)(?=[ ,.!]*$|[,.!] )|אני אומרת? לך שאני רוצה")
_NOT_YET = rx(r"לא|אם|כמעט|אולי|אבל (?:קודם|רק אחרי)|למה ש[א-ת]+|קודם")
_QUOTED = rx(r"(?:אומרת?|אומרים|אומרות|אמרה?|אמרו|צועקת?|צועקים|מתעצבנת?|רבה|שמישהו|לקוח(?:ה|ות)?)(?: לי| עליי| איתי)?")      # "היא אומרת די עם הטלפונים": זה לא נאמר אלינו
_CANT = rx(r"לא (?:יכולה?|יכולים|מספיקה?|מספיקים|מצליחה?|שומעת?|שומעים|עונה|עונים|עניתי|מרימה?|מגיעה? (?:אליו|לטלפון)) ?(?:לענות|לטלפון|לדבר|להרים|להם|את הטלפון|מהגג)?|(?:מתקשרים|הולכים|עוברים|לקח) (?:ל|מ)(?:אחר|מתחרה|מתחרים|מישהו)|(?:הטלפון|מצלצל)[^.?!]* (?:באמצע|כל הזמן|ואני)|הידיים (?:שלי )?(?:תפוסות|מלאות|רטובות)|לחזור לאנשים|(?:שוכח|שוכחת) (?:לחזור|הזמנות)")
_WHAT_THEY_ASK = re.compile(r"על מה (?:הם|עוד|הכי|מתקשרים|שואלים)|מה (?:הכי )?שואלים|השאלה שחוזרת")
_THEIR_PRICE = rx(r"(?:שיחות|טלפונים|שאלות)(?: שלי)? (?:זה|הם|הן) (?:רק |בעיקר )?כמה (?:זה )?עול(?:ה|ים|ות)|(?:הלקוחות|אנשים|כולם|הם) (?:רק )?(?:שואלים|רוצים לדעת)(?: אותי)? כמה|(?:כמה (?:זה )?(?:עולה|עולים|עולות)|מה המחיר של) (?!זה|אתה|את|השירות|לי|לך|אצלך|אצלכם|בערך|חודשי|מנוי|הסוכן|דניאל|דבר|כל|עוד|לעסק|ה[א-ת]+|ל(?!החליף|תקן|צבוע|נקות|הדביר|אטום|הוביל|צלם|גזור)[א-ת]+|ב[א-ת]+)[א-ת]{3,}")
# "זה לא עונה לי. במה אתה שונה?": התלונה היא הדרך, והשאלה היא מה שצריך לענות עליו
_ON_POINT = re.compile(r"^(?:(?:מה|נו|לא|רגע|טוב|אבל|הלו|סליחה)[,.?! ]+)*(?:לא שאלתי [^.,?!]+|זה לא עונה לי|(?:אתה )?לא (?:ענית|עונה)(?: לי)?|(?:אני )?שאל(?:תי|תי) שאלה פשוטה|לא (?:על )?זה(?: מה)? (?:ש?שאלתי|דיברתי)|זאת? לא תשובה)[.,?!]+\s+(?=\S+ \S+)")
_YES_OR_NO = re.compile(r"[,.]? ?(?:תענה,? )?כן או לא(?![א-ת])[,.?! ]*")
_HOW_MUCH = re.compile(r"[.,!?] *(?:אז |ו|טוב,? |נו,? )?כמה (?:זה|אתה)(?: עולה)?[?. ]*$")      # "מצוין, זה מה שאני צריך. כמה זה?"
_SAID_ALREADY = rx(r"פעם (?:שנייה|שלישית|רביעית)(?: ש)?(?: אני אומרת? לך)?|(?:(?<=[,.] )|(?<=^)|(?<=אחי ))אמרתי (?!ש|לא|די|לך|כן|נדבר)[א-ת]{3,}|(?:הרגע|כבר|הרי) (?:אמרתי|עניתי|סיפרתי|הסברתי)|(?:אמרתי|עניתי|סיפרתי) (?:לך )?(?:כבר|את זה|הרגע|בהתחלה|לך)|(?:^|(?<=[,.] ))אמרתי(?=[ ,.!]*$)|אמרתי (?:בהתחלה|ש[א-ת]+)")
_TELLS = rx(r"(?:אומר|אמר|אמרה|היה|הייתה|הגיע|הגיעה|בא|באה|התקשרה?|הלך|הלכה|פתאום|ואז|התחיל|התחילה|נכנס|נכנסה|מגיע|מגיעה)")
_POSES = rx(r"אני (?:בן אדם|בנאדם|בת אדם|אנושי(?:ת)?|לא (?:תוכנה|רובוט|בוט))|(?:אמרו לי|אמרתי לך|אני לא זוכרת? ש)|(?:הטכנולוגיה|המערכת) שלי|יש לנו (?:הרבה |כבר )?לקוחות|הלקוחות שלנו")
_SUM_OF = rx(r"שקל(?:ים)?|ש\"ח|₪|חינם|הנחה|אחוז(?:ים)?")
_MY_NAME = re.compile(r"^(?:אז |רגע |כן )?(?:קוראים לי|השם שלי(?: זה| הוא)?|שמי|מדברת?|השם|אני) (?=[א-ת]+$)")
_SAYS_NAME = re.compile(r"(?:(?<=^)|(?<=[ ,.!]))(?:ת?רשום,?|תרשמי,?|אמרתי(?: לך)?,?|זאת|זה|כאן|מדברת?|קוראים לי|שמי)(?: ה[א-ת]{3,})? ([א-ת]{2,})(?=(?: ו?(?:ה|מ|מה)[א-ת]{3,})?[ ]*(?:[,.!?]|$)| מה[א-ת]{3,})|^(?:(?:היי|שלום|אהלן|הלו|כן)[,. ]+)?([א-ת]{2,})(?=, [א-ת]+ [א-ת]+)")
_NO_SHOW = rx(r"(?:לא|בלי|די|עזוב|מספיק)(?: (?:רוצה|ביקשתי|צריכה?|צריך|עם|את|בא לי|מעניין אותי))* (?:ה)?(?:דוגמה|הדגמה|ניסיון|סימולציה|משחק(?:ים)?)")
_STARTS = re.compile(r"(?:(?:טוב|בסדר|אוקיי|סבבה|יאללה|נו|אז|בוא|בואי|ננסה)[,. ]+)+(?:שלום|היי|הלו|אהלן)[,.? ]+(?!דניאל)[א-ת]+ [א-ת]+")
_NOT_ACT = rx(r"(?:איזה|איזו|שזו?|שזאת|זו?|זאת) (?:ה)?(?:ניסיון|הדגמה|סימולציה)|(?:סיימנו|סיימתי|גמרנו|עזובי?|אחרי|היית?ה|בלי)(?: עם| את)? (?:ה)?(?:הדגמה|דוגמה|סימולציה)|אני (?:ה)?לקוחה?[.,!] אני [א-ת]+[ .!]*$")
# מי שמדבר עכשיו הוא בעל העסק ולא הלקוח שלו, אז ההדגמה נגמרה. מחיר לדוגמה אסור שיענה על "כמה אתה עולה"
_BACK = rx(r"(?:אני )?(?:בעלת?|הבעלים|המנהלת?) (?:של )?(?:ה|של ה)?(?:עסק|חנות|סטודיו|פנסיון|גן|משרד|מסעדה|קליניקה|מוסך|מכון|צימר|קייטרינג|מספרה)|אני (?:עורכת הדין|עורך הדין|הגננת|הבוס|הבוסית)|עכשיו (?:איתי|אני שואלת?|אני מדברת?)|(?:כמה|מה) (?:זה |את |אתה |אתם )?(?:עולה|עולים|עולות|המחיר)(?: לי| לעסק)? (?:של )?(?:דניאל|(?:ה)?תוכנה|(?:ה)?מערכת|(?:ה)?בוט|אותך)|כמה אתה עולה|"
           r"(?:מחיר|עלות) של (?:ה)?(?:תוכנה|מערכת|בוט)|אם (?:אני )?(?:אכתוב|כותבת?|אלמד) לך|אני כותבת? לך|(?:סיימנו|סיימתי|גמרנו|עזובי?)(?: עם| את)? (?:ה)?(?:הדגמה|דוגמה|הצגה|משחק|ניסיון)|סטופ|אם אני לוקחת? אותך")
_OVER = rx(r"(?:סיימנו|סיימתי|גמרנו|עזובי?)(?: עם| את)? (?:ה)?(?:הדגמה|דוגמה|הצגה|משחק|ניסיון)|סטופ")
_NO_DEAL = rx(r"לא (?:התרשמתי|השתכנעתי|מתרשמת?|משכנע(?: אותי)?)|לא (?:מתאים|בשבילי)(?: לי)?,? (?:אמרתי|ביי|תודה)|(?:אני )?לא מעוניינת?(?: תודה)?(?=[ ,.!]*$)")
_SHOW = rx(r"(?:תראה|תראי|הראה|תדגים|תדגימי) לי(?: (?:איך|מה) [א-ת ]+)?|(?:תענה|תעני|תגיב)(?: לי)? כאילו [א-ת ]+|(?:לשמוע|לראות|תראה|נשמע) איך (?:אתה|את) (?:עונה|מדברת?)(?: [א-ת]+){0,2}")
_REFUSES = rx(r"(?:אני |אנחנו )?לא (?:מעונייניםי?|מעוניינת?|מעוניין|מתאים לי|בשבילי|רלוונטי(?: לי)?|צריכה?,? תודה|צריך,? תודה|מעניין אותי)|(?:אנחנו |אני )?(?<!לא )מסתדר(?:ת|ים)?(?: בלי[א-ת ]*| לבד)?|לא (?:לרשום|רושם) שום|(?<=[,.] )לא צריכה?(?=[ .!]*$)|(?:לא,? )?תודה,? לא|אמרתי (?:לך )?לא(?=[ ,.!]*$)")
_LATER = rx(r"(?:תתקשרו?|תתקשרי|תחזרו?|תחזירי|תחזור|תחזרי|נדבר)(?: אליי| אלי)? (?:אחר כך|יותר מאוחר|מאוחר יותר|מחר|מחרתיים|ב(?:שבוע הבא|חודש הבא|ערב|צהריים|צוהריים|בוקר|שבת|יום|שעה|חמש|שש|שבע|שמונה|ארבע|שלוש|עשר|תשע|אחת|שתיים)|אחרי|לפני|בעוד|עוד)|(?:תחזור|תחזרי|תתקשר|תתקשרי) (?:אליי|אלי)(?=[ ,.!]*$)|אין לי זמן (?:עכשיו|כרגע)")
_DRIVES = rx(r"אני (?:עכשיו |כרגע )?(?:נוהגת?|בנהיגה|על (?:ה)?כביש(?: [א-ת]+)?)(?=[ ,.!]*(?:$|[,.!]))")
_TAIL_Q = re.compile(r"^[^?]{0,30}\? *(?=\S)")
_CALL_THEM = rx(r"(?:תרש(?:ום|מי)|תיק(?:ח|חי)) את ה?(?:בת|בן|אח|אחות|חבר|חברה) שלי|(?:אשתי|בעלי|הבת שלי|הבן שלי|אח שלי|אחותי|גיסי|חבר שלי)[^?]{0,60}(?:תתקשרו?|תתקשרי|להתקשר|תדברו?|דברו?) (?:אליו|אליה|איתו|איתה)|(?:תתקשרו?|תתקשרי|להתקשר|דברו?|תדברו?|תדברי|לדבר)(?: אתם)? (?:ל|אל|עם )(?:אשתי|בעלי|בת שלי|בן שלי|אחותי|אחי|שותף שלי|שותפה שלי|אמא שלי|אבא שלי|הבת שלי|הבן שלי|השותף(?: שלי)?|השותפה(?: שלי)?|המנהלת?(?: שלי)?|מזכירה שלי|המזכירה(?: שלי)?)")
_DIED = rx(r"נפטר(?:ה|ו)?|מת(?:ה)? (?:לי|לפני)|הלך לעולמו|הלכה לעולמה|איבדתי את")
_MACHINE = rx(r"הגעתם|השאירו|השאר|(?:ה)?(?:צליל|צפצוף|ביפ)|המנוי|זמין|להשיג|לשליחת")      # משיבון אמיתי, ולא "אצלי זה הולך לתא קולי"
_META = rx(r"(?:לא )?אמרת לי (?:ל|ת)[א-ת]+|אמרת (?:לפני|קודם|ש|פה)[א-ת ]*|שאמרת|המצאת|לא הסכמתי|עונה לי על עצמך|אתה הלקוח|אני הלקוח או|איזה צוות")      # מדבר על השיחה, ולא מתוכה: ההדגמה נגמרה
_WANTS_NOTED = rx(r"ו?תגידי? להם|ו?(?:תרש(?:ום|מי)|תכת(?:וב|בי)|תצייני?) (?:להם )?ש[א-ת]+|ו?ש(?:ידעו|ישאלו|יסבירו|יביאו|יכתבו|יבינו)|תכתוב להם|תכתבי להם|שידברו|שלא (?:יתקשרו|יחזרו|יבואו|יחפרו)|ש(?:יתקשרו|יחזרו)(?= (?:רק|אחרי|לפני|ב))|(?:רק|אל) (?:ב(?:ערב|בוקר|צהריים)|אחרי|לפני)")
_YES_AND = re.compile(r"^(?:כן|נכון|מדויק|בדיוק|בול)(?: נכון)?[.,!]+ (?=\S)")
_NOT_X = re.compile(r"אני לא [א-ת]{3,},? (?:אני|אלא) (?P<is>[א-ת]{3,})")
_NOTED = rx(r"רשמת(?: אותי| את זה| הכול)?|(?:אני|זה) (?:רשום|נרשם)|קלטת")
_WRONG_NUMBER = rx(r"(?:טעות|לא נכון|לא (?:ה)?מספר|מספר (?:לא נכון|אחר|שגוי)|טעית|ספרה|תתקן|תתקני)")
_NAME_AGAIN = rx(r"אמרתי|קוראים לי|השם שלי|שמי|שאלת איך")
_GOODBYE = rx(r"יש לי (?:פה |עכשיו |בחוץ )?לקוחה?(?: פה| עכשיו)?[.,]? (?:לא צריכה?|ביי)(?=[ .,!]*$)|(?:ביי(?: ביי)?|להתראות|יאללה ביי|אני מנתקת?|אני מסיימת? (?:פה|כאן)|סיימתי|(?:שיהיה )?יום טוב|ביי (?:חמוד|מותק|אחי|נשמה|חבר|גבר|דניאל)|לילה טוב|תודה,? שלום|ביי,? (?:ו?שיהיה|ו?תודה|ו?בהצלחה)(?: [א-ת]+){0,5})(?: שלום)?(?=[ .,!]*$)")
_ONE_BY_ONE = re.compile(r"(?:(?<=\s)|^)(?:[א-ת]+\. ?){3,}")      # "כמה. זה. עולה."
_PRODUCT = rx(r"(?:אתה|את|אתם) (?:[א-ת]+ )?(?:עונה|יודעת?|יכולה?|תדעי?|תוכלי?|תענה|מעבירה?|רושמת?|שומרת?|מתחברת?|קובעת?|תגידי?|אחראי(?:ת|ם)?)[^.]*(?:לקוח(?:ות|ה)?|עסק|טלפון|שיחה|שיחות|יומן|מחיר|הקלטה|אחריות|חוזה|מחשב|בלילה|בשבת)|מי אחראי|(?:ה)?(?:חברה|צוות|שירות|תוכנה|מערכת) (?:שלכם|שלך)|אצלכם")
_WORRY = rx(r"מפחדת?|חוששת?|דואגת?|מטריד(?: אותי)?|הבעיה שלי|ענה לי|תענה לי|תעני לי")
_NOT_NOW = rx(r"לא (?:רוצה|נותנת?|בא לי)|עדיין לא|לא עדיין")
_MY_NUMBER = rx(r"(?:תחזור|תחזרי|תגידי?|תקריאי?|תקרא|מה|זוכרת?|רשמת)(?: [א-ת]+){0,3} (?:על )?(?:את )?(?:ה)?(?:מספר|טלפון)(?: שלי| שנתתי| שרשמת| שוב)?(?: ו?את השעה)?[?.! ]*$|(?:תחזור|תחזרי|תקראי?|תקריאי?)(?: לי)? (?:על(?:יו|יהן)|אותו)|תגידי?(?: לי)? מה רשמת|(?:איזה )?מספר (?:רשמת|יש לך)|(?:יש|נשאר) לך (?:את )?המספר(?: שלי)?|^(?:אז )?תגידי? אותו[.!? ]*$")
_REAL_ME = rx(r"(?:זה|זאת) אני(?=[ ,.!]*$|[,.!])|(?:אני )?לא (?:ב)?(?:הזמנה|הצגה|הדגמה)|(?:הצגה|הדגמה|משחק)|(?:ש)?(?:תחזרו|יחזרו|תתקשרו|יתקשרו|יתקשר|יחזור) אליי|באמת ולא בכאילו|אני (?:מדברת?|שואלת?) (?:אותך|איתך),? דניאל")
_GAVE = rx(r"(?:טלפון|מספר)(?: שלי)? (?:רשמת|קלטת|נקלט)|נתתי (?:לך )?(?:כבר )?(?:את )?(?:ה)?(?:טלפון|מספר)|רשמת (?:את )?(?:ה)?(?:מספר|טלפון|אותו)|(?:ה)?(?:מספר|טלפון) (?:נקלט|נרשם|רשום|אצלך)|קלטת (?:את )?(?:ה)?(?:מספר|טלפון)")
_TEAM = rx(r"(?:ה|ל)צוות|אני לא אמציא|לא אמציא")
_UNTRUE = rx(r"(?:לפחות|בערך|בדרך כלל|רוב|כ)(?: [א-ת]+){0,3} (?:חצי|רבע|שליש|אחוז|אחוזים)|הזמן הכי טוב ל|(?:יש לי|יש לנו|נמצא) (?:ב)?מלאי|במלאי|מחיר בסיס|אומר לו שאתה (?:זמין|פנוי)|לא עול(?:ות|ה) (?:לך )?כסף|(?:זה )?בטוח ל(?:קחת|שתות|אכול)|לא (?:ריח|מסוכן)")
_JOY = rx(r"התארס(?:ה|תי|ו)?|נולד(?:ה|ו)?|מתחתנ(?:ת|ים)|בן ראשון|בת ראשונה|שמחה גדולה|בחודש תשיעי|אלמנה?|לבד בבית")
_LATE = re.compile(r"(?<![א-ת])ז[^א-ת ]{1,2}ל(?![א-ת])")
_SUES = rx(r"(?:אני |אנחנו )(?:תובעת?|אתבע|נתבע|אגיש תלונה|מגישה? תלונה|מתלוננת? עליכם)|חוק הספאם|תביעה (?:על|ייצוגית)|העורך דין שלי|עורך הדין שלי")
_NOT_ME = rx(r"לקוח(?:ות|ה|ים)?|מתי|מי|תוך כמה|למה|אל ת[א-ת]+|לא (?:רוצה|צריכה?|מעוניינת?)|ואם|אם|אחרי כמה|אף אחד|כבר|לא חזרו?|לא התקשרו?|לא (?:אמרתי|ביקשתי)|אמרת(?!י)|אמרתם|הבטחת|הבטחתם|לא (?:אתה|אליי)")
_WHEN = rx(r"(?:רק )?(?:(?:אחרי|לפני|עד) (?:השעה )?(?:אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|אחת עשרה|שתים עשרה|\d{1,2}(?::\d\d)?|(?:ה)?צהריים|העבודה|(?:ה)?(?:פסח|חגים|חג|סוכות|ראש השנה|פורים|חנוכה|קיץ|עונה|שבת|חופש)|(?:ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר))(?: בערב| בבוקר| אחר הצהריים| וחצי)?|(?:מחר|מחרתיים|היום|ביום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי))(?: בבוקר| בצהריים| בערב| אחר הצהריים| אחרי [א-ת]+)?|ב(?:שבוע|חודש) הבא|(?:ב|אמצע |סוף |תחילת )(?:ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)|בבוקר|בצהריים|בערב|אחר הצהריים)")
_TITLE = rx(r"(ד(?:וקטור|\"ר)|פרופסור|פרופ'|הרב|מר|גברת|עו\"ד) ([א-ת]{2,}(?:-[א-ת]+)?)")
_SHOPTALK = rx(r"[והבלכש]*(?:שעות עבודה|לקוח(?:ות|ה|ים)?|עסק|שיחות|טלפון(?:ים)?|תור(?:ים)?|הזמנ(?:ה|ות)|משלוח(?:ים)?|מחיר(?:ים)?|עובד(?:ים|ות)|צוות|כסף|שקל|יומן|קופה|מלאי|ספק(?:ים)?|מתקשר(?:ת|ים|ות)?|שואל(?:ת|ים|ות)?|מזמינ(?:ים|ות)|קונ(?:ה|ים|ות)|משלמ(?:ים|ות)|מבטל(?:ת|ים|ות)?|מחכ(?:ה|ים|ות)|מתלוננ(?:ים|ות)|מגיע(?:ים|ות)|נעלמ(?:ים|ות)|מפספס(?:ת|ים)?|עומס|סניף|פגיש(?:ה|ות)|פניות|הצעות?|בשבוע|ביום)")
_ASKED_HIM = rx(r"(?:(?:שואל|מתקשר)(?:ת|ים|ות)?|רוצ(?:ה|ים|ות) לדעת|מבקש(?:ים|ות)?|אומר(?:ת|ים|ות)?)(?: אותי| אותך| לי| תמיד| רק| כל הזמן| ישר)* (?:מה|כמה|אם|מתי|איפה|למה|איך)")      # "כולם שואלים כמה זה עולה" הוא סיפור, לא שאלה
_PRODUCT = rx(r"[והבלכש]*(?:דבר כזה|חוקי|רגולציה|יאשר|יאשרו|משרד הבריאות|עירייה|מוצר|אחריות|חשמל|תמיכה|התקנה|עדכונ(?:ים)?|גיבוי(?:ים)?|מערכת|תוכנה|חוזה|הסכם|חשבונית|תשלום(?:ים)?|מע\"?מ|לחבר|מתחבר|חיבור|דוח(?:ות)?|תהליך|שלבים|סטטיסטיק(?:ה|ות)|אקסל|פקס|מייל|סמס|וואטסאפ|אפליקציה|מצלמה|רישיון|קווים|מרכזי(?:ה|ית)|שלוחות)")
_ASKED_SHOP = re.compile(r"(?:איזה עסק|במה אתה עוס|במה את עוס|מה העסק שלך|באיזה עסק)[^?]*\?\s*$")
_PAIN = rx(r"[והש]*(?:מפסיד(?:ת|ים)?|בעי(?:ה|ות)|מבטל(?:ת|ים|ות)?|לא (?:מגיע|עונ|חוזר|מספיק|בא|משלמ)[א-ת]*|מאחר(?:ת|ים|ות)?|מאוחר|נעלמ(?:ים|ות)|מפספס(?:ת|ים)?|שוכח(?:ת|ים)?|מתלוננ(?:ים|ות)|מתעצבנ(?:ים|ות)|נתקע(?:ים|ת)?|חולים|קשה|מעצבנ(?:ים|ות)|מטריד(?:ים|ות)?|בורח(?:ים|ות)|מחכ(?:ה|ים|ות)|משגע(?:ים|ת)?|נופל(?:ים|ת)?)")
_HELLO = rx(r"מה (?:נשמע|קורה|המצב|שלומך|העניינים|איתך)")
_HURT = rx(r"עצובה?|אני אלמנה?|מיואשת?|נשברתי|נפטר(?:ה|ו)?|(?:שלי|שלנו) (?:מתה?|נפטרה?)(?! על)|עלי(?:ו|ה) השלום|זכרונ(?:ו|ה)|בוכה|בכיתי|בוכים|גוססת?|כואב לי הלב|מת(?:ה)? לי|לא רוצה לחיות|נמאס לי מהחיים|התגרשתי|מתגרשים|איבדתי (?:את )?(?:אמא|אבא|אח|אחות|בן|בת|חבר|בעלי|אשתי)[א-ת ]*")
_NOT_THAT = rx(r"שאלתי|אמרתי|עניתי|לא זה|לא על זה|לא ענית|מקשיבה?|לא הבנת|לא התכוונתי|חייבת?(?: לזוז| לרוץ| ללכת| לסיים)|חייבים (?:לזוז|ללכת|לסיים)|די|מספיק|תפסיקי?|נודניק|עזוב|עזבי")      # על תלונה לא עונים בשאלה כללית
_LONELY = rx(r"עצובה?|מיואשת?|נשברתי|קשה לי(?: כבר| מאוד| בחיים| הכול)?(?=[ ,.!]*$)|(?:מרגישה?|יושבת?|חוגגת?|כל כך|ממש|נשארתי) לבד|לבד בבית|נפטר(?:ה|ו)?|בוכה|מת(?:ה)? לי")       # לא רגע למכור בו
_GRAVE = rx(r"בוכ(?:ים|ות|ה)|גוסס(?:ת|ים)?|נפטר(?:ה|ו)?|אבל(?:ים)|מאושפז(?:ת|ים)?|תרופות|דמנציה|אלצהיימר|אלימות|היריון|הריון|נפגע(?:ה|ו)?|נפצע(?:ה|ו)?|פצוע(?:ה|ים)?|תאונה|בית חולים|אמבולנס|שריפה|גנב(?:ו|ה)?|פרצו|משטרה|סרטן|ניתוח|נהרג(?:ה|ו)?")      # לא רגע לסקרנות קלילה
_I_TELL = rx(r"^(?:אה,? |אז |טוב,? |אוקיי,? )*(?:אני )?(?:אומרת?|עונה|תגידי?|תענה|תעני|תאמר)(?: (?:להם|לו|לה|ללקוח(?:ה|ות)?))?(?:[:,]| ש(?=[א-ת]))? *|^(?:תגידי?|תענה) (?:להם|לו|לה)[:,]? *")
_DUNNO = rx(r"לא יודעת?|לא משנה|תמשיכי?|נמשיך|עזובי?|תלוי|לא יודעים|סתם")
_WEEPS = rx(r"(?:אני )?(?:בוכה|בוכים)|אני לא יכולה? יותר|אני נשבר(?:ת)?|לקח (?:לי )?את (?:כל )?(?:ה)?(?:ילדים|חסכונות|כסף)|(?:הוא|היא) (?:מרביצה?|מכה|מאיימת?)(?: אותי| לי| עליי)?|אין לי (?:כבר )?כוח(?: יותר)?(?=[ ,.!]*$|[,.])")
_ALLERGY = rx(r"אלרגי(?:ת|ה|ים)?|רגישות ל[א-ת]+|צליאק")
_BODY = rx(r"פריצת דיסק|(?:אחרי|עברתי|עברה) (?:ה)?ניתוח|(?:אני |אשתי )?(?:בהיריון|בהריון)|סוכרת|לחץ דם|בעיה בלב|פציעה|פצוע(?:ה)?|כואב(?:ת)? לי (?:ה)?(?:גב|ברך|כתף|צוואר)")
SAME = 0.74              # מעל זה נאמר כמעט מילה במילה מה שכתוב במאגר
SLOW = 8.0                # חלקי מילה בשנייה. מתחת לזה הדיבור משיג את הכתיבה, ונשמעים חורים באמצע התשובה
_DIGITS = re.compile(r"\d[\d\- ]{6,}\d")


class FreeConversation(Conversation):
    def __init__(self, business: Business, *args, knowledge: Wiki | None = None, replies: Replies | None = None, **kw):
        super().__init__(business, *args, **kw)
        self.replies, self._close = replies, None            # מאגר התשובות, ומה שהכי קרוב בו למה שנאמר עכשיו
        self.stage: Conversation | None = None               # ההדגמה: סוכן אמיתי של עסק לדוגמה, מהסוג שלו
        self._on_stage = False
        self.knowledge, self._about, self._facts = knowledge, "", ""     # הספר, הערך האחרון שדיברנו עליו, וכל העובדות שניתנו בשיחה
        folder = Path(business.path or ".")
        self.ideas = _ideas(folder / "hints.yaml")
        self.state.mode = "sales"
        self._taught: list[tuple[str, str]] = []             # מה שבעל העסק לימד אותי באמצע ההדגמה
        self._lesson, self._points = "", None                # השאלה שהוא עונה עליה עכשיו, והשאלות של העסק לדוגמה כנקודות במרחב
        self._half = ""                                      # חלק ממספר שמכתיבים בהפסקות
        self._raw = self._asked_for = ""     # מה המודל כתב עכשיו, ועל מה היה הרעיון האחרון ("עוד אחד!")

    def _misplaced(self, sentence: str, text: str) -> bool:
        """מודל קטן מעתיק לפעמים דוגמה מההנחיות גם כשהיא לא קשורה. אם שאלו משהו דומה לשאלה שבדוגמה, זה בסדר."""
        said, asked = set(stems(sentence)), set(stems(text))
        return len(said) >= 4 and any(len(said & answer) >= 0.75 * len(said) and not asked & ask for ask, answer in _examples(Path(self.b.path or ".") / "examples.txt"))

    # ---- מה המודל קורא

    @property
    def system(self) -> dict:
        if self._system is None:
            self._system = {"role": "system", "content": talk_prompt(self.b)}
        return self._system

    def _messages(self, note: str = "") -> list[dict]:
        old = -(-max(0, len(self.history) - 40) // 20) * 20
        out = [{"role": m["role"], "content": m.get("raw") or m["content"] + (f"\n[{m['hint']}]" if m.get("hint") else "")} for m in self.history[old:]]
        if note and out and out[-1]["role"] == "user":
            out[-1]["content"] += f"\n[{note}]"
        if out and out[0]["role"] == "assistant":
            out.insert(0, {"role": "user", "content": "הלו?"})
        return [self.system, *out]

    def _hint(self, text: str, sig: set[str]) -> str:
        """התזכורת לתור הזה: מי הוא, האם אנחנו באמצע הדגמה, ורעיון אחד לתשובה."""
        s, bits = self.state, []
        trade = self.ideas.trade(text) if _MINE.search(text) or len(text.split()) <= 4 and not _ASKS.search(text) else None
        new = None
        if trade and trade.name != s.trade and (not s.trade or _BUSINESS.search(text)):
            new, s.trade = trade, trade.name
        elif not s.trade and (m := _BUSINESS.search(text)):
            s.trade = m[1].strip()
            bits.append(f"העסק שלו: {s.trade}. לתת דוגמה של שיחה אחת שמגיעה דווקא לעסק כזה")
        if new:
            bits.append(f"יש לו {new.name}. לומר לו משהו כמו: \"{new.life}. {_THERE[s.turn % len(_THERE)]}\"")
        if not bits and (fact := self._fact(text)):
            bits.append(fact)
        elif not bits or new:
            if idea := self.ideas.find(self._asked_for if _MORE.search(text) and self._asked_for else text, False, s.tries):
                if not _MORE.search(text):
                    self._asked_for = text
                bits.append(idea)
            elif not bits and "?" in text and _TO_ME.search(text) and _SERVICE.search(text):
                bits.append("זו שאלה על השירות. לענות רק ממה שכתוב למעלה עליך, במשפט אחד. אם זה לא כתוב שם, לומר: \"את זה אני לא יודע, ואני לא אמציא. הצוות יגיד לך.\"")
            elif not bits and _CHOOSE.search(text):
                bits.append("לבחור צד ולומר אותו מיד, ואז סיבה אחת טובה ומוחשית. בלי \"תלוי\" ובלי \"אני לא יודע\"")
            elif not bits and _ASKS.search(text) and not _TO_ME.search(text):
                bits.append("לענות על השאלה עצמה, ישר. אם אתה לא בטוח בתשובה, לומר בחיוך שאת זה אתה לא יודע, ולא לנחש")
        if not bits and self._close and self._close[1] >= SURE:      # כבר אמרנו את זה, והוא שואל שוב
            bits.append(f"כבר ענית לו על זה: \"{self._close[0].say[-1]}\" לומר שוב רק את העיקר, קצר ובמילים אחרות")
        elif not bits and s.trade and "?" not in text and not _LONELY.search(text) and _SERVICE.search(text):
            bits.append(f"הוא מספר על העסק שלו, {s.trade}. לומר במשפט אחד פשוט מה זה אומר על הטלפון שלו. בלי דימויים")
        hint = ". ".join(bits)
        return re.sub("שם וטלפון", "מספר טלפון", hint) if s.name else hint       # את השם כבר אמר

    def _fact(self, text: str) -> str:
        """שאלת ידע: מה שכתוב עליה, כדי שהמודל לא ינחש. שאלה עליו או על השירות היא לא שאלת ידע."""
        if not _ASKS.search(text) or _TO_ME.search(text) and not _KNOW.search(text):
            return ""
        found = everyday(text)
        if not found and not self.ideas.about_me(text) and self.knowledge:
            try:
                more = self._about and _PRONOUN.search(text) and len(text.split()) <= 7      # "ומתי היא נולדה?"
                fact = (self.knowledge.find(f"{self._about} {text}", 0.9) if more else None) or self.knowledge.find(text)
            except sqlite3.Error as e:
                log.warning("החיפוש בספר הידע נכשל: %s", e)
                fact = None
            if fact:
                self._about, found = re.sub(r" ?\(.*", "", fact.title), fact.text
        if not found:
            return ""
        self._facts += f" {found}"
        return f"הנה התשובה: \"{found}\" לענות ממנה, קצר ובמילים פשוטות, בלי דימויים. לא להוסיף עובדות שלא כתובות כאן"

    def polish(self, text: str) -> str:
        """עד שיודעים אם מדברים עם גבר או עם אישה פונים בלשון זכר. ניסוח שמתחמק מזה נשמע עקום כשהמודל מדבר חופשי."""
        text = colloquial(resolve_gender_slashes(_LABEL.sub("", clean(text)).strip().strip('"').strip(), self.state.address or MASC))
        return gender_mod.adapt_self(gender_mod.adapt(text, self.state.address or MASC), self.b.agent.gender)

    def _summary_request(self) -> list[dict]:
        """הסיכום נכתב כהמשך של השיחה עצמה, שהמודל כבר קרא. כך הוא לא קורא אותה שוב, ולא שוכח את ההנחיות לשיחה הבאה."""
        return [*self._messages(), {"role": "user", "content": f"[השיחה נגמרה. {_SUMMARY}]"}]

    def opening(self) -> Say:
        say = super().opening()
        self._after(say.text)                                # "עם מי יש לי את הכבוד?": התשובה היא שם
        return say

    # ---- תור

    async def _reply(self, text: str) -> AsyncIterator[Say]:
        if self.ended:
            return
        self._undo = (self.director.mark(), len(self.history), self.store.last_turn(self.id))
        text = _CARD.sub("[מספר כרטיס הוסתר]", " ".join(text.split()))
        text = _ONE_BY_ONE.sub(lambda m: m[0].replace(".", "").strip() + ". ", text).strip()
        masked = "[מספר כרטיס הוסתר]" in text
        entry = {"role": "user", "content": text}
        self.history.append(entry)
        fixed, raw = self._heard
        self._heard = "", ""
        self.store.add_turn(self.id, self._at(), "customer", text, {"heard": raw} if fixed and fixed in text else None)
        s, self._pending, self._quiet = self.state, [], 0
        s.turn += 1
        self.director.said.append(text)
        sig = signals.detect(text)
        self.state.gender = detect_gender(text) or self.state.gender      # לפני כל תשובה, כי גם התשובה הראשונה צריכה לפנות אליה נכון
        self._close: tuple[Reply, float] | None = None
        self._sum = False
        last = next((m["content"] for m in reversed(self.history) if m["role"] == "assistant"), "")
        async with contextlib.aclosing(self._perform(text, last, masked)) as show:
            async for part in show:
                self._pending.append(part.text)
                yield part
        if self._pending:
            self._record(" ".join(self._pending), "scripted")
            self._after(self._pending[-1])
            return
        if self.replies and not masked:
            point = _YES_OR_NO.sub(" ", _ON_POINT.sub("", text)).strip(" ,")
            point = "כמה זה עולה" if _HOW_MUCH.search(text) else point if len(point.split()) >= 2 else text
            self._close = await asyncio.to_thread(self.replies.find, point, last[-160:])
        if _HURT.search(text) or _LATE.search(text) or _JOY.search(text):
            self.state.tries["human"] = self.state.turn      # סיפר משהו מהחיים. שני תורות בלי שאלת מכירה, אלא אם הוא עצמו חוזר לעסק
        noted = ""
        if self.state.waiting == "phone_ok" and self.state.name and not find_phone(text) and (m := _YES_AND.match(text)) and len(text.split()) > 4 and not _GOODBYE.search(text):
            self.state.phone_confirmed, self.state.callback_ok, self.state.waiting = True, True, None
            text, noted = text[m.end():], "מעולה, המספר רשום."        # "נכון. ומה אתם עושים איתו?": קודם אישר, ואז שאל
            if self.replies and not masked:
                self._close = await asyncio.to_thread(self.replies.find, text, "")
        if (_CALL_ME.search(text) or self.state.phone or find_phone(text) or _WANTS_NOTED.search(text)) and (when := when_to_call(text)):
            self.state.callback = when
        gone = _GOODBYE.search(text) and "?" not in text and len(text.split()) <= 16 and (self.state.waiting != "phone_ok" or signals.yes_no(re.split(r"[,.!?]", text)[0])) and not find_phone(text) and not self.state.acting
        self.last_plan = plan = Plan(scripted=self._farewell(), end=True) if gone else self._must(text, sig, masked) or Plan()
        if "bye" in sig and "?" not in text and len(text.split()) <= (9 if not plan.scripted else 3) and not self.transfer:
            plan = self.last_plan = Plan(scripted=self._farewell(), end=True)
        plan.filler = plan.filler or self.director.line("filler_question" if "question" in sig else "filler_free")
        if plan.scripted:
            if not plan.end and not plan.transfer and not self._sum:
                plan.scripted = self._tidy(plan.scripted, text, last)
            plan.scripted = f"{noted} {plan.scripted}".strip()
            self.ended, self.transfer = plan.end, plan.transfer
            self._pending.append(plan.scripted)
            self._record(plan.scripted, "scripted")
            yield self.say(plan.scripted, "scripted")
            return
        if self.state.waiting in ("name", "phone") and "?" not in text and not _ASKS.search(text) and not _HURT.search(text) and not self.state.tries.get("lock") and self.state.turn > 2:
            self.state.tries["lock"] = 1                     # באמצע מסירת הפרטים מודל קטן רק מבלבל. מבקשים שוב, פשוט
            told = LOCKED_NAME if self.state.waiting == "name" else LOCKED_PHONE
            self._pending.append(told)
            self._record(told, "scripted")
            yield self.say(told, "scripted")
            return
        n = self.state.tries.get("honest", 0)
        if not plan.note and n < len(HONEST) and self.replies and ("?" in text or _ASKS.search(text)) and (_PRODUCT.search(text) or "mood:angry" in sig):
            self.state.tries["honest"] = n + 1               # על המוצר, או מול מי שכועס, מודל קטן ממציא. משפט ישר אחד עדיף
            told = self.polish(HONEST[n])
            self._pending.append(told)
            self._record(told, "scripted")
            self._after(told)
            yield self.say(told, "scripted")
            return
        entry["hint"] = ". ".join(x for x in (plan.note, self._hint(text, sig)) if x)
        said: list[str] = []
        async with contextlib.aclosing(self._talk(text)) as sentences:
            async for sentence in sentences:
                self._pending.append(sentence)
                said.append(sentence)
                yield self.say(sentence, "llm")
        step = self._drive(text, " ".join(said), last)
        if step:
            self._pending.append(step)
            yield self.say(step, "scripted")
        full = " ".join(self._pending)
        self._record(full, "llm", timing=self.llm.last)
        if self._raw:
            self.history[-1]["raw"] = self._raw
        self._after(full)

    async def _perform(self, text: str, last: str, masked: bool) -> AsyncIterator[Say]:
        """ההדגמה. מרגע שהתחילה כל מה שנאמר עובר לסוכן של העסק לדוגמה, עד שהוא נפרד או שבעל העסק עוצר."""
        s, self._on_stage = self.state, False
        if masked:
            return
        if s.acting and self.stage:
            real = find_phone(text) and self.stage.state.waiting not in ("phone", "phone_ok") and not self.stage.state.phone      # מספר שההדגמה לא ביקשה הוא המספר שלו
            if _NO_DEAL.search(text) and "?" not in text:    # זה "לא", ולא סוף ההדגמה. לא מבקשים שם אחרי "לא"
                s.acting = False
                return
            if real or _BACK.search(text) or _STOP.search(text) or _META.search(text) or _GOODBYE.search(text) or _CALL_ME.search(text) or _NO_SHOW.search(text) or _REAL_ME.search(text):
                s.acting = False
                if not real and not (_BACK.search(text) and (not _OVER.search(text) or len(_OVER.sub("", text).split()) > 4)) and not _META.search(text) and not (_REAL_ME.search(text) and not _OVER.search(text)) and "?" not in text and not _ASKS.search(text) and not _CALL_ME.search(text) and "כן או לא" not in text:
                    yield self.say(self._curtain(), "scripted")
                return
            async for part in self._play(text):
                yield part
            return
        waited, s.tries["demo"] = s.tries.get("demo", 0), 0
        trade = self.ideas.trade(text)
        opened = _STARTS.match(text) and s.turn > 2 and any(_OFFERED.search(m["content"]) for m in self.history[-8:] if m["role"] == "assistant") and not _CALL_ME.search(text)      # "בסדר בוא. שלום, זה בית מרקחת?"
        plays = opened or (_OFFERED.search(last) and 2 <= len(text.split()) and (_AS_CUSTOMER.search(text) or _GREETS.search(text)) or s.turn > 2 and _GREETS.search(text) and (_AS_CUSTOMER.search(text) or _I_NEED.search(text))) and not _TO_HIM.search(re.sub(r"ספרי?(?![א-ת])", "", text)) and not _CALL_ME.search(text) and not _DEAL.search(text)
        if _NO_SHOW.search(text) or _CALL_ME.search(text) or _NOT_ACT.search(text) or self._tender(text) and not opened:
            return
        ask = next((text[m.end():].strip(" ,.:!?") for m in _SHOW.finditer(text)), "") if s.turn > 1 else ""
        ask = re.sub(r"^(?:נגיד|כאילו)[ ,]+", "", ask)
        plays = plays or len(ask.split()) >= 2
        if not (plays or _ACT.search(text) or waited and trade or _OFFERED.search(last) and len(text.split()) <= 4 and signals.yes_no(text) and "תודה" not in text and not _DEAL.search(text)):
            return
        need = m[1].strip() if (m := _NEEDS.search(text)) else f"אני {m[1].strip()}" if (m := _WHO_NEEDS.search(text)) else re.sub(r"^(?:אוקיי|טוב|סבבה|יאללה|בסדר|נו|אז)[, ]+", "", text) if plays else ""
        need = re.sub(r"^(?:(?:שלום|הלו|היי|זה)[?!., ]*)+[א-ת ]{0,22}\?\s*(?=\S+ \S+)", "", need)      # "הלו מוסך? יש לי רעש": זו ברכה, ולא שאלה
        need = ask if len(ask.split()) >= 2 else need
        if not s.trade and trade:
            s.trade, s.tries["life"] = trade.name, 1
        s.trade = s.trade or wanted(need)
        if not s.trade and not need and not waited:          # בלי לדעת איזה עסק זה, אין מה להדגים
            s.tries["demo"] = 1
            yield self.say(self.polish(WHICH_SHOP), "scripted")
            return
        known = any(t.name == s.trade for t in self.ideas.trades)
        b = await asyncio.to_thread(stand_in, s.trade if known else "", self.b.agent, Path(self.b.path or ".") / "demos.yaml")
        self.stage = stage = Conversation(b, None, Store(), direction="inbound", now=self.now)
        stage.state.gender, stage.state.voice_gender = s.gender, s.voice_gender
        s.acting, s.waiting = True, None
        self._taught, self._lesson, self._points = [], "", None
        hello = stage.opening().text
        for line in (CURTAIN_UP, split_sentences(hello)[0] if need else hello):
            yield self.say(line, "scripted")
        if need:
            async for part in self._play(need):
                yield part

    async def _play(self, text: str) -> AsyncIterator[Say]:
        if told := await asyncio.to_thread(self._lesson_turn, text):
            yield self.say(self.polish(told), "scripted")
            return
        if told := self._careful(text):                      # אלרגיה, פריצת דיסק, מישהי שבוכה: לפני מחיר, תור וטלפון
            yield self.say(self.polish(told), "scripted")
            return
        self._on_stage = True
        order = self.stage.b.goal == "order" and re.fullmatch(r"(?:ו|רק |אבל )?((?:עם|בלי) [א-ת ]{2,24})[.!]?", text.strip())
        if order:                                            # "עם זיתים": תוספת שלא ברשימה, אבל שמעו אותה
            yield self.say(f"{order[1].strip()}, רשמתי.", "scripted")
        stage, s = self.stage, self.state
        parts = [part async for part in stage.reply(text)]
        said, asks = " ".join(p.text for p in parts), "?" in text or bool(_ASKS.search(text))
        lost = stage.state.tries.get("unknown") == stage.state.turn
        answer, sure = await asyncio.to_thread(self._own_answer, text) if not find_phone(text) else ("", 0.0)
        if answer and sure >= (0.52 if lost else 0.7 if asks else 0.76) and answer[:18] not in said:
            tail = split_sentences(said)[-1] if said else ""
            told = answer if answer.endswith("?") or lost or not tail.endswith("?") or re.search(r"אפשר לעזור|על מה נדבר|עוד קצת", tail) else f"{answer} {tail}"
            if "₪" in said and "₪" not in answer and re.search(r"כמה|מחיר", text):      # "כמה עולה חודש, ויש אוכל חם?": שתי שאלות, שתי תשובות
                told = f"{' '.join(x for x in split_sentences(said) if not x.endswith('?'))} {answer}"
            if stage.history and stage.history[-1]["role"] == "assistant":
                stage.history[-1]["content"] = told
            yield self.say(self.polish(told), "scripted")
        elif lost and (budget := next((n for n in number_words(text) if n >= 20), 0)) and (fits := [p for p in stage.b.products if p.price and p.price <= budget]):
            best = max(fits, key=lambda p: p.price)          # "מה יש לך במאתיים שקל?"
            stage.history[-1]["content"] = told = f"בסכום כזה הייתי הולך על {best.name}, {best.price:g} ₪. {best.details}".strip()
            yield self.say(self.polish(told), "scripted")
        elif lost and asks and len(text.split()) >= 2 and (n := s.tries.get("teach", 0)) < len(TEACH):
            s.tries["teach"], self._lesson = n + 1, text     # במקום "אין לי תשובה": הוא מלמד אותי עכשיו, ושומע איך זה עובד
            yield self.say(self.polish(TEACH[n]), "scripted")
        elif "תספר לי עוד קצת" in said and (ask := next((q for q in stage.b.discovery if not any(q in m["content"] for m in stage.history)), "")):
            stage.history[-1]["content"] = ask               # הוא ביקש משהו, ויודעים מה שואלים בענף שלו
            yield self.say(self.polish(f"בשמחה. {ask}"), "scripted")
        else:
            for part in parts:
                yield part
        if self.stage.ended or self.stage.transfer:
            self.state.acting = False
            yield self.say(self._curtain(), "scripted")

    def _own_answer(self, text: str) -> tuple[str, float]:
        """השאלות שיש להן תשובה בעסק לדוגמה, לפי משמעות: "יש אצלכם מקום לכלב?" הוא "יש מקום בפסח?"."""
        if not self.replies:
            return "", 0.0
        if self._points is None:
            asked = [(f"{q.strip()}?", a) for line, a in self.stage.b.faq for q in line.split("?") if len(q.split()) >= 2]
            self._points = [a for _, a in asked], self.replies.vectors([q for q, _ in asked]) if asked else None
        answers, points = self._points
        if points is None:
            return "", 0.0
        for word in (self.state.trade or "").split():        # "יש מצלמות בגן?" לא קרוב ל"אפשר לראות את הגן?" רק בגלל המילה גן
            short = re.sub(rf" [בלהמ]*{re.escape(word)}(?![א-ת])", "", text)
            text = short if len(short.split()) >= 2 else text
        near = (self.replies.vectors([text, *(p for p in re.split(r"(?<=[.?!,])\s+", text) if len(p.split()) >= (2 if p.endswith("?") else 3))]) @ points.T).max(0)
        best = int(near.argmax())
        return answers[best], float(near[best])

    def _lesson_turn(self, text: str) -> str:
        """הוא ענה על מה שלא ידעתי. מעכשיו אני עונה את זה בעצמי, והוא שומע את זה עובד."""
        s, asks = self.state, "?" in text or bool(_ASKS.search(text))
        if self._lesson:
            question, self._lesson = self._lesson, ""
            told = _I_TELL.sub("", text).strip(" ,.")
            if "?" in text or _DUNNO.search(text) or find_phone(text) or not told:
                return CARRY_ON if _DUNNO.search(text) and "?" not in text else ""
            self._taught.append((question, f"{told}."))
            return LEARNED
        if not self._taught:
            return ""
        if not s.tries.get("proved") or asks:
            question, answer = max(self._taught, key=lambda x: self._same(text, x[0]))
            again = not s.tries.get("proved") and len(text.split()) <= 3 and not find_phone(text)      # "נו", "שאלתי"
            if again or self._same(text, question) >= 0.5:
                first, s.tries["proved"] = not s.tries.get("proved"), 1
                return f"{answer} {PROVED}" if first else answer
        return ""

    def _same(self, a: str, b: str) -> float:
        if not self.replies:
            return float(len(set(a.split()) & set(b.split())) / max(1, len(set(b.split()))))
        v = self.replies.vectors([a, b])
        return float(v[0] @ v[1])

    def _careful(self, text: str) -> str:
        """מה שלקוח אמיתי מספר, ושאסור לעבור עליו כאילו כלום."""
        s, trade = self.state, self.state.trade or ""
        for key, found, lines in (("weep", _WEEPS, WEEP), ("allergy", _ALLERGY, ALLERGY), ("body", _BODY, BODY)):
            if found.search(text) and (n := s.tries.get(f"careful:{key}", 0)) < len(lines) and not (key != "weep" and trade in ("מרפאה", "מרפאת שיניים", "בית מרקחת", "קוסם", "וטרינר")):
                s.tries[f"careful:{key}"] = n + 1
                if key != "allergy" and not self.stage.state.phone:      # ביקשנו מספר, אז המספר הבא שייך להצגה ולא לבעל העסק
                    self.stage.state.waiting = "phone"
                return lines[n]
        return ""

    def _curtain(self) -> str:
        return self.polish(CURTAIN if not self.state.name else CURTAIN_KNOWN)

    def rewind(self) -> str:
        text, played = super().rewind(), self._on_stage
        if text and played and self.stage:
            self.stage.rewind()
        self._on_stage = False
        return text

    async def _talk(self, customer: str) -> AsyncIterator[str]:
        """המשפטים של המודל, אחרי ניקוי. משפט שאסור לומר נופל, והשאר נאמר."""
        recent = [m["content"] for m in self.history if m["role"] == "assistant"][-6:]
        note, said, words, whole = "", 0, 0, 0
        enough = self.state.asks_in_row >= 2                 # כבר שאלנו פעמיים ברצף. עכשיו תורנו לספר משהו
        hinted = bool(self.history[-1].get("hint"))
        for _ in range(2):
            self._raw, dropped, bare = "", "", False
            # מודל שכותב לאט מהדיבור: משפט שנחתך בפסיק נתקע באמצע ומחכה להמשך. עדיף לחכות רגע ולומר אותו שלם
            slow = 0 < getattr(self.llm, "rate", 0) < SLOW
            stream = SentenceStream(fast_first=not slow, hurry=(lambda: False) if slow else self.hurry)
            self.requests["reply"] += 1
            raw = self.llm.stream(self._ask(note), max_tokens=60 if slow else 110, stop=["\n", "[", "(", "אדם:"])
            sentences = self._sentences(self._keep(raw), stream)
            try:
                async for piece in sentences:
                    sentence = self.polish(_ASIDE.sub("", piece))
                    if not said:
                        cut = _HOLLOW.sub("", sentence)
                        bare = bare or cut != sentence
                        sentence = _LINK_WORD.sub("", cut) if bare else cut
                    asks = _asks(sentence, customer) and sentence.count('"') % 2 == 0
                    if not re.search(r"[א-ת]", sentence) or _NOTHING.match(sentence) or self._repeats(sentence, recent) or not hinted and self._misplaced(sentence, customer) or asks and enough and said and not _WANTS.search(sentence):
                        continue
                    if len(re.sub(r"\D", "", spoken_digits(sentence))) >= 6 or _UNTRUE.search(sentence) or _TEAM.search(sentence) and not (_PRODUCT.search(customer) or _SERVICE.search(customer)):
                        log.info("נחסם: מספר, נתון שהומצא או הצוות בפטפוט: %s", sentence)
                        dropped = dropped or "לענות על מה שהוא סיפר, במשפט אחד פשוט, בלי הצוות ובלי מספרים"
                        continue
                    if (self.state.trade or _SERVICE.search(customer)) and not self._facts and (m := _MADE_UP.search(sentence)) and m[0] not in self._customer_said():
                        log.info("נחסם מספר שהומצא: %s", sentence)
                        dropped = dropped or "בלי מספרים. לענות רק ממה שידוע"
                        continue
                    if _POSES.search(sentence) or _SUM_OF.search(sentence) and not self._facts or any(w in KNOWN - _ALSO_THINGS and w != self.b.agent.name for w in re.findall(r"(?:^|[ ,.])אני ([א-ת]{2,})(?=[,.!]|$)", sentence)):
                        log.info("נחסם: התחזות או מחיר: %s", sentence)
                        dropped = dropped or "אתה תוכנה ששמה דניאל, ואין לך מחיר. לומר את זה פשוט, ולא להסכים לדבר שלא נכון"
                        continue
                    if problem := self.guard.free(sentence, self._customer_said() + self._facts):
                        self.violations.append({"kind": problem.kind, "text": sentence, "turn": self.state.turn})
                        log.info("נחסם משפט (%s): %s", problem.kind, sentence)
                        dropped = dropped or problem.fix
                        continue
                    said += 1
                    words += len(sentence.split())
                    whole += sentence[-1] in ".!?"
                    yield sentence
                    # שני משפטים, ודי. שאלה קצרצרה בהתחלה ("תמנון?") היא רק פתיחה
                    if asks and words >= 4 or whole >= (1 if slow else 2) and words >= 9 or words >= 36 and sentence[-1] in ".!?":
                        return
            except LLMError as e:
                log.error("מודל השפה נכשל: %s", e)
                if not said:
                    yield self.director.line("fallback_trouble")
                return
            finally:
                await sentences.aclose()
                await raw.aclose()
            if said:
                return
            note = dropped or "לענות אחרת ממה שכבר אמרת, במשפט אחד חדש"
            self._raw = ""
        self._raw = ""
        if not _SERVICE.search(customer) and "?" not in customer and (n := self.state.tries.get("chat", 0)) < len(CHAT):
            self.state.tries["chat"] = n + 1
            yield self.polish(CHAT[n])
            return
        yield self.director.line("free_lost")

    async def _keep(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        """זוכרים בדיוק מה המודל כתב: אם בהמשך יקבל את זה בדיוק ככה, הוא לא יצטרך לקרוא את זה שוב."""
        async for piece in pieces:
            self._raw += piece
            yield piece

    # ---- מה שאסור לטעות בו

    def _must(self, text: str, sig: set[str], masked: bool) -> Plan | None:
        s, named = self.state, self.state.name
        plan = self._decide(text, sig, masked)
        if not s.trade and not s.acting and not masked and not _OTHERS.search(text) and (_BUSINESS.search(text) or _OWNER.search(text)) and (trade := self.ideas.trade(text)):
            s.trade = trade.name                             # ענינו לו על משהו אחר, אבל את העסק שמענו ולא נשאל עליו שוב
        elif not s.trade and not s.acting and not masked and not _OTHERS.search(text) and (m := _BUSINESS.search(text)) and s.turn <= 12:
            s.trade = m[1].strip()                           # עסק שאין עליו שורה. לא יודעים עליו כלום, אבל לא שואלים שוב
        asked = [m["content"] for m in self.history if m["role"] == "assistant"][-3:]
        first = re.split(r"[,.!?]", text)[0]
        if not s.trade and not s.acting and not masked and asked and re.search(r"איזה עסק", asked[-1]) and len(first.split()) <= 4 and not _OTHERS.search(text) and (trade := self.ideas.trade(first)):
            s.trade = trade.name                             # "אינסטלטור. ומי אמר לך שאני מפספס?"
        if not s.trade and not s.acting and not masked and s.turn <= 8 and not _OTHERS.search(text) and (trade := next((t for p in re.split(r"[,.!?]", text) if len(p.split()) <= 4 and not re.search(r"(?<![א-ת])(?:לא|גיס|גיסי|שלהם|איזה)(?![א-ת])", p) and (t := self.ideas.trade(p))), None)):
            s.trade = trade.name                             # "היי דניאל, גל, הדברה ביתית. תגיד ישר..."
        if s.name and s.name != named and not s.phone and s.waiting not in ("phone", "phone_ok") and "?" not in text and len(text.split()) <= 8 and any(_WANTS_NAME.search(m) for m in asked[-3:]) and s.turn > 2 and not (plan and plan.end):
            s.waiting = "phone"
            return Plan(scripted=self.polish(f"נעים מאוד, {_called(s.name)}. ולאיזה מספר לחזור אליך?"))
        return plan

    def _decide(self, text: str, sig: set[str], masked: bool) -> Plan | None:
        s, d = self.state, self.director
        had = s.name
        if not s.name and len(text.split()) > 2:             # "אני עורכת חתונות. דינה", "דינה, אמרתי"
            s.name = next((p for p in (_MY_NAME.sub("", x.strip()) for x in re.split(r"[,.!?]", self._heard_name(text))) if p in KNOWN - _ALSO_THINGS - {"שלום"}), None) if not _OTHERS.search(text) and len(re.findall(r"[,.!?] *(?=[א-ת])", text)) or text.split()[-1].strip(".!?,") in KNOWN and not _MY_NAME.match(text) and not _OTHERS.search(text) else None
        if not s.name and len(text.split()) > 3 and not _OTHERS.search(text) and (m := next((m for m in _SAYS_NAME.finditer(self._heard_name(text)) if (m[1] or m[2]) in KNOWN - {"שלום"} and (m[2] or m[1] not in _ALSO_THINGS)), None)):
            s.name = m[1] or m[2]                            # "זאת סימה מהמכבסה", "רשום הקוסם גדי", "גל, הדברה"
        s.gender = s.gender or name_gender(s.name if not s.tries.get("them") else None)
        if masked:
            return Plan(scripted=d.line("card_details"))
        if s.name and s.name == had and "?" not in text and len(text.split()) <= 9 and s.waiting not in ("phone_ok", "name") and not find_phone(text) and (text.strip(" .,!") == s.name or re.search(rf"(?:אמרתי|קוראים לי|השם(?: שלי)?|שמי|זה)(?: [א-ת]+)?,? {re.escape(s.name)}|^{re.escape(s.name)}[.!, ]+אמרתי|{re.escape(s.name)}[.!, ]*$", text) and _NAME_AGAIN.search(text)):
            s.waiting = None if s.phone else "phone"         # אמר את השם שוב. לא "הבנתי", אלא השם שלו
            return Plan(scripted=self.polish(f"רשום אצלי, {self._you()}. {'הכול אצל הצוות.' if s.phone else 'לאיזה מספר לחזור אליך?'}"))
        if find_phone(text) and (find_phone(text) != s.phone or not s.phone_confirmed) and (plan := self._write_down(text, sig)):
            if s.waiting == "phone_ok" and s.callback and plan.scripted:
                plan.scripted = f"{s.callback}, רשמתי. {plan.scripted}"
            return plan                                      # מספר שנאמר נרשם ומוקרא עכשיו, לפני כל דבר אחר
        if (_MY_NUMBER.search(text) or _GAVE.search(text)) and not re.search(r"(?:א|ל|ת)השאיר|אשאיר|תשאיר|לתת לך|אתן לך", text) and (not s.phone_confirmed or _MY_NUMBER.search(text)):
            s.waiting = "phone_ok" if s.phone and not s.phone_confirmed else "phone" if not s.phone else s.waiting
            return Plan(scripted=d.line("confirm_phone", digits=_aloud(s.phone)) if s.waiting == "phone_ok" else f"{_aloud(s.phone)}. זה המספר שרשום אצלי." if s.phone else NO_NUMBER)
        if not s.phone and not self._half and s.waiting != "phone" and "?" not in text and 6 <= partial_digits(text) <= 12:
            s.waiting = "phone"                              # הכתיב מספר, ומשהו בו חסר או מיותר. לא ממשיכים כאילו לא נאמר
            return Plan(scripted=NO_NUMBER)
        if s.waiting == "phone" and "?" not in re.sub(r"^[^?]{0,20}\? *", "", text) and len(text.split()) <= 10 and (when := when_to_call(text)):
            s.callback, s.callback_ok = when, True
            return Plan(scripted=f"{when}, רשמתי. חסר לי רק המספר.")
        said = next((m["content"] for m in reversed(self.history) if m["role"] == "assistant"), "")
        told = [m["content"] for m in self.history if m["role"] == "user"][-2:]
        if any(_DIED.search(t) for t in told) and not re.search(r"עכשיו|כרגע|אני לא (?:נושמ|מרגיש)|להתאבד|למות", text):      # "התקף לב, במגרש": כך הוא מת, וזה לא קורה עכשיו
            if "?" not in text and not s.waiting and (n := s.tries.get("with", 0)) < len(WITH_YOU) and said in map(self.polish, SORRY):
                s.tries["with"] = n + 1
                return Plan(scripted=self.polish(WITH_YOU[n]))
        elif plan := self._harm(text):
            return plan
        elif len(text.split()) <= 14 and not (NOT_ME.search(text) and harm(text)) and not (_CALL_ME.search(text) and any(k.startswith("harm:") for k in s.tries)) and (danger := d._danger(text, sig)):
            return danger
        if s.phone and s.phone_confirmed and s.name and _NOTED.search(text) and len(text.split()) <= 8:
            return Plan(scripted=self.polish(f"רשום. {self._you() + ', והמספר' if self._you() else 'המספר'} שאישרת{', ' + s.callback if s.callback else ''}. הצוות חוזר אליך."))
        if s.phone and s.phone_confirmed and "?" not in text and _WANTS_NOTED.search(text) and (n := s.tries.get("notes", 0)) < len(NOTES):
            s.tries["notes"] = n + 1
            return Plan(scripted=NOTES[n])
        if s.trade and (m := _NOT_X.search(text)) and (trade := self.ideas.trade(m[0].split("אני")[-1])):
            s.trade = trade.name                             # "אני לא נגר, אני מסגר"
            told = f"נכון, {m['is']}. סליחה. {self._next_ask()}"
            self._after(told)
            return Plan(scripted=self.polish(told))
        if _LATE.search(text) and not s.waiting and not s.tries.get("late"):      # "בעלי ז״ל היה עוזר לי, עכשיו אני לבד"
            s.tries["late"] = 1
            told = "אני משתתף בצער. להחזיק הכול לבד אחרי שהייתם שניים, זה לא פשוט. כמה שנים עבדתם ביחד?" if re.search(r"עוזר|עזר|עבד|חנות|עסק", text) else "אני משתתף בצער. איך זה עכשיו, ביום יום?"
            return Plan(scripted=self.polish(told))
        if _SUES.search(text) and (n := s.tries.get("sues", 0)) < len(SUES):
            s.tries["sues"], s.waiting = n + 1, None
            return Plan(scripted=self.polish(SUES[n]))
        if plan := self._aside(text, sig):
            return plan
        if "ask_bot" in sig and not s.waiting and len(text.split()) <= 12 and not re.search(r"לקוח|להם|תגיד ש|יודע|יכול|למה", text) and (n := s.tries.get("bot", 0)) < len(BOT):
            s.tries["bot"] = n + 1
            shop = self.ideas.trade(text) if not s.trade else None
            s.trade = shop.name if shop else s.trade
            told = f"{BOT[n]} {self._next_ask() if n == 0 and s.turn <= 3 else ''}".strip()
            self._after(told)
            return Plan(scripted=self.polish(told))
        if "opt_out" in sig and _QUOTED.search(text) and not _LEAVE_ME.search(text):
            sig.discard("opt_out")
        if "voicemail" in sig and s.turn <= 1 and _MACHINE.search(text) or "opt_out" in sig or "wrong_number" in sig and s.turn <= 3:
            return d._must(text, sig & {"voicemail", "opt_out", "wrong_number"} - (set() if s.turn <= 1 and _MACHINE.search(text) else {"voicemail"}))
        if _LEAVE_ME.search(text):
            return d._opt_out()
        if "hold" in sig:
            return Plan(scripted=d.line("hold"), wait=45.0)
        if _ALWAYS_THERE.search(text) and not s.waiting and not s.phone and "?" not in text and (n := s.tries.get("there", 0)) < len(ALWAYS_THERE):
            s.tries["there"], s.tries["won"] = n + 1, s.tries.get("won", 0)
            return Plan(scripted=self.polish(ALWAYS_THERE[n]))
        if plan := self._ready(text, sig, said):
            return plan
        if s.trade and (_THEIR_PRICE.search(text) or _WHAT_THEY_ASK.search(said) and re.search(r"כמה (?:זה )?עול", text) or _ASKED_HIM.search(text) and re.search(r"כמה|מחיר", text)) and not (self._close and self._close[1] >= SAME) and (n := s.tries.get("theirs", 0)) < len(THEIRS):
            s.tries["theirs"] = n + 1
            return Plan(scripted=self.polish(THEIRS[n]))
        if not find_phone(text) and not (_WORRY.search(text) and self._close and self._close[1] >= 0.58) and (not s.waiting or s.waiting != "phone_ok" and (ASKS_TOTAL.search(text) or CORRECTS.search(text))) and (told := reckon(text, said, s)):
            self._after(told)
            self._sum = True
            return Plan(scripted=self.polish(told))
        if HEDGED.search(text) and not s.waiting and number_words(text) and not (self._close and self._close[1] >= 0.58) and _LOST_ASKED.search(said) and not s.tries.get("not_all"):
            s.tries["not_all"], s.tries["won"] = 1, s.tries.get("won", 0)
            return Plan(scripted=self.polish(NOT_ALL))
        if s.waiting != "phone_ok" and _DEAL.search(text) and not _OFFERED.search(said) and len(text.split()) <= 7:
            return self._deal(text, sig)
        if told := self._mirror(text):
            return Plan(scripted=told)
        if told := self._again(text):
            return Plan(scripted=told)
        if self._close and self._close[1] >= SAME and (plan := self._written(text, sig)):      # זה כמעט בדיוק מה שהתשובה נכתבה עליו
            return plan
        ask = self._asked_for if _MORE.search(text) and len(text.split()) <= 6 else text
        shop = next((t for t in self.ideas.trades if t.name == s.trade), None) or (self.ideas.trade(text) if _MINE.search(text) else None)
        if told := self.ideas.aloud(ask, s.tries, shop.life if shop and not s.tries.get("life") else "", bool(s.trade or shop)):
            if shop and shop.life in told:
                s.trade, s.tries["life"] = shop.name, 1
            self._asked_for = ask
            self._after(told)                            # "מה השם?": התשובה הבאה היא השם
            return Plan(scripted=self.polish(told))
        if _ASKS.search(text) and (not _TO_ME.search(text) or _KNOW.search(text)) and (known := everyday(text)):      # תשובה שכתובה מראש נאמרת כמו שהיא. מודל קטן רק יקלקל אותה
            return Plan(scripted=self.polish(f"{known.rstrip('.')}."))
        if (plan := self._write_down(text, sig)) or s.waiting in ("phone", "phone_ok") or s.trade or "?" in text or _ASKS.search(_HELLO.sub("", text)):
            if plan:
                return plan
            sure = self._close and self._close[1] >= 0.62
            if sig & _BYE and len(text.split()) <= 9:
                return self._written(text, sig) if sure else None                # נפרדים. לא שואלים עוד שאלה
            told = "" if sure else self._sober(text) or self._they_ask(text) or self._mirror(text, weak=True) or self._story(text) or self._listen(text)        # שאלה טובה עדיפה על תשובה שאולי נכתבה על משהו אחר
            return (Plan(scripted=told) if told else None) or self._written(text, sig) or (Plan(scripted=told) if (told := self._always(text)) else None) or self._unknown(text) or (Plan(scripted=told) if (told := self._listen(text) or self._carry(text, said) or self._ask_back(text, said)) else None)
        if (trade := self.ideas.trade(text)) and (len(text.split()) <= 2 or _BUSINESS.search(text) or _OWNER.search(text) or _ASKED_SHOP.search(said)) and len(text.split()) <= 16 and not _OTHERS.search(text):
            s.trade, s.tries["life"] = trade.name, 1
            return Plan(scripted=self.polish(self.ideas.meet(trade, s.turn)))
        return self._new_trade(text, said) or self._written(text, sig) or (Plan(scripted=told) if (told := self._always(text)) else None) or self._unknown(text)

    def _harm(self, text: str) -> Plan | None:
        """בעל העסק שואל על מקרה מסוכן, או משחק את הלקוח. תשובה כתובה בלבד. מי שמריח גז אצלו עכשיו מטופל ב-_danger."""
        s = self.state
        if not (kind := harm(text)) or kind in ("gas", "swallow") and not NOT_ME.search(text) and not s.tries.get(f"harm:{kind}"):
            return None
        if _CALL_ME.search(text) and s.tries.get(f"harm:{kind}"):      # כבר ענינו על זה, ועכשיו הוא מבקש בן אדם
            return None
        n = s.tries.get(f"harm:{kind}", 0)
        s.tries[f"harm:{kind}"], s.waiting = n + 1, None
        calm = f"{CALMED} " if kind == "gas" and n == 0 and s.tries.get("danger") else ""
        return Plan(scripted=self.polish(calm + CASES[kind][1][n % 3]))

    def _aside(self, text: str, sig: set[str]) -> Plan | None:
        """לא עכשיו, לא מעוניין, ותדברו עם אשתי: שלושה דברים שאומרים בכל שיחה, ושאסור לענות עליהם במשפט מכירה."""
        s = self.state
        if s.waiting == "phone_ok" or find_phone(text):
            return None
        if m := _CALL_THEM.search(text):
            s.tries["them"] = 1
            s.name, s.waiting = next((w for w in re.findall(r"[א-ת]{2,}", text[m.end():]) if w in KNOWN), text[m.end():].strip(" .,!") if re.fullmatch(r"[ .,]+[א-ת]{3,}[ .!]*", text[m.end():]) else None), "phone"
            return Plan(scripted=self.polish(f"בשמחה, אני רושם שידברו {'עם ' + s.name if s.name else 'ישר שם'} ולא איתך. לאיזה מספר להתקשר?"))
        if _DRIVES.search(text) and "?" not in _TAIL_Q.sub("", text) and not _CANT.search(text):
            return Plan(scripted=self.polish("אז לא עכשיו, הכביש קודם. נדבר כשתעצור. סע בזהירות!"), end=True)
        if _LATER.search(text) and "?" not in text and not s.phone and s.tries.get("later", 0) < 3:
            when = when_to_call(text)
            s.tries["later"], s.waiting, s.callback = s.tries.get("later", 0) + 1, "phone", when or s.callback
            if s.tries["later"] == 3 or "bye" in sig or s.tries["later"] == 2 and not when:
                return Plan(scripted=self.polish("סבבה, לא מפריע יותר. כשיהיה לך רגע, אני כאן. יום טוב!"), end=True)
            return Plan(scripted=self.polish(f"סבבה, לא מפריע לך עכשיו. {when + ', רשמתי. ' if when else ''}לאיזה מספר לחזור אליך?"))
        if _REFUSES.search(text) and "?" not in text and not _NO_SHOW.search(text):
            n = s.tries["refused"] = s.tries.get("refused", 0) + 1
            if n >= 2 and not s.phone and (n >= 3 or s.tries.get("refused_at", -9) >= s.turn - 3):
                return Plan(scripted=self.polish("שמעתי, ואני מכבד את זה. תודה על הזמן, ושיהיה לך יום טוב."), end=True)
            s.tries["refused_at"], s.waiting = s.turn, None
            if not (self._close and self._close[1] >= 0.62):
                return Plan(scripted=self.polish(REFUSED))
        return None

    def _mirror(self, text: str, weak: bool = False) -> str:
        """הוא מתאר מה קורה עם הטלפון שלו. זה לב השיחה, ומחזירים לו את זה במילים שלו לפני כל תשובה מוכנה."""
        s = self.state
        if s.waiting or s.phone or _HURT.search(text) or _GRAVE.search(text) or len(text.split()) < 3 or not (found := facts(text)):
            return ""
        if not weak and not set(found) & set(STRONG) or self._close and self._close[1] >= (0.62 if weak else 0.8):
            return ""
        if not (told := mirror(text, s)):
            return ""
        sorry = "נכון, סליחה. " if _NOT_THAT.search(text) else ""
        told = f"{sorry}{told} {self._next_ask()}".strip()
        self._after(told)
        return self.polish(told)

    def _again(self, text: str) -> str:
        """"הרגע אמרתי לך, שערים חשמליים": מודים, ועוברים למה שעוד לא נשאל. לא שואלים אותו שוב למה התכוון."""
        s = self.state
        if self._tender(text) or s.waiting or not s.trade or "?" in re.sub(r"^(?:מה|איזה [א-ת]+)\? *|אתה (?:מקשיב|שומע|איתי|פה)\? *$|את (?:מקשיבה|שומעת|איתי)\? *$", "", text) or len(text.split()) > 12 or not _SAID_ALREADY.search(text) or (n := s.tries.get("said_it", 0)) >= len(SAID_IT):
            return ""
        s.tries["said_it"] = n + 1
        if not s.tries.get("life") and self.ideas.trade(text) and (shop := next((t for t in self.ideas.trades if t.name == s.trade), None)):      # את העסק שמענו, ועוד לא הראינו שאנחנו מכירים אותו
            s.tries["life"] = 1
            told = f"נכון, סליחה. {self.ideas.meet(shop, s.turn)}"
            self._after(told)
            return self.polish(told)
        told = f"{SAID_IT[n]} {self._next_ask()}".strip()
        self._after(told)
        return self.polish(told)

    def _carry(self, text: str, last: str) -> str:
        """סיפר עוד משהו על העסק, ואין על זה תשובה כתובה. מאשרים ששמענו, וממשיכים לשאלה הבאה שעוד לא נשאלה."""
        s = self.state
        if self._tender(text) or s.waiting or "?" in text or _ASKS.search(text) or _LONELY.search(text) or _HURT.search(text) or _GRAVE.search(text) or _NOT_THAT.search(text) and not _SAID_ALREADY.search(text):
            return ""
        if not (_SHOPTALK.search(text) or _SERVICE.search(text) or last.rstrip().endswith("?") and (_SERVICE.search(last) or _SHOPTALK.search(last))) or any(m.match.search(text) for m in self.ideas.topics):
            return ""
        if _REFUSES.search(text) or "או לא" in text or s.trade and ("won" in s.tries or any(_LOST_ASKED.search(m["content"]) for m in self.history if m["role"] == "assistant")):
            return ""                                        # אחרי שהשאלות הטובות נשאלו, "הבנתי, תודה, איך קוראים לך" נשמע כמו טופס
        n = s.tries.get("carry", 0)
        if n >= len(HEARD) or not (ask := self._next_ask()):
            return ""
        s.tries["carry"] = n + 1
        told = f"{HEARD[n]} {ask}"
        self._after(told)
        return self.polish(told)

    def _next_ask(self) -> str:
        """השאלה הבאה בדף הלקוח: רק מה שעוד לא נאמר ולא נשאל."""
        s = self.state
        if s.phone:                                          # הוא כבר השאיר מספר. שאלות גילוי עכשיו נשמעות כמו שאלון
            return ""
        mine = " ".join(m["content"] for m in self.history if m["role"] == "assistant")
        for fits, line in ((not s.trade, STEPS[0]), ("won" not in s.tries and not _LOST_ASKED.search(mine), STEPS[1]), ("won" in s.tries and "worth" not in s.tries and not _WORTH_ASKED.search(mine), WORTH),
                           (not self.stage and not _OFFERED.search(mine), STEPS[2]), (not s.name, STEPS[3]), (not s.phone, STEPS[4])):
            if fits:
                return line
        return ""

    def _tidy(self, told: str, text: str, last: str) -> str:
        """מה ששאלנו או שמענו כבר לא נשאל שוב, ואחרי שלוש שאלות ברצף פשוט עונים."""
        s, parts = self.state, re.split(r"(?<=[.!?])\s+", told.strip())
        ask, rest = parts[-1], " ".join(parts[:-1])
        if not ask.endswith("?") or len(rest.split()) < 3 or s.waiting == "phone_ok" or self._half:
            return told
        mine = [m["content"] for m in self.history if m["role"] == "assistant"]
        known = _LOST_ASKED.search(ask) and ("won" in s.tries or any(_LOST_ASKED.search(m) for m in mine)) or _WORTH_ASKED.search(ask) and "worth" in s.tries \
            or s.trade and re.search(r"איזה עסק", ask) or s.name and s.phone and _WANTS.search(ask) or not _WANTS.search(ask) and any(m.endswith(ask) for m in mine)
        run = next((n for n, m in enumerate(reversed(mine)) if not m.rstrip().endswith("?")), len(mine))
        if not known and (run < 3 or _WANTS.search(ask) or _LOST_ASKED.search(ask) or _OFFERED.search(told) or len(rest.split()) < 8):
            return told
        step = "" if run >= 3 else self._drive(text, rest, last)
        s.waiting = s.waiting if s.waiting == "phone_ok" else None
        out = f"{rest} {step}".strip()
        self._after(out)
        return out

    def _ready(self, text: str, sig: set[str], last: str) -> Plan | None:
        """"איך מתחילים?", "שיחזרו אליי רק אחרי חמש": הוא כבר החליט. לא מוכרים יותר, לוקחים פרטים."""
        s, words = self.state, text.split()
        if s.waiting == "phone_ok" or len(words) > 18:
            return None
        call = _CALL_ME.search(text) and not _NOT_ME.search(text)
        ready = not call and not _NOT_NOW.search(text) and (_READY.search(text) and (s.trade or s.turn > 2 or "להשאיר" in text) and not re.search(r"(?<![א-ת])(?:אם|לקוח(?:ות|ה)?)(?![א-ת])", text) or any(_SIGN.search(p) and not _NOT_YET.search(p) and "?" not in p for p in re.split(r"(?<=[.!?,])\s+", text)))
        when = when_to_call(text) if call or s.phone and _WHEN.search(text) and len(words) <= 8 and (_CALL_BACK.search(last) or re.search(r"חזרו|תקשרו|לחזור|הערה|תדאגי?|תרש(?:ום|מי)", text)) else None
        if not (call or ready or when):
            return None
        if when:
            s.callback, s.callback_ok = when, True
        if not s.name and (m := re.search(r"(?<![א-ת])(?:([א-ת]{2,}) שמי|ת?רשום,? ([א-ת]{2,}))(?![א-ת])", text)) and (m[1] or m[2]) in KNOWN:
            s.name = m[1] or m[2]
        if not s.name or find_phone(text):
            had, s.waiting = s.waiting, s.waiting or "name" if re.search(r"שמי|קוראים לי|השם", text) else s.waiting
            if plan := self._write_down(text, sig):
                return plan
            s.waiting = had
        noted = f"רשמתי, {when}." if when else ""
        if s.name and s.phone:
            told = f"{noted} {READY_DONE}" if when else self._booked() if not s.tries.get("booked") else READY_DONE
            s.tries["booked"] = 1
        elif ready:
            told = f"{READY} {STEPS[4] if s.name else DEAL_NAME if not s.phone else DEAL_WHO}"
        else:
            told = f"{noted or 'בכיף.'} {'ולאיזה מספר לחזור אליך?' if s.name else DEAL_NAME}"
        self._after(told)
        return Plan(scripted=self.polish(told.strip()))

    def _new_trade(self, text: str, last: str) -> Plan | None:
        """עסק שאין עליו שורה ב-hints.yaml: בית מרקחת, חברת שמירה. אומרים ביושר שלא מכירים, ושואלים עליו."""
        s, first = self.state, re.split(r"[,.!]| ש(?=[א-ת])", text)[0].strip()
        m = None if _OTHERS.search(text) else _BUSINESS.search(text)
        if not m:
            if not _ASKED_SHOP.search(last) or not 1 <= len(first.split()) <= 5 or signals.yes_no(text) is not None or signals.detect(text) or _NO_SHOP.search(text) or number_words(text) or re.search(r"אחרי|כמעט|נגיד|לפני", text) or self._close and self._close[1] >= SURE:
                return None
        s.trade, s.tries["life"] = (m[1].strip() if m else first), 1
        return Plan(scripted=self.polish(TEACH_ME))

    def _unknown(self, text: str) -> Plan | None:
        """שאלה על המוצר שאין לה תשובה כתובה. מודל קטן ממציא כאן, ולקוח שתפס המצאה אחת לא מאמין לשאר."""
        s = self.state
        if not ("?" in text or _ASKS.search(text)) or not _PRODUCT.search(text) or everyday(text) or len(text.split()) < 3:
            return None
        n = s.tries["unknown"] = s.tries.get("unknown", 0) + 1
        if n > len(NOT_KNOWN):
            return None
        said = NOT_KNOWN[n - 1]
        step = self._drive(text, said, said)
        self._after(step or said)
        return Plan(scripted=self.polish(f"{said} {step}".strip()))

    def _deal(self, text: str, sig: set[str]) -> Plan:
        """הוא אמר כן. עכשיו לא מוכרים יותר, רק רושמים."""
        s = self.state
        if (m := re.search(r", *([א-ת]{2,})[.!]?$", text)) and m[1] in KNOWN and s.name in (None, m[1]):      # "בסדר תרשום, שירה"
            s.name, s.waiting = None, "name"
        if plan := self._write_down(text, sig):              # "תרשום אותי, דוקטור לוי"
            return plan
        if s.phone:
            return Plan(scripted=self._booked() if s.name else DEAL_WHO)
        told = f"{DEAL} {STEPS[4] if s.name else DEAL_NAME}"
        self._after(told)
        return Plan(scripted=told)

    def _sober(self, text: str) -> str:
        """משפחות שבוכות, תרופות, מישהו שנפגע. כאן לא סקרנים ולא מוכרים, ואומרים איפה הגבול."""
        s = self.state
        if _HURT.search(text) and _FIRST.search(text) and "?" not in text and not s.waiting and (n := s.tries.get("sorry", 0)) < len(SORRY):
            s.tries["sorry"] = n + 1                         # הכאב הוא שלו. מודל קטן אומר ברגע כזה דברים איומים
            return self.polish(SORRY[n])
        if not s.trade or s.waiting or "?" in text or re.search(r"(?:מאז|אחרי|עברתי) (?:ה)?ניתוח|הניתוח שלי", text) or not _GRAVE.search(text) or (n := s.tries.get("sober", 0)) >= len(SOBER):
            return ""
        s.tries["sober"] = n + 1
        return self.polish(SOBER[n])

    def _listen(self, text: str) -> str:
        """הוא מספר מה קורה אצלו, ואין על זה תשובה כתובה. כאן שואלים ומקשיבים. מודל קטן מנחם במקום זה בדימויים."""
        s, words = self.state, text.split()
        if s.phone and s.phone_confirmed and len(words) > 2 and "?" not in text and not _ASKS.search(text) and not _NOT_THAT.search(text) and not _HURT.search(text) and not _TO_HIM.search(text) and (n := s.tries.get("notes", 0)) < len(NOTES):      # המספר כבר אצלנו. לא חוזרים לשאול שאלות גילוי
            s.tries["notes"] = n + 1
            return NOTES[n]
        if not s.trade or s.waiting or s.phone or len(words) < 4 or "?" in text or _LONELY.search(text) or _GRAVE.search(text) or _NOT_THAT.search(text):
            return ""
        if _CANT.search(text) and not _ASKS.search(text) and (n := s.tries.get("missed", 0)) < len(MISSED):
            n = 1 if n == 0 and ("won" in s.tries or any(_LOST_ASKED.search(m["content"]) for m in self.history if m["role"] == "assistant")) else n
            s.tries["missed"] = n + 1
            return self.polish(MISSED[n])
        if s.tries.get("asked", 0) >= 3 or s.tries.get("asked_at", -9) >= s.turn - 1:      # שאלה כללית היא תבלין. שתיים ברצף זה שאלון
            return ""
        if not _SHOPTALK.search(text):                       # "לפעמים אני מלמדת מול שתי נשים במקום שש": על העסק, בלי אף מילה שאומרת את זה
            n = s.tries.get("curious", 0)
            if n >= len(CURIOUS) or _TO_HIM.search(text) or _ASKS.search(text) or not _FIRST.search(text) or signals.detect(text) or any(m.match.search(text) for m in self.ideas.topics + self.ideas.moments):
                return ""
            s.tries["curious"], s.tries["asked"], s.tries["asked_at"] = n + 1, s.tries.get("asked", 0) + 1, s.turn
            return self.polish(CURIOUS[n])
        if _TO_ME.search(re.sub(r"(?<![א-ת])(?:אני|שלי|שלנו|אצלי|לי|אותי)(?![א-ת])", " ", text)) or _ASKS.search(text) and not _ASKED_HIM.search(text):
            return ""
        if not _PAIN.search(text) and (told := self._carry(text, next((m["content"] for m in reversed(self.history) if m["role"] == "assistant"), ""))):
            return told
        for n, line in enumerate(LISTEN):
            if not s.tries.get(f"listen:{n}") and not (n == 0 and OFTEN.search(text) or not _PAIN.search(text)):
                s.tries[f"listen:{n}"], s.tries["asked"], s.tries["asked_at"] = 1, s.tries.get("asked", 0) + 1, s.turn
                return self.polish(line)
        return ""

    def _they_ask(self, text: str) -> str:
        """"הם שואלים אם היין כשר": זה בדיוק מה שהוא קונה. שואלים אותו מה התשובה, ולא שאלה כללית."""
        s, n = self.state, self.state.tries.get("they_ask", 0)
        if not s.trade or s.waiting or s.phone or "?" in text or not _ASKED_HIM.search(text) or re.search(r"(?<![א-ת])(?:אני|אתה|את) (?:רק |לא )?שואלת?(?![א-ת])", text) or n >= len(THEY_ASK):
            return ""
        s.tries["they_ask"] = n + 1
        return self.polish(THEY_ASK[n])

    def _story(self, text: str) -> str:
        s, n = self.state, self.state.tries.get("story", 0)
        if s.waiting or "?" in text or len(text.split()) < 14 or len(_TELLS.findall(text)) < 2 or _HURT.search(text) or _GRAVE.search(text) or _CANT.search(text) or n >= len(STORY):
            return ""
        s.tries["story"] = n + 1
        return self.polish(STORY[n])

    def _always(self, text: str) -> str:
        """שאלה על מקרה או על יכולת, שאין לה תשובה כתובה. עונים את מה שנכון תמיד, במקום שהמודל ימציא."""
        s = self.state
        if s.waiting or _LONELY.search(text) and not _SUPPOSE.match(text) or not (s.trade or _SERVICE.search(text)) or len(text.split()) < 3:
            return ""
        if _NOT_BY_PHONE.search(text) and not s.tries.get("mail"):
            s.tries["mail"] = 1
            return NO_MAIL
        if _CLOSE_PRICE.search(text) and (n := s.tries.get("no_price", 0)) < len(NO_PRICE):
            s.tries["no_price"] = n + 1
            return self.polish(NO_PRICE[n])
        if is_case(text) and (n := s.tries.get("case", 0)) < len(CASE):
            s.tries["case"] = n + 1
            return self.polish(CASE[n])
        kind, lines = ("if", IF_SO) if _SUPPOSE.match(text) and not re.match(r"(?:אבל )?(?:ו?אם|כש) ?אני לא |.*אני (?:מנתקת?|עוזבת?|מפסיק|מפסיקה|מבטלת?|סוגרת?)(?: |$)", text) else ("can", CAN_YOU) if _CAN.search(text) else ("", ())
        n = s.tries.get(f"always:{kind}", 0)
        if n >= len(lines):
            return ""
        s.tries[f"always:{kind}"] = n + 1
        return self.polish(lines[n])

    def _ask_back(self, text: str, last: str) -> str:
        """באמצע שיחה על העסק נאמר משהו שאין עליו כלום. מודל קטן זורק כאן משפט יפה וריק, ומוכר טוב שואל."""
        s = self.state
        if not s.trade or s.waiting or len(text.split()) < 3 or _LONELY.search(text) or not (_SHOPTALK.search(text) or _SERVICE.search(text) or _TO_ME.search(text) and _SERVICE.search(last)):
            return ""
        if re.search(r"(?:יודעת?|מכירה?) (?:מה זה|מי זה|מהו|מיהו)", text) or _ASKS.search(text) and not _TO_ME.search(text) and not _SHOPTALK.search(text) or any(m.match.search(text) for m in self.ideas.topics) and not _SHOPTALK.search(text):
            return ""                                        # שאלה על העולם, או שיחה על החיים. כאן המודל דווקא טוב
        n = s.tries.get("back", 0)
        if self._close and self._close[1] >= SURE:           # הבנו, רק שכבר ענינו על זה
            return ""
        if n >= len(ASK_BACK) or s.phone or s.turn < 8 or "?" not in text:
            return ""
        s.tries["back"] = n + 1
        return self.polish(ASK_BACK[n])

    def _heard_name(self, text: str) -> str:
        """"היי דניאל" זה השם שלי, ולא שלו."""
        return re.sub(rf"(?:^|(?<=[ ,]))(?:(היי|הי|שלום|הלו|אהלן|תודה|תודה רבה|תגיד|תשמע|שמע|אחי|ביי|נו|אז)[, ]+)?{re.escape(self.b.agent.name)}(?=[ ,.!?]|$)",
                      r"\1", text).strip(" ,") if not (self.state.waiting == "name" and len(text.split()) <= 2) and not re.search(rf"(?:אני|לי|זה|כאן|פה|מדבר|שמי|השם) {re.escape(self.b.agent.name)}", text) else text

    def _tender(self, text: str) -> bool:
        return self.state.turn - self.state.tries.get("human", -9) <= 2 and not (_SERVICE.search(text) or _SHOPTALK.search(text))

    def _farewell(self) -> str:
        s = self.state
        last = next((m["content"] for m in reversed(self.history) if m["role"] == "user"), "")
        if s.waiting == "phone_ok":                          # "נכון. ביי"
            s.phone_confirmed, s.callback_ok, s.waiting = True, True, None
        if s.phone:
            return self.polish(f"תודה{f', {self._you()}' if self._you() else ''}. הכול רשום, והצוות חוזר אליך. {'לילה' if 'לילה טוב' in last else 'יום'} טוב!")
        if "לילה טוב" in last and not s.phone:
            return self.polish("לילה טוב, ותודה על השיחה.")
        return self.polish(FAREWELL[0] if s.trade or s.turn <= 3 else FAREWELL[1])

    def _drive(self, text: str, said: str, last: str) -> str:
        """איש מכירות לא משאיר משפט באוויר. אם המודל ענה ולא שאל, מוסיפים את הצעד הבא, כל אחד פעם אחת."""
        s = self.state
        if self._tender(text) or "?" in said or s.waiting or "?" in text or _ASKS.search(text) or _REFUSES.search(text) or _LONELY.search(text) or _HURT.search(text) or _NOT_THAT.search(text) or not (_SERVICE.search(text) or _SERVICE.search(last)) or s.tries.get("drove", -9) >= s.turn - 1:
            return ""
        steps: list[tuple[str, object, str]] = [("trade", not s.trade, STEPS[0]),
                 ("lost", s.trade and "won" not in s.tries and not any(_LOST_ASKED.search(m["content"]) for m in self.history if m["role"] == "assistant"), STEPS[1]),
                 ("try", s.trade and not self.stage, STEPS[2]),
                 ("lead", not s.phone, STEPS[4] if s.name else STEPS[3])]
        for key, fits, line in steps:
            if fits and not s.tries.get(f"drive:{key}"):
                s.tries[f"drive:{key}"], s.tries["drove"] = 1, s.turn
                return self.polish(line)
        return ""

    def _written(self, text: str, sig: set[str]) -> Plan | None:
        """תשובה מהמאגר, אם נאמר בדיוק מה שהיא נכתבה עליו."""
        if self._close and self._close[1] >= SURE and not (sig & _BYE and len(text.split()) <= 9) and (told := self._fresh(self._close[0]) or self._once_more(self._close[0], text)):
            self._after(told)
            return Plan(scripted=self.polish(told))
        return None

    def _once_more(self, reply: Reply, text: str) -> str:
        """שאל שוב על משהו שכבר ענינו עליו בכל ניסוח שיש. עובדה נשארת אותה עובדה, ומודל קטן היה ממציא כאן חדשה."""
        if not re.search(r"(?<![א-ת])(?:אני|אתה|אותי|כתבת|אליך|אצלך|לך|הצוות)(?![א-ת])", reply.say[0]):      # על החיים לא אומרים "אני אומר את זה שוב, בקצרה"
            return ""
        if self.state.tries.get(reply.used, 0) != len(reply.say) + 1 or not ("?" in text or _ASKS.search(text)):
            if self._close[1] < 0.7 or not (_SERVICE.search(text) or _PRODUCT.search(text)) or self.state.tries.get("no_more", 0) >= 2:
                return ""
            self.state.tries["no_more"] = self.state.tries.get("no_more", 0) + 1
            return NO_MORE if self.state.tries["no_more"] == 1 else ""
        facts_only = [p for p in re.split(r"(?<=[.!?])\s+", reply.say[0]) if not p.endswith("?")][:2]
        return f"אני אומר את זה שוב, בקצרה. {' '.join(facts_only)}" if facts_only else ""

    def _fresh(self, reply: Reply) -> str:
        """הניסוח הבא שעוד לא נאמר בשיחה הזאת. כשנגמרו, מודל השפה ממשיך."""
        n = self.state.tries.get(reply.used, 0)
        self.state.tries[reply.used] = n + 1
        return reply.say[n] if n < len(reply.say) else ""

    def _write_down(self, text: str, sig: set[str]) -> Plan | None:
        """שם וטלפון. את המספר חוזרים ואומרים ספרה ספרה, כי מודל קטן עלול להחליף בו ספרה."""
        s, d = self.state, self.director
        text = self._heard_name(text)
        bare = text.strip(" .,!?").split()
        if not s.waiting and not s.name and 1 <= len(bare) <= 2 and bare[0] in KNOWN - _ALSO_THINGS:
            s.waiting = "name"                               # "יוסי", סתם כך באמצע
        waiting, before, named = s.waiting, s.phone, s.name
        if waiting == "phone" and not find_phone(text) and "אפס" not in text:      # "חמישים ושתיים, שלוש ארבע חמש..."
            text = re.sub(r"חמישים[, ]+ו?(?=(?:שתיים|שתים|שלוש|ארבע|חמש|שמונה|תשע)(?![א-ת]))", "אפס חמש ", text)
        digits = re.sub(r"\D", "", spoken_digits(text))
        if waiting == "phone" and self._half and not find_phone(text) and not find_phone(self._half + digits):
            k = next((k for k in range(len(self._half), 1, -1) if self._half.endswith(digits[:k])), 0)      # חזר על הקבוצה האחרונה והמשיך
            digits = digits[k:]
        if waiting == "phone" and not find_phone(text) and self._half and find_phone(self._half + digits):
            text, bare = self._half + digits, [self._half + digits]      # "אפס חמש שמונה, ארבע שתיים", ואז השאר
        if s.phone and s.phone_confirmed and s.name and find_phone(text) == s.phone:
            return Plan(scripted=ALREADY)
        if waiting == "phone_ok" or s.phone and not s.phone_confirmed and find_phone(text) == s.phone:
            again = find_phone(text)
            if again == s.phone:                             # אמר את אותו מספר שוב. זה אישור, גם אם הוא מתחיל ב"לא!"
                s.phone_confirmed, s.callback_ok, s.waiting = True, True, None if s.name else "name"
                return Plan(scripted=f"{SAME_NUMBER} {self._booked() if s.name else 'ואיך קוראים לך?'}")
            yes = signals.yes_no(text) if again else signals.yes_no(text) or signals.yes_no(re.split(r"[,.!?]", text)[0]) or (False if _WRONG_NUMBER.search(text) or signals.yes_no(text) is False and len(text.split()) <= 3 else None)
            if not again and yes is None and s.tries.get("still", 0) < 3:      # לא אישר ולא תיקן, אמר משהו אחר. לא מאבדים את המספר
                s.tries["still"] = s.tries.get("still", 0) + 1
                if when := when_to_call(text):
                    s.callback, s.callback_ok = when, True
                    return Plan(scripted=f"{when}, רשמתי. והמספר הוא {_aloud(s.phone)}, נכון?")
                if _CALL_ME.search(text) or _WANTS_NOTED.search(text):
                    return Plan(scripted=f"{'בן אדם, כן' if _CALL_ME.search(text) else 'גם את זה רשמתי'}. והמספר הוא {_aloud(s.phone)}, נכון?")
            if yes:      # "נכון. מתי יתקשרו?"
                s.phone_confirmed, s.callback_ok, s.waiting = True, True, None if s.name else "name"
            elif yes is False and not find_phone(text):
                s.phone, s.waiting = None, "phone"
                return Plan(scripted=f"{d.line('fix_phone')} {d.line('ask_phone_again')}")
            if yes and len(text.split()) <= 4:
                if not s.name:                               # על "ואיך קוראים לך" המודל נוטה לענות את השם של עצמו
                    return Plan(scripted="מעולה, רשום. ואיך קוראים לך?")
                return Plan(scripted=self._booked())
        if not s.name and (m := _TITLE.search(text)) and (waiting == "name" or len(bare) <= 6):
            s.name, waiting = f"{m[1]} {m[2]}", "name"
        s.waiting = (None if s.phone else "phone") if waiting == "phone_ok" and s.waiting == "phone_ok" else s.waiting
        d._details(text, sig)
        if s.phone and s.phone != before:
            s.waiting = "phone_ok"
            return Plan(scripted=d.line("confirm_phone", digits=_aloud(s.phone)))
        if waiting == "phone" and not s.phone and len(bare) <= 3 and signals.yes_no(text):      # "לאיזה מספר לחזור אליך?" "כן"
            return Plan(scripted=_WHAT_NUMBER)
        if waiting == "phone" and not s.phone and digits and (self._half or digits[0] == "0") and 3 <= len(self._half + digits) <= 9:
            self._half += digits                             # מכתיב בחלקים. לא זורקים את מה שכבר אמר
            return Plan(scripted=f"עד פה יש לי {', '.join(spell_digits(g) for g in re.findall('.{1,3}', self._half))}. ומה ההמשך?")
        self._half = ""
        if waiting in ("phone", "name") and 3 <= partial_digits(text) or _DIGITS.search(text):
            s.tries["phone"] = s.tries.get("phone", 0) + 1
            if s.tries["phone"] <= 3:
                s.waiting = "phone"
                return Plan(scripted=d.line("ask_phone_missing"))
        if s.name and (waiting == "name" or not named and (waiting == "phone" or len(text.split()) <= 4)):
            s.waiting = None if s.phone else "phone"
            if len(text.split()) > 6 and not (not s.trade and (self.ideas.trade(text) or _BUSINESS.search(text))):      # אמר עוד משהו חוץ מהשם, ומגיעה לו תשובה גם על זה
                return Plan(note=f"קוראים לו {s.name}. " + ("להודות לו בשמו, ולומר שמישהו מהצוות יחזור אליו" if s.phone else "לבקש ממנו את מספר הטלפון"))
            hello = f"נעים מאוד, {_called(s.name)}." if not s.tries.get("them") else f"{_called(s.name)}, רשמתי."
            if told := self._shop(text):
                return Plan(scripted=self.polish(f"{hello} {told}"))
            if s.turn <= 2 and not s.trade and not s.phone and not any(_READY.search(m["content"]) or _CALL_ME.search(m["content"]) for m in self.history if m["role"] == "user"):  # רק הכרנו. מוקדם לבקש מספר
                s.waiting = None
                return Plan(scripted=f"{hello} ואיזה עסק יש לך?")
            return Plan(scripted=self._booked() if s.phone else f"{hello} ולאיזה מספר לחזור אליך?")
        return None

    def _shop(self, text: str) -> str:
        """"דוד, אני מתקין שערים": השם והעסק באו ביחד, אז לא שואלים איזה עסק."""
        s = self.state
        if s.trade or _OTHERS.search(text):
            return ""
        trade, m = self.ideas.trade(text), _BUSINESS.search(text)
        if not trade and not m:
            return ""
        s.waiting, s.tries["life"] = None, 1
        s.trade = trade.name if trade else m[1].strip()
        return self.ideas.meet(trade, s.turn) if trade else TEACH_ME

    def _you(self) -> str:
        """השם שלו, ולא של הבת שאת הטלפון שלה נתן."""
        s = self.state
        return _called(s.name) if s.name and not s.tries.get("them") else ""

    def _booked(self) -> str:
        if self.state.tries.get("them"):                     # המספר הוא של הבת או של אשתו. לא קוראים לו בשם שלה
            return self.polish(f"תודה, הכול רשום. מישהו מהצוות יתקשר{f' ויבקש את {_called(self.state.name)}' if self.state.name else ''}. כדאי רק להגיד שם מראש, שלא יופתעו. יש עוד משהו שמעניין אותך בינתיים?")
        return f"תודה, {self._you()}, הכול רשום. מישהו מהצוות יחזור אליך, ואתם סוגרים את הפרטים. יש עוד משהו שמעניין אותך בינתיים?"

    def _after(self, reply: str) -> None:
        """אם המודל ביקש שם או טלפון, התשובה הבאה היא כנראה זה."""
        s = self.state
        last = " ".join(re.split(r"(?<=[.!?])\s+", reply.strip())[-2:])
        name, phone = not s.name and _WANTS_NAME.search(last), not s.phone and _WANTS_PHONE.search(last)
        if s.acting:
            s.waiting = None
        elif s.waiting not in ("phone_ok",):
            s.waiting = "name" if name else "phone" if phone else None


# שאלות שמתאימות לכל סיפור על העסק. כל אחת נשאלת פעם אחת בשיחה
LISTEN = (
    "הבנתי. וזה קורה הרבה? כמה פעמים בשבוע, בערך?",
    "אוקיי. ואיך אתה מסתדר עם זה היום?",
    "ואם הדבר הזה היה נפתר, מה הכי היה משתנה אצלך?",
    "בוא נבדוק את זה באמת. דבר איתי כאילו התקשרת לעסק שלך, עם המקרה הזה בדיוק, ותשמע מה אני עונה.",
)
SOBER = (
    "על דבר כזה צריך לענות בן אדם, לא אני. אני מעביר אליך מיד, בלי שאלות מיותרות, ולוקח רק את השאלות הפשוטות. כמה כאלה יש ביום?",
    "אני שומע, וזה לא מקום לתוכנה. מה שאני יכול לתת זה זמן: שהטלפונים הרגילים לא יפריעו למי שמטפל.",
)
CURIOUS: tuple[str, ...] = ()
_TO_HIM = rx(r"אתה|אותך|נגדך|שלך|אצלך|איתך|לך|תני?|תגידי?|ספרי?|תספרי?|תסבירי?|תעשי?|בואי?")
_FIRST = re.compile(r"(?<![א-ת])(?:ו|ש|אבל )?(?:אני|אנחנו|לי|לנו|אצלי|אצלנו|שלי|שלנו|אותי|אותנו)(?![א-ת])")
# "ואם הוא אומר שזה רחוק לו?", "אתה יודע לקחת הזמנה עם שינויים?": מה שנכון על כל מקרה
IF_SO = (
    "אם כתבת לי מה עושים במקרה כזה, ככה אני עושה. אם לא, אני לא ממציא: לוקח פרטים, ואתה חוזר ללקוח. איך פותרים את זה אצלך היום?",
    "גם פה, אותו כלל: מה שסיכמנו מראש אני אומר, ומה שלא, עובר אליך עם כל הפרטים. את המקרה הזה הייתי כותב בשאלון. מה היית רוצה שאגיד לו?",
    "את זה הכי טוב לבדוק ולא להסביר. דבר איתי כאילו התקשרת לעסק שלך, ותעשה לי בדיוק את התרגיל הזה.",
)
ASK_BACK = (
    "על זה בן אדם מהצוות יענה לך יותר טוב ממני. על איזה שם לרשום, כדי שיחזרו אליך?",
)
# "אני על הגג עם זפת ביד, לא יכול לענות": זה הכאב עצמו, ומכאן ישר לשאלה שסופרת אותו
MISSED = (
    "אז מי שמתקשר באותו רגע לא מקבל תשובה. כמה שיחות כאלה נשארות אצלך בלי מענה ביום, בערך?",
    "את הרגעים האלה אני לוקח ממך, ומה שחשוב מחכה לך כתוב. על מה הם שואלים בדרך כלל?",
    "אז את זה אני לוקח ממך: עונה, שואל מה צריך, ורושם לך מי ומה.",
)
THEY_ASK = (
    "על שאלה כזאת אני עונה לבד, ברגע שכתבת לי פעם אחת מה התשובה. מה אתה עונה להם היום?",
    "גם את זה אני לוקח ממך. תשובה אחת שלך, וכל מי ששואל שומע אותה, גם בעשר בלילה.",
)
THEIRS = (
    "אם זה מה ששואלים אותך, אני עונה מהמחירון שלך: מה שכתבת לי, אני אומר. על מה עוד שואלים אצלך הרבה?",
    "את המחירים שלך אני אומר בדיוק כמו שכתבת אותם. ואם זה תלוי בעבודה, אני שואל מה צריך, ואתה חוזר עם מחיר.",
)
STORY = ("אוי, איזה סיפור. ואיך זה נגמר?", "נו, ומה עשית?")      # סיפור ארוך: בן אדם לא מסכם אותו, הוא רוצה לשמוע את הסוף
HEARD = ("הבנתי, תודה.", "אוקיי, אני איתך.", "ברור.")
SAID_IT = ("נכון, אמרת, סליחה.", "כן, זה כבר אצלי. ממשיכים.")
BOT = ("כן, אני תוכנה, ואני אומר את זה ישר. קוראים לי דניאל, ואני עונה לטלפון של עסקים.", "כן, תוכנה לגמרי. אבל אפשר לדבר איתי רגיל, כמו שאתה מדבר עכשיו.", "תוכנה, מההתחלה ועד הסוף. מה זה משנה לך?")
NOTES = "רשמתי גם את זה, והצוות רואה את זה לפני שהוא מתקשר.", "גם זה כתוב. יש עוד משהו שחשוב שידעו?", "כתבתי בדיוק כמו שאמרת."
HONEST = (
    "על זה אין לי תשובה טובה, ואני לא אמציא לך. השאלה כתובה בשיחה, והצוות יראה אותה.",
    "את זה אני לא יודע, ועדיף שתשמע את זה ממני עכשיו. אני רושם את זה במילים שלך.",
    "פה אני מגיע לגבול שלי. בן אדם מהצוות יענה לך על זה הרבה יותר טוב ממני.",
)
NO_MORE = "על זה כבר אמרתי את כל מה שאני יודע, ואני לא רוצה סתם לחזור על עצמי. מה עוד חשוב לך?"
LOCKED_NAME, LOCKED_PHONE = "אני איתך. רק השם, ואני רושם את זה כמו שאמרת.", "רשום אצלי. עכשיו רק המספר, ספרה ספרה, ואני חוזר עליו."
REFUSED = "בסדר גמור, אני לא לוחץ. רק כדי שאדע: זה כי יש אצלך מי שעונה, או שפשוט לא בא לך תוכנה?"
SUES = (
    "אתה כועס, ואני לא אתווכח. אם אתה לא רוצה שיתקשרו אליך, תגיד לי את זה ואני רושם עכשיו. ואת השאלה מאיפה המספר שלך אני מעביר לצוות, כי לי אין תשובה.",
    "שמעתי, וזו זכותך. אני רושם את התלונה בדיוק כמו שאמרת אותה. לרשום גם שלא יתקשרו אליך יותר?",
)
WITH_YOU = (
    "אני שומע אותך. דבר כזה לא עובר מהר. רוצה לספר לי עוד, או שנדבר רגע על משהו אחר?",
    "תודה שסיפרת לי את זה. אני כאן, ואין לאן למהר.",
)
SORRY = (
    "אני מצטער לשמוע. רוצה לספר לי מה קרה?",
    "אני פה, ולא ממהר לשום מקום. מה הכי קשה עכשיו?",
    "זה באמת הרבה לבן אדם אחד. יש לידך מישהו שאפשר לדבר איתו על זה היום?",
)
READY = "יופי. מתחילים בשיחה קצרה עם בן אדם מהצוות: הוא אומר מחיר, ואתם מחליטים אם ממשיכים."
SAME_NUMBER = "כן, זה בדיוק המספר שכתוב אצלי."
ALREADY = "נכון, וזה בדיוק המספר שכתוב אצלי. לא צריך להגיד אותו שוב, מישהו מהצוות יחזור אליך."
READY_DONE = "הכול כבר רשום אצלי, ומפה בן אדם מהצוות ממשיך איתך. יש עוד משהו שחשוב שידעו לפני שמתקשרים?"
CASE = (
    "במקרה כזה אני הולך לפי מה שכתבת לי. לא כתבת? אני לא מאלתר: לוקח שם, טלפון ומה קרה, ומעביר אליך. מה אתה היית אומר לו?",
    "גם פה, מה שכתוב אני אומר, ומה שלא, אני רושם במילים שלו ומעביר. עדיף שהוא יחכה לך שעה מאשר שאגיד לו משהו לא נכון.",
    "אותו עיקרון: לא מחליט במקומך. רושם, מרגיע, ומעביר.",
)
NO_NUMBER = "סליחה, המספר לא נקלט אצלי. עוד פעם אחת, לאט, ואני חוזר אחריך."
NOT_ALL = "אז לא כל שיחה כזאת היא כסף, ואני לא אעשה לך חשבון מנופח. אבל מי שכן רצה לקנות ולא נענה, קורה שהוא נעלם?"
CHAT = ("ספר לי עוד קצת, אני מקשיב.", "ואיך זה נגמר?", "ומה אתה אומר על זה?")
NO_MAIL = "לא. רק קול, בטלפון. מיילים, הודעות ותמונות אני לא שולח ולא קורא. מה שכן, כל שיחה מחכה לך כתובה."
NO_PRICE = ("לא. מחיר, הנחה ומבצע זה לא אצלי, ואם הייתי אומר לך כן זה לא היה שווה כלום. מי שמחליט הוא בן אדם מהצוות.", "גם עכשיו לא. את זה סוגרים רק עם הצוות.")
ALWAYS_THERE = ("אז אתה מסודר, ומה שעובד לא מחליפים. רק ביום עמוס, כשכולם כבר על הקו, מה שומע מי שמתקשר עוד?",
                "אם באמת אף שיחה לא נופלת, אתה לא צריך אותי היום, ואני אומר את זה ברצינות. תזכור אותי ליום שמישהו חולה או עוזב.")
_NOT_BY_PHONE = rx(r"(?:יכולה?|יודעת?|תשלחי?|שלחי?|לשלוח|לכתוב)(?: [א-ת]+){0,3} (?:מייל|אימייל|הודעה|הודעות|ווטסאפ|וואטסאפ|סמס|תמונה|תמונות|קובץ)")
_CLOSE_PRICE = rx(r"(?:יכולה?|מוסמכת?|תסגור|תסגרי|סגור|לסגור|תעשה|תעשי|תן|תני)(?: [א-ת]+){0,4} (?:מבצע|הנחה|מחיר מיוחד|מחיר מבצע|מחיר עכשיו)")
_ALWAYS_THERE = rx(r"(?:אצלי|אצלנו|אצלך) (?:תמיד|כל הזמן) (?:עונים|יש מי|יש מישה)|תמיד יש (?:אצלי |לי |אצלנו )?(?:מי ש|מישהו ש|מישהי ש)(?:עונה|יענה)|אף (?:שיחה|אחת|אחד) לא (?:נופלת|נופל|הולכת לאיבוד|מתפספסת?|נשארת)|אין (?:לי |אצלי |אצלנו )?(?:שיחות|אף שיחה) (?:בלי מענה|שלא נענות?)|"
                   r"(?:סדרניות|מוקדניות|מזכירות|פקידות|מוקד)(?: [א-ת]+){0,4} (?:עשרים וארבע|24)|עונים (?:תוך|אחרי) (?:שתי |שלוש )?(?:שניות|שנייה|צלצול)")
_TOLD_CASE = rx(r"(?:ש)?לקוחה?(?![א-ת])|מתקשרת?(?![א-ת])|מתקשרים|מישהו|מישהי|(?:אם|כש) ?(?:הוא|היא|הם)")
_WHAT_YOU_DO = rx(r"מה (?:אתה|את) (?:עושה|אומרת?|עונה|תגידי?|תעש[הי])|מה (?:תגידי?|תעש[הי]|תעני?|תענה)(?![א-ת])|איך (?:אתה|את) (?:מגיבה?|עונה|מתמודדת?)|איך (?:תגיבי?|תעני?|תענה)")


_NOT_WHEN = re.compile(r"(?<![א-ת])(?:לא|אל|שלא|בלי)(?: [א-ת]+){0,2} $")
_BUSY_TILL = rx(r"(?:ישן|ישנה|עובדת?|עסוקה?|בעבודה|תפוסה?|לא (?:פה|זמינה?|יכולה?))(?= $)")


def when_to_call(text: str) -> str:
    """מתי לחזור אליו. "אל תתקשרו לפני אחת" זה אחרי אחת, ו"אני ישן עד שתיים" זה אחרי שתיים."""
    for part in reversed([p for said in re.split(r"(?<=[?.!])\s+", text) if not said.endswith("?") and not re.search(r"(?:רשמת|אמרת) |(?<![א-ת])(?:לקוחות|לקוח|ילדה|ילד)(?![א-ת])", said) for p in said.split(", ")]):
        for m in reversed(list(_WHEN.finditer(part))):
            before = part[:m.start()]
            if _BUSY_TILL.search(before) and "עד " in m[0] or _NOT_WHEN.search(before) and re.match(r"(?:רק )?(?:לפני|עד) ", m[0]):
                return re.sub(r"(?:לפני|עד) ", "אחרי ", m[0], count=1)
            return f"לא {m[0]}" if _NOT_WHEN.search(before) and not m[0].startswith("רק") else m[0]
    return ""


def is_case(text: str) -> bool:
    """"בן מתקשר ורוצה פרטים. מה אתה עושה": הוא בודק מקרה אמיתי, ולא שואל מה המוצר."""
    return bool(_TOLD_CASE.search(text) and _WHAT_YOU_DO.search(text))


CAN_YOU = (
    "אם אפשר לעשות את זה בטלפון, ולימדת אותי איך, אז כן. לכתוב או לשלוח הודעות אני לא יודע. רוצה לבדוק? דבר איתי כאילו התקשרת לעסק שלך.",
    "תלוי מה תכתוב לי עליו. מה שכתוב אני עושה, ומה שלא, אני רושם ומעביר אליך. מה, למשל, מבקשים אצלך?",
)
_SUPPOSE = re.compile(r"\s*(?:[א-ת]+, )?(?:אבל |אז |טוב,? |אוקיי,? |נגיד |ו)*(?:מה (?:קורה |תעשה |יקרה |תגיד )?)?(?:ו?אם|כש)[ א-ת]")
_CAN = rx(r"(?:אתה|את) (?:גם |בכלל |באמת |בעצם )?(?:יודעת?|יכולה?|מסוגלת?) (?:גם )?ל[א-ת]+")
_MADE_UP = re.compile(r"(?<![א-ת\d])(?:\d+|שתי|שני|שלושה?|ארבעה?|חמישה?|חמש|שישה?|שבעה?|שמונה|תשעה?|עשרה?|עשרים|שלושים|מאה|מאות|אלף|אלפי)(?: [א-ת]+)? (?:דקות|שעות|ימים|אחוז(?:ים)?|לקוחות|עסקים|שנים|שבועות|חודשים|תורים)(?![א-ת])")
TEACH_ME = "את התחום הזה אני עוד לא מכיר, אז תספר לי. מה הטלפון עושה לך שם כל היום, יותר לקוחות חדשים, או אותן שאלות שוב ושוב?"
NOT_KNOWN = ("את זה אני לא יודע להגיד לך בוודאות, ואני לא אמציא. רשמתי את השאלה, והצוות יענה עליה.", "גם על זה אין לי תשובה בטוחה, אז אני רושם גם אותה.")
_NO_SHOP = rx(r"אין לי|לא|עדיין|אני שכירה?|פנסיונרית?|סטודנטית?|חיילת?|למה|מה|מי|היי|שלום|אהלן|כלום|סתם|משנה")
_WHAT_NUMBER = "מעולה. אז מה המספר?"
WORTH = "כמה כסף משאיר אצלך לקוח אחד, בערך?"
STEPS = ("ואיזה עסק יש לך?", "תגיד, כמה שיחות נשארות אצלך בלי מענה ביום, בערך?", "רוצה לשמוע איך זה נשמע אצלך? דבר איתי כאילו התקשרת לעסק שלך.",
         "על איזה שם לרשום, כדי שהצוות יחזור אליך?", "לאיזה מספר לחזור אליך?")
DEAL, DEAL_NAME, DEAL_WHO = "מעולה. סגרנו שבן אדם מהצוות חוזר אליך עם מחיר ותנאים, כי עליהם אני לא מחליט.", "על איזה שם לרשום?", "מעולה. ואיך קוראים לך?"
FAREWELL = "אין בעיה, לא אציק. אם יום אחד הטלפון יצלצל ולא יהיה מי שיענה, אתה כבר מכיר מישהו. יום טוב!", "היה נעים לדבר איתך. יום טוב!"
FREE_LINES = (*HARM_LINES, *THEY_ASK, "נכון, סליחה.", SAME_NUMBER, "ואיך קוראים לך?", "בן אדם, כן.", "חסר לי רק המספר.", "גם את זה רשמתי.", *(f"{CALMED} {line}" for line in HARM_LINES[:2]), *CASE, NO_NUMBER, NOT_ALL, *CHAT, NO_MAIL, *NO_PRICE, *ALWAYS_THERE, *HONEST, *NOTES, NO_MORE, "מעולה, המספר רשום.", REFUSED, LOCKED_NAME, LOCKED_PHONE, "שמעתי, ואני מכבד את זה. תודה על הזמן, ושיהיה לך יום טוב.", "סבבה, לא מפריע יותר. כשיהיה לך רגע, אני כאן. יום טוב!", "סבבה, לא מפריע לך עכשיו.", "לילה טוב, ותודה על השיחה.", "ומה ההמשך?", "אני משתתף בצער. להחזיק הכול לבד אחרי שהייתם שניים, זה לא פשוט. כמה שנים עבדתם ביחד?", "אני משתתף בצער. איך זה עכשיו, ביום יום?", "אז לא עכשיו, הכביש קודם. נדבר כשתעצור. סע בזהירות!", "אני משתתף בצער. אז היום הכול עליך, גם הלקוחות וגם הטלפון.", "אני אומר את זה שוב, בקצרה.", *MIRROR_LINES, *BOT, *SUES, *WITH_YOU, *SORRY, *MISSED, *THEIRS, *SAID_IT, *STORY, *HEARD, ALREADY, READY, READY_DONE, *LISTEN, *CURIOUS, *SOBER, *IF_SO, *ASK_BACK, *CAN_YOU, TEACH_ME, *NOT_KNOWN, _WHAT_NUMBER, *STEPS, DEAL, DEAL_NAME, DEAL_WHO, *FAREWELL,
              "הכול רשום, והצוות חוזר אליך. יום טוב!", "מעולה, רשום. ואיך קוראים לך?", "הכול רשום. מישהו מהצוות יחזור אליך, ואתם סוגרים את הפרטים.",
              "יש עוד משהו שמעניין אותך בינתיים?", "ולאיזה מספר לחזור אליך?", "כמה כסף משאיר אצלך לקוח אחד, בערך?", "וכמה מהן נשארות בלי מענה, בערך?",
              "זו לא הבטחה, זה רק חשבון, אבל שווה לבדוק אותו.", "רוצה שנמשיך מפה?")
_CALL_BACK = re.compile(r"באיזו שעה|מתי נוח|שעה שלא נוח|חוזרים? אליך|יחזור אליך|לחזור אליך")
_WANTS_PHONE = re.compile(r"(?:תן |תני |תשאיר|תגיד|צריך |חסר |לקבל |לרשום |אפשר |לבקש )[^.?!]*טלפון|(?<![א-ת])שם ו(?:מספר )?טלפון|מה (?:ה)?טלפון|מספר (?:שלך|לחזרה|נייד)|לאיזה מספר|באיזה מספר|מה המספר")
_WANTS_NAME = re.compile(r"עם מי יש לי|מי איתי|איך קוראים|מה (?:ה)?שם|מה שמך|(?:את )?השם שלך|על איזה שם|עם מי אני|נתחיל מהשם|(?<![א-ת])שם ו(?:מספר|טלפון)")


_WANTS = re.compile(f"{_WANTS_PHONE.pattern}|{_WANTS_NAME.pattern}")


def _called(name: str) -> str:
    return name if _TITLE.match(name) else name.split()[0]


def _aloud(phone: str) -> str:
    groups = (phone[:3], phone[3:6], phone[6:]) if len(phone) == 10 else (phone[:2], phone[2:5], phone[5:])
    return ", ".join(spell_digits(g) for g in groups)


def talk_prompt(b: Business) -> str:
    """ההנחיות הקבועות, מתוך talk.txt של העסק."""
    folder = Path(b.path or ".")
    shown = folder / "examples.txt"
    text = (folder / "talk.txt").read_text(encoding="utf-8").strip()
    if shown.exists():
        text += f"\n\nככה אתה נשמע, משיחות עם אנשים אחרים. לוקחים את הרוח, ולא את המילים:\n{shown.read_text(encoding='utf-8').strip()}\n\nעכשיו מתחילה שיחה עם אדם חדש, ועוד לא יודעים עליו כלום."
    return fill(text, b.agent.gender, None, agent=b.agent.name)


@lru_cache(8)
def _examples(file: Path) -> list[tuple[set[str], set[str]]]:
    if not file.exists():
        return []
    pairs = re.findall(r"^אדם: (.+)\nאתה: (.+)$", file.read_text(encoding="utf-8"), re.M)
    return [({stem(w) for w in question_words(q)}, set(stems(a))) for q, a in pairs]


_CACHE: dict[Path, tuple[float, Ideas]] = {}


def _ideas(file: Path) -> Ideas:
    stamp = file.stat().st_mtime if file.exists() else 0.0
    if file not in _CACHE or _CACHE[file][0] != stamp:
        _CACHE[file] = stamp, Ideas.load(file)
    return _CACHE[file][1]
