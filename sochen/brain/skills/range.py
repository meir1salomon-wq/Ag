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
from ..knowledge import stem, tokens
from .pricelist import _ENDS

_BY_THE_WAY = r"(?: גם| בכלל| אולי| במקרה| פה| שם| כאן| אצלכם| אצלך| איזה| איזשהו| איזושהי| סוג של| את)*"
_DO_THEY = rx(rf"(?:(?:אתם|אתן|את|אתה){_BY_THE_WAY} (?:עושים|עושות|עושה|מוכרים|מוכרות|מוכרת?|מציעים|מציעות|מציעה?|מחזיקים|מגישים|מכינים)|יש (?:לכם|לכן|אצלכם|אצלך|לך)|אצלכם יש|"
              rf"(?:אפשר|ניתן)(?: גם)? (?:לעשות|לקנות|להזמין|לאכול|לשתות|למצוא)(?= .*(?:אצלכם|אצלך|פה|שם|כאן|גם)| גם)){_BY_THE_WAY} (?P<what>[^?.!,;]+)")
# "יש לכם תור?", "אתם עושים הנחות?", "יש לכם ניסיון?": לא דבר שמוכרים
_NOT_GOODS = rx(r"^(?:תורי?(?:ם)?|מקום|מקומות|זמן|פנוי|פנויה|הנחות?|מבצעים?|ניסיון|המלצות|ביקורות|סניף|סניפים|אתר|מספר|טלפון|כתובת|מייל|ווטסאפ|וואטסאפ|אינסטגרם|פייסבוק|"
                r"קשר|קשרים|בעיה|שאלה|שאלות|רעיון|מושג|אחריות|חשבונית|קבלה|זה|את זה|אותו|אותה|מה|עוד|משהו|מישהו|מישהי|אפשרות|דרך|פתרון|כאלה|כזה|כוונה|לעשות|לקבל|להציע|לומר|להגיד|לתת|לעזור|לבדוק|לשלוח|לחזור|להתקשר|להיות|להמליץ)(?![א-ת])")
_ALL_KINDS = set(tokens("שירות שירותים דבר דברים כל מיני סוג סוגים מוצר מוצרים כזה כזאת כאלה טוב טובה טובים יפה יפים חדש חדשה חדשים מיוחד מיוחדת מיוחדים"))      # לא אומר על מה שאלו
_NO = rx(r"(?<![א-ת])(?:ו|ש)?(?:אין|לא|בלי|ללא|חוץ מ)")
# "המחיר תלוי באורך השיער?", "זה משתנה לפי הגודל?"
_DEPENDS = rx(r"(?:תלוי|תלויה|משתנה|משתנים|נקבע|נקבעת)(?: (?:גם|אולי|בעצם|רק|קצת|אצלכם))* (?:לפי|על פי|בין)? ?(?P<what>ב?ה?[א-ת]+(?: [א-ת]+){0,3})\s*\?")


class Range:
    def _do_you_do(self, text: str, sig: set[str]) -> str:
        s, m = self.s, _DO_THEY.search(text)
        if not m or s.waiting or s.mode not in ("", "sales", "service") or s.leaving or sig & {"cancel", "vacancy", "problem", "discount", "promo"} \
                or find_when(text, self.now()) or self._needs(text):
            return ""
        what = re.sub(r"(?: גם| אצלכם| אצלך| פה| כאן| שם| במקרה| בכלל)+$", "", _ENDS.sub("", f" {m['what']} ").strip(" -\"'"))
        if not what or _NOT_GOODS.search(what) or len(what.split()) > 4:
            return ""
        words = [w for w in re.findall(r"[א-ת]{2,}|[A-Za-z]{2,}", what) if (t := tokens(w)) and not number_words(w) and t[0] not in _ALL_KINDS]
        if not words:
            return ""
        if p := next((x.one for x in mentions(self.b.products, what) if x.one and x.sure and not self._leftover(what, x)), None):
            return self._yes_we_do(p)
        if (known := self._it_says(words)) and len(known.split()) > 3:      # שם של מוצר הוא לא תשובה
            return self.fill(known if _NO.search(known) or known.startswith("כן") else f"כן, {known}")
        if all(self._it_says([w]) for w in words):           # כל מילה כתובה, אבל לא ביחד. מי שמחבר הוא המודל, עם מה שכתוב לפניו
            return ""
        kin = [p for p in self.b.products if not p.addon and {stem(w) for w in words} & set(tokens(p.name))]
        return self._unknown(text, self.line("not_on_the_list", what=what), f"יש {self._just_names(kin[:3])}." if kin else "")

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
        names = [f"{b.name} {b.category} {b.area}", *(f"{p.name} {p.fits} {' '.join(p.match)}" for p in b.products)] if len(words) == 1 else []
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
