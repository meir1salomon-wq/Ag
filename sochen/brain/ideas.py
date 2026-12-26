"""רעיונות שהמודל מקבל באוזן ברגע הנכון.

מודל קטן יודע לדבר, ולא תמיד יודע מה כדאי לומר. הוראות ארוכות מבלבלות אותו, ורעיון אחד ליד מה שנאמר עכשיו עוזר לו מאוד.
הרעיונות כתובים בקובץ hints.yaml של העסק, והמודל מנסח אותם במילים שלו.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..hebrew.patterns import rx
from .wiki import answers


_ABOUT_HIM = rx(r"אתה|את(?= [א-ת]+ת(?![א-ת]))|אותך|איתך|אצלך|עליך|ממך|שלך|הקלטות|פרטיות|מי (?:ילמד|מלמד|יסביר|שומע)|ואם אני רוצה|ומה (?:אם|עם|בלילה|בשבת)")
_THERE = "בדיוק שם אני נכנס.", "את השיחות האלה אני לוקח ממך.", "בשביל זה אני פה.", "ברגע כזה בדיוק אני עונה במקומך.", "כאן אני יכול להוריד ממך משהו."
_AND_YOU = "וכמה כאלה נשארים היום בלי מענה?", "מי עונה אצלך היום, כשהידיים תפוסות?", "ומה קורה היום עם מי שלא נענה?", "כשזה קורה לך, אתה מספיק לחזור אליהם?", "מה אתה עושה היום כשהטלפון מצלצל באמצע?"
_WHICH = re.compile(r"(?:ואתה, מה העסק שלך\?|באיזה עסק אנחנו מדברים\?|איזה עסק יש לך\?(?: אגיד לך [^.?!]*\.)?)")      # כבר יודעים


_AT_PLACE = re.compile(r"(?<![א-ת])אני (?:(?:עכשיו|פה|כאן|עוד|בדיוק|תקוע|תקועה|יושב|יושבת|עומד|עומדת|מחכה) )*(?:בתור )?(?:בסופר|במכולת|בקופה|אצל ה?[א-ת]+|במרפאה|בקופת חולים|במוסך|במספרה|במסעדה|בבית קפה|בקניון|בבנק|בדואר|בחנות)(?![א-ת])")      # איפה הוא נמצא, ולא במה הוא עוסק
_NEAR = re.compile(r"(?<![א-ת])(?:ליד|מול|מאחורי|קרוב ל|צמוד ל) ?(?:ה)?(?:בית ספר|גן ילדים|[א-ת]+)")

@dataclass
class Trade:
    """סוג עסק: מתי הטלפון שלו כואב, ומה שואלים לקוח שלו."""
    name: str
    match: re.Pattern
    life: str
    asks: str


@dataclass
class Moment:
    match: re.Pattern
    ideas: list[str]
    aloud: bool = False            # "say" במקום "idea": נאמר כמו שהוא. בדיחה שמנסחים מחדש היא כבר לא בדיחה
    after: list[str] = field(default_factory=list)      # כשכל המשפטים המוכנים כבר נאמרו, המודל מקבל רעיון וממשיך לבד
    alone: str = ""                # מה מוסיפים לתגובה קצרה כשלא נאמר עוד כלום
    asked: bool = False            # נאמר כמו שהוא רק בתשובה לשאלה עליו. "בשבת הייתי אצל ההורים" זה לא "אתה עובד בשבת?"
    link: str = ""                 # ומה מחבר בינה לבין התשובה הזאת
    brief: bool = False            # תגובה קצרה ("צודק, אני איטי"), שאחריה עונים גם על שאר מה שנאמר
    outside: bool = False          # רק מחוץ למשחק תפקידים: "כמה זה עולה" בתוכו שואל על הפיצה


class Ideas:
    def __init__(self, trades: list[Trade], moments: list[Moment], topics: list[Moment]):
        self.trades, self.moments, self.topics = trades, moments, topics

    @classmethod
    def load(cls, file: Path) -> Ideas:
        raw = (yaml.safe_load(file.read_text(encoding="utf-8")) if file.exists() else None) or {}

        for m in [*(raw.get("moments") or [])]:             # רעיון שהוא כולו משפט אחד במרכאות נאמר כמו שהוא, והמודל ממשיך ממנו אם שאלו שוב
            if "say" not in m and all(re.fullmatch(r'"[^"]+"', str(i).strip()) for i in m["idea"]):
                m["say"], m["asked"] = [str(i).strip().strip('"') for i in m["idea"]], True

        def moments(key: str) -> list[Moment]:
            return [Moment(rx(m["match"], re.I), [str(i) for i in m.get("say") or m["idea"]], "say" in m, m.get("idea", []) if "say" in m else [], m.get("alone", ""), bool(m.get("asked")), m.get("link", ""), bool(m.get("brief")), m.get("when") == "self")
                    for m in raw.get(key) or []]
        return cls([Trade(t["name"], rx(t["match"], re.I), t["life"], t["asks"]) for t in raw.get("trades") or []], moments("moments"), moments("topics"))

    def trade(self, text: str) -> Trade | None:
        """העסק שהוזכר. כשהוזכרו כמה, הביטוי הארוך הוא המדויק: "מרפאת שיניים" ולא "מרפאה"."""
        text = _NEAR.sub(" ", _AT_PLACE.sub(" ", text))                          # "קיוסק ליד בית ספר" הוא קיוסק
        found = [(len(m[0]), -m.start(), i) for i, t in enumerate(self.trades) if (m := t.match.search(text))]
        return self.trades[max(found)[2]] if found else None

    def aloud(self, text: str, used: dict[str, int], life: str = "", known: bool = False) -> str:
        """מה שנאמר כמו שהוא: בדיחה, או תשובה לרגע שמכריע את השיחה ("למה שאסגור איתך?").

        ברגעים האלה מודל קטן נחלש, והאדם לא מוכן לחכות. ``life`` הוא מה שקורה בטלפון של העסק שלו, ונכנס לתשובה.
        """
        out: list[str] = []
        tail = ""
        for m in [*self.moments, *self.topics]:
            if not m.aloud or m.asked and not _ABOUT_HIM.search(text) or not m.match.search(text) or out and m.brief:
                continue
            if told := self._told(m, used, life, known):
                if out and m.link and not used.get("link"):
                    used["link"] = 1
                    out.append(m.link)
                out.append(told)
                tail = m.alone
                if not m.brief:
                    break
        return " ".join([*out, tail]).strip()

    def lines(self) -> list[str]:
        """כל מה שנאמר כמו שהוא, כדי להקריא אותו מראש."""
        said = [p for m in [*self.moments, *self.topics] if m.aloud for i in [*m.ideas, m.alone, m.link] for p in i.split("$life. ") if p]
        return [*said, *(f"{a}." for a in answers()), *_THERE, *_AND_YOU, *(f"{t.life}." for t in self.trades)]

    def meet(self, trade: Trade, turn: int) -> str:
        """הוא סיפר איזה עסק יש לו. מראים לו מיד שמכירים את היום שלו, ושואלים דבר אחד."""
        n = turn + zlib.crc32(trade.name.encode())             # לא אותו משפט לכל עסק: מי ששומע שתי שיחות מבין שזה תסריט
        return f"{trade.life}. {_THERE[n % len(_THERE)]} {_AND_YOU[n // 7 % len(_AND_YOU)]}"

    def _told(self, m: Moment, used: dict[str, int], life: str, known: bool) -> str:
        """המשפט הבא שעוד לא נאמר בשיחה הזאת. כשנגמרו, ויש למודל רעיון להמשיך ממנו, הוא ממשיך."""
        fresh = [i for i in m.ideas if (life or "$life" not in i) and f"said:{i[:40]}" not in used]
        if life:                                             # תשובה על העסק שלו עדיפה על תשובה כללית
            fresh.sort(key=lambda i: "$life" not in i)
        if not fresh:
            return "" if m.after or m.brief else self._next(m, used)
        used[f"said:{fresh[0][:40]}"] = 1
        return (_WHICH.sub("", fresh[0]) if known else fresh[0]).replace("$life", life).strip()

    @staticmethod
    def _next(m: Moment, used: dict[str, int], ideas: list[str] | None = None) -> str:
        ideas = ideas or m.ideas
        key = f"idea:{ideas[0][:24]}"
        n = used.get(key, 0)
        used[key] = n + 1
        return ideas[n % len(ideas)]

    def about_me(self, text: str) -> bool:
        return any(m.match.search(text) for m in self.moments)

    def find(self, text: str, acting: bool, used: dict[str, int]) -> str:
        """הרעיון שהכי מתאים למה שנאמר. ``used`` זוכר מה כבר עלה, כדי שבדיחה לא תחזור פעמיים."""
        for m in [*self.moments, *self.topics]:
            if m.aloud and not m.after or m.outside and acting or not m.match.search(text):
                continue
            return self._next(m, used, m.after)
        return ""
