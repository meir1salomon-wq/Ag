"""עובדה קצרה שהלקוח מוסיף בלי ששאלו: "היא בת שבע", "מאזדה 3, 2019", "ברמת גן", "זה מקרין לרגל".

לא מתעלמים ממנה, ולא מחכים למודל שיגיד עליה משהו: חוזרים עליה במילה, שידע ששמענו, רושמים אותה,
וממשיכים בדיוק מהמקום שבו היינו.
"""

from __future__ import annotations

from typing import NamedTuple

from ...hebrew.parse import AGO, find_when
from ...hebrew.patterns import rx
from ...hebrew.places import place_in
from ..calendar import when_phrase
from ..discovery import CARS, NUMBER, SAID, TROUBLE, WRONG
from ..plan import Plan
from .company import for_people, how_many
from .pricelist import often

_HALF = r"(?: וחצי| ורבע)?"
_AGE = rx(rf"(?<![א-ת])(?:בת|בן|בני) (?:{NUMBER}|חצי שנה|חצי|שנה|שנתיים|חודש|חודשיים|שבועיים)(?: ו(?:{NUMBER}))?{_HALF}(?: (?:שנים|שנה|חודשים|שבועות|ימים))?{_HALF}(?![א-ת])")
_SHORT = [_AGE, rx(rf"(?:{CARS})(?: (?:\d{{1,4}}(?!\d)|(?!שלי|שלנו|שלו|שלה|משנת|של|עם|ישנה?|חדשה?)[א-ת']{{3,}}))?"),
          rx(rf"(?:דירת |בית של )?{NUMBER}{_HALF} (?:חדרים|מטר|מטרים)|קומה (?:[א-ת]+|\d+)|קומת קרקע"),
          rx(rf"{NUMBER} (?:אנשים|איש|נפשות|ילדים|סועדים|אורחים|מוזמנים|עובדים|מבוגרים|משתמשים)")]
_ABOUT_HIM = ("size", "people", "year", "car", "animal", "event", "budget", "nights")
_HEAVY = {"life:loss", "life:hard", "life:split", "life:reserve", "mood:sad", "mood:angry"}      # על זה לא אומרים "רשמתי"
_MORE = rx(r"(?:מ)?(?:אחרי|לפני) (?:ה)?(?:לידה|ניתוח|תאונה|שיפוץ|חתונה)|ב?היריון|ב?הריון|לא מחוסנת?|מחוסנת?|מסורסת?|מעוקרת?|מקרינה? ל|"
           r"(?<![א-ת])(?:יש|אין|בלי) (?:(?:לי|לנו|לו|לה|שם|פה|שום|הרבה|קצת|עם) )*(?:מעלית|מדרגות|חניה|גינה|מרפסת|ילדים|כלב|חתול|ניסיון|עבר)(?![א-ת])")
_LASTS = rx(rf"(?:(?:זה|כבר|גרתי|גרנו|עבדתי|היה|ככה|שם|בערך|איזה|כמעט) )+(?:{NUMBER} )?(?:יומיים|ימים|שבוע|שבועיים|שבועות|חודש|חודשיים|חודשים|שנה|שנתיים|שנים)(?![א-ת])")
_ELSE = rx(r"(?<![א-ת])(?:מישהו|מישהי|משהו אחר|מקום אחר|חברה אחרת|חבר(?:ה|ות|ים)? שלי)(?![א-ת])")      # "חברה שלי הולכת למקום ברמת גן": לא עליו
_QUIET = {"yes", "problem", "item", "when", "existing", "request", "sounds_ok", "visit_have", "vacancy", "upgrade"}


class Fact(NamedTuple):
    echo: str                  # החלק הקצר שאפשר לחזור עליו: "היא בת שבע, לברדורית" ← "בת שבע"
    sure: bool                 # זה כל מה שנאמר, ואין כאן גם מהלך אחר


def fact(text: str) -> Fact | None:
    """עובדה על המקרה שלו, או None: "ברמת גן", "מאתמול בלילה", "אחרי לידה"."""
    if _ELSE.search(text):
        return None
    long = len(text.split())
    echo = place_in(text) or next((m[0].strip(" ,.") for p in _SHORT if (m := p.search(text))), "")
    if echo:
        return Fact(echo, len(echo.split()) * 3 >= long)
    if AGO.search(text) or _MORE.search(text) or _LASTS.search(text) or WRONG.search(text) or often(text):
        return Fact("", long <= 6)
    if any(SAID[k].search(text) for k in _ABOUT_HIM):
        return Fact("", long <= 5)
    return Fact("", False) if TROUBLE.search(text) else None


_FOR_KIN = rx(r"(?<![א-ת])ל[א-ת]+(?= של(?:י|נו)\W*$|\W*$)")      # "לאמא שלי" ← "לאמא"


class Facts:
    _dated = False             # שאלנו עכשיו "לאיזה תאריך זה?", ולכן "מחר" הוא תשובה ולא בקשה לתור

    def _fact(self, text: str, sig: set[str], dates: bool = False, plain: bool = False) -> str | None:
        """מה אומרים על עובדה שהלקוח הוסיף. None כשאין כאן עובדה, וריק כשהתגובה כבר תיאמר לבד (_react).

        ``plain``: רק עובדה ולא סיפור. "אני יושבת עשר שעות מול מחשב" ראוי לתגובה של ממש, ולא ל"רשמתי".
        """
        s, long = self.s, len(text.split())
        if "?" in text or long > 14 or sig & _HEAVY or {x for x in sig if not x.startswith(("life:", "mood:"))} - _QUIET:
            return None
        found = fact(text)
        when = find_when(text, self.now()) if dates or self._dated else None
        dated = bool(when and (when.day or when.days or when.week_offset))
        if not (found and found.sure or dated) and self._unclear(sig):
            return None                                     # אולי הוא התקדם או היסס, ולא רק סיפר
        there, echo = bool(found), found.echo if found else ""
        if plain and not self._dated and (long > 9 if echo else long > 5 and not (self.fixes and WRONG.search(text))):
            return None
        if dated:
            there, echo = True, when_phrase(when, self.now())
        if not there:
            return None
        told = text.strip(" .,!")
        if all(told != a.strip(" .,!") for _, a in s.learned):
            s.learned.append(("עוד פרט", told))
        if s.booking_id:
            self.store.update_booking(s.booking_id, note=self._note())
        if self._moment(sig):
            return ""
        if self.fixes and WRONG.search(text) and not s.tries.get("poor"):
            return self._poor_you("wrong", text, sig)
        return self.line("noted_echo", it=echo) if echo else self.line("noted_fact")

    def _also_told(self, text: str, sig: set[str]) -> str | None:
        """ביקשנו שם או טלפון, והוא הוסיף עוד משהו: "בראשון לציון", "מאתמול", "לאמא שלי", "לארבעה". אומרים שרשמנו, ולא "פספסתי את השם"."""
        s = self.s
        if "?" in text or self._given or self._drafting() or s.tries.get("detail", 0) >= 3:
            return None
        if s.did("ticket") and not ((found := fact(text)) and found.sure and (found.echo or len(text.split()) <= 3)):      # פנייה פתוחה: סיפור שלם מטופל שם
            return None
        rest = {x for x in sig if not x.startswith("life:")}
        if rest == {"another"} and len(text.split()) <= 4 and (m := _FOR_KIN.search(text.strip())):
            noted = self.line("noted_echo", it=m[0])
        elif (n := how_many(text)) > 1 and not rest - {"when"} and self.b.goal != "order" and len(text.split()) <= 4:
            noted = self.line("noted_echo", it=for_people(n))
        else:
            noted = self._fact(text, sig - {"another"})
        if noted is None:
            return None
        s.tries["detail"] = s.tries.get("detail", 0) + 1
        s.tries[s.waiting] = max(0, s.tries.get(s.waiting, 1) - 1)      # הוא לא סירב, ולכן זה לא נספר כעוד ניסיון
        told = text.strip(" .,!")
        if s.did("ticket"):
            self._add(told)
        elif all(told != a for _, a in s.learned):
            s.learned.append(("עוד פרט", told))
        return noted

    def _carry_on(self, noted: str, text: str, sig: set[str]) -> Plan:
        """אחרי ההמלצה הוא לא אמר לא, אלא הוסיף פרט. מי שמספר לאן להגיע כבר בפנים, וממשיכים איתו לצעד הבא."""
        if self._offered_now() and self.b.goal != "order":
            plan = self._close(text, sig | {"buy"}, noted)
            if noted and noted not in plan.scripted:
                plan.lead = noted
            return plan
        return Plan(scripted=noted, ask=self._advance()) if noted else Plan(scripted=self._advance())
