"""מה יש אצל העסק ומה אין: "אתם עושים גם איפור?", "יש לכם תספורת לילדים?".

מודל קטן עונה על זה "בטח" גם כשאין לו מושג, והלקוח מגיע ומתאכזב. לכן מה שכתוב נענה מיד ב"כן",
ומה שלא כתוב נאמר ביושר, עם הדבר הקרוב שכן יש, והשאלה נרשמת לבעל העסק.
"""

from __future__ import annotations

import re

from ...hebrew.parse import find_when, number_words
from ...hebrew.patterns import rx
from ..business import Product
from ..catalog import mentions
from ..knowledge import _FRAME, _LIGHT, stem, suited, tokens
from ..plan import Plan
from .pricelist import _ENDS

_BY_THE_WAY = r"(?: גם| בכלל| אולי| במקרה| פה| שם| כאן| אצלכם| אצלך| איזה| איזשהו| איזושהי| סוג של| את)*"
_TRADE = (r"(?:מתקינ|מתקנ|קונ|משכיר|מלמד|מטפל|מנק|מצלמ|בונ|צובע|מספר|גוזר|מחליפ|מרכיב|מוביל|מאמנ|אופ|מבשל|מייצר|מדפיס|תופר|מארגנ|בודק|מייבא|מייעצ|מלוו|מבטח|מתווכ|מאלפ|מגדל|משפצ|"
          r"מאחסנ|מעצב|מקעקע|עוקר|מיישר|מלבינ|מחברי?|מפרק|משדרג|ממירי?|מכייל|משווק|מפיק|מנהל)(?:ים|ות)")
_DO_THEY = rx(rf"(?:(?:אתם|אתן){_BY_THE_WAY} (?P<verb>{_TRADE})|(?:אתם|אתן|את|אתה){_BY_THE_WAY} (?:עושים|עושות|עושה|מוכרים|מוכרות|מוכרת?|מציעים|מציעות|מציעה?|מחזיקים|מגישים|מכינים)|יש (?:לכם|לכן|אצלכם|אצלך|לך)|אצלכם יש|"
              rf"(?:אפשר|ניתן)(?: גם)? (?:לעשות|לקנות|להזמין|לאכול|לשתות|למצוא)(?= .*(?:אצלכם|אצלך|פה|שם|כאן|גם)| גם)){_BY_THE_WAY} (?P<what>[^?.!,;]+)")
# "יש לכם תור?", "אתם עושים הנחות?", "יש לכם ניסיון?": לא דבר שמוכרים
_NOT_GOODS = rx(r"^(?:תורי?(?:ם)?|מקום|מקומות|זמן|פנוי|פנויה|הנחות?|מבצעים?|ניסיון|המלצות|ביקורות|סניף|סניפים|אתר|מספר|טלפון|כתובת|מייל|ווטסאפ|וואטסאפ|אינסטגרם|פייסבוק|"
                r"קשר|קשרים|בעיה|שאלה|שאלות|רעיון|מושג|אחריות|חשבונית|קבלה|זה|את זה|אותו|אותה|מה|עוד|משהו|מישהו|מישהי|אפשרות|דרך|פתרון|כאלה|כזה|כוונה|לעשות|לקבל|להציע|לומר|להגיד|לתת|לעזור|לבדוק|לשלוח|לחזור|להתקשר|להיות|להמליץ)(?![א-ת])")
_ALL_KINDS = set(tokens("שירות שירותים דבר דברים כל מיני סוג סוגים כזה כזאת כאלה טוב טובה טובים יפה יפים חדש חדשה חדשים מיוחד מיוחדת מיוחדים"))      # לא אומר על מה שאלו
_NO = rx(r"(?<![א-ת])(?:ו|ש)?(?:אין|לא|בלי|ללא|חוץ מ)")
# "המחיר תלוי באורך השיער?", "זה משתנה לפי הגודל?"
_DEPENDS = rx(r"(?:תלוי|תלויה|משתנה|משתנים|נקבע|נקבעת)(?: (?:גם|אולי|בעצם|רק|קצת|אצלכם))* (?:לפי|על פי|בין)? ?(?P<what>ב?ה?[א-ת]+(?: [א-ת]+){0,3})\s*\?")


# "כמה זמן זה לוקח?", "וכמה זה עולה?": שואל על מה שדיברנו עליו הרגע, בלי לומר את שמו
_THAT = rx(r"(?<![א-ת])(?:זה|הוא|היא|לוקח|לוקחת|עולה|נמשך|נמשכת)(?![א-ת])")

# "הבת שלי רוצה ללמוד אנגלית", בבית ספר שיש בו רק עיצוב
_LEARN = rx(r"(?<![א-ת])(?:(?:ללמוד|קורס|חוג)(?: (?:של|על|את))? (?:ב|ל)?|(?:שיעורי|לימודי) |שיעורים ב)(?P<what>[א-ת]{3,}(?: [א-ת]{3,})?)")
_NO_SUBJECT = set(tokens("משהו כאן אצלכם איך כמה ערב בוקר מתחילים מתקדמים ילדים ילד נוער מבוגרים פרטי פרטיים פרטים קבוצתי ניסיון היכרות השלמה חדש ראשון בערב בבוקר מקצוע תחום גם מעניין קצר ארוך רציני שבועי בזום אונליין דיגיטלי מקוון בשביל כי עם לבד"))


def _bones(name: str) -> str:
    """השם בלי ו' ובלי י', כדי ש"צובעים" ו"צבע", "מחליפים" ו"החלפת" ייפגשו."""
    return re.sub("[ויא]", "", name).translate(str.maketrans("ךםןףץ", "כמנפצ"))


class Range:
    def _asked_for(self, text: str) -> tuple[str, list[str]]:
        """"אתם עושים גם איפור לכלות?" -> ("איפור לכלות", המילים שאומרות משהו). ריק כשלא שאל אם יש משהו."""
        if not (m := _DO_THEY.search(text)):
            return "", []
        what = re.sub(r"(?: גם| אצלכם| אצלך| פה| כאן| שם| במקרה| בכלל)+$", "", _ENDS.sub("", f" {m['what']} ").strip(" -\"'"))
        if not what or _NOT_GOODS.search(what) or len(what.split()) > 4:
            return "", []
        return what, [w for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}", what) if (t := tokens(w)) and not number_words(w) and t[0] not in _ALL_KINDS]

    def _thing(self, text: str, answer: str) -> str:
        """הדבר שהוא שאל עליו ושאנחנו עושים, כשהוא לא במחירון: "טסט". אחרי זה לא שואלים אותו "מה צריך לעשות באוטו?"."""
        what, words = self._asked_for(text)
        if not words or _NO.match(answer) or self._is_usual(text) or any(x.sure for x in mentions(self.b.products, what)):
            return ""
        return what

    def _that_too(self, text: str) -> str:
        """"אתם מוכרים טאבלטים?" "אברר." "וכמה זה עולה?": שואל על הטאבלט, ולא על המחירון."""
        s = self.s
        if not s.unlisted or s.turn - s.about_at > 1 or not _THAT.search(text) or set(tokens(text)) - _FRAME - _LIGHT:
            return ""
        s.about_at = s.turn
        return self._unknown(f"{text.strip(' ?.!')} {s.unlisted}?", self.line("that_too"))

    def _about_it(self, text: str) -> str:
        s = self.s
        if not s.about or s.turn - s.about_at > 2 or not _THAT.search(text) or set(tokens(text)) - _FRAME - _LIGHT:
            return text
        return f"{text.strip(' ?.!')} {s.about}?"

    def _do_you_do(self, text: str, sig: set[str]) -> str:
        s = self.s
        what, words = self._asked_for(text)
        if not words or s.waiting or s.mode not in ("", "sales", "service") or s.leaving or sig & {"cancel", "vacancy", "problem", "discount", "promo"} \
                or find_when(text, self.now()) or self._needs(text):
            return ""
        if p := next((x.one for x in mentions(self.b.products, what) if x.one and x.sure and not self._leftover(what, x) and not self._for_others(what, x.one)), None):
            return self._yes_we_do(p)
        if (known := self._it_says(words)) and len(known.split()) > 3:      # שם של מוצר הוא לא תשובה
            return self.fill(known if _NO.search(known) or known.startswith("כן") else f"כן, {known}")
        if all(self._it_says([w]) for w in words):           # כל מילה כתובה, אבל לא ביחד. מי שמחבר הוא המודל, עם מה שכתוב לפניו
            return ""
        kin = [p for p in self.b.products if not p.addon and {stem(w) for w in words} & set(tokens(p.name))]
        s.unlisted, s.about_at, s.about = what, s.turn, ""
        said = self.line("not_sure_we_do") if _DO_THEY.search(text)["verb"] else self.line("not_on_the_list", what=what)
        return self._unknown(text, said, f"יש {self._just_names(kin[:3])}." if kin else "")

    def _other_subject(self, text: str, sig: set[str]) -> Plan | None:
        """רוצה ללמוד משהו שלא כתוב שמלמדים. אומרים את זה מיד, עם מה שכן יש, ולא ממליצים לו על קורס אחר."""
        s = self.s
        if s.mode not in ("", "sales", "service") or s.waiting or s.unlisted or not self.b.products or sig & {"cancel", "problem", "price_question"} or not (m := _LEARN.search(text)):
            return None
        words = [w for w in m["what"].split() if (t := tokens(w)) and t[0] not in _NO_SUBJECT and t[0] not in _ALL_KINDS and not number_words(w)]
        if not words or words[0] != m["what"].split()[0] or find_when(m["what"], self.now()) or self._needs(text) or any(self._it_says([w]) for w in words) or any(x.one for x in mentions(self.b.products, m["what"])):
            return None
        s.mode, s.stage = "sales", "discover"
        s.unlisted, s.about_at, s.about = words[0], s.turn, ""
        own = [p for p in self.b.products if not p.addon][:3]
        return Plan(scripted=self._unknown(text, self.line("not_on_the_list", what=words[0]), f"יש {self._just_names(own)}."), open=True)

    def _another_job(self, text: str, p: Product) -> str:
        """"אתם צובעים גברים?" במספרה שיש בה "תספורת גברים" ו"צבע שורשים": הפועל שייך לשירות אחד, והשם לאחר. לא אומרים "כן"."""
        if not (m := _DO_THEY.search(text)) or not m["verb"]:
            return ""
        root = _bones(re.sub(r"(?:ים|ות)$", "", m["verb"]))[-3:]
        other = next((x for x in self.b.products if len(root) == 3 and root in _bones(x.name)), None)
        if not other or root in _bones(p.name):
            return ""
        return self._unknown(text, self.line("not_sure_we_do"), f"יש {self._just_names([other, p])}.")

    def _price_of_it(self, text: str) -> str:
        """"אתם עושים פן?" "כן." "כמה זה עולה?": המחיר של הפן, ואם הוא לא כתוב אומרים את זה. לא מחיר של משהו אחר."""
        s, asked = self.s, self._about_it(text)
        if asked == text:
            return ""
        if "₪" in (own := self._told_topic(s.about, set())):      # "תספורת לילד": "כן, מגיל שנתיים, וזה עולה 60 ₪"
            return self._once(suited("כמה זה עולה?", own), text)
        told = self._price_told(asked)
        if told and set(tokens(s.about)) & set(tokens(told)):
            return self._once(told, text)
        return self._unknown(asked, self.line("topic_unknown", about=f"המחיר של {s.about}"))

    def _yes_we_do(self, p: Product) -> str:
        """"אתם עושים תספורת גברים?": כן, והמחיר. מי ששאל על דבר אחד כבר לא נשאל מה הוא מחפש."""
        s = self.s
        s.focus = p.id
        if p.minutes and self.b.goal == "book" and s.mode in ("", "sales", "service") and not s.client and s.stage in ("open", "answer", "discover") and "sales" in self.b.modes:
            s.mode, s.stage, s.pitched = "sales", "match", s.pitched + 1
        return f"כן, {p.spoken}."

    def _it_says(self, words: list[str]) -> str:
        """המשפט שבו העסק כתב על כל זה. מילה קצרה חייבת להופיע כמו שהיא: "פן" הוא לא "פנים"."""
        def there(w: str, x: str) -> bool:
            return bool(re.search(rf"(?<![א-ת])[ושהבלכמ]{{0,2}}{re.escape(w)}(?![א-ת])", x)) if len(w) <= 3 else stem(w) in tokens(x)
        b = self.b
        lines = [*re.split(r"(?<=[.!?])\s+", f"{b.pitch} {b.about}"), *self._sentences(), *(p.details for p in b.products)]
        names = [f"{b.name} {b.category} {b.area} {b.calendar.get('what', '')}", *(f"{p.name} {p.fits} {' '.join(p.match)}" for p in b.products)] if len(words) == 1 else []
        return next((f"{x.strip().rstrip('.!')}." for x in (*lines, *names) if x and all(there(w, x) for w in words)), "")

    @staticmethod
    def _just_names(products: list[Product]) -> str:
        names = [p.name for p in products]
        return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} ו{names[-1]}"

    def _price_depends(self, text: str) -> str:
        """"המחיר תלוי באורך השיער?": מה שכתוב על זה. מחירון הוא לא תשובה."""
        if not (m := _DEPENDS.search(text)):
            return ""
        what = re.sub(r"^ב(?=[א-ת]{3})", "", m["what"].strip())
        words = [w for w in re.findall(r"[א-ת]{2,}", what) if tokens(w)]
        known = self.know.answer(text) or words and self._it_says(words)
        return self.fill(known) if known else self._unknown(text, self.line("topic_unknown", about=what))
