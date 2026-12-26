"""מילים של מי שמדבר, חזרה אליו. עובד על כל נושא, גם כזה שאף אחד לא כתב עליו תשובה.

``mirror``  "הכיסא שלו לידי ריק" ← "הכיסא שלו לידך ריק."
``choose``  "לדבר איתו או לעבור דירה?" ← "הייתי מתחיל בלדבר איתו."
``script``  "קבלן צריך פיגום למחר. מה אתה אומר לו?" ← מה אומרים לקבלן, ומה נרשם לבעל העסק.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..hebrew.patterns import rx

_SWAP = {"אני": "אתה", "אנחנו": "אתם", "שלי": "שלך", "שלנו": "שלכם", "לי": "לך", "לנו": "לכם", "אותי": "אותך", "אותנו": "אתכם", "איתי": "איתך",
         "איתנו": "איתכם", "אצלי": "אצלך", "אצלנו": "אצלכם", "לידי": "לידך", "בי": "בך", "ממני": "ממך", "עליי": "עליך", "עלי": "עליך", "אליי": "אליך",
         "אלי": "אליך", "בשבילי": "בשבילך", "אשתי": "אשתך", "בעלי": "בעלך", "אחותי": "אחותך", "אחי": "אחיך", "בתי": "בתך", "אמי": "אמא שלך", "חבריי": "החברים שלך"}
_PREFIX = re.compile(r"^([וש]|כש|וש)(?=[א-ת]{2,})")
_THIRD = {"הוא", "היא", "הם", "הן", "זה", "אתה", "את", "אתם"}
_PAST = re.compile(r"^[א-ת]{2,}תי$")
_FUTURE = re.compile(r"^א[א-ת]{2,}$")
_NEVER = rx(r"שאלתי|אמרתי|ענית|אמרת|שואל אותך|אתה|את|אתם|תגידי?|תשמעי?|תקשיבי?|תראי?|דניאל|לא יודעת?|יודעת? מה|בקיצור|טוב|עזוב|עזבי|נו|אחי|סתם|כן|לא משנה|רובוט|תוכנה|מחשב|קוראים לי|שמי|לא רוצה|תודה|ביי|מה|מי|איך|איזה|איזו|למה|כמה|מתי|עסק|בדיחה|מספר|פעם (?:שלישית|שנייה)|באמת|בעצם|לא (?:הבנתי|רציתי|ביקשתי|ביקשת)|אני צריכה?|תענה|תעני|יגיד|מת(?:ה|ו)?|נפטר(?:ה|ו)?|סרטן|להתאבד|למות")
_WEAK_START = {"אבל", "כי", "אז", "גם", "רק", "עם", "של", "את", "או", "אם", "ואז", "וגם", "כמו", "על", "אל", "עד", "מאז", "שום", "כל"}
_FILLER = re.compile(r"^(?:(?:וואלה|וואי|יאללה|אוף|אז|אבל|כי|ואז|בעצם|האמת|תאמין לי|אתה יודע(?: מה)?|את יודעת|אתה מבין|את מבינה|שמע|תשמע|ח{3,}[א-ת]*|רגע)[ ,]+)+|^(?:השתנה|קרה|מרגישה?|חשבתי|אמרו|יצא)? ?ש(?=(?:אני|אנחנו|אשתי|אמא|אבא|הוא|היא|הם|יש|אין|בסוף|ה[א-ת]{3,}) )")


def turn(phrase: str) -> str:
    """מגוף ראשון לגוף שני: "אני עולה מדרגה" ← "אתה עולה מדרגה". ריק כשלא בטוח שזה יצא עברית."""
    out, words = [], phrase.split()
    for i, w in enumerate(words):
        p = _PREFIX.match(w)
        head, bare = (p[1], w[p.end():]) if p and w not in _SWAP and w[p.end():] in _SWAP else ("", w)
        if bare in _SWAP:
            out.append(head + _SWAP[bare])
        elif _PAST.match(w) and w not in ("אמיתי", "בעייתי", "חברתי", "חוויתי", "ביתי", "מתי", "שתי", "לשתי", "אשתי"):
            out.append(w[:-1])                               # הלכתי ← הלכת
        elif i and words[i - 1] == "אני" and _FUTURE.match(w) and w[-1] not in "ףםןץך" and w not in ("אוהב", "אוכל", "אומר", "אוהבת", "אופה", "אוסף"):
            return ""                                        # "אני אלך": עתיד, ולא הופכים אותו בלי לטעות
        elif re.search(r"[א-ת]{2,}נו$", w) and w not in ("אינו", "ממנו", "איננו"):
            return ""
        else:
            out.append(w)
    return " ".join(out)


class Echo:
    def __init__(self, texts: list[str]):
        self.often = Counter(w for t in texts for w in set(re.findall(r"[א-ת]{2,}", t)))
        self.all = max(1, len(texts))

    def rare(self, word: str) -> float:
        """כמה המילה מיוחדת. "גרעינים" כן, "היום" לא."""
        word = re.sub(r"^[והבלמשכ](?=[א-ת]{3,})", "", word) if not self.often[word] else word
        return math.log(self.all / (1 + self.often[word]))

    def mirror(self, text: str) -> str:
        """שתיים עד שש מילים ממה שאמר, הכי מיוחדות והכי קרובות לסוף. ריק אם אין מה לתפוס."""
        best, told = 0.0, ""
        parts = [p for s in re.split(r"(?<=[.!?])\s*", text) if not s.rstrip().endswith("?") for p in re.split(r"[,.!]\s*", s)]
        parts = [p.strip() for p in parts if p.strip()]
        for k, part in enumerate(parts):
            part = re.sub(r"\s+(?:רגע|נו|אחי|חמוד|כזה|ככה|אגב)$", "", _FILLER.sub("", part + " ").strip())
            for cut in self._cuts(part.split()):
                phrase = " ".join(cut)
                if _NEVER.search(phrase) or not (said := turn(phrase)):
                    continue
                worth = [self.rare(w) for w in cut if len(w) > 2]
                if not worth or max(worth) < 4.5:
                    continue
                score = sum(sorted(worth)[-2:]) - 0.35 * abs(len(cut) - 4) + 0.6 * k / len(parts)
                if score > best:
                    best, told = score, said
        return told

    @staticmethod
    def _cuts(words: list[str]):
        if 2 <= len(words) <= 6 and words[0] not in _WEAK_START and words[0] not in ("זה", "זאת", "בוא", "בואי") and not re.match(r"ת[א-ת]+", words[0]) and not (words[0] == "אני" and len(words) == 2):
            yield words
        for i in range(max(1, len(words) - 5), len(words) - 1):      # רק זנב של משפט, ורק ממקום שמשפט באמת יכול להתחיל בו
            w = words[i]
            if words[i - 1] in ("ואז", "אז", "כי", "אבל", "ש", "היום") or w in ("בלי", "עם", "אחרי") and len(words) - i >= 2:
                yield words[i:]


_CHOICE = re.compile(r"(?<![א-ת])(ל[א-ת]{2,}(?: [א-ת\"']+){0,4}?),? או (ל[א-ת]{2,}(?: [א-ת\"']+){0,4}|לא)\s*\?")
_OPINION = rx(r"מה (?:אתה|את) (?:אומרת?|חושבת?|מציעה?|היית עושה)|מה דעתך|כן או לא|שווה(?: לי)?|כדאי(?: לי)?|רעיון טוב|נראה לך")
_RISKY = rx(r"תרופ(?:ה|ות)|כדור(?:ים)?|רופאה?|ניתוח|להתגרש|להתאבד|להשקיע|הלוואה|משכנתא|מניות|קריפטו|לתבוע|עורך דין|להפסיק|לעזוב|להתפטר|להרביץ|נשק|לשתות|לנהוג|הריון|עסק|טלפון|לקוח(?:ות)?|מחיר|לקנות אותך|להצביע|ביבי|ממשלה")
AGREED = (
    "כן. חשבת על זה עד הסוף, וזה כבר אומר לי שאתה רוצה. לך על זה.",
    "אני בעד. ואם זה לא ילך, לפחות יהיה לך סיפור.",
    "הייתי עושה את זה. מה עוד מחזיק אותך?",
)


def choose(text: str, used: dict) -> str:
    """שאלו אותו מה דעתו. חבר טוב בוחר צד, ולא אומר שאין לו מושג."""
    if _RISKY.search(text) or _WHAT_TELL.search(text) or len(text.split()) > 40:
        return ""
    tail = " ".join(re.split(r"(?<=[.!?])\s+", text)[-2:])
    if m := _CHOICE.search(tail):
        first, second = turn(m[1]), turn(m[2])
        if first and second and not used.get("choose"):
            used["choose"] = 1
            return f"הייתי מתחיל ב{first}. " + ("ואם זה לא עובד, תמיד אפשר לעצור." if second == "לא" else f"{second}, תמיד אפשר גם אחר כך.")
        return ""
    if (_OPINION.search(tail) or re.search(r"(?:^|[.!?]\s+)ל[א-ת]{3,}\?", text)) and len(text.split()) >= 5 and (n := used.get("agree", 0)) < len(AGREED):
        used["agree"] = n + 1
        return AGREED[n]
    return ""


_TO_THEM = r"(?:לו|לה|להם|להן|איתו|איתה|איתם|לאחד כזה|ללקוח|ללקוחה)"
_WHAT_TELL = rx(rf"מה (?:אתה|את|היית|תגידי?|תעשי?|תעני?|עושים|אומרים|עונים)(?: (?:אומרת?|עושה|עונה|תגידי?|תעשי?|תעני?|מגידה?))? {_TO_THEM}|{_TO_THEM} מה (?:אתה|את) (?:אומרת?|עושה)|איך (?:אתה|את) (?:עונה|מדברת?|מטפלת?) (?:{_TO_THEM}|בזה|בו|בה)|תן לי דוגמה (?:מה|איך)")
_WHAT_DO = re.compile(r"מה (?:אתה|את) עושה\s*\?*\s*$")
_CALLS = rx(r"מתקשר(?:ת|ים|ות)?|צריכ(?:ה|ים|ות)?|שואל(?:ת|ים|ות)?|רוצ(?:ה|ים|ות)|מחפש(?:ת|ים|ות)?|בפאניקה|צועק(?:ת)?|לחוצ(?:ה)?|כועס(?:ת)?")
_PANIC = rx(r"פאניקה|בוכה|לחוצה?|צועקת?|בלחץ|ברח(?:ה)?|דחוף|עכשיו|מיד|לבד|נתקעה?|תקועה?|מפחדת?|כועסת?|עצבני(?:ת)?|בלילה")
_ANYONE = rx(r"לקוחה?|הורה|אמא|אבא|קבלן|עורך דין|מישהו|מישהי|בן אדם|אישה|זוג|בחור(?:ה)?|חולה|אורח(?:ים|ת)?|סטודנט(?:ית)?|מנהלת?|בת של|בן של")
SCRIPTS = (
    ("אני אומר ככה: הגעת למקום הנכון, אני כותב הכול ומעביר לו עכשיו. מה השם, ולמתי זה צריך להיות?", "ואצלך מחכה: {}. זה מספיק לך כדי לחזור אליו מוכן?"),
    ("קודם אני שואל עוד שאלה אחת, זאת שאתה תמיד שואל. אחר כך שם, טלפון, ומתי נוח לחזור.", "אתה פותח את זה ורואה: {}. מה השאלה הראשונה שאתה היית שואל שם?"),
)
CALMLY = ("קודם מרגיע: אני כאן, ואני לא מנתק. אחר כך שם, טלפון ומה קרה, ואם הגדרת לי שזה דחוף, אני מנסה להשיג אותך.", "ואצלך כתוב: {}. איזה מקרה היית רוצה שיעיר אותך, ואיזה יחכה לבוקר?")


def script(text: str, used: dict) -> str:
    """בעל העסק מתאר מי מתקשר, ושואל מה אומרים לו. עונים עם מה שהוא תיאר, ולא עם "אני עונה לטלפון של העסק"."""
    if not (_WHAT_TELL.search(text) or _WHAT_DO.search(text) and _CALLS.search(text)):
        return ""
    kept, them = [], False
    for part in re.split(r"[.!?,]\s*", text):
        part = re.sub(r"^(?:נגיד|נניח|למשל|אז|אבל|ואם|אם|טוב|אוקיי|תגיד לי|תגיד)\s+(?:ש(?=[א-ת]))?", "", part.strip())
        if not part or _WHAT_TELL.search(part) or _WHAT_DO.search(part) or re.search(r"(?<![א-ת])(?:אני|אתה|את|תגידי?|משפט אחד|אמרתי|שאלתי|פעם|נעזוב|עזוב|סולח|מושבים|וואי)(?![א-ת])", part):
            continue
        them = them or bool(_CALLS.search(part) or _ANYONE.search(part))
        if not them:                                         # "סוסים!! נו באמת. הורה מתקשר...": מתחילים מהמתקשר
            continue
        part = re.sub(r"\s*(?<![א-ת])(?:ש)?מתקשר(?:ת|ים|ות)?(?: (?:אליי|אלי|אלינו|אצלי))?(?![א-ת])", "", " " + part).strip()
        if len(part) > 2:
            kept.append(turn(part) or part)
    facts = ", ".join(kept)
    if re.search(r"מאות|אלף|שקל|מחיר|יקר|הנחה", facts):     # על מחיר יש תשובות משלו
        return ""
    if not 3 <= len(facts.split()) <= 18 or "{" in facts:
        return ""
    if _PANIC.search(text) and not used.get("script:calm"):
        used["script:calm"], (say, note) = 1, CALMLY
    elif (n := used.get("script", 0)) < len(SCRIPTS):
        used["script"], (say, note) = n + 1, SCRIPTS[n]
    else:
        return ""
    return f"{say} {note.format(facts)}"


def frame(said: str, kind: int, used: dict) -> str:
    """מה מוסיפים אחרי שחזרנו על מה שאמר. ``kind``: 0 קשה, 1 טוב, 2 סתם סיפור."""
    n = used.get(f"frame:{kind}", 0)
    if not said or n >= len(FRAMES[kind]):
        return ""
    used[f"frame:{kind}"] = n + 1
    return FRAMES[kind][n].format(said)


FRAMES = (
    ("{}. אוף, זה לא קל.", "{}. ומי יודע מזה חוץ ממני?", "{}. אני שומע אותך.", "{}. וזה חוזר אליך גם בלילה?"),
    ("{}! איזה יופי.", "{}. חחח, אני כבר רואה את זה.", "{}! נו, ומה אמרו מסביב?", "{}. דברים כאלה שווים הכול."),
    ("{}. נו, ספר לי.", "{}. ומה עבר לך בראש?", "{}. אני רואה את זה מול העיניים.", "{}? ואז מה?", "{}. וואלה, לא הייתי מנחש."),
)
ECHO_LINES = (*AGREED, *(line for line, _ in SCRIPTS), CALMLY[0])
