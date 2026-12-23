"""זיהוי מין הלקוח מתוך מה שהוא אומר, והתאמת הפנייה אליו.

בעברית אין פנייה ניטרלית אמיתית: "אתה מעוניין" או "את מעוניינת". פנייה בלשון הלא נכונה היא
הטעות שהכי מסגירה בוט, ולכן המין נקבע רק מראיה בדברי הלקוח ("אני מחפשת") או מתיקון מפורש שלו.
"""

from __future__ import annotations

import re

from .numbers import FEM, MASC

# צורות הווה שנבדלות בכתב בין זכר לנקבה: (זכר, נקבה)
PAIRS = [tuple(p.split("/")) for p in """
מעוניין/מעוניינת צריך/צריכה מחפש/מחפשת יודע/יודעת חושב/חושבת בטוח/בטוחה גר/גרה עובד/עובדת
עסוק/עסוקה נשוי/נשואה גרוש/גרושה מתלבט/מתלבטת מתעניין/מתעניינת מבין/מבינה מוכן/מוכנה יכול/יכולה
מעדיף/מעדיפה אוהב/אוהבת זוכר/זוכרת שומע/שומעת מדבר/מדברת נוהג/נוהגת משלם/משלמת מקבל/מקבלת
מתקשר/מתקשרת מרגיש/מרגישה מסכים/מסכימה אומר/אומרת שואל/שואלת לומד/לומדת מתאמן/מתאמנת
חוזר/חוזרת נמצא/נמצאת יושב/יושבת מתכנן/מתכננת מבקש/מבקשת מתחיל/מתחילה מגיע/מגיעה עצבני/עצבנית
עייף/עייפה רגיל/רגילה מתעסק/מתעסקת מנהל/מנהלת סטודנט/סטודנטית חייל/חיילת פנסיונר/פנסיונרית
שכיר/שכירה עצמאי/עצמאית מטפל/מטפלת לקוח/לקוחה מנוי/מנויה מאוכזב/מאוכזבת מתוסכל/מתוסכלת
מודאג/מודאגת סקרן/סקרנית פתוח/פתוחה נוסע/נוסעת עומד/עומדת כועס/כועסת מתנצל/מתנצלת מחזיק/מחזיקה
סובל/סובלת מוכרח/מוכרחה חייב/חייבת זקוק/זקוקה מכיר/מכירה מסוגל/מסוגלת משתמש/משתמשת שמח/שמחה
בודק/בודקת רושם/רושמת מעביר/מעבירה מצטער/מצטערת שולח/שולחת ממליץ/ממליצה זמין/זמינה מזמין/מזמינה
מוזמן/מוזמנת מנסה/מנסה מחכה/מחכה סוגר/סוגרת קובע/קובעת מברר/מבררת ממתין/ממתינה מסתדר/מסתדרת
מתגורר/מתגוררת מאמין/מאמינה מציע/מציעה מודה/מודה מתכוון/מתכוונת הולך/הולכת אחראי/אחראית
""".split()]
_M = {m for m, f in PAIRS if m != f}
_F = {f for m, f in PAIRS if m != f}

_EXPLICIT_F = re.compile(r"אני (?:אישה|אשה|בת \d|בת (?:ה)?[א-ת]+)|(?:דבר|תדבר|דברי|תדברי|פנה|תפני|תפנה) אלי+ (?:בלשון )?(?:נקבה|כמו אישה)|אני לא (?:גבר|אדון)")
_EXPLICIT_M = re.compile(r"אני (?:גבר|בן \d)|(?:דבר|תדבר|דברי|תדברי|פנה|תפני|תפנה) אלי+ (?:בלשון )?זכר|אני לא (?:אישה|אשה|גברת)")

_WORD = re.compile(r"[א-ת'\"]+")
_ADVERBS = {"לא", "כן", "גם", "ממש", "מאוד", "עדיין", "כבר", "פשוט", "באמת", "רק", "די", "קצת", "כרגע",
            "עכשיו", "בדיוק", "תמיד", "בכלל", "יותר", "הכי", "ככה", "אפילו", "בעצם", "דווקא", "היום", "לגמרי",
            "כל", "הזמן", "אולי", "ו", "כזה", "כזאת", "פה", "שם", "לפעמים", "בסך", "הכול", "הכל"}

# פעלים וביטויים בגוף שני: כשהמין ידוע מתקנים את הפנייה גם אם מודל השפה התבלבל
_SECOND = dict(p.split("/") for p in """
תוכל/תוכלי תרצה/תרצי תגיד/תגידי תספר/תספרי תבוא/תבואי תהיה/תהיי תנסה/תנסי תראה/תראי תשמע/תשמעי
תקבל/תקבלי תשלם/תשלמי תחשוב/תחשבי תדע/תדעי תעדיף/תעדיפי תצטרך/תצטרכי תגיע/תגיעי תבחר/תבחרי
תחליט/תחליטי תרגיש/תרגישי תתקשר/תתקשרי תחזור/תחזרי תמצא/תמצאי תיהנה/תיהני תזכור/תזכרי
תשאל/תשאלי תבדוק/תבדקי תלחץ/תלחצי תכבה/תכבי תדליק/תדליקי תחבר/תחברי תנתק/תנתקי תפתח/תפתחי
בוא/בואי שמע/שמעי תן/תני קח/קחי ספר/ספרי אמור/אמרי חכה/חכי נסה/נסי לחץ/לחצי בדוק/בדקי
""".split())
_SECOND_F = {f: m for m, f in _SECOND.items()}
_PRESENT = {m: f for m, f in PAIRS if m != f}
_PRESENT_F = {f: m for m, f in _PRESENT.items()}
# מילים שמשמשות גם שם עצם או תואר, ולכן מתקנים אותן רק מיד אחרי "אתה/את"
_AMBIGUOUS = {"ספר", "קח", "לקוח", "מנוי", "מנהל", "חייל", "סטודנט", "פתוח", "שכיר", "עצמאי", "גר", "בטוח", "פנסיונר"}


def detect(text: str) -> str | None:
    """"m"/"f" אם הלקוח חשף את מינו במשפט, אחרת None."""
    if _EXPLICIT_F.search(text):
        return FEM
    if _EXPLICIT_M.search(text):
        return MASC
    words = _WORD.findall(text)
    votes = {MASC: 0, FEM: 0}
    for i, w in enumerate(words):
        if w not in ("אני", "ואני", "שאני", "כשאני", "אנוכי"):
            continue
        # מדלגים על תוארי פועל: "אני ממש לא מעוניינת"
        for w2 in words[i + 1:i + 6]:
            if w2 in _ADVERBS:
                continue
            if w2 in _F:
                votes[FEM] += 1
            elif w2 in _M:
                votes[MASC] += 1
            break
        # משפט חיווי ארוך: "אני כל היום יושבת", "אני אמא לשלושה"
        if len(words) > i + 1 and words[i + 1] in ("אמא", "סבתא"):
            votes[FEM] += 1
        if len(words) > i + 1 and words[i + 1] in ("אבא", "סבא"):
            votes[MASC] += 1
    # השמטת הכינוי: "לא מעוניינת, תודה", "צריכה לחשוב על זה"
    if not any(votes.values()):
        head = [w for w in words[:4] if w not in _ADVERBS]
        if head:   # רק כשהמילה הראשונה היא הצורה עצמה; "אשתי מעוניינת" או "היא צריכה" לא מעידות על הדובר
            if head[0] in _F - {"גרה", "מנהלת", "לקוחה"}:
                votes[FEM] += 1
            elif head[0] in _M - {"גר", "מנהל", "לקוח", "מנוי", "פתוח", "בטוח", "עצמאי", "חייב", "סטודנט"}:
                votes[MASC] += 1
    if votes[FEM] == votes[MASC]:
        return None
    return FEM if votes[FEM] > votes[MASC] else MASC


_PREP = {"אחרי", "לפני", "עם", "את", "של", "על", "בלי", "לגבי", "בגלל", "ליד", "מול", "אל", "אצל", "במקום", "בזמן", "כל", "ואת", "עד"}
_SKIP_BACK = {"שלך", "שלנו", "שלי", "שלו", "שלה", "שלכם", "גם", "לא", "כבר", "תמיד", "פשוט", "הזאת", "הזו", "עצמה", "כנראה", "בטח", "רק"}
_SHE = {"היא", "אשתך", "אשתו", "אישתך", "אמא", "אמך", "בתך", "זאת", "זו", "מישהי", "אחת"}


def _third_person(text: str, pos: int) -> bool:
    """"המדריכה תראה לך": תראה כאן היא נסתרת ולא פנייה ללקוח. אותן אותיות, משמעות אחרת."""
    clause = re.split(r"[,.!?:;–]", text[:pos])[-1]
    words = _WORD.findall(clause)
    while words and words[-1] in _SKIP_BACK:
        words.pop()
    if not words:
        return False
    w = re.sub(r"^(?:כש|ו|ש)(?=ה[א-ת]{3,})", "", words[-1])
    subject = w in _SHE or w.lstrip("וש") in _SHE or (len(w) > 3 and w[0] == "ה" and w[-1] in "הת")
    return subject and not (len(words) > 1 and words[-2] in _PREP)


def adapt(text: str, gender: str | None) -> str:
    """מתקן פנייה בגוף שני שלא תואמת למין הידוע של הלקוח."""
    if gender not in (MASC, FEM):
        return text
    if gender == FEM:
        text = re.sub(r"(?<![א-ת])([ושכ]|כש|ואם )?אתה(?![א-ת])", lambda m: (m.group(1) or "") + "את", text)
        second, present, pron = _SECOND, _PRESENT, "את"
    else:
        # "את" היא גם מילת יחס ("לראות את המקום"), ולכן מתקנים רק כשאחריה פועל בנקבה
        fem_after = "|".join(sorted(map(re.escape, _PRESENT_F), key=len, reverse=True))
        text = re.sub(rf"(?<![א-ת])([ושכ]|כש)?את(?=\s+(?:לא |גם |עדיין |בטח |כבר )?(?:{fem_after})(?![א-ת]))",
                      lambda m: (m.group(1) or "") + "אתה", text)
        second, present, pron = _SECOND_F, _PRESENT_F, "אתה"

    def verb(m: re.Match) -> str:
        pre, w = m.group(1) or "", m.group(2)
        return pre + second[w] if w in second and w not in _AMBIGUOUS and not _third_person(text, m.start()) else m.group(0)
    text = re.sub(r"(?<![א-ת])([שוכ]|כש)?([א-ת]{2,})(?![א-ת])", verb, text)

    def after_pronoun(m: re.Match) -> str:
        w = m.group(3)
        return m.group(1) + m.group(2) + present.get(w, second.get(w, w))
    skip = r"(?:(?:לא|גם|עדיין|בטח|כבר|ממש|יותר|הכי|באמת|כרגע) )*"
    return re.sub(rf"((?<![א-ת])(?:[ושכ]|כש)?{pron} )({skip})([א-ת]+)", after_pronoun, text)


# פעלים שבתחילת משפט, בלי "אני", אומר הסוכן על עצמו: "מבינה אותך", "רושמת לי"
_AGENT_VERBS = {"מבין", "שומע", "בודק", "רושם", "מעביר", "מצטער", "שולח", "ממליץ", "מציע", "מתנצל", "שמח", "מאמין", "מסכים", "מברר"}
_AGENT_VERBS |= {_PRESENT[v] for v in _AGENT_VERBS}


def adapt_self(text: str, agent: str) -> str:
    """הסוכן מדבר על עצמו בלשון אחת לאורך כל השיחה: "אני מבינה" ולא "אני מבין"."""
    table = _PRESENT if agent == FEM else _PRESENT_F
    skip = r"(?:(?:לא|גם|כן|ממש|בהחלט|לגמרי|פשוט|כבר|עדיין) )*"
    text = re.sub(rf"((?<![א-ת])ו?ש?אני {skip})([א-ת]+)", lambda m: m.group(1) + table.get(m.group(2), m.group(2)), text)
    if text.rstrip().endswith("?"):
        return text
    return re.sub(r"(^|[.!]\s+)((?:(?:אז|כן|אוקיי|בטח|בסדר|לגמרי|ממש)[, ]+)?)([א-ת]+)(?=[ ,.!]|$)",
                  lambda m: m[1] + m[2] + (table.get(m[3], m[3]) if m[3] in _AGENT_VERBS else m[3]), text)


def _plural(verb: str) -> str:
    """"מחפש" ← "מחפשים", "תרצי" ← "תרצו"."""
    if verb in _SECOND_F:
        return verb[:-1] + "ו"
    if verb in _SECOND:
        return _SECOND[verb][:-1] + "ו"
    verb = _PRESENT_F.get(verb, verb)
    verb = verb[:-1] if verb.endswith("ה") else verb.translate(str.maketrans("ךםןףץ", "כמנפצ"))
    return verb + "ים"


_NEUTRAL = [(re.compile(p), r) for p, r in [
    (r"(?<![א-ת])(?:האם )?(ש?)(?:אתה יכול|את יכולה|תוכלי?) (?=ל[א-ת])", r"\1אפשר "),
    (r"(?<![א-ת])(?:האם )?(ש?)(?:אתה רוצה|את רוצה|תרצ[הי]) (?=ל[א-ת])", r"\1מתאים לך "),
    (r"(?<![א-ת])(ש?)(?:אתה רוצה|את רוצה|תרצ[הי])(?![א-ת])", r"\1מתאים לך"),
    (r"(?<![א-ת])(?:אתה צריך|את צריכה) (?=ל[א-ת])", "צריך "),
    (r"(?<![א-ת])(?:בוא|בואי) (?=נ[א-ת])", "בואו "),
]]


def neutral(text: str) -> str:
    """מין הלקוח לא ידוע: ניסוח שמתאים לכולם. "תרצה לקבוע?" ← "מתאים לך לקבוע?", ומה שנשאר עובר ללשון רבים."""
    for rx, to in _NEUTRAL:
        text = rx.sub(lambda m, to=to, text=text: m.group(0) if _third_person(text, m.start()) else m.expand(to), text)
    fem = "|".join(sorted(map(re.escape, _PRESENT_F), key=len, reverse=True))
    masc = "|".join(sorted(map(re.escape, _PRESENT), key=len, reverse=True))
    skip = r"((?:(?:לא|גם|עדיין|בטח|כבר|ממש|יותר|הכי|באמת|כרגע) )*)"
    text = re.sub(rf"(?<![א-ת])([ושכ]|כש)?(?:אתה {skip}({masc})|את {skip}({fem}))(?![א-ת])",
                  lambda m: f"{m[1] or ''}אתם {m[2] or m[4] or ''}{_plural(m[3] or m[5])}", text)
    text = re.sub(r"(?<![א-ת])([ושכ]|כש)?אתה(?![א-ת])", lambda m: (m[1] or "") + "אתם", text)

    def verb(m: re.Match) -> str:
        w = m.group(2)
        ours = (w in _SECOND or w in _SECOND_F) and w not in _AMBIGUOUS and not _third_person(text, m.start())
        return (m.group(1) or "") + _plural(w) if ours else m.group(0)
    # רק צורות עתיד (ת...) וציווי חד משמעי; "ספר" או "לחץ" יכולים להיות שמות עצם
    return re.sub(r"(?<![א-ת])([שוכ]|כש)?(ת[א-ת]{2,}|בואי?|שמעי|תני|קחי|ספרי|חכי|נסי|לחצי|בדקי)(?![א-ת])", verb, text)
