"""הפיכת טקסט כתוב לטקסט שאפשר להקריא.

מנוע דיבור מקריא את מה שכתוב, ולא את מה שהתכוונו. "149 ₪", "054-1234567" ו"מעוניין/ת"
נשמעים רע אם לא הופכים אותם קודם למילים. כל מה שהסוכן אומר עובר כאן לפני הסינתזה.
"""

from __future__ import annotations

import re
import unicodedata

from .nouns import noun_gender
from .numbers import (FEM, MASC, cardinal, clock, counted, day_part, decimal, money, ordinal,
                      spell_digits)

_BIDI = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2190-\u21FF\u2B00-\u2BFF\uFE0F]")
_STAGE = re.compile(r"\*(?!\d)[^*\n]{1,60}\*|\([^()\n]{0,80}\)|\[[^\[\]\n]{0,80}\]")

_MONTHS = ["", "ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט",
           "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
_MONTH_RE = "|".join(_MONTHS[1:])
_WEEKDAY = {"א": "ראשון", "ב": "שני", "ג": "שלישי", "ד": "רביעי", "ה": "חמישי", "ו": "שישי"}

# קיצורים נפוצים. מפתחות אחרי נרמול הגרשיים ל-" ול-'
_ABBREV = {
    'ש"ח': "שקלים", 'אחה"צ': "אחר הצהריים", 'לפנה"צ': "לפני הצהריים", 'עו"ד': "עורך דין",
    'ד"ר': "דוקטור", 'ארה"ב': "ארצות הברית", 'ראשל"צ': "ראשון לציון", 'ת"א': "תל אביב",
    'ת"ז': "תעודת זהות", 'ע"י': "על ידי", 'ע"פ': "על פי", 'עפ"י': "על פי", 'ע"מ': "על מנת",
    'בד"כ': "בדרך כלל", 'סה"כ': "סך הכול", 'כ"א': "כל אחד", 'עמ"נ': "על מנת", 'בע"ה': "בעזרת השם",
    'חו"ל': "חוץ לארץ", 'דו"ח': "דוח", 'מ"ר': "מטר רבוע", 'ק"מ': "קילומטר", 'ק"ג': "קילו",
    'ס"מ': "סנטימטר", 'מ"מ': "מילימטר", 'קמ"ש': "קילומטר לשעה", 'כ"ס': "כרטיס", 'א"א': "אי אפשר",
    'לק"י': "לק", 'הנ"ל': "הנזכר לעיל", 'בימ"ש': "בית משפט", 'ביה"ס': "בית הספר", 'בי"ס': "בית ספר",
    "וכו'": "וכולי", "וכד'": "וכדומה", "מס'": "מספר", "טל'": "טלפון", "דק'": "דקות", "שע'": "שעות",
    "עמ'": "עמוד", "רח'": "רחוב", "שד'": "שדרות", "גב'": "גברת", "פרופ'": "פרופסור", "חב'": "חברת",
    # ראשי תיבות שנקראים כמילה. נשארים כמו שהם, ורק מוגנים מהתאמה חלקית ("מ" + "ע"מ")
    'מע"מ': 'מע"מ', 'בע"מ': 'בע"מ',
}
_ABBREV_RE = re.compile(
    r"(?<![\wא-ת])([ובלכמשה]?)(" + "|".join(sorted((re.escape(k) for k in _ABBREV), key=len, reverse=True))
    + r")(?![\wא-ת])")

# מילים לועזיות שהמודל עלול לכתוב באנגלית. מנועים בלי הגייה אנגלית היו מדלגים עליהן
_LATIN = {
    "whatsapp": "ווטסאפ", "info": "אינפו", "office": "אופיס", "gmail": "ג'ימייל", "sms": "אס אם אס", "email": "מייל", "e-mail": "מייל", "mail": "מייל",
    "online": "אונליין", "wifi": "וויי פיי", "wi-fi": "וויי פיי", "zoom": "זום", "google": "גוגל",
    "facebook": "פייסבוק", "instagram": "אינסטגרם", "waze": "ווייז", "bit": "ביט", "paybox": "פייבוקס",
    "iphone": "אייפון", "android": "אנדרואיד", "apple": "אפל", "samsung": "סמסונג", "youtube": "יוטיוב",
    "netflix": "נטפליקס", "router": "ראוטר", "ok": "אוקיי", "okay": "אוקיי", "vip": "וי איי פי",
    "crm": "סי אר אם", "app": "אפליקציה", "demo": "דמו", "led": "לד", "usb": "יו אס בי", "tv": "טי וי",
    "gb": "ג'יגה", "mb": "מגה", "mbps": "מגה", "gbps": "ג'יגה", "pdf": "פי די אף", "qr": "קיו אר",
    "ai": "איי איי", "spa": "ספא", "sim": "סים", "esim": "אי סים", "bluetooth": "בלוטות'",
    "inverter": "אינוורטר", "premium": "פרימיום", "pro": "פרו", "basic": "בייסיק", "plus": "פלוס",
}
_LETTERS = {"a": "איי", "b": "בי", "c": "סי", "d": "די", "e": "אי", "f": "אף", "g": "ג'י", "h": "אייץ'",
            "i": "איי", "j": "ג'יי", "k": "קיי", "l": "אל", "m": "אם", "n": "אן", "o": "או", "p": "פי",
            "q": "קיו", "r": "אר", "s": "אס", "t": "טי", "u": "יו", "v": "וי", "w": "דאבל יו",
            "x": "איקס", "y": "וואי", "z": "זד"}

_FINALS = {"ם": "מ", "ן": "נ", "ץ": "צ", "ף": "פ", "ך": "כ"}
_PRE = "[ובלכמשה]"           # אות שימוש שמוצמדת למספר: ב-5, ל-12, מ-9
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"


def clean(text: str) -> str:
    """הסרת כל מה שלא אומרים בקול: עיצוב, אימוג'י, הוראות בימוי וסימני כיווניות."""
    text = unicodedata.normalize("NFC", text)
    text = _BIDI.sub("", text)
    text = text.translate(str.maketrans({"״": '"', "“": '"', "”": '"', "„": '"', "׳": "'", "’": "'",
                                         "‘": "'", "´": "'", "`": "'", "־": "-", "–": " - ", "—": " - ",
                                         "…": "...", "\u00a0": " ", "•": " "}))
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = _STAGE.sub(" ", text)
    text = _EMOJI.sub("", text)
    text = re.sub(r"^\s*(?:#+|>|\d+[.)]|-)\s+", "", text, flags=re.M)
    text = re.sub(r"\*(?!\d)|[_#~|<>{}\\]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- מין

def resolve_gender_slashes(text: str, gender: str | None) -> str:
    """"מעוניין/ת", "את/ה", "אתה/את" — בוחר צורה אחת לפי מין הלקוח.

    אי אפשר לומר לוכסן בקול. כשהמין לא ידוע נבחרת צורת הזכר, שהיא ברירת המחדל בעברית.
    """
    female = gender == FEM

    def pronoun(m: re.Match) -> str:
        return m.group(1) + ("את" if female else "אתה")
    text = re.sub(r"(?<![א-ת])([ושכ]?)(?:את/ה|אתה/את|את/אתה)(?![א-ת])", pronoun, text)

    def whole(m: re.Match) -> str:
        a, b = m.group(1), m.group(2)
        fem_first = a[-1] in "ית" and b[-1] not in "ית"
        masc, fem = (b, a) if fem_first else (a, b)
        return fem if female else masc

    def suffix(m: re.Match) -> str:
        base, suf = m.group(1), m.group(2)
        if not female:
            return base
        if suf in ("ת", "ית", "ה", "י") and base[-1] in _FINALS:
            base = base[:-1] + _FINALS[base[-1]]
        if base.endswith("ה") and suf in "תה":   # רוצה/ת, עושה/ה: בכתב הצורות זהות
            return base
        return base + suf
    text = re.sub(r"(?<![א-ת])([א-ת]{2,})/(ית|ת|ה|י)(?![א-ת])", suffix, text)
    # שתי מילים שלמות עם שורש משותף: "בוא/בואי", "רוצה/רוצה", "אדוני/גברתי"
    text = re.sub(r"(?<![א-ת])([א-ת]{2,})/([א-ת]{2,})(?![א-ת/])",
                  lambda m: whole(m) if m.group(1)[:2] == m.group(2)[:2] else f"{m.group(1)} או {m.group(2)}", text)
    return text


# ---------------------------------------------------------------- מספרים

def _to_int(s: str) -> int:
    return int(s.replace(",", ""))


def _amount(s: str) -> tuple[int, str]:
    s = s.replace(",", "")
    whole, _, frac = s.partition(".")
    return int(whole), frac


def _money(num: str) -> str:
    whole, frac = _amount(num)
    if frac and len(frac) <= 2 and frac.rstrip("0"):
        return money(whole, int(frac.ljust(2, "0")))
    return money(whole)


def _phone(m: re.Match) -> str:
    digits, pre = re.sub(r"\D", "", m.group(0)), m.group("pre") or ""
    if digits.startswith("972"):
        digits = "0" + digits[3:]
    if digits.startswith(("1700", "1800", "1801", "1599")):
        head = "אחת " + cardinal(int(digits[1:4]), FEM)
        rest = digits[4:]
        return head + ", " + ", ".join(spell_digits(rest[i:i + 3]) for i in range(0, len(rest), 3))
    area = 3 if len(digits) == 10 else 2
    body = digits[area:]
    groups = [digits[:area], body[:3], body[3:]]
    return pre + ", ".join(spell_digits(g) for g in groups if g)


def _star(m: re.Match) -> str:
    d = m.group(1)
    if len(d) == 4 and d[0] != "0" and d[2] != "0":
        return f"כוכבית {cardinal(int(d[:2]), FEM)}, {cardinal(int(d[2:]), FEM)}"
    return "כוכבית " + spell_digits(d)


def _time(h: str, mi: str, part: bool) -> str:
    return clock(int(h), int(mi), with_part=part)


_HAS_PART = re.compile(r"^\s*(?:בבוקר|בצהריים|בצהרים|אחר הצהריים|אחרי הצהריים|בערב|בלילה|לפנות)")


def _times(text: str) -> str:
    t = r"([01]?\d|2[0-3]):([0-5]\d)"

    def rng(m: re.Match) -> str:
        pre = (m.group(1) or "").replace("-", "")
        a, b = (int(m.group(2)), int(m.group(3))), (int(m.group(4)), int(m.group(5)))
        start = clock(*a, with_part=day_part(a[0]) != day_part(b[0]))
        return f"{'מ' if pre in ('', 'מ') else pre}{start} עד {clock(*b, with_part=True)}"
    text = re.sub(rf"(?<![\w\d:])(?:בין )?([מב]-?)?{t}\s*(?:-|עד|ל-)\s*{t}(?![\d:])", rng, text)

    def one(m: re.Match) -> str:
        pre = (m.group(1) or "").rstrip("-")
        tail = m.string[m.end():]
        return pre + _time(m.group(2), m.group(3), part=not _HAS_PART.match(tail))
    return re.sub(rf"(?<![\d:])({_PRE}-?)?{t}(?![\d:])", one, text)


def _dates(text: str) -> str:
    def full(m: re.Match) -> str:
        pre = (m.group(1) or "").rstrip("-")
        d, mo, y = int(m.group(2)), int(m.group(3)), m.group(4)
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        out = f"{pre}{cardinal(d, MASC)} ב{_MONTHS[mo]}"
        if y:
            out += " " + cardinal(int(y) + (2000 if len(y) == 2 else 0), FEM)
        return out
    text = re.sub(rf"(?<![\d./])({_PRE}-?)?(\d{{1,2}})[./](\d{{1,2}})[./](\d{{4}}|\d{{2}})(?![\d./]*\d)", full, text)
    # תאריך בלי שנה: בלוכסן זה תאריך, עם נקודה רק אם לפניו אות שימוש או "יום/תאריך" (אחרת זה שבר עשרוני)
    text = re.sub(rf"(?<![\d./])({_PRE}-?)?(\d{{1,2}})/(\d{{1,2}})()(?![\d/])", full, text)
    text = re.sub(r"(?<![\d.])((?:ב)-)(\d{1,2})\.(\d{1,2})()(?![\d.]|\s*(?:%|אחוז|שקל|₪))", full, text)
    text = re.sub(rf"(?<![\d.])({_PRE}-?)?(\d{{1,2}})(?=(?:\s+(?:ל|ב)(?:{_MONTH_RE}|חודש)(?![א-ת])))",
                  lambda m: (m.group(1) or "").rstrip("-")
                  + (ordinal if (m.group(1) or "").startswith("ה") else cardinal)(int(m.group(2)), MASC), text)
    return text


def _weekdays(text: str) -> str:
    """"ימים א'-ה'" ו"יום ג'" — ימי השבוע נכתבים באות ונאמרים במילה."""
    def rng(m: re.Match) -> str:
        return f"{m.group(1)} {_WEEKDAY[m.group(2)]} עד {_WEEKDAY[m.group(3)]}"
    text = re.sub(r"((?:ב)?(?:ימים|ימי|יום))\s+([א-ו])'?\s*(?:-|עד)\s*([א-ו])'?(?![א-ת'])", rng, text)
    text = re.sub(r"(?<![א-ת\w])([א-ו])'\s*-\s*([א-ו])'(?![א-ת])",
                  lambda m: f"{_WEEKDAY[m.group(1)]} עד {_WEEKDAY[m.group(2)]}", text)
    return re.sub(r"((?:[בלמוה])?(?:יום))\s+([א-ו])'(?![א-ת])", lambda m: f"{m.group(1)} {_WEEKDAY[m.group(2)]}", text)


def _numbers(text: str) -> str:
    money_word = r"(?:₪|שקלים חדשים|שקלים|שקל)(?![א-ת])"

    def pre_of(m: re.Match) -> str:
        return (m.group("p") or "").rstrip("-")

    def money_range(m: re.Match) -> str:
        a, b = _amount(m.group("a"))[0], _amount(m.group("b"))[0]
        return f"{pre_of(m)}{cardinal(a, MASC)} עד {money(b)}"
    text = re.sub(rf"(?<![\d.,])(?P<p>{_PRE}-?)?(?P<a>{_NUM})\s*-\s*(?P<b>{_NUM})\s*{money_word}", money_range, text)
    text = re.sub(rf"(?<![\d.,])(?P<p>{_PRE}-?)?(?P<a>{_NUM})\s*{money_word}", lambda m: pre_of(m) + _money(m.group("a")), text)
    text = re.sub(rf"(?<![\d.,])(?P<p>{_PRE}-?)?₪(?P<a>{_NUM})", lambda m: pre_of(m) + _money(m.group("a")), text)
    text = re.sub(rf"(?<![\d.,])(?P<p>{_PRE}-?)?\$\s?(?P<a>{_NUM})|(?P<a2>{_NUM})\s?\$",
                  lambda m: pre_of(m) + f"{counted(_amount(m.group('a') or m.group('a2'))[0], MASC)} דולר", text)

    def percent(m: re.Match) -> str:
        whole, frac = _amount(m.group("a"))
        n = decimal(whole, frac, MASC) if frac else cardinal(whole, MASC)
        return f"{pre_of(m)}{n if (whole, frac) != (1, '') else 'אחוז'}" + ("" if (whole, frac) == (1, "") else " אחוז") + \
            (" אחד" if (whole, frac) == (1, "") else "")
    text = re.sub(rf"(?<![\d.,])(?P<p>{_PRE}-?)?(?P<a>{_NUM})\s?(?:%|אחוזים|אחוז)(?![א-ת])", percent, text)

    def ranged(m: re.Match) -> str:
        noun = m.group("n") or ""
        g = noun_gender(noun) or FEM
        a, b = _to_int(m.group("a")), _to_int(m.group("b"))
        return f"{pre_of(m)}{cardinal(a, g)} עד {counted(b, g) if noun else cardinal(b, g)}"
    text = re.sub(rf"(?<![\d.,\w])(?P<p>{_PRE}-?)?(?P<a>\d+)\s*-\s*(?P<b>\d+)(?![\d.,:\-]*\d)(?=(?:\s+(?P<n>[א-ת'\"]+))?)", ranged, text)

    def plain(m: re.Match) -> str:
        pre, raw, noun = pre_of(m), m.group("a"), m.group("n") or ""
        digits = raw.replace(",", "")
        if "." not in raw and (len(digits) >= 7 and "," not in raw and not digits.endswith("000")
                               or (digits[0] == "0" and len(digits) > 1)):
            return pre + spell_digits(digits, 3)
        whole, frac = _amount(raw)
        g = noun_gender(noun)
        if frac:
            return pre + decimal(whole, frac, g or MASC)
        if noun and whole == 1 and g:           # "חודש אחד", לא "אחד חודש" — הסדר מתהפך
            return pre + "\x00" + ("אחד" if g == MASC else "אחת")
        if pre.endswith("ה") and noun == "" and 1 <= whole <= 10:
            return pre + ordinal(whole, MASC)
        definite = noun.startswith("ה") and noun_gender(noun[1:]) is not None
        return pre + (counted(whole, g, definite) if g else cardinal(whole, FEM))
    text = re.sub(rf"(?<![\d.,A-Za-z])(?P<p>(?<![א-ת]){_PRE}-?)?(?P<a>{_NUM})(?![\dA-Za-z]|[.,]\d)(?=(?:\s+(?P<n>[א-ת'\"]+))?)", plain, text)
    return re.sub(r"\x00(אחד|אחת)\s+([א-ת'\"]+)", r"\2 \1", text)


# ---------------------------------------------------------------- לועזית וסמלים

def _latin(text: str, keep_unknown: bool) -> str:
    def email(m: re.Match) -> str:
        def part(s: str) -> str:
            return " נקודה ".join(_LATIN.get(p.lower(), p) for p in s.split("."))
        host = m.group(2).lower().replace("co.il", "קו.איי-אל").replace(".com", ".קום").replace(".org", ".אורג")
        return f"{part(m.group(1))} שטרודל {part(host).replace('-', ' ')}"
    text = re.sub(r"([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)", email, text)
    text = re.sub(r"(?:https?://)?(?:www\.)?([\w-]+)\.co\.il\b", r"\1 נקודה קו נקודה איי אל", text)
    text = re.sub(r"(?:https?://)?(?:www\.)?([\w-]+)\.com\b", r"\1 נקודה קום", text)
    def word(m: re.Match) -> str:
        w = m.group(0)
        if w.lower() in _LATIN:
            return _LATIN[w.lower()]
        if w.isupper() and len(w) <= 4:
            return " ".join(_LETTERS[c.lower()] for c in w)
        return w if keep_unknown else " ".join(_LETTERS.get(c, "") for c in w.lower()).strip()
    return re.sub(r"[A-Za-z]+(?:-[A-Za-z]+)*", word, text)


def to_speech(text: str, listener: str | None = None, lexicon: dict[str, str] | None = None,
              keep_latin: bool = True) -> str:
    """הטקסט כפי שיוקרא בקול.

    ``listener`` הוא מין הלקוח ("m"/"f"), ``lexicon`` מילון הגייה של העסק (שם מותג לכתיב שנקרא נכון),
    ו-``keep_latin`` משאיר מילים לועזיות לא מוכרות למנוע שיודע להגות אנגלית.
    """
    text = clean(text)
    for src, dst in sorted((lexicon or {}).items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"(?<![\wא-ת]){re.escape(src)}(?![\wא-ת])", dst, text, flags=re.I)
    text = resolve_gender_slashes(text, listener)
    text = re.sub(r"(?<!\d)24/7(?!\d)", "עשרים וארבע שבע", text)
    text = re.sub(r"(?<![\w])([2-6])G(?!\w)", lambda m: "דור " + cardinal(int(m.group(1)), FEM), text)
    text = _weekdays(text)
    # שקלים לפני הקיצורים, כדי ש"149 ש"ח" יטופל ככסף ולא כמספר ומילה
    text = re.sub(r'(?<=\d)\s*ש"ח', " ₪", text)
    text = _ABBREV_RE.sub(lambda m: _ABBREV.get(m.group(0)) or m.group(1) + _ABBREV[m.group(2)], text)
    text = re.sub(r"(?<![\d*])\*(\d{3,5})(?!\d)", _star, text)
    text = re.sub(rf"(?<!\d)(?<!\d-)(?:(?P<pre>(?<![א-ת]){_PRE})-)?(?:\+972[- ]?|0)(?:5\d|7\d|[23489])[- ]?\d{{3}}[- ]?\d{{4}}(?!\d)|(?<!\d)1-?(?:700|800|801|599)-?\d{{3}}-?\d{{3}}(?!\d)", _phone, text)
    text = _times(text)
    text = _dates(text)
    text = _numbers(text)
    text = _latin(text, keep_latin)
    text = text.replace("&", " ו").replace("+", " פלוס ").replace("=", " שווה ").replace("@", " שטרודל ").replace("₪", " שקלים ")
    text = re.sub(r"(?<=[א-ת])/(?=[א-ת])", " או ", text)
    # מקף בין מילים נשמע כהפסקה; מקף בתוך מילה ("אי-אפשר") הוא רווח
    text = re.sub(r"\s-+\s", ", ", text)
    text = re.sub(r"(?<=[א-ת])-(?=[א-ת])", " ", text)
    text = re.sub(r"\.{2,}", ",", text)
    text = re.sub(r"\s+([,.!?:;])", r"\1", text)
    text = re.sub(r"([,.!?:;])(?:\s*[,;:])+", r"\1", text)
    text = re.sub(r"([!?])[!?.]+", r"\1", text)
    # פסיק בסוף נשאר: הוא מה שגורם למנוע להמשיך את הנגינה ולא לסיים משפט
    return re.sub(r"\s+", " ", text).lstrip(" ,;:-").rstrip(" ;:-")
