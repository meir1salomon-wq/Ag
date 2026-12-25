"""הרגע הראשון של השיחה: "היי, מדברת מיכל", "אני צריכה עזרה במשהו", "מישהו התקשר אליי מהמספר הזה".

ככה נפתחות רוב השיחות, ועוד אין בזה מה לפענח. עונים מיד, כמו מי שיושב ליד הטלפון, ומפנים מקום לעניין עצמו.
כל כלל כאן תופס רק משפט שלם שאין בו שום דבר נוסף. אם נאמר גם העניין, הוא קודם.
"""

from __future__ import annotations

import re

from ...hebrew.names import KNOWN
from ...hebrew.parse import asks_for, introduces
from ...hebrew.patterns import rx
from .. import manners, sense
from ..knowledge import stem
from ..plan import Plan

_WORD = re.compile(r"[א-ת]+(?:['\"״׳][א-ת]+)*")
_WHENEVER = r"(?: (?:עכשיו|היום|אתמול|שלשום|הבוקר|בבוקר|בערב|בצהריים|קודם|לפני (?:רגע|שעה|שעתיים|יום|יומיים|כמה (?:דקות|שעות|ימים)|(?:כ|ב)?(?:עשר|רבע|חצי)(?: (?:דקות|שעה))?)|פעם(?:יים)?|כמה פעמים|שוב))*"
_NUMBER = r"(?: (?:מ|ב)ה?(?:מספר|טלפון)(?: הזה| שלכם)?| מכם| ממכם| מאצלכם| מפה| משם)*"

# "יש לי עניין איתכם", "אני מתקשרת לגבי משהו": רק מילים שאומרות "יש לי משהו". כל מילה אחרת היא כבר העניין עצמו
_NOTHING_YET = set("""היי הי שלום הלו אהלן כן אז טוב אוקיי אה אהה סליחה רגע תגיד תגידי תראה תראי תשמע תשמעי תקשיב תקשיבי בבקשה פשוט רק קצת אולי ככה בעצם האמת
אני אנחנו לי לנו יש אצלי מתקשר מתקשרת מתקשרים התקשרתי התקשרנו פונה פניתי רוצה רוצים רציתי רצינו צריך צריכה צריכים הייתי שמח שמחה אשמח נשמח אפשר תוכל תוכלי תוכלו יכול יכולה יכולים אתה את אתם מישהו מישהי
עזרה לעזור עזור תעזור תעזרי תעזרו סיוע לברר בירור לבדוק להתייעץ התייעצות עצה ייעוץ בעיה תקלה עניין נושא משהו דבר דברים פנייה בקשה לפנות לטפל טיפול כדי בשביל ש
אליכם אתכם איתכם איתך לכם לך מכם אצלכם אליך אותי לגבי בקשר בנוגע בעניין על עם אחד אחת איזה איזו איזשהו איזושהי איזשהי קטן קטנה מסוים מסוימת חשוב חשובה דחוף דחופה ככה כזה כזאת במשהו למשהו בדבר""".split())
_HAS_MATTER = rx(r"עזרה|לעזור|תעזור[יו]?|סיוע|לברר|בירור|לבדוק|להתייעץ|התייעצות|עצה|ייעוץ|בעיה|תקלה|עניין|משהו|נושא|פנייה|בקשה")
_TROUBLE = rx(r"בעיה|תקלה|דחופה?")
_ADVICE = rx(r"להתייעץ|התייעצות|עצה|ייעוץ")
# "הלו, יש שם מישהו?"
_ANYONE = rx(r"^(?:(?:הלו|אלו|היי|שלום|רגע|סליחה)[\s,.!?]*)*(?:יש (?:פה |שם |כאן )?(?:מישהו|מישהי)(?: שם| פה| כאן| על הקו| בקו)?|(?:מישהו|מישהי) (?:שם|פה|כאן|על הקו|בקו)|(?:שומעת?|שומעים)(?: אותי)?(?: טוב| בסדר| עכשיו)?|(?:אלו[\s,.!?]*)+)[\s.!?]*$")
# "התקשרתם אליי", "יש לי שיחה שלא נענתה מהמספר הזה". "התקשרתם אליי לגבי ההתקנה" הוא כבר עניין
_CALLED_ME = rx(r"(?:(?:התקשר|צלצל|חייג|חיפש|טלפנ)(?:תם|תן|ת|ו)|(?:מישהו|מישהי|נציגה?) (?:מכם |ממכם |משם |שלכם )?(?:התקשרה?|צלצלה?|חיפשה?|חייגה?)|(?:היא|הוא) (?:התקשרה?|חיפשה?|צלצלה?))"
                rf"{_NUMBER} (?:אליי|אלי|אותי|לי|אלינו|אותנו){_NUMBER}{_WHENEVER}{_NUMBER}[\s.!?]*$|"
                rf"(?:שיחה|צלצול|טלפון)(?: אחת| אחד)? (?:שלא נענת?ה|שפספסתי|שלא עניתי(?: לה)?|נכנסת|לא נענת?ה){_NUMBER}{_WHENEVER}{_NUMBER}[\s.!?]*$|"
                rf"(?:קיבלתי|הייתה לי|היה לי|ראיתי) (?:איזה |איזו )?(?:שיחה|צלצול|טלפון){_NUMBER}{_WHENEVER}{_NUMBER}[\s.!?]*$|"
                rf"(?:חוזרת?|מחזירה?) (?:אליכם|אליך|לכם|לך|(?:ל)?שיחה|צלצול|למספר(?: הזה)?)(?: (?:כי |ש)?(?:התקשרתם|חיפשתם)(?: אותי| אליי)?)?{_WHENEVER}[\s.!?]*$|"
                rf"ראיתי ש?(?:התקשרתם|חיפשתם|צלצלתם)(?: אליי| אותי| אלי)?{_WHENEVER}[\s.!?]*$")
_MANY_TIMES = rx(r"לא (?:התקשר|חיפש|חזר)|אף אחד|(?:שלוש|ארבע|חמש|עשר|\d+|אלף|מלא) פעמים|כל (?:הזמן|יום|שעה)|למה|די|תפסיק[ויי]?|מטריד(?:ים|ה)?")
_MESSAGE = rx(rf"(?:קיבלתי|קיבלנו|הגיעה? (?:אליי|אלי|לי)|שלחתם (?:לי|אליי)|ראיתי) (?:(?:מכם|ממכם|איזה|איזו|איזשהי|איזושהי|עכשיו|אתמול|היום|פה) )*(?:הודעה|הודעת (?:טקסט|וואטסאפ|ווטסאפ|סמס)|מייל|אימייל|סמס|SMS|וואטסאפ|ווטסאפ|מכתב)"
              rf"{_NUMBER}(?: (?:לטלפון|לנייד|בנייד|במייל|בטלפון))?{_WHENEVER}{_NUMBER}[\s.!?]*$")
_WHERE_AM_I = rx(r"^(?:(?:היי|שלום|הלו|רגע|סליחה|אה|אז)[\s,.!?]+)*(?:ל?אן (?:אני )?(?:הגעתי|התקשרתי|חייגתי)|מי (?:אתם|אתן)|איפה אני|מה (?:זה |ה)המקום(?: הזה)?|(?:איזה|מה) (?:מקום|עסק) זה|(?:זה|הגעתי ל|חייגתי ל|התקשרתי ל)(?: ה?מספר)?[\s-]*\d[\d\s-]{5,})(?: בעצם| בכלל)?[\s?.!]*$|"
                 r"לא (?:יודעת?|בטוחה?)(?: אם| ש)? ?(?:אני )?(?:ש?הגעתי|ש?התקשרתי|מדברת?)(?: עם| ל| אל)? ?(?:ה?מקום|ה?מספר)? ?ה?נכון|(?:זה|הגעתי ל|אני ב)ה?(?:מקום|מספר) ה?נכון\s*\?")
# מה שמבקשים רק במקום מסוג אחר. נבדק מול מה שהעסק כתב, כי פיצרייה כן עושה פיצה
_ELSEWHERE = rx(r"(?:להזמין|לקבוע|לשריין|לשמור|לקבל|רוצה|רוצים|רציתי|צריכה?|צריכים|אפשר|יש לכם|אתם עושים)(?: [א-ת]+){0,2} "
                r"(?:תור ל)?(?P<what>שולחן(?= ל(?:הערב|היום|מחר|שניים|שלושה|ארבעה|חמישה|שישה|\d|זוג|שבת|יום))|פיצה|פיצות|סושי|המבורגר|שווארמה|פלאפל|מונית|תספורת|מניקור|פדיקור|טסט לרכב|פנצ'ר|"
                r"רופא שיניים|שיננית|וטרינר|קוסמטיקאית|אינסטלטור|חשמלאי|מנעולן|זר פרחים|חדר ללילה|כרטיסים לסרט)(?![א-ת])")
_OOPS = rx(r"(?:התקשרתי|חייגתי|לחצתי|צלצלתי|הגעתי|התקשר לי|התחייג|זה)(?: לי)?(?: אליכם| סתם| כנראה| כאן| לכאן| פשוט| לפה)* (?:בטעות|לא נכון)|(?:טעיתי|התבלבלתי) (?:ב)?(?:מספר|חיוג)|"
           r"^(?:(?:אה+|אוי|סליחה|רגע|אופס|לא|אז|הבנתי|טוב|אוקיי)[\s,.!]+)*(?:(?:זו|זאת|זה|הייתה|הייתה לי|יש לי|כנראה|אז) )*טעות(?: שלי| במספר| בחיוג)?[\s.!]*(?:סליחה)?[\s.!]*$|לא (?:אליכם|לכם|לפה) (?:התכוונתי|רציתי)|"
           r"(?:רציתי|התכוונתי|ניסיתי|חיפשתי) (?:להתקשר |להגיע )?(?:ל|אל )?(?:מישהו|מישהי|מקום|מספר|עסק) אחרת?")
_SOMEONE_ELSE = rx(r"^(?:(?:אה+|אוי|סליחה|רגע|אופס)[\s,.!]+)*חשבתי (?:ש)?(?:זה|התקשרתי ל|הגעתי ל|אני מדברת? עם)(?: ה?(?:מספר|טלפון) של)? ?[א-ת ]{0,20}(?:אחרת?)?[\s.!]*$")
_CLIENT = set("""היי שלום הלו אני אנחנו כבר מזה לקוח לקוחה לקוחות מנוי מנויה מנויים שלכם אצלכם פה כאן אתכם הרבה זמן שנה שנתיים שנים שלוש ארבע חמש שש שבע עשר כמה קיים קיימת קיימים ותיק ותיקה ותיקים חודש חודשים קבוע קבועה מכירים איתכם""".split())
_IS_CLIENT = rx(r"(?:לקוחה?|לקוחות|מנוי|מנויה|מנויים)")
_NEW_HERE = rx(r"^(?:(?:היי|שלום|הלו|אז)[\s,.!]+)*(?:אני |אנחנו )?(?:(?:לקוחה?|מנויה?) חדשה?|חדשה? (?:פה|אצלכם|כאן|אתכם)|(?:זאת |זו |זה )?(?:ה?פעם ה?ראשונה)(?: שלי| שאני (?:מתקשרת?|פונה|אצלכם|פה|כאן)(?: אליכם)?)?)[\s.!]*$")
_STILL_HERE = rx(r"(?:אתם|העסק|המקום|החנות|המספר)(?: הזה)? (?:עדיין |עוד |בכלל )+(?:עובדים?|פעילים?|פעילה|קיימים?|קיימת|קיים|פעיל)\s*\?*$|(?:עדיין|עוד) (?:קיימים|פעילים|עובדים)\s*\?+$")
_SOMEONE = rx(r"^(?:(?:היי|שלום|הלו|טוב|אז|תגידי?|סליחה|אהלן|בוקר טוב|ערב טוב)[\s,.!]+)*(?:אפשר (?:רגע |בבקשה )?(?:לדבר עם|לקבל)|יש (?:לי )?(?:עם )?מי (?:ל|ש)|(?:אני )?(?:רוצה|צריכה?|רציתי|מחפשת?) (?:רגע )?(?:לדבר עם|את)?|תעביר[יו]? אותי ל|זה|יש(?: שם| פה| כאן| אצלכם)?)? ?(?:מישהו|מישהי|לדבר|יכולה? לעזור|(?:ה?מחלקת |מישהו מ(?:מחלקת )?)?ה?(?:שירות(?: ה?לקוחות)?|מכירות|הזמנות|תמיכה(?: ה?טכנית)?|קבלה|מזכירות|מוקד|הנהלת חשבונות|חשבונות|גבייה)|שירות(?: ה?לקוחות)?)(?: פה| שם| כאן| אצלכם| בבקשה| לדבר איתו| שיכול לעזור(?: לי)?| לעזור לי)?[\s.?!]*$")
# "אני רוצה לדבר עם מי שיכול לתת לי את כל התשובות עכשיו"
_WHO_KNOWS = rx(r"(?:לדבר|אדבר|מדברת?) עם (?:מישהו |מישהי )?(?:מי )?ש(?: ?[א-ת]+){1,6}? (?:ה?תשובות|ה?תשובה|לענות|לעזור|מבינה?|יודעת?)(?![א-ת])")
# "סוף סוף מישהו עונה", "אני מתקשר בפעם השלישית היום"
_WAITED = rx(r"^(?:(?:וואי|וואו|אוף|אוי|היי|שלום|הלו|נו)[\s,.!]+)*(?:סוף סוף(?: (?:מישהו|מישהי|עונים|עונה|ענו|תפסתי|הצלחתי))?|(?:כמה זמן|שעה|חצי שעה|רבע שעה|עשרים דקות|עשר דקות|נצח|המון זמן|מלא זמן|שעתיים) (?:אני |כבר |ש?(?:אני )?)*(?:מחכה|מחכים|חיכיתי|ממתינה?|על הקו|מנסה|בהמתנה|לוקח (?:לכם |לך |עד ש|(?:עד )?ל(?:קבל |הגיע ל)?(?:ענות|תשובה|מענה|נציג)))|"
             r"(?:חיכיתי|מחכה|המתנתי|ממתינה?|חיכינו)(?: [א-ת]+){0,4} (?:על הקו|בקו|למענה|שיענו|שתענו|לתשובה)|(?:אי אפשר|קשה|בלתי אפשרי) (?:לתפוס|להשיג|להגיע) (?:אתכם|אליכם|אותכם))[א-ת ,]{0,40}[\s.!?]*$")
_AGAIN_ME = rx(r"^(?:(?:היי|שלום|הלו|אוף|נו|טוב)[\s,.!]+)*(?:אני |זאת |זה )?(?:כבר )?(?:(?:מתקשרת?|מתקשרים|התקשרתי|התקשרנו)(?: אליכם| לכם| כבר| שוב)* )?(?:(?:ב|כבר ה?|זאת? ה?)?פעם (?:ה?(?:שנייה|שלישית|רביעית|חמישית|עשירית|מאה|אלף))|(?:שלוש|ארבע|חמש|שש|עשר|מאה|אלף|\d+) פעמים)(?: ש?(?:אני )?(?:מתקשרת?|מתקשרים|פונה|מנסה)(?: אליכם| לכם)?)?(?: היום| השבוע| ברצף| מהבוקר)*[\s.!]*$")
# מי שמחפש עבודה, ומי שרוצה למכור לעסק: את שניהם לא מוכרים ולא חוקרים. רושמים הודעה לצוות
_JOB = rx(r"(?:מחפשת?|רוצה|רציתי|מעוניינת?|אשמח) (?:[א-ת]+ ){0,2}?(?:עבודה(?! (?:טובה|נקייה|מקצועית))|לעבוד (?:אצלכם|אצלך|אתכם|איתכם|פה|שם)|משרה|ג'וב)(?![א-ת])|(?:אתם|יש אצלכם|יש לכם) (?:[א-ת]+ ){0,2}?(?:מגייסים|מחפשים (?:[א-ת]+ )?(?:עובד(?:ים|ות|ת)?|מלצר(?:ים|יות|ית)?|אנשים)|דרושים|משרות?|עבודה)(?![א-ת])|"
          r"ש?דרוש(?:ים|ות|ה)? (?:לכם |אצלכם )?(?:עובד(?:ים|ות|ת)?|מלצר(?:ים|יות|ית)?)(?![א-ת])|ש?אתם מגייסים|קורות (?:ה?חיים)|(?:לגבי|בקשר ל|על|בעניין) ה?(?:משרה|עבודה|גיוס|מודעת דרושים)(?![א-ת])|ריא?יון עבודה|להתקבל לעבודה|מודעת (?:ה)?דרושים")
_SELLS = rx(r"(?:אני |אנחנו )(?:[א-ת]+ ){0,2}?(?:מציעה?|מציעים|משווקת?|משווקים|מוכרת?|מוכרים|עושים|מספקים) (?:לכם|לך|לעסקים|לעסק|למסעדות|לבתי עסק)(?![א-ת])|(?:להציע|לשווק|לקדם|לפרסם|למכור) (?:לכם|לך|אתכם|לעסק|את העסק)(?![א-ת])|"
            r"שיתוף פעולה|שת[\"״]?פ(?![א-ת])|קידום (?:אתרים|ממומן|ה?עסק)|(?:בניית|בונה|בונים|לבנות) (?:לכם )?אתר(?:ים)?(?![א-ת])|(?:גיוס|איסוף|לאסוף|מגייסים) תרומות|(?:לתרום|תרומה) ל(?:עמותה|עמותת|ילדים|נזקקים)|(?:מדברת?|מתקשרת?|אני) מ(?:עמותת|ארגון|סוכנות|עיתון|מקומון)(?![א-ת])")
_FROM_COMPANY = rx(r"^מ(?:חברת|משרד|ה?משרד|סוכנות|עמותת|ארגון|בנק|ביטוח|עיריית|רשות|ה?עירייה|ה?בנק|ה?ספק|קבוצת|מרכז)(?![א-ת])")
_ABOUT_AD = rx(r"^(?:(?:היי|שלום|הלו|אהלן)[\s,.!]+)*(?:אני |זה |זאת )?(?:מתקשרת? |התקשרתי )?(?:בקשר ל|לגבי |בעניין |על )(?:ה)?(?:מודעה|פרסום|פרסומת|פוסט|מבצע שפרסמתם)(?: שלכם| ש(?:ראיתי|פרסמתם))?(?: ב[א-ת]+)?[\s.!]*$")
_LEFT_DETAILS = rx(r"^(?:(?:היי|שלום|הלו|אהלן)[\s,.!]+)*(?:אני )?(?:השארתי|מילאתי|שלחתי)(?: לכם| אצלכם)? (?:פרטים|טופס|פנייה|הודעה)(?: (?:ב|דרך )ה?(?:אתר|פייסבוק|אינסטגרם|אינטרנט|וואטסאפ))?(?: שלכם)?(?: היום| אתמול| לפני [א-ת]+(?: ימים)?)?[\s.!]*$")
_TECHNICIAN = rx(r"^(?:(?:היי|שלום|הלו|אהלן)[\s,.!]+)*(?:אני |אנחנו )?(?:צריכה?|צריכים|רוצה|רוצים|מבקשת?|אפשר|תשלחו|לשלוח|להזמין) (?:לי |לנו |לשלוח |להזמין |לתאם |ש?(?:יבוא|יגיע) )*(?:דחוף )?(?:ביקור )?(?:של )?טכנאי(?: אליי| הביתה| בבקשה| דחוף| היום| מחר)*[\s.!?]*$")
_WAITING_FOR = rx(r"(?:חיכיתי|מחכה|חיכינו|מחכים|ביקשתי|ביקשנו|השארתי|השארנו|שלחתי|אמור|אמורים|אמורה|הבטיחו|הבטחתם|אמרתם|אמרו|עדיין לא|עוד לא|לא קיבלתי)(?![א-ת])")
_THE_PRICE = rx(r"(?:מחיר(?:ים|י)?|הצעת מחיר|עלות|כמה זה)(?![א-ת])")
# "תמסרי לדנה שהתקשרתי"
_TELL = re.compile(r"(?:תגיד[יו]?|תגד[יו]?|תמסור|תמסר[יו]|תעביר[יו]?|למסור|להגיד|אפשר להשאיר(?: הודעה)?) (?:בבקשה |הודעה |רק )*ל(?P<who>[א-ת']{2,}) (?:ש|הודעה)")
_PERSONAL = rx(r"(?:זה |עניין |משהו |שיחה )?(?:אישית?|פרטית?)(?: ש?לי)?|(?:היא|הוא) (?:מכירה?|יודעת?|מחכה)|(?:אני )?(?:אמא|אבא|בעלה?|אשתו|אחות[הו]?|אחיו?|חברה?) ש?ל(?:ה|ו|שלה|שלו)?")
_TEAM = rx(r"עדיף|מישהו|מישהי|נציגה?|אדם|צוות|אנושית?|תעביר[יו]?")


class Hello:
    def _hello(self, text: str, sig: set[str]) -> Plan | None:
        s = self.s
        words = _WORD.findall(text)
        if not words or s.waiting:
            return None
        if s.turn <= 2 and self.direction != "outbound" and not s.tries.get("met") and (met := introduces(text)):
            return self._nice_to_meet(*met)
        if s.tries.get("missed") == s.turn - 1 and len(words) <= 6 and (sig & {"no", "unsure", "repeat"} or "לא" in words and "יודע" in text):
            return self._who_called()
        if s.tries.get("missed") == s.turn - 1 or s.tries.get("waited") == s.turn - 1:
            if plan := self._was_waiting(text, sig):
                return plan
        if plan := self._asks_person(text, sig, words):
            return plan
        if s.tries.get("talk_to_me") == s.turn - 1 and len(words) <= 7 and (sig & {"want_human", "a_person"} or _TEAM.search(text) and "?" not in text):
            return self._handoff()
        if s.tries.get("right_place") == s.turn - 1 and len(words) <= 4 and "question" not in sig and sig & {"yes", "no"}:
            return self._not_for_us() if "no" in sig else Plan(scripted=f"{self.line('yes_here')} {self.line('how_help')}")
        if self.direction == "inbound" and s.turn <= 4 and _OOPS.search(text) and len(words) <= 12 and not sig & {"billing", "problem", "cancel"}:
            return self._not_for_us()
        if self.direction == "outbound" or s.turn > 3 or s.mode not in ("", "service") or s.problem or s.pitched or s.priced or s.basket or s.booked or len(words) > 16:
            return None
        return self._first_words(text, sig, words)

    def _first_words(self, text: str, sig: set[str], words: list[str]) -> Plan | None:
        s = self.s
        if plan := self._not_a_customer(text, sig):
            return plan
        if _WAITED.search(text):
            return Plan(scripted=self.line("long_wait"))
        if _AGAIN_ME.search(text):
            return Plan(scripted=self.line("called_again"))
        if _ABOUT_AD.search(text):
            return Plan(scripted=self.line("about_ad"))
        if _LEFT_DETAILS.search(text) and "no_call" not in sig:
            return Plan(scripted=self.line("left_details"))
        if _TECHNICIAN.search(text):
            if self.b.problems and "support" in self.b.modes:
                s.mode, s.stage, s.client = "support", "diagnose", True
                return Plan(scripted=self.line("technician"))
            if not self.know.answer(text):                   # טכנאי, במסעדה: כנראה התבלבל במספר
                s.tries["right_place"] = s.turn
                return Plan(scripted=f"{self.line('here_is', what=self._what_we_are())} {self.line('looking_for_us')}")
        if _ANYONE.search(text):
            return Plan(scripted=self.line("hear_first") if s.turn == 1 else f"{self.line('hear_you')} {self._resume()}", again=True)
        if _MANY_TIMES.search(text):
            return None
        if _CALLED_ME.search(text):
            return self._you_called_me()
        if _MESSAGE.search(text):
            s.tries["message"] = s.turn
            return Plan(scripted=self.line("what_message"))
        if s.turn <= 2 and (m := _ELSEWHERE.search(text)) and not all(self._it_says([w]) or stem(w) in self.field for w in re.findall(r"[א-ת]{3,}", m["what"])):
            s.tries["right_place"] = s.turn                  # "אפשר להזמין שולחן להערב?", אצל ספק אינטרנט
            return Plan(scripted=f"{self.line('here_is', what=self._what_we_are())} {self.line('looking_for_us')}")
        if _WHERE_AM_I.search(text):
            s.tries["right_place"] = s.turn
            return Plan(scripted=f"{self.line('here_is', what=self._what_we_are())} {self.line('looking_for_us')}")
        if _SOMEONE_ELSE.search(text) and "question" not in sig:
            return Plan(scripted=f"{self.line('someone_else')} {self.line('how_help')}")
        if _STILL_HERE.search(text):
            return Plan(scripted=f"{self.line('still_open')} {self.line('how_help')}")
        if _NEW_HERE.search(text):
            return Plan(scripted=f"{self.line('welcome_new')} {self.line('how_help')}")
        if set(words) <= _CLIENT and _IS_CLIENT.search(text) and "?" not in text:
            s.client, s.mode = True, s.mode or "service"
            return Plan(scripted=self.line("hello_client"))
        if (_SOMEONE.search(text) or _WHO_KNOWS.search(text)) and not s.tries.get("talk_to_me"):
            s.tries["talk_to_me"] = s.turn
            return Plan(scripted=self.line("talk_to_me"))
        if set(words) <= _NOTHING_YET and _HAS_MATTER.search(text) and not manners.may_i_ask(text):
            kind = "trouble" if _TROUBLE.search(text) else "advice" if _ADVICE.search(text) else "any"
            return Plan(scripted=self.line(f"help_{kind}"))
        return None

    def _asks_person(self, text: str, sig: set[str], words: list[str]) -> Plan | None:
        """"אפשר לדבר עם דנה?", "זה דני?", "תמסרי לרמי שהתקשרתי"."""
        s = self.s
        if s.tries.get("is_it") == s.turn - 1 and "question" not in sig and (sig & {"yes", "want_human"} or _PERSONAL.search(text)):
            return self._handoff()
        if (m := _TELL.search(text)) and m["who"] in KNOWN and m["who"] != self.b.agent.name and not s.did("ticket"):
            s.wanted, s.mode = m["who"], s.mode or "service"
            self.act("ticket", topic=f"הודעה ל{s.wanted}")
            self.store.open_ticket(self.b.id, "callback", f"הודעה ל{s.wanted}", text[:300], self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "ticket"
            return self._ask("phone" if s.name else "name", self.line("pass_on"))
        found = asks_for(text) if len(words) <= 14 else None
        if not found or sig & {"buy", "when", "visit_move", "visit_cancel"} and "want_human" not in sig:       # "אפשר לקבוע אצל דנה?"
            return None
        who, is_it = found
        if who.split()[0] == self.b.agent.name:
            return Plan(scripted=self.line("its_me"))
        s.wanted = who
        if not is_it:
            return self._handoff()
        s.tries["is_it"] = s.turn
        return Plan(scripted=self.line("is_it_person", name=who))

    def _was_waiting(self, text: str, sig: set[str]) -> Plan | None:
        """"כן, חיכיתי לתשובה על המחיר". אם התשובה אצלנו היא באה מיד, ואם לא, מזכירים לצוות."""
        s = self.s
        if "yes" in sig and len(_WORD.findall(text)) <= 3 and s.tries.get("waited") != s.turn - 1:
            s.tries["waited"] = s.turn
            return Plan(scripted=self.line("waited_what"))
        if s.tries.get("waited") != s.turn - 1 and not _WAITING_FOR.search(text):
            return None
        s.mode = s.mode or "service"
        price = self._price(text) if "price_question" in sig or _THE_PRICE.search(text) else ""
        if known := price or self._known_answer(text, sig | {"question"}):
            return Plan(scripted=f"{self.line('waited')} {known}", open=True)
        if sig & {"cancel", "problem", "billing", "visit_move", "visit_cancel", "visit_when", "buy", "what_offer"} or s.did("ticket"):
            return None                                      # יש לזה טיפול משלו
        self.act("ticket", topic="מחכה לתשובה")
        self.store.open_ticket(self.b.id, "callback", "לקוח מחכה לתשובה מאיתנו", text[:300], self.call_id, self.now(), s.name, s.phone)
        s.outcome, s.client = s.outcome or "ticket", True
        return self._ask("phone" if s.name else "name", self.line("waited_take"))

    def _not_a_customer(self, text: str, sig: set[str]) -> Plan | None:
        """מחפש עבודה, או מציע לעסק שירות. אם העסק כתב על זה משהו, זו התשובה. אם לא, הצוות מקבל הודעה."""
        s = self.s
        key = "job" if _JOB.search(text) else "vendor" if _SELLS.search(text) and not sig & {"problem", "billing", "price_question"} else ""
        if not key and s.tries.get("company") == s.turn - 1 and not sig & {"buy", "price_question", "problem", "cancel", "billing", "what_offer", "question"}:
            key = "vendor"
        if not key or s.did("ticket"):
            return None
        if key == "job" and (known := self.know.answer(text)):
            return Plan(scripted=self.fill(known), open=True)
        title = {"job": "מחפש עבודה", "vendor": "הודעה לצוות"}[key]
        s.mode, s.client = "service", True
        self.act("ticket", topic=title)
        self.store.open_ticket(self.b.id, "callback", title, text[:300], self.call_id, self.now(), s.name, s.phone)
        s.outcome = s.outcome or "ticket"
        return self._ask("phone" if s.name else "name", self.line(f"{key}_take"))

    def _nice_to_meet(self, name: str, rest: str) -> Plan:
        """"היי, מדברת מיכל": אומרים שלום בשם. אם היא כבר אמרה גם למה התקשרה, השלום הוא מילה אחת והתשובה באה מיד."""
        s = self.s
        s.tries["met"] = 1
        s.name = s.name or name
        first = name.split()[0]
        if _FROM_COMPANY.search(rest):                       # "מדבר אבי מחברת הביטוח"
            s.tries["company"] = s.turn
        if manners.how_are_you(rest) is None and not manners.matter(rest) or re.fullmatch(r"[\s,.]*מ[א-ת]+(?: [א-ת]+){0,3}[\s.!]*", rest):
            return Plan(scripted=f"{self.line('met', name=first)} {self.line('how_help')}")
        about = self._detect(rest)
        self.heard = self._read(rest, about)
        plan = self._decide_move(rest, sense.apply(self.heard.sure, about))
        hello = self.line("met_short", name=first)
        if first not in plan.scripted:
            plan.lead = f"{hello} {plan.lead}".strip()
        if plan.note:
            plan.note += f"\nכבר אמרת ללקוח: \"{hello}\" לא לומר שלום שוב."
        return plan

    def _you_called_me(self) -> Plan:
        """אם זו הייתה שיחה שלנו, אומרים על מה היא הייתה. אם לא, מישהו מהצוות חיפש אותו, ולא מנחשים למה."""
        s = self.s
        if s.phone and (why := self.store.why_we_called(self.b.id, s.phone, self.now())):
            return Plan(scripted=f"{self.line('we_called')} {why} {self.line('good_now')}")
        s.tries["missed"] = s.turn
        return Plan(scripted=f"{self.line('here_is', what=self._what_we_are())} {self.line('who_called')}")

    def _who_called(self) -> Plan:
        s = self.s
        if not s.did("ticket"):
            self.act("ticket", topic="מישהו התקשר ללקוח")
            self.store.open_ticket(self.b.id, "callback", "לחזור ללקוח", "קיבל שיחה מהעסק ולא יודע על מה. לבדוק מי חיפש אותו.", self.call_id, self.now(), s.name, s.phone)
            s.outcome = s.outcome or "callback"
        said = self.line("who_called_ask")
        return Plan(scripted=f"{said} {self.line('callback_known')}") if s.phone else self._ask("phone", said)

    def _not_for_us(self) -> Plan:
        self.s.outcome = "wrong_number"
        return Plan(scripted=self.line("your_mistake"), end=True)

    def _in_short(self) -> str:
        """עסק שעוד לא כתב איך הוא מציג את עצמו: מה הוא, איפה, ומה יש אצלו."""
        names = [p.name for p in self.b.products if not p.addon][:3]
        what = self._what_we_are().removeprefix(self.b.name).strip(" ,") or self.b.category      # "מוסך אבי": המילה כבר בשם
        have = f"{', '.join(names[:-1])} ו{names[-1]}" if len(names) > 1 else "".join(names)
        return " ".join(x for x in (self.line("we_are", what=what) if what else "", self.line("we_have", names=have) if have else "") if x)

    def _what_we_are(self) -> str:
        """"סטודיו ליבה, סטודיו פילאטיס מכשירים בגבעתיים"."""
        name, what = self.b.name, self.b.category.strip(" .")
        area = f" ב{self.b.area.strip(' .').split(',')[0]}" if self.b.area and self.b.area.split(",")[0].strip() not in what else ""
        if area:                                             # "בקבוצות קטנות בגבעתיים" כבר ארוך מדי לטלפון
            what = re.sub(r"^(\S+ \S+.*?) ב[א-ת]{4,}(?: [א-ת]+)?$", r"\1", what)
        return f"{name}, {what}{area}" if what and what not in name else name + area
