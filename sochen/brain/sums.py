"""החשבון שמוכר: כמה שיחות הולכות לאיבוד, וכמה כסף זה בחודש.

המספרים הם רק של בעל העסק, והחשבון נעשה כאן ולא במודל השפה, שטועה בכפל. את ההנחה היחידה, שאחת מעשר שיחות נסגרת, אומרים בקול.
"""

from __future__ import annotations

import re

from ..hebrew.parse import find_phone, number_words
from ..hebrew.patterns import rx
from .state import State

_LOST_ASKED = re.compile(r"כמה[^?]*(?:בלי מענה|לא (?:נענ|הספק|מספיק)|מפספס)[^?]*\?")
_CALLS_ASKED = re.compile(r"כמה שיחות יש[^?]*\?")
_WHO_ANSWERS = re.compile(r"מי עונה אצלך|ומה קורה היום")
_UNANSWERED = re.compile(r"עם מי שלא נענה")
_PER = rx(r"אתמול|היום|ביום|בשבוע|בחודש|שיחות")
_DAILY = rx(r"ביום|בשבוע")
_MONEY = rx(r"שקל(?:ים)?|שח|אלף|כסף|₪")
_WORTH_ASKED = re.compile(r"כמה (?:כסף )?(?:שווה|משאיר|משלם|מכניס)[^?]*\?")
_WORTH_SAID = rx(r"(?:לקוח|לקוחה|עבודה|עסקה|הזמנה|תור|פגישה)(?: אחד| אחת| ממוצע| ממוצעת)? (?:שווה|משאירה?|משלמת?|מכניסה?|עולה)(?: לי| אצלי)?|(?:הוא |היא |זה )?שווה(?: לי)?|(?:בממוצע|ממוצעת?)|(?:שיעור|תספורת|טיפול|ביקור|תיקון|מנוי|שעה|מנה) (?:עולה|אצלי)|אני (?:גובה|לוקחת?)|כל (?:לקוחה?|תספורת|טיפול|תור|הזמנה|עבודה|פגישה|שיעור|ביקור|מנוי|עסקה|קריאה|תיקון|עוגה|שולחן)")
_PRICE_SAID = re.compile(r"(?<![א-ת])(?:זה|עולה|עולים|עולות|אצלי|אצלנו|ממוצעת?|בערך|בסביבות|סביב)(?: (?:זה|בערך|אצלי|אצלנו|בסביבות|סביב|בממוצע|איזה|משהו כמו))* (?:[\d,]+|(?:ו?(?:מאה|מאתיים|מאות|אלף|אלפיים|אלפים|אחת|שתיים|שניים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|שלושה|ארבעה|חמישה|שישה|שבעה|שמונה|תשעה|עשרה|עשרים|שלושים|ארבעים|חמישים|שישים|שבעים|שמונים|תשעים|שלושת|ארבעת|חמשת|ששת|שבעת|שמונת|תשעת|עשרת)(?: |$))+)(?: ?(?:שקל|שקלים|ש\"ח|₪))?[.! ]*$")
_LOST = rx(r"(?:הולכ(?:ים|ות)|נזרק(?:ים|ות)) (?:לי )?(?:לפח|לאיבוד)|אבוד(?:ים|ות)|הולכ(?:ים|ות) ל(?:מישהו|מישהי|מתחר|אחר)[א-ת]*(?: אחרת?)?|שוכח(?:ת|ים)? (?:לחזור|להחזיר|לענות)|לא חוזר(?:ת|ים)?|מפספס(?:ת|ים)?|מפסיד(?:ה|ים)?|לא (?:עונה|עונים|נענות|נענה|נענו|מספיקה?(?: לענות)?|מצליחה? לענות)|הולכות לאיבוד|בלי מענה")
_CALLS = rx(r"שיחות|טלפונים|צלצולים|פעמים|כאלה|מתקשרים|לקוחות|תלמידים|אנשים")
_GONE = rx(r"עזב(?:ה|ו)? (?:אותי|אותנו)|(?:איבד|הפסד|פספס)(?:תי|נו)|להפסיד|לאבד|לפספס|(?:מפספס|מפסיד)(?:ת|ים|ה)?|(?:ברח|ברחה|ברחו|הלך|הלכה|הלכו|נפל|נפלה|נפלו|נופלת?|נופלים|נופלות|הולכים|הולכות|בורחים|בורחות) (?:לי|לנו)")
_CANCEL = rx(r"ביטול(?:ים)?|מבטל(?:ת|ים|ות)?|לא (?:מגיעים|מגיעות|הגיעו|מופיעים)|הברזות|מבריז(?:ים|ות)?")
_LESS = rx(r"(?:תוריד|תורידי|נוריד|תחלק|נחלק)(?: את זה| אותו)? (?:ל|ב)חצי|אתה (?:קצת )?(?:מגזים|מנפח)|מוגזם|זה (?:קצת )?(?:הרבה|יותר) מדי")
_TELL_ME = re.compile(r"(?:אז |נו )?(?:תן|תני|תגיד|תגידי|ספר|ספרי) ")
_WHAT_IF = re.compile(r"\s*(?:אבל |אז |אוקיי,? )*ו?(?:מה )?(?:אם|קורה|יקרה|תעשה|איך|למה|האם)(?![א-ת])")
_GONE_WORTH = re.compile(r"כמה כסף זה היה[^?]*\?")
_HOW_OFTEN = re.compile(r"כל כמה זמן זה קורה[^?]*\?")
OFTEN = rx(r"כל יום|פעמיים|פעם ב|פעמים|ביום|בשבוע|בחודש|כל שבוע|כל חודש")
ASKS_TOTAL = rx(r"(?:אז )?כמה (?:זה|כסף זה|כסף) (?:יוצא|בחודש|בשנה|ביחד|בסך הכול|בסך הכל|לחודש|לשנה)|(?:אז )?כמה יוצא")
_ODD = rx(r"השבוע|גשם|בעונה(?! יותר)|לפני (?:ה)?חג(?:ים)?|בחגים|מבצע")
_BACK = rx(r"(?:חזרתי|עניתי|הספקתי|עונה|חוזר(?:ת)?|מספיקה?)(?: לענות| לחזור)?(?: אולי| רק| בערך| לאיזה| על| ל)*")
_CHEAPER = rx(r"(?:פחות|יותר|זול) ממני|יותר בזול|פחות משלי")
_COINS = re.compile(r"^(.*?)(?:שקל(?:ים)?|ש\"?ח|₪)(?![א-ת])(.*)$")
_NOT_COUNT = rx(r"תני?|תגידי?|סיבות|דוגמאות|אחוז(?:ים)?|שעות|שעה|דקות|שנים|שנה|עובדים|אנשים|סניפים|בן|בת|לקוחות חדשים|תביא|תבטיח|מבטיחה?|התחייבות|אתה|עד עשר")
# (מה נאמר, כמה כאלה יש בחודש עבודה, איך חוזרים על זה)
_EVERY = (rx(r"ב(?:ימי |יום |כל )?שישי|כל שישי|בשבת|בסופי? (?:ה)?שבוע|בסופש(?:בוע)?|במוצאי שבת"), 4, "בסוף שבוע"), (rx(r"בשבוע|לשבוע|שבועי(?:ת)?|כל שבוע"), 4, "בשבוע"), (rx(r"בחודש|לחודש|חודשי(?:ת)?|כל חודש"), 1, "בחודש")


_HOUR = r"(?:אחת עשרה|שתים עשרה|אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|\d{1,2}(?::\d\d)?)"
_CLOCK = re.compile(rf"(?<![א-ת])(?:(?:אחרי|לפני|עד|מ)[ -]?(?:השעה )?{_HOUR}(?![א-ת])(?! שיחות| לקוחות)|ב?{_HOUR} (?:בערב|בבוקר|בלילה|בצהריים|בצוהריים|אחר הצהריים))(?![א-ת])")      # "מי שמתקשר בשמונה בערב": שעה, ולא שמונה שיחות
_NO_SUM = rx(r"(?:אני |שאני )מאלפת?|מאלפת? (?=כלבים)|(?:אמרתי|שאלתי|ביקשתי|שאלת|סיפרתי)(?: [א-ת]+){0,2} (?:פעמיים|[א-ת]+ פעמים)")
_DIGIT = r"(?:[\d,]+|ו?(?:מאה|מאתיים|מאות|אלף|אלפיים|אלפים|אחת|שתיים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר|עשרים|שלושים|ארבעים|חמישים|שישים|שבעים|שמונים|תשעים))(?![א-ת])"
_NOT_THAT = re.compile(rf"(?<![א-ת])ו?לא {_DIGIT}(?: {_DIGIT})*")                 # "חמש ולא מאה": המאה היא לא המספר שלו
_REDO = rx(r"לא ביום|לא שקל|לא בחודש|לא בשבוע|(?:חשבון|חישוב) לא נכון|טעית בחשבון|אמרתי [א-ת]+(?: [א-ת]+)? שיחות")
_TOO_MUCH = rx(r"חי(?:ה)? בסרט|הגזמת|מופרך|דמיוני|לא הגיוני|הזיה|על מה אתה מדבר|מאיפה הבאת את (?:זה|המספר)")


# "חמש שש, אבל רובם סתם שואלים אם מוכן": אלה לא לקוחות שאבדו, וחשבון של כסף כאן רק מרגיז
HEDGED = rx(r"אבל (?!גם)|רובם|רובן|חלקם|חצי (?:זה|מהם|מהן|ספקים)|לא כל(?:ם|ן)?|אי אפשר|סתם שואלים|קבועים|קבועות|כבר לקוחות|ספקים|בוכה|בוכים|בלי לראות")
_UNSURE = rx(r"לא (?:יודעת?|בטוחה?) (?:אם|ש[א-ת]+)|מי אמר(?: ש[א-ת]+)?|אין לי מושג")
CORRECTS = re.compile(f"{_REDO.pattern}|{_TOO_MUCH.pattern}")
_TAIL = re.compile(r"^[^?]{0,40}\? *(?=\S)")
_MINUS = re.compile(r"[,. ]*לא (?:ביום|בחודש|בשבוע|שקל)|^[^?]*\? *")


def _count(text: str, low: float, high: float) -> float | None:
    if find_phone(text) or _NOT_COUNT.search(text) or "%" in text:
        return None
    return next((n for n in number_words(_CLOCK.sub(" ", _NO_SUM.sub(" ", re.sub(r"(?<![א-ת])[ובלמ]?(?:אף|כל) אח[דת]", " ", _NOT_THAT.sub(" ", text))))) if low <= n <= high), None)


def _every(text: str) -> tuple[int, str]:
    return next(((times, word) for m, times, word in _EVERY if m.search(text)), (22, "ביום"))


def _clients(n: int) -> str:
    return f"{n} לקוחות" if n > 1 else "לקוח אחד"


_A_JOB = rx(r"(?:ל)?(?:לקוחה?|ביקור|הובלה|תור|טיפול|עבודה|הזמנה|שיעור|תיקון|קנייה|אירוע|התקנה|פגישה|ממוצעת?|עסקה|סט|צילום|תספורת|ניקוי)")
_NOT_CALLS = rx(r"מגיל|גיל|נכדים|ילדים|בנים|בנות|מילים|(?:עשר|עשרים|שלושים|ארבעים|חמישים|שישים|שבעים|שמונים) שנ(?:ה|ים)|נשוי|נשואה|בגיל")


def reckon(text: str, last: str, s: State) -> str:
    """המשפט הבא בחשבון, או ריק אם לא נאמר עכשיו מספר ששייך אליו. ``last`` הוא מה שהסוכן אמר לפני כן."""
    if _CHEAPER.search(text):                                # "מוכר טון במאתיים שקל פחות ממני": זה ההפרש, ולא מה ששווה לקוח
        return ""
    text = re.sub(r"^[^?]{0,25}\?\s+(?=\S)", "", text) if _LOST_ASKED.search(last) or _WORTH_ASKED.search(last) else text      # "לפני חג? עשרים"
    if _LOST_ASKED.search(last) and (m := re.search(r"(?:ביום|בשבוע) רגיל,? ([^,.]+)", text)) and _count(m[1], 1, 400):
        text = f"{m[1]} ביום"                                # "לפני חג עשרים, ביום רגיל שתיים"
    if _LOST_ASKED.search(last):
        s.tries["lost_at"] = s.turn
    if ASKS_TOTAL.search(text) and (total := s.tries.get("total")):
        return f"בערך {total:,} ₪ בחודש. ובשנה זה כבר {total * 12:,}. זה מה שהולך לאיבוד, לפי המספרים שלך. {_next(s)}"
    if _LOST_ASKED.search(last) and _NOT_CALLS.search(text):      # "אני אוהד מגיל שש", "יש לי שישה נכדים"
        return ""
    if _UNSURE.search(text):                                 # "אני לא יודע אם אני מפסיד": אין כאן מספר, ולא עושים ממנו חשבון
        return ""
    if s.trade and "total" not in s.tries and "?" not in text and _MONEY.search(text) and (big := next((n for n in reversed(number_words(text)) if BIG <= n <= 1_000_000), 0)) and not find_phone(text) and (HEDGED.search(text) or _LOST_ASKED.search(last)):
        return _half(int(big), s)                            # "אולי שתיים, אבל אם זה בר מצווה זה עשרים אלף"
    if HEDGED.search(text) and "worth" not in s.tries and "?" not in text and (_WORTH_ASKED.search(last) or _WORTH_SAID.search(text)) and _MONEY.search(text) and (worth := _count(text, 50, 1_000_000)):
        s.tries["worth"] = int(worth)                        # "אלפיים, אבל אם זה אירוע אז יותר": את הסכום שמענו, ולא שואלים אותו שוב
    if HEDGED.search(text) and not CORRECTS.search(text) and not _LOST.search(text) and not _GONE.search(text):
        return ""
    if _LESS.search(text) and (total := s.tries.get("total")) and total >= 20:
        s.tries["total"] = total = total // 2
        return f"בסדר, מורידים לחצי. נשאר בערך {total:,} ₪ בחודש, ובשנה {total * 12:,}. זה עדיין סכום שחבל לוותר עליו. {_next(s)}"
    if _TOO_MUCH.search(text) and s.tries.get("total") and (worth := s.tries.get("worth") or s.tries.get("each")):      # "אתה חי בסרט, שני שערים בחודש אני עושה"
        if s.tries.get("cut"):
            return ""
        s.tries["cut"], s.tries["total"] = 1, worth
        return f"צודק, זה יצא מנופח. אז שוכחים מהחשבון ולוקחים רק לקוח אחד בחודש, {worth:,} ₪. אם זה כל מה שמתפספס, זה שווה לך בדיקה?"
    if "won" in s.tries and _REDO.search(text) and "?" not in _TAIL.sub("", text) and _count(_MINUS.sub("", text), 1, 400):
        for key in ("won", "worth", "total", "each"):
            s.tries.pop(key, None)
        told = reckon(_MINUS.sub("", text), "כמה שיחות נשארות אצלך בלי מענה ביום, בערך?", s)
        return f"תודה שתיקנת. {told}" if told else ""
    if _ODD.search(text) and "?" not in text and (_DAILY.search(text) or _LOST_ASKED.search(last)) and _count(text, 1, 10_000) and "won" not in s.tries:
        return "זה שבוע חריג, אז לא נכפול אותו בכל השנה. ובשבוע רגיל, כמה שיחות נשארות בלי מענה ביום, בערך?" if not s.tries.get("odd") and not s.tries.update(odd=1) else ""
    if (every := s.tries.get("all")) and "won" not in s.tries and "?" not in text and re.search(r"(?<![א-ת])(?:ה?חצי|רוב[םן]?|שליש)(?![א-ת])", text) and len(text.split()) <= 8:
        part, how = (every // 3, "שליש") if "שליש" in text else (every // 2, "חצי")      # "שלושים ביום", ואז "חצי אני לא עונה"
        if part >= 1 and (told := reckon(f"{part} {'ביום' if s.tries['all_times'] == 22 else 'בשבוע' if s.tries['all_times'] == 4 else 'בחודש'}", "כמה שיחות נשארות אצלך בלי מענה ביום, בערך?", s)):
            return told
    if told := _left(text, s) or _both(text, last, s) or _gone(text, last, s):
        return told
    if _WORTH_ASKED.search(last) and (won := s.tries.get("won")):
        return _bottom(won, worth, s) if (worth := _count(text, 10, 1_000_000)) else ""
    said = _WORTH_ASKED.search(last) or s.trade and len(text.split()) <= 6 and _A_JOB.search(text) and not _DAILY.search(text) or _WORTH_SAID.search(text) or s.trade and len(text.split()) <= 9 and _PRICE_SAID.search(text) and not find_phone(text)      # "לילה עולה אלף מאתיים"
    if said and "?" not in text and _priced(text) and "total" not in s.tries and "worth" not in s.tries and (worth := _count(text, 50, 1_000_000)):
        return _bottom(s.tries["won"], worth, s) if "won" in s.tries else _half(int(worth), s)
    if "?" in text or _WHAT_IF.match(text) or _TELL_ME.match(text):                  # "ואם נופלות חמש הזמנות ביחד?" זו שאלה, ולא תשובה שלו
        return ""
    lost = _LOST_ASKED.search(last) or _LOST.search(text) and (_CALLS.search(text) or _PER.search(text)) or _UNANSWERED.search(last) and _DAILY.search(text)
    calls = _CALLS_ASKED.search(last) or _WHO_ANSWERS.search(last) and _PER.search(text) or s.trade and len(text.split()) <= 4 and (_DAILY.search(text) or "שיחות" in text) or s.trade and len(text.split()) <= 9 and _DAILY.search(text) and "שיחות" in text
    if not (lost or calls) or len(text.split()) > 20 or "won" in s.tries:
        return ""
    if _MONEY.search(text):                                  # שאלנו כמה שיחות, והוא ענה כמה כסף. גם זה חצי מהחשבון
        if not _LOST_ASKED.search(last) or not (worth := _count(text, 10, 1_000_000)):
            return ""
        return _half(int(worth), s)
    if not (n := _count(text, 1, 400) or _count(re.split(r"[.,]", text)[0], 1, 400) or (2 if re.search(r"(?<![א-ת])פעמיים ב", text) else 0)):
        return ""
    times, word = _every(text) if _PER.search(text) and not re.fullmatch(r"[^א-ת]*(?:[א-ת]+ ){0,3}שיחות[^א-ת]*", text) else _every(re.split(r"[.!] ", last)[-1])
    month = int(n * times)
    if re.search(r"יש (?:לי|לנו) [^,.]*לקוחות(?! ביום)|שעזבו|לשעבר|רשימה|ישנים", text):    # כמה לקוחות יש לו בכלל, ולא כמה מתקשרים
        return ""
    if times == 22 and n > 60:                               # מספר כזה כמעט תמיד נשמע לא נכון, או שזה כל השיחות
        return f"רגע, {int(n)} ביום? זה המון. ומתוכן, כמה נשארות בלי מענה?"
    many = f"{int(n)} {word}" if n > 1 else f"אחת {word}"
    if not lost:
        s.tries["all"], s.tries["all_times"] = int(n), times
        return f"{many} זה כבר {month:,} שיחות בחודש. וכמה מהן נשארות בלי מענה, בערך?" if times > 1 else f"{month:,} שיחות בחודש, יפה. וכמה מהן נשארות בלי מענה, בערך?"
    if re.search(r"(?<![א-ת])הולכ(?:ים|ות) ל(?:מישה|מתחר|אחר)", text):      # אלה כבר הלכו. אין מה להניח שרק אחד מעשר היה סוגר
        s.tries["won"] = month
        start = f"{many}, אלה בערך {_clients(month)} בחודש שכבר בחרו במישהו אחר."
        return f"{start} {_bottom(month, s.tries['worth'], s).replace('שאולי הולכים לאיבוד', 'שהולכים אליהם')}" if "worth" in s.tries else f"{start} כמה כסף משאיר אצלך לקוח אחד, בערך?"
    s.tries["won"] = won = max(1, month // 10)
    start = f"{many} זה בערך {month:,} שיחות בחודש. " if times > 1 else ""
    share = "אחת מעשר" if month >= 10 else "אחת מהן"
    start += f"נגיד שרק {share} נסגרת, זה {_clients(won)} בחודש."
    return f"{start} {_bottom(won, s.tries['worth'], s)}" if "worth" in s.tries else f"{start} כמה כסף משאיר אצלך לקוח אחד, בערך?"


def _left(text: str, s: State) -> str:
    """"ארבעים שיחות ביום, חזרתי אולי לעשר": שלושים לא קיבלו תשובה, והוא לא צריך להגיד לנו את זה."""
    if "?" in text or "won" in s.tries or not _BACK.search(text) or not _DAILY.search(text) or _MONEY.search(text) or find_phone(text) or _WHAT_IF.match(text):
        return ""
    nums = [n for n in number_words(text) if 1 <= n <= 200]
    if len(nums) != 2 or nums[0] <= nums[1]:
        return ""
    lost, (times, word) = int(nums[0] - nums[1]), _every(text)
    month = lost * times
    s.tries["won"] = won = max(1, month // 10)
    return f"רגע, {int(nums[0])} פחות {int(nums[1])}. זה {lost} {word} שלא דיברת איתם. גם אם רק אחת מעשר נסגרת, זה {_clients(won)} בחודש. כמה כסף משאיר אצלך לקוח אחד, בערך?"


def _both(text: str, last: str, s: State) -> str:
    """"חמש ביום לא נענות, טיפול 350": שני חצאי החשבון במשפט אחד."""
    parts = [p for p in re.split(r"[,.;!]\s+|\s+(?=ו?כל (?:לקוח|טיפול|תור|הזמנה|שיעור|עבודה))", text) if p.strip()]
    if len(parts) < 2 or "?" in text or "won" in s.tries or _WHAT_IF.match(text) or _TELL_ME.match(text) or find_phone(text):
        return ""
    lost = worth = None
    for p in parts:
        n = _count(p, 1, 1_000_000)
        if not n or n >= 50 and _DAILY.search(p) and not _MONEY.search(p):
            continue
        if n <= 60 and not _MONEY.search(p) and (_DAILY.search(p) or "שיחות" in p or _LOST_ASKED.search(last)) and (_LOST.search(text) or _LOST_ASKED.search(last) or _UNANSWERED.search(last)):
            lost = lost or (n, *_every(p))
        elif n >= 50 and not _DAILY.search(p):
            worth = worth or n
    if not lost or not worth:
        return ""
    month = int(lost[0] * lost[1])
    s.tries["worth"], s.tries["won"] = int(worth), (won := max(1, month // 10))
    return f"{int(lost[0])} {lost[2]} זה בערך {month:,} שיחות בחודש. נגיד שרק {'אחת מעשר' if month >= 10 else 'אחת מהן'} נסגרת. {_bottom(won, worth, s)}"


def _priced(text: str) -> bool:
    return bool(_MONEY.search(text) or re.search(r"אלף|אלפים|מאה|מאות|מאתיים|\d{3}", text))


def _half(worth: int, s: State) -> str:
    s.tries["worth"] = worth
    if worth >= BIG:
        return _one(worth, s)
    return f"אז לקוח אחד שווה אצלך {worth:,} ₪, וזה כבר חצי מהחשבון. וכמה שיחות ביום נשארות בלי מענה, בערך?"


def _gone(text: str, last: str, s: State) -> str:
    """עבודה שכבר הלכה לאיבוד, ולא שיחה שאולי הייתה נסגרת. כאן אין מה להניח: אלה לקוחות אמיתיים, והוא יודע כמה הם היו שווים."""
    if "won" in s.tries or len(text.split()) > 18 or find_phone(text):
        return ""
    before = m[1] if (m := _COINS.match(text)) else ""
    money = number_words(before)[-1:] or (number_words(text)[-1:] if _GONE_WORTH.search(last) or "אלף" in text or "אלפים" in text else [])
    worth = money[0] if money and money[0] >= 50 else 0
    cancel = _CANCEL.search(text)
    asked = "lost_at" in s.tries and s.turn - s.tries["lost_at"] <= 3 and OFTEN.search(text)      # "אולי שלוש בחודש, ארבע מאות שקל"
    if re.search(r"(?<![א-ת])(?:שיחות|טלפונים|צלצולים)(?![א-ת])", text):      # שיחה שלא נענתה היא עוד לא עבודה שאבדה
        return ""
    fresh = (_GONE.search(text) or cancel or asked) and worth or _GONE_WORTH.search(last) and worth
    if fresh:
        s.tries["worth"], s.tries["gone"] = int(worth), 1
    if not s.tries.get("gone") or not (fresh or _HOW_OFTEN.search(last) or OFTEN.search(text)):
        return ""
    left = [n for n in number_words(text) if 1 <= n <= 200 and n != worth]
    n = 2 if re.search(r"פעמיים", text) else int(left[0]) if left else 1 if re.search(r"(?<![א-ת])פעם ב|כל (?:יום|שבוע|חודש)", text) else 0
    if not n or not OFTEN.search(text) or _NOT_COUNT.search(text):
        why = "בגלל ביטול אחד" if cancel else "רק כי אף אחד לא ענה"
        return f"אאוץ'. {int(worth):,} ₪, {why}. כל כמה זמן זה קורה לך?" if fresh else ""
    times, word = _every(text)
    month = n * times
    s.tries["won"], s.tries["total"] = month, month * s.tries["worth"]
    many = {1: "פעם אחת", 2: "פעמיים"}.get(n, f"{n} פעמים")
    much = f"אלה בערך {month} כאלה בחודש" if times > 1 else f"{month} כאלה בחודש" if month > 1 else "אחד כזה בחודש"
    many = f"{many} {word}, {much}" if times > 1 else f"{many} {word}"
    if cancel:
        return (f"{many}. כפול {s.tries['worth']:,}, זה {s.tries['total']:,} ₪ בחודש של שעות ריקות. "
                f"כל ביטול אני לא אמנע, אבל אני יכול להתקשר ולהזכיר, ולמי שמבטל אני מציע קודם שעה אחרת. {_next(s)}")
    return (f"{many}. כפול {s.tries['worth']:,}, זה {s.tries['total']:,} ₪ בחודש שהולכים למי שכן ענה. "
            f"גם אם אני מציל רק חצי, זה {s.tries['total'] // 2:,}. {_next(s)}")


def _next(s: State) -> str:
    return "רוצה שנמשיך מפה?" if s.phone else "על איזה שם לרשום, כדי שהצוות יחזור אליך?" if not s.name else "לאיזה מספר לחזור אליך?"


BIG = 8000


def _one(worth: int, s: State) -> str:
    """צילום חתונה, מכירת דירה: כל עסקה גדולה ונדירה. כפל בשיחות יוציא מספר מגוחך, ושיחה אחת מספיקה."""
    s.tries.update(won=1, each=worth, total=worth)
    return f"אז אצלך לא סופרים שיחות. לקוח אחד זה {worth:,} ₪, ומספיק אחד כזה שצלצל, לא נענה, והתקשר לבא בתור. {_next(s)}"


def _bottom(won: int, worth: float, s: State) -> str:
    ask = _next(s)
    s.tries["each"] = int(worth)
    if worth >= BIG:
        return _one(int(worth), s)
    if won * worth > 40_000 and won > 4:                    # סכום שנשמע דמיוני לא משכנע. לוקחים ממנו רק את מה שקל להאמין לו
        s.tries["won"], s.tries["total"] = 4, int(4 * worth)
        return (f"על הנייר יוצא {int(won * worth):,} ₪ בחודש, וזה נשמע דמיוני גם לי. אז ניקח רק לקוח אחד בשבוע: זה {int(4 * worth):,} ₪ בחודש. "
                f"זו לא הבטחה, זה רק חשבון לפי המספרים שלך. {ask}")
    s.tries["total"] = int(won * worth)
    much = f"{_clients(won)} כפול {int(worth):,} זה בערך" if won > 1 else "גם לקוח אחד כזה הוא"
    return (f"אז לפי המספרים שלך, {much} {int(won * worth):,} ₪ בחודש שאולי הולכים לאיבוד. "
            f"זו לא הבטחה, זה רק חשבון, אבל שווה לבדוק אותו. {ask}")
