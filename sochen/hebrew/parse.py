"""חילוץ פרטים מדיבור חופשי: טלפון, שם, מייל, וזמן לפגישה.

נעשה בכללים ולא במודל שפה: אלה הפרטים שאסור לטעות בהם, והם נאמרים בתבניות קבועות.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .holidays import after
from .names import KNOWN
from .numbers import MASC, cardinal, clock
from .patterns import rx

_DIGIT_WORDS = {
    "אפס": "0", "אחת": "1", "אחד": "1", "שתיים": "2", "שתים": "2", "שניים": "2", "שנים": "2", "שלוש": "3",
    "שלושה": "3", "ארבע": "4", "ארבעה": "4", "חמש": "5", "חמישה": "5", "שש": "6", "שישה": "6", "שבע": "7",
    "שבעה": "7", "שמונה": "8", "תשע": "9", "תשעה": "9",
}
_TENS_WORDS = {"עשר": 10, "עשרים": 20, "שלושים": 30, "ארבעים": 40, "חמישים": 50, "שישים": 60, "שבעים": 70,
               "שמונים": 80, "תשעים": 90}


def spoken_digits(text: str) -> str:
    """ממיר רצף ספרות שנאמר במילים לספרות: "אפס חמש ארבע" ← "054". גם "חמישים וארבע" ← "54"."""
    out: list[str] = []
    tens: int | None = None

    def flush() -> None:
        nonlocal tens
        if tens is not None:
            out.append(str(tens))
            tens = None
    for tok in re.findall(r"\d+|[א-ת]+", text):
        bare = tok[1:] if tok.startswith("ו") and (tok[1:] in _DIGIT_WORDS or tok[1:] in _TENS_WORDS) else tok
        if tok.isdigit():
            flush()
            out.append(tok)
        elif bare in _TENS_WORDS:
            flush()
            tens = _TENS_WORDS[bare]
        elif bare in _DIGIT_WORDS:
            if tens is not None and bare != tok and tens > 10:
                out.append(str(tens + int(_DIGIT_WORDS[bare])))
                tens = None
            else:
                flush()
                out.append(_DIGIT_WORDS[bare])
        elif tok == "עשרה" and out and len(out[-1]) == 1:
            out[-1] = "1" + out[-1]
        else:
            flush()
            out.append(" ")
    flush()
    return re.sub(r"\s+", " ", "".join(out)).strip()


_HUNDREDS = re.compile(r"(?<![א-ת])(ו?(?:" + "|".join(sorted(_DIGIT_WORDS, key=len, reverse=True)) + r")) מאות(?![א-ת])")
_PHONE = re.compile(r"(?:\+?972|0)(5\d{8}|7\d{8}|[23489]\d{7})")


def _runs(text: str) -> list[list[str]]:
    """רצפים של ספרות שנאמרו. כל מילה אחרת סוגרת את הרצף, כדי ש"לפני אחת" לא יידבק למספר."""
    text = re.sub(r"(?<![א-ת])ו?מאתיים(?![א-ת])", "שתיים אפס אפס", _HUNDREDS.sub(r"\1 אפס אפס", text))
    out: list[list[str]] = [[]]
    for tok in re.findall(r"\+?\d+|[א-ת]+", text):
        bare = tok[1:] if tok.startswith("ו") and (tok[1:] in _DIGIT_WORDS or tok[1:] in _TENS_WORDS) else tok
        if tok.lstrip("+").isdigit() or bare in _DIGIT_WORDS or bare in _TENS_WORDS or tok == "עשרה" and out[-1]:
            out[-1].append(tok)
        elif out[-1]:
            out.append([])
    return [r for r in out if r]


def _in_run(run: list[str]) -> str | None:
    for start, tok in enumerate(run):
        if tok != "אפס" and not re.match(r"\+?972|0", tok):
            continue
        rest = " ".join(run[start:])
        # "אפס חמישים ארבע" הוא 054, אף שנאמר חמישים. האורך מכריע
        for way in (rest, re.sub(r"^אפס חמישים (?!ו)", "אפס חמש ", rest)):
            digits = way.replace(" ", "") if re.fullmatch(r"[\d+ ]+", way) else spoken_digits(way).replace(" ", "")
            if m := _PHONE.fullmatch(digits):
                return "0" + m.group(1)
    return None


def find_phone(text: str) -> str | None:
    """מספר טלפון ישראלי, בספרות או במילים, בכל חלוקה לקבוצות. אם תיקן את עצמו, האחרון קובע."""
    runs = _runs(text)
    if found := [p for p in map(_in_run, runs) if p]:
        return found[-1]
    if re.search(r"(?:לפני (?:זה|הכול|כן)|בהתחלה)[^א-ת]*(?:יש )?אפס", text) and (p := next((p for p in (_in_run(["אפס", *r]) for r in runs) if p), None)):
        return p                                             # "חמישים וארבע, תשע שמונה... לפני זה אפס"
    said = [spoken_digits(" ".join(r)).replace(" ", "") for r in runs]
    for a, b in zip(said, said[1:]):                         # "שש שש שלוש... רגע לא, שש שש שתיים", או המשך אחרי הפרעה
        k = next((k for k in range(len(b), 0, -1) if a.endswith(b[:k])), 0)
        for whole in (a + b[k:], a[:3] + b if len(b) == 7 else ""):
            if a.startswith("05") and _PHONE.fullmatch(whole):
                return whole
    for candidate in (re.sub(r"(?<=\d)[\s\-.,]+(?=\d)", "", text), spoken_digits(text).replace(" ", "")):
        m = re.search(r"(?<!\d)(?:\+?972|0)(5\d{8}|7\d{8}|[23489]\d{7})(?!\d)", candidate)
        if m:
            return "0" + m.group(1)
    return None


def partial_digits(text: str) -> int:
    """כמה ספרות נאמרו ברצף האחרון. משמש כדי לא לקטוע לקוח באמצע הכתבת מספר."""
    tail = re.search(r"((?:\d|\s|-|" + "|".join(sorted([*_DIGIT_WORDS, *_TENS_WORDS], key=len, reverse=True))
                     + r"|ו(?=[א-ת]))+)[\s.,]*$", text)
    return len(re.sub(r"\D", "", spoken_digits(tail.group(1)))) if tail else 0


def find_email(text: str) -> str | None:
    t = re.sub(r"\s*(?:שטרודל|כרוכית)\s*", "@", text)
    t = re.sub(r"\s*נקודה\s*", ".", t)
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t)
    return m.group(0).lower() if m else None


_NOT_NAMES = set("""
אהלן שוב אה נו אהה אהא אההה מממ אממ המממ וואו וואי וואלה קדימה המחיר
אקרא אחשוב אבדוק אחזור אתקשר אשמח אגיד אשאל אדבר אסתכל אשלח אכתוב אחליט אעדכן אודיע אתן אקח אבוא אגיע אנסה אמשיך אהיה אעשה אלך אראה אחכה אשקול אתייעץ אסיים אצא אתחיל אעדיף אוכל אצטרך ארצה מסתדר מסתדרת עדיף מעדיף מעדיפה אפשרי מושלם נהדר
לא כן מעוניין מעוניינת צריך צריכה רוצה מחפש מחפשת פה כאן מדבר מדברת בסדר טוב בדיוק עדיין כבר גם רק יודע יודעת
חושב חושבת לקוח לקוחה מהחברה של זה זאת עובד עובדת גר גרה בבית ממש מאוד עכשיו היום אוהב אוהבת יכול יכולה מנסה
בטוח בטוחה עסוק עסוקה נוהג נוהגת באמצע לקוחות מתקשר מתקשרת פשוט אשתי בעלי שלום היי הלו תודה סתם נראה שומע שומעת
ואני אני את אתה הוא היא אבל כי אז מה איך מי למה כמה מתי איפה אחד אחת מנוי הבן הבת אמא אבא
מחר מחרתיים אתמול בערב בבוקר בצהריים אחרי לפני יום שבוע חודש שעה דקה רגע שנייה אחר כך עוד יותר פחות יש אין אפשר
אוקיי סבבה יופי מעולה מצוין נכון ברור בטח יאללה אולי כמו בעצם רק על עם אל אם או לך לי שלי שלך אותי אותך משהו מישהו
אנחנו אנו זוג הכי מוקדם מאוחר בהקדם גמור כל אותו אותה אצל לבד שנינו שתינו
כלום הכול הכל ביי להתראות סליחה בבקשה אחלה נשמע מתאים עזוב עזבי תודה בעיה חשבון מספר טלפון פרטים מייל
אחשוב אחזור אבדוק אתקשר אשאל אראה אדבר אגיד אעדכן אודיע אשלח אמשיך אוכל ארצה אתן אקח אנסה אשמח אלך אבוא אגיע אתייעץ
משנה חשוב רלוונטי צריך צריכים שם שאלה שאלות קשה נוח דחוף אנונימי פרטי פרטית אישי אישית
בטל בטלי תבטל תבטלי תעשה תעשי תגיד תגידי תרשום תרשמי תשלח תשלחי תבדוק תבדקי תעזור תעזרי תסביר תסבירי תחכה תחכי תקשיב תקשיבי
תזמין תזמיני תוסיף תוסיפי תביא תביאי תוריד תורידי תחליף תחליפי תעביר תעבירי תסגור תסגרי תמשיך תמשיכי תקבע תקבעי תחזור תחזרי
תתקשר תתקשרי תמחק תמחקי תאשר תאשרי תתחיל תתחילי תכתוב תכתבי תזמינו תוסיפו תן תני תנו משלוח איסוף
ממנו ממנה ממני איתך איתכם איתו איתה אליך אליכם עליו עליה מהבית מהעבודה מהרכב מהאוטו מהנייד
""".split())
_VERBISH = re.compile(r"^(?:ש?ת[א-ת]{2,}ו|ת[א-ת]{3,}י|תתקשר[וי]?|תחזר?ו?רו?|לה?[א-ת]{3,}|[א-ת]{2,}תי|נדבר|נראה|אני[א-ת]*)$")      # תתקשרו, לחשוב, רציתי


_HUM = rx(r"^(?:אה+|אמ+|המ+|אוף|נו|רגע|וואו|וואי|סליחה|תראי|תשמעי|תקשיבי|תראה|תשמע|תגידי|תגיד)[,\s.]+")      # "אה, ואפשר להביא גם חברה?"
_LEAD_IN = rx(r"^(?:(?:אה+|אמ+|אז|כן|לא|בטח|ברור|טוב|אוקיי?|בסדר|סבבה|יאללה|שלום|היי|זה|זאת|אני|השם|שמי|רק|על(?: ה?שם)?|(?:(?:אפשר|את יכולה|אתה יכול) )?(?:לרשום|לכתוב|לשים)(?: את)?(?: על(?: ה?שם)?)?|(?:ת?רשו?מי?|ת?כתו?בי?)(?: לי)?)[,\s]+)+")
_ASKING = {"מה", "מתי", "איך", "למה", "כמה", "איפה", "מי", "האם", "אפשר", "איזה", "איזו"}
_TWO_PART = {"בן", "בר", "בת", "אבו", "אל", "דה", "בית"}      # "יעל בן דוד"


_HI = r"(?:היי+|הי|שלום(?: רב| לך| לכם)?|הלו|אהלן|כן|טוב|אז|אוקיי|בוקר (?:טוב|אור)|צהריים טובים|ערב טוב|שבוע טוב|חג שמח|סליחה|רגע|אה+)"
_INTRO = re.compile(rf"^(?:{_HI}[\s,.!]+)*(?:(?P<sure>(?:אני )?(?:מדברת?|שמי|קוראים לי|השם שלי(?: הוא| זה)?)(?: כאן| פה| איתך| איתכם)?)|(?P<me>אני|כאן|פה)|זה|זאת) (?P<name>[א-ת'\"]{{2,}})(?P<rest>.*)$", re.S)
_STARTS = re.compile(r"^\s*(?:$|[,.;!:]|(?:ו?אני|ו?אנחנו|ו?רצי(?:תי|נו)|ו?יש|ו?אפשר|התקשרתי|ו?קיבלתי|ו?מה|ו?כמה|ו?איך|ו?מתי|ו?איפה|ו?האם|ו?ה[א-ת]{4,} שלי|מ[א-ת]{3,})(?![א-ת]))")


def introduces(text: str) -> tuple[str, str] | None:
    """"שלום, מדברת מיכל לוי, רציתי לשאול משהו": השם, ומה שנאמר אחריו. None אם הלקוח לא הציג את עצמו."""
    m = _INTRO.match(" ".join(text.split()))
    if not m:
        return None
    first, rest = m["name"], m["rest"]
    if rest.lstrip().startswith("?") and not m["sure"]:
        return None                                          # "זה יוסי?"
    if first in _ALSO_WORDS and not m["sure"]:
        return None                                          # "אני חיה לבד"
    second = re.match(r"\s+(?:(בן|בר|אבו|אל|דה) )?([א-ת'\"-]{2,})", rest)
    if second and first in KNOWN and _surname(second[2]) and _STARTS.match(rest[second.end():]):
        return first + second[0].rstrip(), rest[second.end():].strip(" ,.;!:")
    if not _STARTS.match(rest) and not (first in KNOWN and (m["sure"] or m["me"])):
        return None
    if first not in KNOWN and not (m["sure"] and _surname(first) and re.match(r"\s*(?:$|[,.;!:])", rest)):
        return None
    return first, rest.strip(" ,.;!:")


_ALSO_WORDS = {"חיה", "בר"}


def _surname(word: str) -> bool:
    """מילה שיכולה להיות שם: לא מילה רגילה, לא פועל, ולא "מחולון"."""
    return word not in _NOT_NAMES and word[1:] not in _NOT_NAMES and not _VERBISH.match(word) and word not in _DIGIT_WORDS and not _FROM.match(word)


_FROM = re.compile(r"^(?:מ|וה|ש|ב|לקוח|מנוי|בעל|אמא|אבא|הבן|הבת|אשת)[א-ת]{2,}")


_WHO = r"(?:(?P<title>ד\"ר|דוקטור|דוקטורית|הרב|עורך הדין|עו\"ד|מר|גברת|גב') )?(?P<who>[א-ת'\"]{2,})(?: (?P<last>[א-ת'\"]{2,}))?"
_FOR = [re.compile(p) for p in (
    rf"(?<![א-ת])(?:לדבר|לשוחח|לקבוע שיחה) (?:רגע |בבקשה |דקה |שוב )?עם {_WHO}",
    rf"(?<![א-ת])(?:תעביר[יו]?|תחבר[יו]?|תקשר[יו]?|להעביר|לחבר) (?:לי |אותי |בבקשה |רגע )*(?:ל|אל |עם ){_WHO}",
    rf"(?<![א-ת])(?:מחפשת?|מחפשים|להשיג|לתפוס|תנ[יו] לי|תן לי|(?:אפשר|תביא[יו]? לי)(?: בבקשה| רגע| לקבל)*) את {_WHO}",
    r"(?:^|[\s,.!])(?P<who>[א-ת'\"]{2,})(?P<title>)(?: (?P<last>[א-ת'\"]{2,}))? (?:נמצאת?|זמינה?|פנויה?|שם|פה|כאן|במשרד|איתך|איתכם|על הקו)(?: שם| פה| כאן| עכשיו| היום| במקרה)*\s*\?",
    rf"(?<![א-ת])(?:נמצאת?|יש)(?: שם| פה| כאן)? (?:מישהו בשם |מישהי בשם |את )?{_WHO}(?: שם| פה| כאן| במקרה)?\s*\?")]
_IS_IT = re.compile(rf"^(?:{_HI}[\s,.!]+)*(?:זה|זאת|זו|מדברת?|אני מדברת? עם) {_WHO}\s*\?\s*$")
_ALSO_THINGS = {"בר", "גל", "אור", "שיר", "טל", "שקד", "תמר", "ורד", "דקל", "שני", "קרן", "גרי", "זיו", "הדר", "שחר", "רים", "אלה", "יפה", "חיה", "מים", "גיל", "כרמל", "אביב", "ברק", "לוי"}


def asks_for(text: str) -> tuple[str, bool] | None:
    """"אפשר לדבר עם דנה?", "רמי שם?": את מי הלקוח מחפש, ואם הוא שואל אם זה מי שענה לו ("זה דני?")."""
    t = " ".join(text.split())
    for i, pattern in enumerate((_IS_IT, *_FOR)):
        for m in pattern.finditer(t):
            who = m["who"]
            if who == "לגבי":
                continue
            if who not in KNOWN and who[0] == "ל" and who[1:] in KNOWN:
                who = who[1:]
            if who not in KNOWN or i == 5 and who in _ALSO_THINGS:       # "יש לכם בר?"
                continue
            last = m["last"] if m["last"] and _surname(m["last"]) and m["last"] not in _HERE_WORDS else ""
            return " ".join(x for x in (m["title"], who, last) if x), i == 0
    return None


_HERE_WORDS = {"שם", "פה", "כאן", "במקרה", "היום", "עכשיו", "בבקשה", "מהמשרד", "מהצוות", "מהמכירות", "לגבי", "בקשר", "בנוגע", "בעניין", "נמצא", "נמצאת", "זמין", "זמינה", "פנוי", "פנויה"}


def find_name(text: str, asked: bool = False) -> str | None:
    """שם פרטי (ומשפחה אם נאמר). ``asked`` כשהסוכן זה עתה שאל לשם, ואז גם "דנה" לבד הוא שם."""
    def ok(name: str) -> str | None:
        parts = re.findall(r"[א-ת'\"-]+", name)
        keep: list[str] = []
        for p in parts[:3 if len(parts) > 2 and parts[1] in _TWO_PART else 2]:
            verb = _VERBISH.match(p) and p not in KNOWN and not (keep and keep[0] in KNOWN)      # "תמר לוינסון" הוא שם
            if p in _NOT_NAMES or (p[0] in "ושכ" and p[1:] in _NOT_NAMES) or len(re.sub(r"[^א-ת]", "", p)) < 2 or p in _DIGIT_WORDS or p.isdigit() or verb:
                break
            keep.append(p)
        return " ".join(keep) or None
    if (known := introduces(text)) and known[0].split()[0] in KNOWN:
        return known[0]
    if re.match(r"\s*(?:וואו|ואו|איזה)(?![א-ת])|\s*(?:ממש יפה|יפה (?:מאוד|מאד))[ !.]*$", text):      # "וואו יפה" הוא מחמאה
        return None
    name = r"([א-ת'\"]{2,}(?:[ -][א-ת'\"]{2,})?)"
    # "זה יוסי" הוא שם רק אם זה שם מוכר, כי באותה תבנית אומרים גם "זה יקר"
    m = re.search(rf"^\s*(?:היי|שלום|הלו|כן)?[,\s]*(?:זה|זאת)\s+{name}\s*[,.]?\s*$", text)
    if m and m.group(1).split()[0] in KNOWN:
        return ok(m.group(1))
    for pat in (rf"(?:קוראים לי|השם שלי(?: הוא)?|השם שלי זה|שמי|השם הוא|השם זה|על שם){'(?: זה)?'}\s+{name}",
                rf"(?:מדבר|מדברת|כאן)\s+{name}\s*[,.]?\s*$"):
        m = re.search(pat, text)
        if m and (found := ok(m.group(1))):
            return found
    if asked:
        parts = [re.findall(r"[א-ת'\"-]{2,}", x) for x in re.split(r"[,.!?]", text)]
        known = [x for x in parts if 1 <= len(x) <= 3 and x[0] in KNOWN]
        if len(parts) > 1 and known and sum(map(len, parts)) <= 7:      # "טוב, תרשמי. משה פרץ", "דנה, דנה כהן"
            if found := ok(" ".join(max(known, key=len))):
                return found
        t = _LEAD_IN.sub("", _HUM.sub("", text.strip(" .,!")))
        head = re.split(r"[,.!?]", t)[0]                   # "טל, ויש לי שאלה"
        words = re.findall(r"[א-ת'\"-]{2,}", head)
        if re.search(r"(?<![א-ת])(?:לא|אין|בלי)(?![א-ת])", text) and not (words and words[0] in KNOWN):
            return None                                    # "אה לא, זה לא מסתדר לי"
        if re.match(r"\s*(?:כן[, ]+)?אני\s", text) and words and words[0] not in KNOWN and (words[0][0] == "מ" or len(words) > 2):
            return None                                    # "אני מחכה מהבוקר"
        if words and words[0] not in KNOWN and any(x.lstrip("ו") in _ASKING for x in words):
            return None                                    # "ועד מתי זה?"
        if words and words[0] in KNOWN and not (len(words) > 1 and words[1] in ("לא", "כבר")):
            return ok(" ".join(words[:3]))
        if 1 <= len(words) <= 3 and len(words) == len(head.split()) and len(t.split()) <= 4:
            return ok(head)
    return None


# ---------------------------------------------------------------- זמנים

_DAYS = {"ראשון": 6, "שני": 0, "שלישי": 1, "רביעי": 2, "חמישי": 3, "שישי": 4, "שבת": 5}   # weekday() של פייתון
_HOURS = {"אחת": 1, "שתיים": 2, "שתים": 2, "שלוש": 3, "ארבע": 4, "חמש": 5, "שש": 6, "שבע": 7, "שמונה": 8,
          "תשע": 9, "עשר": 10, "אחת עשרה": 11, "אחתעשרה": 11, "שתים עשרה": 12, "שתיים עשרה": 12}
_PARTS = [(r"לפנות בוקר", (4, 7)), (r"בוקר|בקרים", (7, 12)), (r"צהריי?ם מאוחרים|אחרי? ה?צהריי?ם|אחה\"צ", (15, 18)),
          (r"צהריי?ם", (12, 15)), (r"לפנות ערב|אחרי ה?עבודה", (17, 21)), (r"ערב(?:ים)?(?![א-ת])", (18, 21)), (r"לילה(?! (?:אחד|אחת|בודד|שלם|נוסף))", (20, 23))]
_DAY = "ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת"
_NEAR = {"מחרתיים": 2, "מחר": 1, "היום": 0}
_GROUPS = [(r"סו[פף] ?(?:ה)?שבוע|סופ\"?ש|סופי ?(?:ה)?שבוע", (4, 5)), (r"אמצע (?:ה)?שבוע", (0, 1, 2)), (r"תחילת (?:ה)?שבוע", (6, 0))]


@dataclass
class When:
    """בקשת זמן של הלקוח. כל שדה שלא נאמר נשאר None."""
    day: date | None = None
    hour: int | None = None
    minute: int = 0
    part: tuple[float, float] | None = None  # טווח שעות: של חלק היום, או של החלון שהלקוח אמר
    week_offset: int | None = None
    days: frozenset[int] = frozenset()       # כמה ימים אפשריים: "בסוף השבוע", "שני או חמישי"
    never: frozenset[int] = frozenset()      # ימים שלא באים בחשבון: "כל יום חוץ מרביעי"
    said: str = ""                           # זמן במילים של הלקוח: "בעוד שעתיים", "אחרי החגים", "בסוף השבוע"
    name: str = ""                           # היום כמו שהלקוח קרא לו. מי שאמר "שישי" ישמע "ביום שישי", גם אם זה מחרתיים
    guess: bool = False                      # "בשבע" בלי בוקר או ערב. ניחשנו ערב, ושעות הפתיחה יכולות לומר אחרת
    window: str = ""                         # חלון שעות במילים: "אחרי חמש", "לפני עשר", "בין שש לשמונה". ``part`` הוא הגבולות שלו
    out_by: bool = False                     # "אני חייבת לצאת בארבע": עד אז צריך גם לסיים, ולא רק להתחיל

    def __bool__(self) -> bool:
        return any(v is not None for v in (self.day, self.hour, self.part, self.week_offset)) or bool(self.days or self.never)

    def matches(self, dt: datetime) -> bool:
        if self.day and dt.date() != self.day:
            return False
        if not self.day and self.days and dt.weekday() not in self.days or dt.weekday() in self.never:
            return False
        if self.hour is not None:
            return (dt.hour, dt.minute) == (self.hour, self.minute)
        if self.part and not (self.part[0] <= dt.hour + dt.minute / 60 < self.part[1]):
            return False
        return True


_COUNTS = {"שתי": 2, "שני": 2, "שלוש": 3, "שלושה": 3, "ארבע": 4, "ארבעה": 4, "חמש": 5, "חמישה": 5, "שש": 6, "שישה": 6, "שבע": 7, "שבעה": 7, "שמונה": 8,
           "עשר": 10, "עשרה": 10, "עשרים": 20, "שלושים": 30, "ארבעים": 40, "כמה": 3}
_SPANS = {"דקות": 1, "שעה": 60, "שעתיים": 120, "שעות": 60, "יום": 1440, "יומיים": 2880, "ימים": 1440, "שבוע": 10080, "שבועיים": 20160, "שבועות": 10080,
          "חודש": 43200, "חודשיים": 86400, "חודשים": 43200, "שנה": 525600}
_IN = re.compile(rf"(?<![א-ת])ב?עוד ((?:(חצי|רבע|\d+|{'|'.join(_COUNTS)}) )?({'|'.join(sorted(_SPANS, key=len, reverse=True))})(?: (וחצי))?)(?![א-ת])")
_MONTHS = ("ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר")
_IN_MONTH = re.compile(rf"(?:(\d{{1,2}}) )?(?<![א-ת])[בל]?(?:(תחילת|אמצע|סוף) )?(?:ה?חודש )?(?:ב|ל|של )?({'|'.join(_MONTHS)}|ה?חודש(?: הבא)?)(?![א-ת])")
_OF_MONTH = re.compile(r"(?<![א-ת\d])(?:ב|ה|ל|עד ה|מה)-?\s?(\d{1,2}|[א-ת]+(?: ו[א-ת]+)?) לחודש( הבא)?(?![א-ת])")      # "בראשון לחודש" הוא תאריך, ולא יום ראשון
_AFTER = re.compile(r"אחרי ה?(חגים|חג|פסח|סוכות|ראש השנה|(?:יום )?כיפור|שבועות|חנוכה|פורים)(?![א-ת])")


def _far(text: str, now: datetime) -> When | None:
    """זמנים שלא נוקבים ביום או בשעה: "בעוד שעה", "בתחילת פברואר", "אחרי פסח"."""
    today = now.date()
    if m := _IN.search(text):
        many = 0.5 if m[2] == "חצי" else 0.25 if m[2] == "רבע" else int(m[2]) if m[2] and m[2].isdigit() else _COUNTS.get(m[2] or "", 1)
        due = now + timedelta(minutes=(many + (0.5 if m[4] else 0)) * _SPANS[m[3]])
        w = When(day=due.date(), said=f"בעוד {m[1]}")
        if _SPANS[m[3]] < 1440:
            w.hour, w.minute = due.hour, due.minute - due.minute % 5
        return w
    if (m := _AFTER.search(text)) and (day := after(m[1], today)):
        return When(day=day, said=m[0])
    if m := _OF_MONTH.search(text):
        n = int(m[1]) if m[1].isdigit() else 1 if m[1] in ("ראשון", "אחד") else next(iter(number_words(m[1])), 0)
        ahead = bool(m[2]) or n <= today.day
        year, month = (today.year + today.month // 12, today.month % 12 + 1) if ahead else (today.year, today.month)
        try:
            return When(day=date(year, month, int(n)), said=f"ב{cardinal(int(n), MASC)} לחודש")
        except ValueError:
            pass
    m = _IN_MONTH.search(text)
    if m and not m[1] and m[3] in _MONTHS:                       # "חמישה בינואר", "עשרים ושניים בפברואר"
        words = text[:m.start()].split()
        k = len(words)
        while k and re.sub(r"^ו", "", words[k - 1]).removeprefix("ה") in _WORD_NUM:
            k -= 1
        if (nums := number_words(" ".join(w.removeprefix("ה") for w in words[k:]))) and 1 <= nums[-1] <= 31:
            text = f"{int(nums[-1])} {text[m.start():]}"
            m = _IN_MONTH.search(text)
    if not m or m[3].startswith(("חודש", "החודש")) and not (m[2] or m[3].endswith("הבא")) \
            or m[3] in _MONTHS and not (m[1] or m[2] or m[0][0] in "בל" or "חודש" in m[0]):          # "יוני" לבד הוא גם שם
        return None
    if m[3] in _MONTHS:
        month = _MONTHS.index(m[3]) + 1
        year = today.year + (month < today.month or month == today.month and m[2] == "תחילת" and today.day > 5)
    else:
        ahead = m[3].endswith("הבא") or m[2] == "תחילת" and today.day > 5
        year, month = (today.year + today.month // 12, today.month % 12 + 1) if ahead else (today.year, today.month)
    try:
        day = date(year, month, int(m[1]) if m[1] else {"אמצע": 14, "סוף": 25}.get(m[2] or "", 1))
    except ValueError:
        return None
    start = f"{m[2]} " if m[2] else ""
    what = m[3] if m[3] in _MONTHS or start else m[3].removeprefix("ה")
    what = f"ה{what}" if start and what.startswith("חודש") else what
    return When(day=max(day, today), said=f"ב{cardinal(int(m[1]), MASC)} ב{m[3]}" if m[1] else f"ב{start}{what}")


_CLOCK = "|".join(sorted(_HOURS, key=len, reverse=True))
# "שיעור ראשון", "תשלום שני": סדר, ולא יום בשבוע
_NOT_NTH = "".join(f"(?<!{n} )" for n in "שיעור אימון מפגש דבר תור טיפול חודש תשלום ילד שלב ביקור מקום ניסיון ניתוח סיבוב".split())
# "שישי בערב", "לחמישי בשמונה", "רביעי הקרוב": יום בשבוע גם בלי המילה "יום"
_SPOKEN_DAY = re.compile(
    rf"(?<![א-ת])(?:עד |[בל])?(?:{_NOT_NTH}(?P<a>ראשון|שני|שלישי)|(?P<b>רביעי|חמישי|שישי))(?=,? (?:(?:ב(?:בוקר|צהריי?ם|ערב|לילה)|אחרי? ה?צהריי?ם|אחה\"צ|לפנות|הקרוב|הזה|הבא(?! בתור))(?![א-ת])|"
    rf"(?:בשעה |ב-?)(?:\d{{1,2}}|{_CLOCK})(?![א-ת\d])))|"
    r"(?<![א-ת])[בל](?P<c>שלישי|רביעי|חמישי|שישי)(?=\s*(?:[.,!?]|$)| (?:בבקשה|על שם|ל(?:זוג|שניים|שלושה|ארבעה|חמישה|שישה|\d))(?![א-ת]))")
# "אפשר לקבוע לראשון?". "אני גר בראשון" הוא ראשון לציון
_FOR_DAY = re.compile(r"(?<![א-ת])(?:לקבוע|להזמין|נקבע|תקבע[יו]?|אפשר|פנוי|פנויה|מקום|שולחן|תור|פגישה|לבוא|להגיע|נבוא|אבוא|אגיע)(?![א-ת])(?:(?!גרה?|גרים|סניף|איפה)[^.,!?])*?(?<![א-ת])[בל](?P<d>ראשון|שני)(?=\s*(?:[.,!?]|$))")
# "עוגה לשבת", "לשבת הקרובה": יום שבת. "מקום לשבת" ו"כואב לי לשבת" הם הפועל
_SITTING = "".join(f"(?<!{w} )" for w in """מקום מקומות איפה אפשר רוצה רוצים נוח כיף פינה לי לנו לה לו להם יכול יכולה יכולים יכולות בואו כיסא כיסאות צריך צריכה צריכים
    קשה כואב נעים באים לבוא אוהב אוהבת אוהבים מעדיף מעדיפה מעדיפים בחוץ בפנים יחד ביחד פשוט רק""".split())
_FOR_SATURDAY = re.compile(rf"(?<![א-ת])ל(?=שבת (?:הקרובה|הבאה|הזאת|הזו|בבוקר|בצהריי?ם|בערב)(?![א-ת]))|(?:^|(?<=[א-ת] )){_SITTING}ל(?=שבת\s*(?:[.,!?]|$))")
_FRIDAY_NIGHT = re.compile(r"(?<![א-ת])(?:[בל]|ל?ה)?ערב (?:יום )?(?:שבת|שישי)(?! שלום)(?![א-ת])")
_SATURDAY_NIGHT = re.compile(r"(?<![א-ת])[בל]?(?:מוצאי|צאת) (?:ה)?שבת(?![א-ת])|(?<![א-ת])[בל]?מוצ[\"״]?ש(?![א-ת])")


# "מאתמול בערב", "כבר מהבוקר", "לפני יומיים": מתי זה קרה, ולא מתי נוח ללקוח
AGO = re.compile(r"(?<![א-ת])(?:כבר )?(?:ו|ש)?(?:(?:מ|מאז |עוד מ)?(?:אתמול|שלשום|אמש)|(?:מ|מאז )ה(?:בוקר|צהריי?ם|לילה)(?= [א-ת])(?! (?:עד|ועד|והלאה|ואילך))|"
                  r"לפני (?:[א-ת\d]+ )?(?:דקות|שעה(?! (?:\d|אחת|שתיים|שתים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע|עשר))|שעתיים|שעות|יומיים|ימים|שבוע|שבועיים|שבועות|חודש|חודשיים|חודשים|שנה|שנתיים|שנים)|(?:פעם|שבוע|חודש|שנה) ש?(?:עברה?|שעברה?))"
                  r"(?: (?:ב|ה|אחרי? ה)(?:בוקר|צהריי?ם|ערב|לילה))?(?![א-ת])")
_SINCE = re.compile(r"(?:מ|מאז )ה(?:בוקר|צהריי?ם|לילה|ערב)\s*[.!]*\s*$")      # "המערכת לא נפתחת לי מהבוקר"
# "היום אנחנו עובדים עם יומן נייר", "היום אני משלם 120": היום הוא "בתקופה הזאת"
_NOWADAYS = re.compile(r"(?<![א-ת])(?:(?:נכון ל|כמו |עד )היום(?![א-ת])|ה?יום (?=(?:אני|אנחנו) (?:משל[מם]|עובד(?:ת|ים|ות)? (?:עם|ב|על|אצל|ידני|לבד)|אצל|עם |מנהל|משתמש|לקוח|מקבל|רושמ|מחובר|מסתדר|כותב|נעזר|מבוטח)|"
                       r"(?:זה|הכו?ל|הכל) (?:ב|עם|על|אצל|ידני|מתנהל|הכו?ל|נעשה|הולך)|יש (?:לי|לנו) (?!(?:כבר )?(?:תור|זמן|שיעור|פגישה|מקום|שולחן|אירוע|טיפול))))")
# "ארוחת בוקר כלולה?" לא מדבר על שעה. "שולחן לארוחת ערב" כן
_MEAL = re.compile(r"(?<![א-ת])(?:ו|ה|ש)?ארוח(?:ת|ות) ה?(?:בוקר|צהריי?ם|ערב)(?![א-ת])")


# "הוא בן 5", "קומה 4", "3 ילדים", "עשר דקות": מספר של משהו, ולא שעה
_NUM = rf"(?:\d{{1,3}}|{_CLOCK}|שני|שתי|אחד|שלושה|ארבעה|חמישה|שישה|שבעה|תשעה|עשרה)"
_COUNTED = (r"(?:שקל(?:ים)?|₪|מיליון|מליון|ש\"ח|אחוז(?:ים)?|%|קילו(?:גרם)?|ק\"ג|גרם|מטר(?:ים)?|מ\"ר|ק\"מ|ס\"מ|מגה|ג'יגה|מאות|אלף|אלפים|איש|נפש(?:ות)?|אנשים|נשים|בנ(?:ות|ים)|יחידות|"
            r"(?:דק|שע|מנ|מכונ|קופס|כוס|קומ|מדרג|פגיש|הזמנ|ליד|חביל|תמונ|שמל|עוג)ות|(?:ימ|שנ|שבוע|חודש|פעמ|סועד|אורח|מבוגר|ילד|תינוק|זוג|חבר|מקומ|חדר|ליל|שיעור|טיפול|מפגש|אימונ|תור|תשלומ|כלב|חתול|גור|רכב|"
            r"מזגנ|חלונ|עובד|משתמש|פריט|ארגז|סניפ|בקבוק|שיניי|חניכ|תלמיד|אירוע|לקוח|מכשיר|טלפונ|ספר|תיק|כיסא|שולחנ|מוצר|סוג|צבע)(?:ים|ות))")
_NUMBERED = r"(?:בן|בת|בני|בנות|ב?גיל|מגיל|ב?קומה|ב?דירה|מספר|ב?כניסה|ב?בניין|ב?בית|ב?מידה|ב?כיתה|ב?שבוע|ב?חודש|ב?חדר|דגם|שלב|אייפון|אנחנו|אנו|נהיה|סך (?:הכל|הכול)|סה\"כ|יותר מ|פחות מ|מתוך)"
_A_COUNT = re.compile(rf"(?<![א-ת]){_NUMBERED}(?: (?:כמעט|בערך|כבר|רק|בסך (?:הכל|הכול)))? ?-?{_NUM}(?: וחצי| ורבע)?(?![א-ת\d:])|"
                      rf"(?<![א-ת\d:.])(?:כ-?|ל-?|עוד |ב-?)?{_NUM}(?: וחצי| או {_NUM}|-\d{{1,2}})? ?{_COUNTED}(?![א-ת])")

# "רק אחרי חמש", "אני עובדת עד ארבע", "בין שש לשמונה": חלון שעות, ולא שעה אחת
_AT = rf"(?:ה?שעה |ה-)?(\d{{1,2}}(?::\d{{2}})?|{_CLOCK})(?![א-ת\d:])( וחצי| ורבע)?"
_SOME = r"(?: [א-ת'\"]+){0,3}?"
_KIDS = r"(?<![א-ת])(?:ה?ילד(?:ה|ים|ות)?|הקטנ(?:ה|ים)|הקטן|ה(?:בן|בת|בנות|בנים)|התינוק(?:ת)?)(?![א-ת])"
_WINDOWS = [(kind, re.compile(rf"(?<![א-ת])(?:{pat})(?: ב(?:בוקר|צהריי?ם|ערב|לילה)(?![א-ת])| אחרי? ה?צהריי?ם| אחה\"צ)?")) for kind, pat in (
    ("between", rf"(?:בין (?:השעות |ה)?|מ-?|משעה |החל מ-?){_AT}(?: ל-?| עד | ועד | ו-?| ?- ?){_AT}|ב-?{_AT} או (?:ב-?)?{_AT}"),
    ("from", rf"(?:לא (?:(?:יכול(?:ה|ים)?|פנוי(?:ה|ים)?|מסתדר|נוח|טוב|אפשרי|מתאים)(?: לי)? )?(?:לפני|מוקדם מ-?)|הכי מוקדם ב?-?|החל מ-?) ?{_AT}|^(?:אז |כן,? )*מ-?{_AT}(?: בערך)?(?=[\s.!]*$)|(?:רק |(?:פנוי|יכול|זמינ)(?:ה|ים)? (?:רק )?|זמין (?:רק )?|אפשר (?:רק )?|נוח לי (?:רק )?)מ-?(?!ה?בוקר){_AT}|מ-?{_AT}(?: ו(?:הלאה|אילך|מעלה)| בערך והלאה)"),
    ("before", rf"(?:לא (?:(?:יכול(?:ה|ים)?|פנוי(?:ה|ים)?|מסתדר|נוח|טוב|אפשרי|מתאים)(?: לי)? )?(?:אחרי|יאוחר מ-?|מאוחר מ-?)|הכי מאוחר ב?-?) ?{_AT}"),
    ("out", rf"(?:(?:חייב|צריכ|מוכרח)(?:ת|ה|ים|ות)?|צריך){_SOME} (?:לצאת|לסיים|לאסוף|להיות(?! (?:אצלכם|שם|אליכם))|לחזור|ללכת|לזוז|להספיק){_SOME} (?:עד |ב-?){_AT}|אוספ(?:ת|ים){_SOME} ב-?{_AT}|"
            rf"{_KIDS}{_SOME} עד {_AT}"),
    ("busy", rf"(?:(?:עובד|לומד)(?:ת|ים|ות)?|בעבודה|במשרד|בלימודים|בבסיס|במשמרת|בישיב(?:ה|ות)|בפגיש(?:ה|ות)|תפוס(?:ה|ים)?|עסוק(?:ה|ים)?|לא (?:יכול(?:ה|ים)?|פנוי(?:ה|ים)?|בבית|זמין|זמינ(?:ה|ים))|"
             rf"יש לי (?:עבודה|ישיבה|ישיבות|משמרת|לימודים|שיעור|פגישה|פגישות|קורס)){_SOME} עד {_AT}|"
             rf"(?:(?:מסיימ|גומר|משתחרר)(?:ת|ים|ות)|מסיים|גומר|משתחרר|אסיים|אתפנה|אשתחרר|מתפנ(?:ה|ית|ים)|(?:יוצא|חוזר|מגיע)(?:ת|ה|ים|ות)?(?: רק)? (?:הביתה|מה(?:עבודה|משרד|לימודים|בסיס))){_SOME} (?:רק )?ב-?{_AT}"),
    ("after", rf"אחרי {_AT}"),
    ("before", rf"(?:לפני|עד) {_AT}"),
)]
# "אתם פתוחים עד שמונה?" שואל על שעות הפתיחה, ולא מבקש חלון
_NOT_MINE = re.compile(r"(?<![א-ת])(?:(?:אתם|אתן|המקום|החנות|המשרד|הסטודיו|הצוות|הטכנאי(?:ם)?|המספרה|המסעדה|המרפאה|המטבח)(?: [א-ת]+){0,2}? )?(?:פתוח|סגור|עובד|פעיל|סוגר|פותח)(?:ים|ה|ות)(?![א-ת])")
_ROUTINES = [(re.compile(r"(?<![א-ת])(?:לפני|עד) ה?צהריי?ם(?![א-ת])"), (0, 12), "לפני הצהריים"), (re.compile(r"(?<![א-ת])לפני ה?עבודה(?![א-ת])"), (0, 9), "לפני העבודה"),
             (re.compile(r"(?<![א-ת])אחרי (?:שעות )?ה?עבודה(?![א-ת])"), (17, 22), "אחרי העבודה")]


def _hour_said(word: str, tail: str | None) -> float:
    h, _, m = word.partition(":")
    return (_HOURS.get(h) or int(h)) + int(m or 0) / 60 + {"וחצי": 0.5, "ורבע": 0.25}.get((tail or "").strip(), 0)


def _window(text: str) -> tuple[re.Match, When] | None:
    """"רק אחרי חמש" הוא חלון מחמש והלאה. מי שעובדת עד חמש תגיע רק חצי שעה אחר כך."""
    for pat, part, words in _ROUTINES:
        if m := pat.search(text):
            return m, When(part=part, window=words)
    for kind, pat in _WINDOWS:
        if not (m := pat.search(text)):
            continue
        clause = f"{re.split(r'[,.?!]', text[:m.start()])[-1]}{m[0]}{re.split(r'[,.?!]', text[m.end():])[0]}"
        if _NOT_MINE.search(clause) and not re.search(r"(?<![א-ת])(?:אני|אנחנו|בעלי|אשתי)(?![א-ת])", clause):
            return m, When()
        got = [g for g in m.groups() if g is not None]
        said: list[float] = []
        for g in got:                                          # כל שעה, ואחריה אולי "וחצי"
            if g.strip() in ("וחצי", "ורבע"):
                said[-1] += _hour_said("0", g)
            else:
                said.append(_hour_said(g, None))
        if any(h > 23.9 for h in said):
            continue
        day = next((rng for p, rng in _PARTS if re.search(p, text)), None)
        late = [h + 12 if h < 12 and (day and day[0] >= 12 or not day and (h < 8 or kind == "busy")) else h for h in said]
        guess = not day and all(h <= 12 for h in said) and kind != "busy"
        names = [f"{clock(int(h), round(h % 1 * 60), with_part=False)}" for h in late]
        end = "" if not day else {4: " בבוקר", 7: " בבוקר", 12: " בצהריים", 15: " אחר הצהריים", 17: " בערב", 18: " בערב", 20: " בלילה"}[day[0]]
        if kind == "between":
            a, b = late[0], late[1] + 12 if late[1] <= late[0] and late[1] < 12 else late[1]
            if b <= a:
                continue
            return m, When(part=(a, b + 0.01), window=f"ב{names[0]} או ב{names[1]}{end}" if " או " in m[0] else f"בין {names[0]} ל{names[1]}{end}", guess=guess and late == said)
        h, low, high = late[0], day[0] if day else 0, 12 if day and day[0] < 12 else 24
        if kind in ("after", "from", "busy"):
            words = f"מ{names[0]}{end} והלאה" if kind == "from" else f"אחרי {names[0]}{end}"
            return m, When(part=(h + {"after": 0.01, "from": 0, "busy": 0.5}[kind], max(high, 24 if h >= 12 else high)), window=words, guess=guess)
        return m, When(part=(low if low < h else 0, h), window=f"לפני {names[0]}{end}", guess=guess, out_by=kind == "out")
    return None


def _not_when(text: str) -> str:
    text = _NOWADAYS.sub(" ", AGO.sub(" ", text))
    return _MEAL.sub(" ", re.sub(_SINCE, " ", text) if len(text.split()) > 2 else text)


# "אני עובד בערבים": אז הוא לא פנוי, וזה לא מה שהוא מבקש
_BUSY_THEN = rx(r"(?:אני|אנחנו|בעלי|אשתי) (?:תמיד |רק |בדרך כלל |גם )?(?:עובדת?|עובדים|לומדת?|לומדים|עסוקה?|עסוקים) (?:רק |גם |כל יום )?ב(?:ערבים|ערב|בקרים|בוקר|לילות|לילה|צהריים|צהרי היום)(?![א-ת])")


def find_when(text: str, now: datetime, bare: bool = False) -> When:
    """``bare`` כשהסוכן זה עתה שאל על מועד, ואז גם "ראשון" לבד הוא יום. "הראשון" הוא האפשרות הראשונה, לא יום."""
    # "ובשבת?", "ומחר?": ההמשך של שאלה קודמת
    text = re.sub(rf"(^|[,.!?]\s*)ו(?=[בל]?(?:יום |ימי )?(?:{_DAY}|{'|'.join(_NEAR)}|{'|'.join(_HOURS)})(?![א-ת]))", r"\1", text)
    text = _SATURDAY_NIGHT.sub(" יום שבת בערב", _FRIDAY_NIGHT.sub(" יום שישי בערב", _FOR_SATURDAY.sub("ב", _not_when(text))))      # ערב שבת הוא יום שישי
    text = _BUSY_THEN.sub(" ", text)
    if far := _far(text, now):
        if part := next((rng for pat, rng in _PARTS if re.search(pat, text)), None) if far.hour is None else None:
            far.part = part                                  # "אחרי החגים, בערב"
        return far
    text = _A_COUNT.sub(" ", text)
    w = When()
    if span := _window(text):                                    # "אני עובדת עד חמש, אפשר בשש?": שעה מפורשת גוברת על החלון
        rest = f"{text[:span[0].start()]} {text[span[0].end():]}"
        exact = find_when(rest, now)
        if exact.hour is None or not span[1]:
            w, text, bare = span[1], rest, False
        else:
            return exact
    today = now.date()
    no = r"(?<!למה )(?:חוץ מ|מלבד |רק לא |לא (?:יכולה? |פנויה? |נוח לי |מסתדר לי |טוב לי )?)(?:[בל]-?)?"
    never: set[int] = set()

    def refuse(m: re.Match) -> str:
        never.update(_DAYS[d] if d in _DAYS else (today + timedelta(days=_NEAR[d])).weekday() for d in m.groups() if d)
        return " "
    text = re.sub(rf"{no}(?:יום |ימי )?({_DAY}|{'|'.join(_NEAR)})(?: (?:ו|או )(?:ב?יום )?({_DAY}))?(?![א-ת])", refuse, text)
    w.never = frozenset(never)
    if re.search(r"(?<![א-ת])(?:ל|ב)?מחרתיים", text):
        w.day = today + timedelta(days=2)
    elif re.search(r"(?<![א-ת])(?:ל|ב)?מחר(?![א-ת])", text):
        w.day = today + timedelta(days=1)
    elif re.search(r"(?<![א-ת])(?:ל|ב)?היום(?![א-ת])|(?<![א-ת])ל?ה(?:ערב|לילה)(?![א-ת])", text):      # "שולחן להערב"
        w.day = today
    next_week = bool(re.search(r"שבוע הבא|סופ\"?ש הבא", text))
    if next_week:
        w.week_offset = 1
    for pat, days in _GROUPS:
        if re.search(pat, text):
            w.days = frozenset(days)
            w.said = "ב" + re.sub(r"סופ\"?ש", "סוף השבוע", re.search(pat, text)[0].replace("סוך", "סוף"))
            if next_week:                      # "סוף שבוע הבא"
                w.said = re.sub(r" ה?שבוע$", " השבוע הבא", w.said)
    if m := re.search(rf"{'(?<![א-ת])(?:ב?יום |ב)?' if bare else '(?:יום|ימי|ימים|ב|(?<![א-ת])ל)'}\s?({_DAY}),? (?:ו|או )(?:[בל]?יום |[בל])?({_DAY})(?![א-ת])|(?<![א-ת])[בל]?(שישי)[ -](שבת)(?![א-ת])", text):
        two = [d for d in m.groups() if d]
        w.days, w.said = frozenset(_DAYS[d] for d in two), f"ביום {two[0]} או {two[1]}"
        text = text[:m.start()] + " " + text[m.end():]
    m = re.search(r"(?:יום|ימי)\s+(ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)|(?<![א-ת])ב?(שבת)(?! שלום)(?![א-ת])", text)
    if not m and bare:
        m = re.search(r"(?<![א-ת])ב?(ראשון|שני|שלישי|רביעי|חמישי|שישי)()(?![א-ת])", text)
    spoken = m and (m.group(1) or m.group(2)) or (m := _SPOKEN_DAY.search(text) or _FOR_DAY.search(text)) and next(d for d in m.groupdict().values() if d)
    if spoken and not w.day:
        target = _DAYS[spoken]
        delta = (target - today.weekday()) % 7
        if next_week:                          # השבוע בישראל מתחיל ביום ראשון
            to_sunday = (6 - today.weekday()) % 7 or 7
            delta = to_sunday + (target + 1) % 7
        elif delta == 0:
            delta = 7
        w.day = today + timedelta(days=delta)
        w.name = "" if next_week else "בשבת" if target == 5 else f"ביום {spoken}"
        w.week_offset = None
    m = re.search(r"ב-?(\d{1,2})[./](\d{1,2})(?!\d)", text)
    if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(1)) <= 31:
        try:
            d = date(today.year, int(m.group(2)), int(m.group(1)))
            w.day = d if d >= today else date(today.year + 1, d.month, d.day)
        except ValueError:
            pass
    if w.window:
        return w
    for pat, rng in _PARTS:
        if re.search(pat, text):
            w.part = rng
            break
    hour = minute = None
    m = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"(?<![א-ת])ו?(?:בשעה|לשעה|השעה|בסביבות|סביב|לקראת|משהו כמו|בערך ב|ב-?|ל-?)\s*(\d{1,2})"      # לא "הרצל 5" ולא "בשביל 5 אנשים"
                      r"(?![\d./:]|\s*(?:שקל|₪|אחוז|%|תשלומ|ימים|דק|שנים|חודשים|שבועות|פעמים|שיעור|איש|אנשים|סועד|חבר|ילד|מבוגר|נפש|מקומות|יחיד|זוג|נשים|בנות|בנים))", text)
        if m and 1 <= int(m.group(1)) <= 23:
            hour, minute = int(m.group(1)), 0
        else:
            names = "|".join(sorted(_HOURS, key=len, reverse=True))
            m = re.search(rf"(?:בשעה |לשעה |השעה |בסביבות |סביב |לקראת |משהו כמו |בערך ב?|(?<![א-ת])[בל])({names})(?![א-ת])(?!\s+(?:שקל|מאות|אלפים|דקות|שעות|ימים|פעמים|תשלומ))", text)
            if not m:                                              # "שלוש אחר הצהריים", בלי ב' לפני השעה
                m = re.search(rf"(?<![א-ת])(?<!שעה )(?<!פעם )({names})(?: וחצי| ורבע)? (?=בבוקר|בצהריי?ם|אחרי? ה?צהריי?ם|אחה\"צ|בערב|בלילה)", text)
            if not m and bare and len(text.split()) <= 5:          # "שבע" או "7", כתשובה ל"באיזו שעה?"
                m = re.search(rf"(?<![א-ת])({names})(?![א-ת])", text) or re.search(r"(?<!\d)(\d{1,2})(?![\d./:])", text)
            if m and (m.group(1) in _HOURS or 1 <= int(m.group(1)) <= 23):
                hour, minute = _HOURS.get(m.group(1)) or int(m.group(1)), 0
        if hour is not None:
            tail = text[m.end(1):m.end(1) + 12]
            minute = 30 if re.match(r"\s*וחצי", tail) else 15 if re.match(r"\s*ורבע", tail) else 0
    if hour is not None and hour <= 23:
        if hour < 12 and w.part and w.part[0] >= 12:
            hour += 12
        elif hour <= 7 and not w.part and ":" not in text:   # "בחמש" בשיחה עסקית הוא חמש אחר הצהריים
            hour, w.guess = hour + 12, True
        w.hour, w.minute = hour, minute or 0
    return w


# ---------------------------------------------------------------- מספרים במילים

_WORD_NUM = {**{k: int(v) for k, v in _DIGIT_WORDS.items()}, **_TENS_WORDS, "עשרה": 10, "מאה": 100, "מאתיים": 200,
             "אלף": 1000, "אלפיים": 2000, "שני": 2, "שתי": 2, "שלושת": 3, "ארבעת": 4, "חמשת": 5, "ששת": 6, "שבעת": 7,
             "שמונת": 8, "תשעת": 9, "עשרת": 10}


def number_words(text: str) -> list[float]:
    """כל המספרים במשפט, בספרות או במילים: "ארבע מאות ועשרים" ← 420, "חמישים ושניים וחצי" ← 52.5."""
    digits = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
    found: list[float] = []
    total = group = 0
    active = ranged = False

    def close() -> None:
        nonlocal total, group, active
        if active:
            found.append(float(total + group))
        total = group = 0
        active = False
    toks = re.findall(rf"[א-ת]+|{digits}|[^\sא-ת]", text)
    for i, tok in enumerate(toks):
        if tok[0].isdigit():                                 # לפי הסדר שבו נאמרו: "חמש שיחות ביום, טיפול 350"
            close()
            found.append(float(tok.replace(",", "")))
            continue
        w = tok
        if w not in _WORD_NUM and w not in ("מאות", "אלפים", "עשר", "עשרה") and w[:1] in "ובלכמהש" and \
                (w[1:] in _WORD_NUM or w[1:] in ("מאות", "אלפים")):
            if active and not w.startswith("ו"):
                close()
            w = w[1:]
        if w == "חצי" or w == "וחצי":
            if active:                                       # "אלפיים וחצי" זה 2,500, "שניים וחצי" זה 2.5
                group += 500 if tok == "וחצי" and total >= 1000 and not group else 0.5
            continue
        if w in ("מאות",) and active:
            if group >= 100 and 0 < group % 10 and not group % 100 // 10 and not toks[i - 1].startswith("ו"):      # "שלוש מאות חמש מאות" הוא טווח, ולא 305
                found.append(float(total + group - group % 10))
                total, group = 0, group % 10 * 100
            else:
                if ranged and found and found[-1] < 10 and group < 10:      # "שלוש ארבע מאות"
                    found[-1] *= 100
                group = group * 100 if group < 10 else group
        elif w in ("אלף", "אלפים") and active and group:
            if total >= 1000 and not toks[i - 1].startswith("ו"):      # "אלפיים שלושת אלפים"
                found.append(float(total))
                total = 0
            elif ranged and found and found[-1] < 1000:      # "ארבעים חמישים אלף": שניהם אלפים
                found[-1] *= 1000
            total, group = total + group * 1000, 0
        elif w in ("עשר", "עשרה") and active and 0 < group % 10 < 10 and group % 100 < 10 and toks[i - 1] in _WORD_NUM:
            group += 10
        elif w in _WORD_NUM:
            v = _WORD_NUM[w]
            if active and not tok.startswith("ו") and (v < 10 and (group % 10 or toks[i - 1] in ("עשר", "עשרה") and group == 10) or 10 <= v < 100 and group % 100 and not (v == 10 and group < 10) or 100 <= v < 1000 and group):
                close()
                ranged = True
            elif not active:
                ranged = False
            active = True
            if v >= 1000:
                total += v
            else:
                group += v
        else:
            close()
    close()
    return found
